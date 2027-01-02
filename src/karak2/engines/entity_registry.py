"""Which monster armies each game mode adds, and how many. Data only.

Maintained by hand, as the tile registry is, and keyed by the same content sets. A count is
the only thing about an entity that depends on the mode; everything else is its definition
in ``content/entities.yaml``. The enabled sets add up, so a mode can bring a new kind or
more of one that another mode already has.
"""

CONTENT_SETS = {
    "base": {
        "SkeletonWarriors": 7,
        "FireEaters": 6,
        "ShadowEaters": 5,
        "SkeletalHulks": 3,
        "SkeletonRiders": 5,
        "EnvoyOfDeath": 4,
        "HammerFollowers": 1,
        "DryadOfAction": 1,
        "DryadOfGlory": 1,
        "DryadOfProtection": 1,
        "DryadOfResources": 1,
        "DryadOfTitan": 1,
    },
    "imperium": {
        "Ghosts": 3,
        "LordOfTime": 1,
        },

    "chaos": {},
    "inferno": {},
}

# How many entities a discovered tile gets, by the draw pool it came from (KR2-BASE PDF p. 5).
ENTITIES_PER_POOL = {1: 1, 2: 2}
