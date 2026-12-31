# DRAFT tile registry: data only, for the Project Owner to fill in.
#
# Not part of the application: nothing imports it and it is not packaged. Its shape and
# format are provisionally accepted. See board-and-tiles.adoc, "Tile content, draw pools and
# artwork names" (B-09 to B-39). Edit this file; never regenerate it over entered counts.
#
# EVERY FILL_ME IS A MISSING COUNT. The name is deliberately undefined, so evaluating this
# file fails until each one is replaced by a whole number. Write 0 where a set adds none.
#     Check:  python3 docs/20-architecture/tile-registry-draft.py   (silent when complete)
#
# Each pair is (pool_1, pool_2). Enabled sets add up (B-17).
#
# This is the complete tile inventory, starting tiles included (B-27). The default starting
# layout takes 2 x HEX6A_w_terrain and 1 x HEX6A_h_start out before shuffling (B-29).
#
# pool_1 is the first tier, pool_2 the second (B-18). Reference totals for what remains
# after that extraction (the registered base pool_1 is therefore 3 higher):
#     base      18 and 10   (KR2-BASE, PDF p. 2)
#     imperium   4 and  4   (KR2-IMP, PDF p. 2)
# The list holds only pictures present on 31 December 2026; add lines as more are prepared.

TILES = {
    # Starting tile (B-27).
    "HEX6A_h_start":      {"geometry": "HEX_6A", "artwork": "HEX6A_h_start.png"},
    "HEX2A_sss_terrain":  {"geometry": "HEX_2A", "artwork": "HEX2A_sss_terrain.png"},
    "HEX2B_www_terrain":  {"geometry": "HEX_2B", "artwork": "HEX2B_www_terrain.png"},
    "HEX2C_fff_terrain":  {"geometry": "HEX_2C", "artwork": "HEX2C_fff_terrain.png"},
    "HEX3A_fw_terrain":   {"geometry": "HEX_3A", "artwork": "HEX3A_fw_terrain.png"},
    "HEX3A_sw_terrain":   {"geometry": "HEX_3A", "artwork": "HEX3A_sw_terrain.png"},
    "HEX3C_fs_terrain":   {"geometry": "HEX_3C", "artwork": "HEX3C_fs_terrain.png"},
    "HEX4A_fs_terrain":   {"geometry": "HEX_4A", "artwork": "HEX4A_fs_terrain.png"},
    "HEX4B_w_terrain":    {"geometry": "HEX_4B", "artwork": "HEX4B_w_terrain.png"},
    "HEX4C_f_terrain":    {"geometry": "HEX_4C", "artwork": "HEX4C_f_terrain.png"},
    "HEX4C_sw_terrain":   {"geometry": "HEX_4C", "artwork": "HEX4C_sw_terrain.png"},
    "HEX5A_f_terrain":    {"geometry": "HEX_5A", "artwork": "HEX5A_f_terrain.png"},
    "HEX5A_fs_terrain":   {"geometry": "HEX_5A", "artwork": "HEX5A_fs_terrain.png"},
    "HEX5A_sw_terrain":   {"geometry": "HEX_5A", "artwork": "HEX5A_sw_terrain.png"},
    "HEX5A_w_terrain":    {"geometry": "HEX_5A", "artwork": "HEX5A_w_terrain.png"},
    "HEX6A_f_terrain":    {"geometry": "HEX_6A", "artwork": "HEX6A_f_terrain.png"},
    "HEX6A_fw_terrain":   {"geometry": "HEX_6A", "artwork": "HEX6A_fw_terrain.png"},
    "HEX6A_w_terrain":    {"geometry": "HEX_6A", "artwork": "HEX6A_w_terrain.png"},
    "HEX6A_x_goblins":    {"geometry": "HEX_6A", "artwork": "HEX6A_x_goblins.png"},
    "HEX6A_x_hell":       {"geometry": "HEX_6A", "artwork": "HEX6A_x_hell.png"},
    "HEX6A_x_rift-max":   {"geometry": "HEX_6A", "artwork": "HEX6A_x_rift-max.png"},
    "HEX6A_x_rift-min":   {"geometry": "HEX_6A", "artwork": "HEX6A_x_rift-min.png"},
    "HEX6A_x_stoneeater": {"geometry": "HEX_6A", "artwork": "HEX6A_x_stoneeater.png"},
}

CONTENT_SETS = {
    "base": {  # mandatory, always enabled (B-09)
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
    "imperium": {  # optional (B-20)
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
    "chaos": {  # optional (B-20); no pictures identified yet, so no lines yet
        "mandatory": False,
        "pools": {},
    },
    "inferno": {  # optional (B-20); no pictures identified yet, so no lines yet
        "mandatory": False,
        "pools": {},
    },
}
