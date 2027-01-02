from collections import Counter

import pytest

from karak2.engine.entities import EntityError
from karak2.engines import content_loader, dice_registry

DIE = """
d:
  name: D
  faces:
    a: {dm: 1, at: 0, effect: null}
    b: {dm: 0, at: 1, effect: null}
  sides: %s
"""


def test_the_hero_die_sides_are_as_entered():
    dice, _ = content_loader.load_dice()
    hero = dice["hero"]
    values = {side: (hero["faces"][face]["dm"], hero["faces"][face]["at"]) for side, face in hero["sides"].items()}

    assert values == {1: (2, 0), 2: (1, 0), 3: (1, 1), 4: (0, 1), 5: (0, 2), 6: (0, 3)}


def test_every_army_die_of_the_supply_is_defined():
    dice, graphics = content_loader.load_dice()

    assert set(dice_registry.CONTENT_SETS["base"]) <= set(dice)
    assert sum(pictures["die"] == "hero" for pictures in graphics.values()) == 11
    assert sum(len(pictures["faces"]) for pictures in graphics.values()) == 89


@pytest.mark.parametrize("sides", [
    "{1: a, 2: b}",
    "{1: a, 2: a, 3: a, 4: a, 5: a, 6: a}",
    "{1: a, 2: b, 3: c, 4: a, 5: a, 6: a}",
])
def test_wrong_sides_are_refused(sides):
    with pytest.raises(EntityError):
        content_loader.parse_dice(DIE % sides)


def test_a_picture_set_must_cover_every_face():
    dice = content_loader.parse_dice(DIE % "null")

    with pytest.raises(EntityError):
        content_loader.parse_dice_graphics("s: {die: d, faces: {a: a.png}}", dice)


def test_the_sides_are_as_the_owner_counted_them():
    dice, _ = content_loader.load_dice()
    counts = {die_id: Counter(die["sides"].values()) for die_id, die in dice.items() if die_id != "hero"}

    assert counts == {
        "knight": {"skull": 1, "sword_1": 4, "sword_2": 1},
        "archer": {"skull": 2, "sword_1": 2, "sword_2": 2},
        "mage": {"skull": 2, "sword_1": 1, "sword_2": 3},
        "bear": {"blank": 2, "sword_1": 4},
        "skeleton": {"blank": 1, "skull": 2, "sword_1": 3},
        "titan": {"blank": 1, "sword_1": 2, "sword_2": 3},
        "emperor_guard": {"shield": 2, "sword_1": 4},
        "lord_of_time": {"hourglass": 2, "x": 1, "sword_1": 2, "sword_2": 1},
    }
