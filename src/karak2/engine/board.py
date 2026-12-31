"""The hexagonal board model: coordinates, tile definitions, placed tiles and connectivity.

Game-neutral and pure. Conventions (docs/20-architecture/board-and-tiles.adoc): axial
``(q, r)``; edges 0 to 5 counterclockwise from east; a rotation counts counterclockwise
steps. A board is a sparse mapping of occupied positions with no built-in size or shape.
A missing position is empty space. Rotated exits, walls, connections, player
coordinates and tile occupancy are always derived, never stored.

Every ``Board`` validates itself when built, so an invalid one cannot exist. A change
returns a new board and leaves the old one as it was.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

Position = tuple[int, int]

EDGES: tuple[int, ...] = (0, 1, 2, 3, 4, 5)
DIRECTIONS: tuple[Position, ...] = ((1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1))

GEOMETRIES: Mapping[str, tuple[int, ...]] = MappingProxyType(
    {
        "HEX_0A": (),
        "HEX_1A": (0,),
        "HEX_2A": (0, 1),
        "HEX_2B": (0, 2),
        "HEX_2C": (0, 3),
        "HEX_3A": (0, 1, 2),
        "HEX_3B": (0, 1, 3),
        "HEX_3C": (0, 1, 4),
        "HEX_3D": (0, 2, 4),
        "HEX_4A": (0, 1, 2, 3),
        "HEX_4B": (0, 1, 2, 4),
        "HEX_4C": (0, 1, 3, 4),
        "HEX_5A": (0, 1, 2, 3, 4),
        "HEX_6A": (0, 1, 2, 3, 4, 5),
    }
)
"""The 14 exit patterns that differ under rotation, each in its reference orientation."""


class BoardError(ValueError):
    """A definition, instance, position or board that the model does not allow."""


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def check_position(position: object) -> Position:
    if not (isinstance(position, tuple) and len(position) == 2 and all(map(_is_int, position))):
        raise BoardError(f"A position is a pair of integers, not {position!r}.")
    return position


def opposite(edge: int) -> int:
    return (edge + 3) % 6


def neighbor(position: Position, edge: int) -> Position:
    dq, dr = DIRECTIONS[edge]
    return (position[0] + dq, position[1] + dr)


def rotate_exits(exits: Iterable[int], rotation: int) -> tuple[int, ...]:
    return tuple(sorted((edge + rotation) % 6 for edge in exits))


def canonical_exits(exits: Iterable[int]) -> tuple[int, ...]:
    """The smallest sorted tuple of a pattern under rotation (its reference orientation)."""

    exits = tuple(exits)
    return min(rotate_exits(exits, rotation) for rotation in EDGES)


@dataclass(frozen=True)
class TileDefinition:
    """A reusable tile pattern in its reference orientation.

    ``geometry`` names the exit pattern where ``tile_id`` does not already do so.
    ``artwork_id`` names a picture; nothing about the tile is read from it.
    """

    tile_id: str
    exits: tuple[int, ...]
    geometry: str | None = None
    artwork_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.tile_id, str) or not self.tile_id:
            raise BoardError("A tile definition needs an id.")
        exits = self.exits
        if not isinstance(exits, tuple) or not all(_is_int(e) and e in EDGES for e in exits) or len(set(exits)) != len(exits):
            raise BoardError(f"Exits are unique edges from 0 to 5, not {exits!r}.")
        if exits != canonical_exits(exits):
            raise BoardError(f"{self.tile_id}: exits {exits} are not in the reference orientation.")


@dataclass(frozen=True)
class TileInstance:
    """One placed tile. Its identity is independent of its position and definition."""

    instance_id: str
    tile_id: str
    rotation: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.instance_id, str) or not self.instance_id:
            raise BoardError("A placed tile needs an instance id.")
        if not _is_int(self.rotation) or self.rotation not in EDGES:
            raise BoardError(f"A stored rotation is an integer from 0 to 5, not {self.rotation!r}.")


@dataclass(frozen=True)
class Board:
    """The placed tiles of one game.

    ``retired`` holds the instance ids of tiles that have left this board, so that an
    id is never given to another tile in the same game.
    """

    definitions: Mapping[str, TileDefinition]
    tiles: Mapping[Position, TileInstance]
    retired: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        definitions = dict(self.definitions)
        tiles = dict(self.tiles)
        if any(key != definition.tile_id for key, definition in definitions.items()):
            raise BoardError("Definitions are keyed by their tile id.")
        ids: set[str] = set()
        for position, tile in tiles.items():
            check_position(position)
            if not isinstance(tile, TileInstance):
                raise BoardError(f"Not a placed tile: {tile!r}.")
            if tile.tile_id not in definitions:
                raise BoardError(f"Unknown tile definition: {tile.tile_id}.")
            if tile.instance_id in ids or tile.instance_id in self.retired:
                raise BoardError(f"Instance id already used: {tile.instance_id}.")
            ids.add(tile.instance_id)
        object.__setattr__(self, "definitions", MappingProxyType(definitions))
        object.__setattr__(self, "tiles", MappingProxyType(tiles))
        object.__setattr__(self, "retired", frozenset(self.retired))

    # -- derived -----------------------------------------------------------------

    def exits_at(self, position: Position) -> tuple[int, ...]:
        """The exits of the tile there, in board directions."""

        tile = self.tiles[position]
        return rotate_exits(self.definitions[tile.tile_id].exits, tile.rotation)

    def connections(self) -> tuple[tuple[str, str], ...]:
        """Pairs of instance ids whose tiles face each other with an exit, each pair once."""

        found = []
        for position in self.tiles:
            for edge in self.exits_at(position):
                other = neighbor(position, edge)
                if edge < 3 and other in self.tiles and opposite(edge) in self.exits_at(other):
                    found.append(tuple(sorted((self.tiles[position].instance_id, self.tiles[other].instance_id))))
        return tuple(sorted(found))

    def connected_to(self, instance_id: str) -> tuple[str, ...]:
        """The tiles with an ordinary connection to this one."""

        return tuple(b if a == instance_id else a for a, b in self.connections() if instance_id in (a, b))

    # -- transitions -------------------------------------------------------------

    def placed(self, position: Position, tile: TileInstance) -> Board:
        if position in self.tiles:
            raise BoardError(f"Position is occupied: {position}.")
        return Board(self.definitions, {**self.tiles, position: tile}, self.retired)

    def removed(self, position: Position) -> Board:
        if position not in self.tiles:
            raise BoardError(f"Position is empty: {position}.")
        tiles = dict(self.tiles)
        gone = tiles.pop(position)
        return Board(self.definitions, tiles, self.retired | {gone.instance_id})

    def turned(self, position: Position, steps: int) -> Board:
        if position not in self.tiles:
            raise BoardError(f"Position is empty: {position}.")
        tile = self.tiles[position]
        turned = TileInstance(tile.instance_id, tile.tile_id, (tile.rotation + steps) % 6)
        return Board(self.definitions, {**self.tiles, position: turned}, self.retired)


def _references_of(definition: TileDefinition) -> dict[str, str]:
    """The published references a definition states, for those it states."""

    stated = {"geometry": definition.geometry, "artwork_id": definition.artwork_id}
    return {name: value for name, value in stated.items() if value is not None}


def positions_within(radius: int) -> tuple[Position, ...]:
    """Every position at most ``radius`` steps from the origin: an area to draw."""

    return tuple(
        (q, r)
        for q in range(-radius, radius + 1)
        for r in range(max(-radius, -q - radius), min(radius, -q + radius) + 1)
    )


@dataclass(frozen=True)
class BoardSnapshot:
    """What a game publishes about its board and where its players stand.

    ``player_tiles`` maps each player to the instance id of the tile they occupy; it is
    the only record of a position. A change that removes or replaces an occupied tile
    must say where its occupants go, or the new snapshot cannot be built.

    ``display_positions`` says which positions to draw, occupied or not. It is display
    configuration only: it does not limit where the board may grow, and it says nothing
    about which positions are eligible for placing a tile.
    """

    board: Board
    display_positions: tuple[Position, ...]
    player_tiles: Mapping[str, str]

    def __post_init__(self) -> None:
        if not isinstance(self.board, Board):
            raise BoardError("A snapshot needs a board.")
        for position in self.display_positions:
            check_position(position)
        if len(set(self.display_positions)) != len(self.display_positions):
            raise BoardError("Display positions repeat.")
        player_tiles = dict(self.player_tiles)
        placed = {tile.instance_id for tile in self.board.tiles.values()}
        for player_id, instance_id in player_tiles.items():
            if instance_id not in placed:
                raise BoardError(f"Player {player_id} stands on no existing tile: {instance_id!r}.")
        object.__setattr__(self, "player_tiles", MappingProxyType(player_tiles))

    def require_players(self, player_ids: Iterable[str]) -> BoardSnapshot:
        """For the engine: exactly these players have a position. Returns the snapshot."""

        if set(self.player_tiles) != set(player_ids):
            raise BoardError("Every player, and no one else, needs a position.")
        return self

    def position_of(self, player_id: str) -> Position:
        instance_id = self.player_tiles[player_id]
        return next(position for position, tile in self.board.tiles.items() if tile.instance_id == instance_id)

    def shares_position(self, player_id: str) -> bool:
        """Whether another player stands where this one does."""

        here = self.player_tiles.get(player_id)
        return here is not None and any(
            other != player_id and there == here for other, there in self.player_tiles.items()
        )

    def destinations(self, player_id: str) -> Mapping[str, Position]:
        """Where this player could step: the connected tiles, by instance id, with their positions."""

        near = set(self.board.connected_to(self.player_tiles[player_id]))
        found = sorted((t.instance_id, at) for at, t in self.board.tiles.items() if t.instance_id in near)
        return MappingProxyType(dict(found))

    def moved(self, player_id: str, instance_id: str) -> BoardSnapshot:
        """The same board with this player standing elsewhere."""

        standing = {**self.player_tiles, player_id: instance_id}
        return BoardSnapshot(self.board, self.display_positions, standing)

    def occupants(self, instance_id: str) -> tuple[str, ...]:
        return tuple(sorted(p for p, on in self.player_tiles.items() if on == instance_id))

    def describe(self) -> dict[str, Any]:
        """The published form, as fresh plain data. Exits and connections are derived here."""

        board = self.board
        return {
            "display_positions": [list(position) for position in self.display_positions],
            "tiles": [
                {
                    "instance_id": tile.instance_id,
                    "q": position[0],
                    "r": position[1],
                    "tile_id": tile.tile_id,
                    "rotation": tile.rotation,
                    "board_exits": list(board.exits_at(position)),
                    **_references_of(board.definitions[tile.tile_id]),
                }
                for position, tile in sorted(board.tiles.items())
            ],
            "connections": [list(pair) for pair in board.connections()],
            "player_tiles": dict(sorted(self.player_tiles.items())),
        }
