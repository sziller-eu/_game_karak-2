"""The default starting layout. Configuration data, edited by hand.

Each placement names a registered tile, its axial coordinates and its rotation. The tiles
are taken from the registry's supply (``tile_registry``); a layout declares no counts.
Decisions B-28, B-32 and B-38 in docs/20-architecture/board-and-tiles.adoc.
"""

STARTING_LAYOUT = (
    {"tile": "HEX6A_w_terrain", "q": -1, "r": 0, "rotation": 0},
    {"tile": "HEX6A_h_start", "q": 0, "r": 0, "rotation": 0},
    {"tile": "HEX6A_w_terrain", "q": 1, "r": 0, "rotation": 0},
)

# Where every player begins: a position the layout occupies.
START_POSITION = (0, 0)
