"""How many of each item every game mode puts up for sale. Data only.

Maintained by hand, as the other registries are, and keyed by the same content sets. What an
item is, its price included, stands in ``content/items.yaml``. This stock is not what monsters
drop (``loot_id`` in ``content/entities.yaml``). Nothing can be bought yet.

Source: KR2-CHA PDF p. 2, the Merchant module's 12 tokens.
"""

CONTENT_SETS = {
    "base": {},
    "imperium": {},
    "chaos": {
        "sword": 3,
        "fireball": 5,
        "hammer": 1,
        "amulet_action": 1,
        "amulet_glory": 1,
        "amulet_protection": 1,
    },
    "inferno": {},
}
