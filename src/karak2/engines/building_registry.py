"""Which city buildings there are to build, per content set. Data only.

Maintained by hand, as the other registries are, and keyed by the same content sets. What a
building is stands in ``content/buildings.yaml``. No game builds anything yet.

Project Owner, 2 January 2027: every player has their own base set. Chaos adds a shared offer
that is drafted before the game: each pick replaces one of the player's buildings, and nothing
is shared once the game starts. Source: KR2-CHA PDF p. 2.
"""

# What every player starts with, one of each.
PLAYER_SET = ("stable", "portal", "glory_banners", "military_camp", "shooting_range", "wizard_tower")

# Tokens offered for the draft.
OFFER = {
    "base": {},
    "imperium": {},
    "chaos": {
        "basilisk_lair": 1,
        "colossi_factory": 1,
        "gryphon_aviary": 1,
        "minotaur_labyrinth": 1,
        "sentinel_grove": 1,
        "citadel": 2,
        "hospital": 2,
        "inn": 2,
        "monument": 2,
        "trading_post": 2,
    },
    "inferno": {},
}

# A building a set reprices: same building, for every player, at the new price.
PRICE_CHANGES = {
    "base": {},
    "imperium": {},
    "chaos": {"glory_banners": {"wood": 1}},
    "inferno": {},
}
