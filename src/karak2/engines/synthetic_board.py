"""Test data for the placeholder engine: synthetic tiles and a fixed starting board.

None of this is Karak 2 content. The ids are temporary and the layout exists only to
show connections, loops, blocked seams, openings and repeated definitions.
"""

from __future__ import annotations

from karak2.engine.board import Board, BoardSnapshot, Position, TileDefinition, TileInstance

CATALOGUE: tuple[TileDefinition, ...] = tuple(
    TileDefinition(tile_id, exits)
    for tile_id, exits in (
        ("HEX_0A", ()),
        ("HEX_1A", (0,)),
        ("HEX_2A", (0, 1)),
        ("HEX_2B", (0, 2)),
        ("HEX_2C", (0, 3)),
        ("HEX_3A", (0, 1, 2)),
        ("HEX_3B", (0, 1, 3)),
        ("HEX_3C", (0, 1, 4)),
        ("HEX_3D", (0, 2, 4)),
        ("HEX_4A", (0, 1, 2, 3)),
        ("HEX_4B", (0, 1, 2, 4)),
        ("HEX_4C", (0, 1, 3, 4)),
        ("HEX_5A", (0, 1, 2, 3, 4)),
        ("HEX_6A", (0, 1, 2, 3, 4, 5)),
    )
)

STARTING_TILES: tuple[tuple[Position, str, int], ...] = (
    ((0, 0), "HEX_4A", 0),
    ((1, 0), "HEX_3B", 3),
    ((1, -1), "HEX_4C", 0),
    ((0, -1), "HEX_5A", 5),
    ((-1, 0), "HEX_4C", 2),
    ((-1, 1), "HEX_5A", 1),
    ((2, 0), "HEX_4B", 2),
    ((0, -2), "HEX_2A", 5),
    ((1, -2), "HEX_3B", 3),
    ((2, -2), "HEX_3A", 3),
    ((-1, -1), "HEX_3A", 4),
    ((2, -1), "HEX_3B", 2),
    ((-2, 0), "HEX_4B", 5),
    ((-2, 1), "HEX_3B", 5),
    ((0, 1), "HEX_3A", 5),
    ((1, 1), "HEX_3C", 3),
    ((-2, 2), "HEX_3A", 0),
    ((-1, 2), "HEX_3C", 2),
    ((0, 2), "HEX_4B", 1),
)

TEST_INTERACTION_AT = "t2"
"""Arriving here raises the synthetic mandatory interaction: test setup, not a game rule."""

DISPLAY_RADIUS = 4
"""How far around the origin the prototype draws empty positions. Not a board limit."""


def _disk(radius: int) -> tuple[Position, ...]:
    return tuple(
        (q, r)
        for q in range(-radius, radius + 1)
        for r in range(max(-radius, -q - radius), min(radius, -q + radius) + 1)
    )


def starting_board(player_ids: tuple[str, ...]) -> BoardSnapshot:
    """Everyone starts on the tile at the origin: test setup, not a game rule."""

    tiles = {
        position: TileInstance(f"t{number}", tile_id, rotation)
        for number, (position, tile_id, rotation) in enumerate(STARTING_TILES, start=1)
    }
    board = Board({d.tile_id: d for d in CATALOGUE}, tiles)
    start = board.tiles[(0, 0)].instance_id
    snapshot = BoardSnapshot(board, _disk(DISPLAY_RADIUS), dict.fromkeys(player_ids, start))
    return snapshot.require_players(player_ids)
