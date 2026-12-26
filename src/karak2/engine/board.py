"""The hexagonal board model: coordinates, tile definitions, placed tiles and connectivity.

Game-neutral and pure. Conventions (docs/20-architecture/board-and-tiles.adoc): axial
``(q, r)``; edges 0 to 5 counterclockwise from east; a rotation counts counterclockwise
steps. A board is a sparse mapping of occupied positions with no built-in size or shape.
A missing position is empty space. Rotated exits, walls and connections are always
derived, never stored.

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
    """A reusable tile pattern in its reference orientation."""

    tile_id: str
    exits: tuple[int, ...]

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


@dataclass(frozen=True)
class BoardSnapshot:
    """What a game publishes about its board.

    ``display_positions`` says which positions to draw, occupied or not. It is display
    configuration only: it does not limit where the board may grow, and it says nothing
    about which positions are eligible for placing a tile.
    """

    board: Board
    display_positions: tuple[Position, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.board, Board):
            raise BoardError("A snapshot needs a board.")
        for position in self.display_positions:
            check_position(position)
        if len(set(self.display_positions)) != len(self.display_positions):
            raise BoardError("Display positions repeat.")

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
                }
                for position, tile in sorted(board.tiles.items())
            ],
            "connections": [list(pair) for pair in board.connections()],
        }
