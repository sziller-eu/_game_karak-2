"""Discovering a new tile: eligible places, the draw, the pending placement and its confirmation.

Game-neutral and pure. Every value is immutable and every function returns new values or raises
:class:`DiscoveryError`, so a refused request leaves all state as it was. Nothing here knows of
turns, players' rights, the web or drawing: a caller decides who may ask and when.

Positions have no bound: the board may grow in any direction, however far. The area a client
draws (``BoardSnapshot.display_positions``) plays no part here.
Documented in docs/20-architecture/board-and-tiles.adoc (B-40 to B-47).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from karak2.engine.board import (
    DIRECTIONS,
    EDGES,
    Board,
    BoardSnapshot,
    Position,
    TileDefinition,
    TileInstance,
    check_position,
    neighbor,
    opposite,
    rotate_exits,
)

_STEPS = {"left": 1, "right": -1}
"""Left turns counterclockwise, which counts the rotation up; right counts it down."""


class DiscoveryError(ValueError):
    """A refused request. ``code`` is stable; the message is for people."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class DrawPools:
    """The two ordered stacks still to be drawn, index 0 on top. Never published."""

    first: tuple[TileInstance, ...] = ()
    second: tuple[TileInstance, ...] = ()

    def remaining(self) -> tuple[int, int]:
        return (len(self.first), len(self.second))

    def is_empty(self) -> bool:
        return not (self.first or self.second)

    def draw(self) -> tuple[TileInstance, int, DrawPools]:
        """The top instance, the number of its pool, and the pools without it."""

        if self.first:
            return self.first[0], 1, DrawPools(self.first[1:], self.second)
        if self.second:
            return self.second[0], 2, DrawPools(self.first, self.second[1:])
        raise DiscoveryError("no_tiles", "There is no tile left to discover.")


@dataclass(frozen=True)
class PendingDiscovery:
    """A drawn instance waiting to be placed. It is not on the board."""

    instance: TileInstance  # carries the chosen rotation
    source_pool: int
    origin: Position
    position: Position

    @property
    def entry_edge(self) -> int:
        """The side that has to open, facing back to the origin."""

        return opposite(direction_between(self.origin, self.position))


def direction_between(origin: Position, target: Position) -> int:
    """The direction of one step from ``origin`` to ``target``."""

    check_position(origin)
    check_position(target)
    step = (target[0] - origin[0], target[1] - origin[1])
    if step not in DIRECTIONS:
        raise DiscoveryError("not_adjacent", "Only a neighbouring position can be discovered.")
    return DIRECTIONS.index(step)


def expansion_sites(board: Board) -> tuple[Position, ...]:
    """The empty positions that some exit opens onto. None means the board cannot grow."""

    found = {
        neighbor(position, edge)
        for position in board.tiles
        for edge in board.exits_at(position)
        if neighbor(position, edge) not in board.tiles
    }
    return tuple(sorted(found))


def check_target(board: Board, pools: DrawPools, origin: Position, target: Position) -> None:
    """Refuse a discovery from ``origin`` to ``target`` that may not happen."""

    direction = direction_between(origin, target)
    if origin not in board.tiles:
        raise DiscoveryError("no_origin", "Discovery starts from a tile on the board.")
    if target in board.tiles:
        raise DiscoveryError("occupied", "A tile already lies there.")
    if direction not in board.exits_at(origin):
        raise DiscoveryError("blocked", "No exit leads that way.")
    if pools.is_empty():
        raise DiscoveryError("no_tiles", "There is no tile left to discover.")


def eligible_targets(board: Board, pools: DrawPools, origin: Position) -> tuple[Position, ...]:
    """Where a discovery from ``origin`` may go."""

    if pools.is_empty() or origin not in board.tiles:
        return ()
    ahead = (neighbor(origin, edge) for edge in board.exits_at(origin))
    return tuple(sorted(position for position in ahead if position not in board.tiles))


def valid_rotations(exits: Iterable[int], entry_edge: int) -> tuple[int, ...]:
    """The rotations that put an exit on ``entry_edge``, lowest first.

    Rotations that look the same are each listed: they may turn a picture differently.
    """

    exits = tuple(exits)
    return tuple(rotation for rotation in EDGES if entry_edge in rotate_exits(exits, rotation))


def _definition(definitions: Mapping[str, TileDefinition], instance: TileInstance) -> TileDefinition:
    definition = definitions.get(instance.tile_id)
    if definition is None:
        raise DiscoveryError("unknown_tile", f"Unknown tile definition: {instance.tile_id}.")
    return definition


def _turned(instance: TileInstance, rotation: int) -> TileInstance:
    return TileInstance(instance.instance_id, instance.tile_id, rotation)


def discover(
    board: Board,
    pools: DrawPools,
    origin: Position,
    target: Position,
    pending: PendingDiscovery | None = None,
) -> tuple[PendingDiscovery, DrawPools]:
    """Draw the top tile for ``target``, turned to its lowest valid rotation.

    ``pending`` is what already waits for placement; only one discovery runs at a time.
    """

    if pending is not None:
        raise DiscoveryError("placement_pending", "Place the discovered tile first.")
    check_target(board, pools, origin, target)
    instance, source_pool, remaining = pools.draw()
    entry = opposite(direction_between(origin, target))
    turns = valid_rotations(_definition(board.definitions, instance).exits, entry)
    if not turns:
        raise DiscoveryError("unplaceable", "That tile has no exit to enter by.")
    return PendingDiscovery(_turned(instance, turns[0]), source_pool, origin, target), remaining


def pending_exits(definitions: Mapping[str, TileDefinition], pending: PendingDiscovery) -> tuple[int, ...]:
    """The exits of the waiting tile in board directions."""

    return rotate_exits(_definition(definitions, pending.instance).exits, pending.instance.rotation)


def rotate(
    definitions: Mapping[str, TileDefinition], pending: PendingDiscovery, turn: str
) -> PendingDiscovery:
    """Turn ``left`` or ``right`` to the next rotation that keeps the entry open."""

    if turn not in _STEPS:
        raise DiscoveryError("invalid_turn", "A turn is 'left' or 'right'.")
    turns = valid_rotations(_definition(definitions, pending.instance).exits, pending.entry_edge)
    for step in range(1, 7):
        rotation = (pending.instance.rotation + _STEPS[turn] * step) % 6
        if rotation in turns:
            return PendingDiscovery(
                _turned(pending.instance, rotation), pending.source_pool, pending.origin, pending.position
            )
    raise DiscoveryError("unplaceable", "That tile has no exit to enter by.")


def confirm(snapshot: BoardSnapshot, player_id: str, pending: PendingDiscovery) -> BoardSnapshot:
    """The board with the waiting tile placed and this player standing on it.

    Everything is checked again against the board as it is now. The display area is carried
    over unchanged; what to draw is the caller's matter.
    """

    board = snapshot.board
    if player_id not in snapshot.player_tiles or snapshot.position_of(player_id) != pending.origin:
        raise DiscoveryError("not_at_origin", "The player no longer stands where the discovery began.")
    direction = direction_between(pending.origin, pending.position)
    if pending.position in board.tiles:
        raise DiscoveryError("occupied", "A tile already lies there.")
    if direction not in board.exits_at(pending.origin):
        raise DiscoveryError("blocked", "No exit leads that way.")
    if opposite(direction) not in pending_exits(board.definitions, pending):
        raise DiscoveryError("blocked_entry", "The tile cannot be entered from there.")
    placed = board.placed(pending.position, pending.instance)
    standing = {**snapshot.player_tiles, player_id: pending.instance.instance_id}
    return BoardSnapshot(placed, snapshot.display_positions, standing)


def widened(snapshot: BoardSnapshot) -> BoardSnapshot:
    """The same snapshot, also drawing every neighbour of every placed tile.

    What is already drawn stays. This is how the drawn area follows a board that has no limit.
    """

    drawn = set(snapshot.display_positions)
    around = {neighbor(position, edge) for position in snapshot.board.tiles for edge in EDGES}
    more = sorted((around | set(snapshot.board.tiles)) - drawn)
    return BoardSnapshot(snapshot.board, (*snapshot.display_positions, *more), snapshot.player_tiles)


def describe_pending(definitions: Mapping[str, TileDefinition], pending: PendingDiscovery) -> dict[str, Any]:
    """The published form of the waiting tile, as fresh plain data. Nothing undrawn is in it."""

    definition = _definition(definitions, pending.instance)
    references = {"geometry": definition.geometry, "artwork_id": definition.artwork_id}
    return {
        "instance_id": pending.instance.instance_id,
        "tile_id": pending.instance.tile_id,
        **{name: value for name, value in references.items() if value is not None},
        "source_pool": pending.source_pool,
        "q": pending.position[0],
        "r": pending.position[1],
        "rotation": pending.instance.rotation,
        "board_exits": list(pending_exits(definitions, pending)),
        "origin": {"q": pending.origin[0], "r": pending.origin[1]},
        "direction": direction_between(pending.origin, pending.position),
        "entry_edge": pending.entry_edge,
    }


def check_conservation(
    registered: Mapping[str, int],
    board: Board,
    pools: DrawPools,
    pending: PendingDiscovery | None = None,
) -> None:
    """Registered copies of every tile = placed + pending + both pools, each instance once."""

    instances = [*board.tiles.values(), *pools.first, *pools.second]
    if pending is not None:
        instances.append(pending.instance)
    if len({instance.instance_id for instance in instances}) != len(instances):
        raise DiscoveryError("not_conserved", "An instance is in two places.")
    found = Counter(instance.tile_id for instance in instances)
    wrong = sorted(
        tile_id for tile_id in found.keys() | registered.keys() if found[tile_id] != registered.get(tile_id, 0)
    )
    if wrong:
        raise DiscoveryError("not_conserved", f"Tile count differs from the registry: {wrong[0]}.")
