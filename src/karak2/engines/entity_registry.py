"""The entity registry: every monster army token of each content set. Data only.

Maintained by hand, as the tile registry is. ``strength`` is the front of the token, ``loot_id``
the item on its back; ``count`` in a content set says how many tokens that set adds, and the
enabled sets add up. Checked when loaded (``karak2.engine.population``). The vocabulary (entity,
entity pool, population, strength, loot_id) is Karak 1's.

Sources: names and counts KR2-BASE PDF p. 2 and KR2-IMP PDF p. 2; strengths and loot KR2-BASE
PDF p. 13 (Bestiary) and KR2-IMP PDF p. 3. One entry per amulet, each held by one Dark Dryad,
is provisional: it rests on the five Dryads, the set of five amulets they guard (KR2-BASE PDF
pp. 2 and 11) and one local scan of five tokens. ``chaos`` and ``inferno`` are not
entered yet.

Reference totals: ``base`` 36, ``imperium`` 4.
"""

ENTITIES = {
    "SkeletonWarrior":      {"name": "Skeleton Warrior", "strength": 1, "loot_id": "sword"},
    "FireEater":            {"name": "Fire Eater", "strength": 1, "loot_id": "fireball"},
    "ShadowEater":          {"name": "Shadow Eater", "strength": 2, "loot_id": "pickpocket"},
    "SkeletalHulk":         {"name": "Skeletal Hulk", "strength": 2, "loot_id": "resource_cart"},
    "HammerFollower":       {"name": "Hammer Follower", "strength": 3, "loot_id": "hammer"},
    "DarkDryadResources":   {"name": "Dark Dryad", "strength": 3, "loot_id": "amulet_resources"},
    "DarkDryadGlory":       {"name": "Dark Dryad", "strength": 3, "loot_id": "amulet_glory"},
    "DarkDryadAction":      {"name": "Dark Dryad", "strength": 3, "loot_id": "amulet_action"},
    "DarkDryadProtection":  {"name": "Dark Dryad", "strength": 3, "loot_id": "amulet_protection"},
    "DarkDryadTitan":       {"name": "Dark Dryad", "strength": 3, "loot_id": "amulet_titan"},
    "SkeletonRider":        {"name": "Skeleton Rider", "strength": 4, "loot_id": "soul_stone_small"},
    "EnvoyOfDeath":         {"name": "Envoy of Death", "strength": 6, "loot_id": "soul_stone_large"},
    "Ghost":                {"name": "Ghost", "strength": 2, "loot_id": "blessing"},
    "LordOfTime":           {"name": "Lord of Time", "strength": 3, "loot_id": "crystal_of_time"},
}

CONTENT_SETS = {
    "base": {
        "SkeletonWarrior": 7,
        "FireEater": 6,
        "ShadowEater": 5,
        "SkeletalHulk": 3,
        "HammerFollower": 1,
        "DarkDryadResources": 1,
        "DarkDryadGlory": 1,
        "DarkDryadAction": 1,
        "DarkDryadProtection": 1,
        "DarkDryadTitan": 1,
        "SkeletonRider": 5,
        "EnvoyOfDeath": 4,
    },
    "imperium": {"Ghost": 3, "LordOfTime": 1},
    "chaos": {},
    "inferno": {},
}

# How many entities a discovered tile gets, by the draw pool it came from (KR2-BASE PDF p. 5).
ENTITIES_PER_POOL = {1: 1, 2: 2}
