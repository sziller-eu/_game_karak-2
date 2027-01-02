"""How many of each tile every game mode adds. Data only.

Maintained by hand. What a tile is stands in ``content/tiles.yaml``. Each pair of counts is
``(pool_1, pool_2)``, the publisher's first and second tier, and the enabled sets add up. The
list is the complete supply, starting tiles included: the starting layout takes its tiles out
before the pools are shuffled (``starting_layout``). Checked when loaded
(``karak2.engine.tiles``). Decisions B-09 to B-39 in docs/20-architecture/board-and-tiles.adoc.

Goblin Cave, Stone Eater Mines and Rifts bring no entities by KR2-IMP PDF p. 2; ``hell`` is
the Dark General's tile (confirmed by the Project Owner). ``chaos`` and ``inferno`` have no
pictures identified yet, so they list no tiles.

Reference totals, for what remains after the default starting layout: ``base`` 18 and 10,
``imperium`` 4 and 4 (KR2-BASE and KR2-IMP, PDF p. 2).
"""

CONTENT_SETS = {
    "base": {  # mandatory, always enabled
        "mandatory": True,
        "pools": {
            "HEX2A_sss_terrain":  (0, 1),
            "HEX2B_www_terrain":  (0, 1),
            "HEX2C_fff_terrain":  (0, 1),
            "HEX3A_fw_terrain":   (1, 1),
            "HEX3A_sw_terrain":   (0, 1),
            "HEX3C_fs_terrain":   (0, 3),
            "HEX4B_w_terrain":    (3, 0),
            "HEX4C_f_terrain":    (2, 0),
            "HEX4C_sw_terrain":   (0, 1),
            "HEX5A_f_terrain":    (2, 0),
            "HEX5A_fs_terrain":   (1, 0),
            "HEX5A_sw_terrain":   (1, 0),
            "HEX5A_w_terrain":    (2, 0),
            "HEX6A_f_terrain":    (3, 0),
            "HEX6A_fw_terrain":   (1, 0),
            "HEX6A_w_terrain":    (4, 0),
            "HEX6A_x_hell":       (0, 1),
            "HEX6A_h_start":      (1, 0)
        },
    },
    "imperium": {  # optional
        "mandatory": False,
        "pools": {
            "HEX4A_fs_terrain":   (0, 1),
            "HEX4C_sw_terrain":   (0, 1),
            "HEX6A_x_goblins":    (1, 0),
            "HEX6A_x_rift-max":   (0, 2),
            "HEX6A_x_rift-min":   (2, 0),
            "HEX6A_x_stoneeater": (1, 0),
        },
    },
    "chaos": {  # optional; no pictures identified yet, so no lines yet
        "mandatory": False,
        "pools": {},
    },
    "inferno": {  # optional; no pictures identified yet, so no lines yet
        "mandatory": False,
        "pools": {},
    },
}
