"""The tile registry: every physical tile of each content set. Data only.

Maintained by hand. Each pair of counts is ``(pool_1, pool_2)``, the publisher's first and
second tier, and the enabled sets add up. The list is the complete supply, starting tiles
included: the starting layout takes its tiles out before the pools are shuffled
(``starting_layout``). Checked when loaded (``karak2.engine.tiles``). Decisions B-09 to B-39 in
docs/20-architecture/board-and-tiles.adoc.

A count is a whole number, 0 or more. ``artwork_id`` names a picture in an operator's local
artwork manifest; no picture is part of this package. ``populated: False`` marks a tile that
brings no entities when discovered (``entity_registry`` says how many the others get): Goblin
Cave, Stone Eater Mines and Rifts by KR2-IMP PDF p. 2; ``hell``, provisionally, on the
unconfirmed reading that it is the Dark General's tile. ``chaos`` and ``inferno`` have no
pictures identified yet, so they list no tiles.

Reference totals, for what remains after the default starting layout: ``base`` 18 and 10,
``imperium`` 4 and 4 (KR2-BASE and KR2-IMP, PDF p. 2).
"""

TILES = {
    # Starting tile.
    "HEX6A_h_start":      {"geometry": "HEX_6A", "artwork_id": "hex6a_h_start"},
    "HEX2A_sss_terrain":  {"geometry": "HEX_2A", "artwork_id": "hex2a_sss_terrain"},
    "HEX2B_www_terrain":  {"geometry": "HEX_2B", "artwork_id": "hex2b_www_terrain"},
    "HEX2C_fff_terrain":  {"geometry": "HEX_2C", "artwork_id": "hex2c_fff_terrain"},
    "HEX3A_fw_terrain":   {"geometry": "HEX_3A", "artwork_id": "hex3a_fw_terrain"},
    "HEX3A_sw_terrain":   {"geometry": "HEX_3A", "artwork_id": "hex3a_sw_terrain"},
    "HEX3C_fs_terrain":   {"geometry": "HEX_3C", "artwork_id": "hex3c_fs_terrain"},
    "HEX4A_fs_terrain":   {"geometry": "HEX_4A", "artwork_id": "hex4a_fs_terrain"},
    "HEX4B_w_terrain":    {"geometry": "HEX_4B", "artwork_id": "hex4b_w_terrain"},
    "HEX4C_f_terrain":    {"geometry": "HEX_4C", "artwork_id": "hex4c_f_terrain"},
    "HEX4C_sw_terrain":   {"geometry": "HEX_4C", "artwork_id": "hex4c_sw_terrain"},
    "HEX5A_f_terrain":    {"geometry": "HEX_5A", "artwork_id": "hex5a_f_terrain"},
    "HEX5A_fs_terrain":   {"geometry": "HEX_5A", "artwork_id": "hex5a_fs_terrain"},
    "HEX5A_sw_terrain":   {"geometry": "HEX_5A", "artwork_id": "hex5a_sw_terrain"},
    "HEX5A_w_terrain":    {"geometry": "HEX_5A", "artwork_id": "hex5a_w_terrain"},
    "HEX6A_f_terrain":    {"geometry": "HEX_6A", "artwork_id": "hex6a_f_terrain"},
    "HEX6A_fw_terrain":   {"geometry": "HEX_6A", "artwork_id": "hex6a_fw_terrain"},
    "HEX6A_w_terrain":    {"geometry": "HEX_6A", "artwork_id": "hex6a_w_terrain"},
    "HEX6A_x_goblins":    {"geometry": "HEX_6A", "artwork_id": "hex6a_x_goblins", "populated": False},
    "HEX6A_x_hell":       {"geometry": "HEX_6A", "artwork_id": "hex6a_x_hell", "populated": False},
    "HEX6A_x_rift-max":   {"geometry": "HEX_6A", "artwork_id": "hex6a_x_rift_max", "populated": False},
    "HEX6A_x_rift-min":   {"geometry": "HEX_6A", "artwork_id": "hex6a_x_rift_min", "populated": False},
    "HEX6A_x_stoneeater": {"geometry": "HEX_6A", "artwork_id": "hex6a_x_stoneeater", "populated": False},
}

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
