from karak2.engines import dice_registry, tile_registry


def test_the_army_dice_supply_is_ten_of_each_kind():
    assert dice_registry.CONTENT_SETS["base"] == {"knight": 10, "archer": 10, "mage": 10}
    assert set(dice_registry.CONTENT_SETS) == set(tile_registry.CONTENT_SETS)


def test_chaos_adds_two_of_each_elite_unit():
    assert dice_registry.CONTENT_SETS["chaos"] == dict.fromkeys(("basilisk", "colossus", "gryphon", "minotaur", "sentinel"), 2)


def test_inferno_adds_the_last_bastion_units():
    assert dice_registry.CONTENT_SETS["inferno"] == {"warden": 4, "amazon": 4, "cavalry": 2}
