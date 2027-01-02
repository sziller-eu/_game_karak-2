"""Items held by players: armies turned to loot, slot limits, and taking up or putting down."""

import pytest

from karak2.engine import CommandRejected, SeatSpec, ViewerContext
from karak2.engine.entities import Discarded, Entities, Entity, HeldBy, OnPlace
from karak2.engines.placeholder import PlaceholderEngine
from karak2.engines.registry_board import RegistryBoard

SEATS = [SeatSpec("p1", "Ada"), SeatSpec("p2", "Bea")]


def game(*definitions, item_up=False, held=()):
    """A game with the named armies on the first player's place, and some items already held."""

    engine = PlaceholderEngine(board_source=RegistryBoard())
    engine.setup(SEATS)
    place = engine._place_of("p1")
    members = [Entity(f"h{i}", d, HeldBy("p1"), item_up=True) for i, d in enumerate(held)]
    members += [Entity(f"e{i}", d, OnPlace(place), item_up=item_up) for i, d in enumerate(definitions)]
    engine._entities = Entities(tuple(members))
    return engine


def view(engine):
    return engine.project(ViewerContext(frozenset(), False))


def items(engine, player_id="p1"):
    return [i["item_id"] for i in view(engine)["player_items"][player_id]]


def offered(engine):
    return [c for c in engine.interaction().decision.choices if c.command in ("test_defeat", "test_pick_up", "test_drop")]


def test_a_beaten_army_leaves_its_item_where_it_stood():
    engine = game("SkeletonWarriors", "FireEaters")

    engine.apply("test_defeat", {"entity_id": "e0"})

    assert items(engine) == []
    sword, army = view(engine)["entities"]
    assert sword["name"] == "Sword" and sword["item_type"] == "weapon" and "strength" not in sword
    assert army["name"] == "Fire Eaters" and army["strength"] == 1


def test_picking_up_is_a_choice_of_its_own():
    engine = game("SkeletonWarriors")
    engine.apply("test_defeat", {"entity_id": "e0"})

    engine.apply("test_pick_up", {"entity_id": "e0"})

    assert items(engine) == ["sword"] and view(engine)["entities"] == [] and items(engine, "p2") == []


def test_a_die_token_leaves_the_game():
    engine = game("LordOfTime")

    engine.apply("test_defeat", {"entity_id": "e0"})

    assert engine._entities["e0"].location == Discarded() and view(engine)["entities"] == []


def test_with_no_room_one_of_the_same_type_is_left_on_the_place():
    engine = game("HammerFollowers", item_up=True, held=("SkeletonWarriors", "SkeletonWarriors", "FireEaters"))

    with pytest.raises(CommandRejected) as refused:
        engine.apply("test_pick_up", {"entity_id": "e0"})
    assert refused.value.code == "no_room"
    with pytest.raises(CommandRejected) as refused:
        engine.apply("test_pick_up", {"entity_id": "e0", "drop_id": "h2"})  # a spell for a weapon
    assert refused.value.code == "wrong_type"

    engine.apply("test_pick_up", {"entity_id": "e0", "drop_id": "h0"})

    assert sorted(items(engine)) == ["fireball", "hammer", "sword"]
    assert [e["loot_id"] for e in view(engine)["entities"]] == ["sword"]


@pytest.mark.parametrize(("definition", "limit"), [("SkeletonWarriors", 2), ("FireEaters", 3), ("DryadOfGlory", 1)])
def test_each_type_has_its_limit(definition, limit):
    engine = game(*[definition] * (limit + 1), item_up=True)

    for i in range(limit):
        engine.apply("test_pick_up", {"entity_id": f"e{i}"})
    with pytest.raises(CommandRejected):
        engine.apply("test_pick_up", {"entity_id": f"e{limit}"})
    assert len(items(engine)) == limit


def test_soul_stones_are_not_limited():
    engine = game(*["EnvoyOfDeath"] * 4, item_up=True)

    for i in range(4):
        engine.apply("test_pick_up", {"entity_id": f"e{i}"})

    assert items(engine) == ["soulstone-2"] * 4


def test_an_item_can_be_put_down():
    engine = game(held=("SkeletonWarriors",))

    engine.apply("test_drop", {"entity_id": "h0"})

    assert items(engine) == [] and [e["name"] for e in view(engine)["entities"]] == ["Sword"]


@pytest.mark.parametrize(
    ("command", "payload"),
    [
        ("test_defeat", {"entity_id": "h0"}),
        ("test_pick_up", {"entity_id": "e0"}),  # the army still stands
        ("test_pick_up", {"entity_id": "nothing"}),
        ("test_drop", {"entity_id": "e0"}),
    ],
)
def test_only_what_is_there_can_be_used(command, payload):
    engine = game("FireEaters", held=("SkeletonWarriors",))
    before = engine._entities

    with pytest.raises(CommandRejected) as refused:
        engine.apply(command, payload)

    assert refused.value.code == "not_there" and engine._entities is before


def test_the_offered_choices_follow_what_is_there():
    engine = game("SkeletonWarriors", "SkeletonWarriors")

    assert [c.label for c in offered(engine)] == ["Test: defeat Skeleton Warriors"]
    engine.apply("test_defeat", {"entity_id": "e0"})
    assert [c.label for c in offered(engine)] == ["Test: defeat Skeleton Warriors", "Test: pick up Sword"]


def test_the_synthetic_board_has_no_items():
    engine = PlaceholderEngine()
    engine.setup(SEATS)

    assert "player_items" not in view(engine) and not offered(engine)
    assert not {"test_defeat", "test_pick_up", "test_drop"} & set(engine.commands())


def test_a_resource_cart_is_carried_in_a_spell_slot():
    engine = game("SkeletalHulks", item_up=True, held=("FireEaters", "FireEaters", "FireEaters"))

    with pytest.raises(CommandRejected) as refused:
        engine.apply("test_pick_up", {"entity_id": "e0"})
    assert refused.value.code == "no_room"

    engine.apply("test_pick_up", {"entity_id": "e0", "drop_id": "h0"})

    assert sorted(items(engine)) == ["fireball", "fireball", "resource-cart"]
