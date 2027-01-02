"""Entities: definitions, instances, their one location, and what stays private."""

from __future__ import annotations

import itertools
import json
from dataclasses import FrozenInstanceError, fields

import pytest

from karak2.engine import SeatSpec, ViewerContext
from karak2.engine.entities import (
    Discarded,
    Entities,
    Entity,
    EntityCatalogue,
    EntityDefinition,
    EntityError,
    HeldBy,
    InSupply,
    ItemFace,
    OnPlace,
    OpponentFace,
)
from karak2.engine.rules import Ruleset, RulesetError
from karak2.engines.entity_catalog import ENTITY_CATALOGUE
from karak2.engines.gameplay_config import PROTOTYPE, PROTOTYPE_VARIANT
from karak2.engines.placeholder import PlaceholderEngine

PLAYERS, PLACES = ("p1", "p2"), ("t1", "t2")
COUNTS = {"synthetic_double_a": 2, "synthetic_item": 1, "synthetic_opponent": 0}


def create(counts=COUNTS) -> Entities:
    numbers = itertools.count(1)
    return Entities.create(ENTITY_CATALOGUE, counts, lambda: f"e{next(numbers)}")


def move(entities, entity_id, location):
    return entities.moved(
        entity_id, location, catalogue=ENTITY_CATALOGUE, player_ids=PLAYERS, place_ids=PLACES
    )


def test_counts_decide_the_instances_and_all_start_in_the_supply():
    entities = create()

    assert [(e.entity_id, e.definition_id) for e in entities] == [
        ("e1", "synthetic_double_a"), ("e2", "synthetic_double_a"), ("e3", "synthetic_item"),
    ]
    assert entities.at(InSupply()) == entities.members
    assert len(create({"synthetic_double_a": 5})) == 5


def test_rulesets_choose_counts_without_changing_a_definition():
    before = ENTITY_CATALOGUE.definitions

    first, second = (Entities.create(ENTITY_CATALOGUE, r.entity_counts) for r in (PROTOTYPE, PROTOTYPE_VARIANT))

    assert (len(first), len(second)) == (7, 5)
    assert ENTITY_CATALOGUE.definitions == before


def test_ids_are_opaque_and_unrelated_between_games():
    first, second = (Entities.create(ENTITY_CATALOGUE, COUNTS) for _ in range(2))
    ids = [e.entity_id for e in (*first, *second)]

    assert len(set(ids)) == len(ids)
    assert not any("synthetic" in i for i in ids)


def test_a_move_keeps_identity_and_has_exactly_one_record():
    entities = create()

    for location in (OnPlace("t1"), HeldBy("p1"), OnPlace("t2"), HeldBy("p2"), Discarded(), InSupply()):
        moved = move(entities, "e1", location)

        assert (moved["e1"].definition_id, moved["e1"].location) == ("synthetic_double_a", location)
        assert len(moved) == len(entities)
        assert sum(e.entity_id == "e1" for place in {x.location for x in moved} for e in moved.at(place)) == 1
        entities = moved


def test_what_a_player_has_is_derived_from_locations():
    before = create()

    held = move(move(before, "e1", HeldBy("p1")), "e3", HeldBy("p1"))

    assert [e.entity_id for e in held.held_by("p1")] == ["e1", "e3"]
    assert held.held_by("p2") == before.held_by("p1") == ()
    assert [e.entity_id for e in move(held, "e1", OnPlace("t1")).held_by("p1")] == ["e3"]


def test_structure_is_checked_and_gameplay_legality_is_not():
    """An opponent face in a player's hands, or any number of items, is well formed."""

    entities = create({"synthetic_opponent": 4})

    for entity in entities.members:
        entities = move(entities, entity.entity_id, HeldBy("p1"))

    assert len(entities.held_by("p1")) == 4


def test_the_model_stores_no_face_and_no_possession_list():
    assert [f.name for f in fields(Entity)] == ["entity_id", "definition_id", "location", "item_up"]
    assert [f.name for f in fields(Entities)] == ["members"]


def test_nothing_can_be_changed_in_place():
    members = list(create().members)
    entities = Entities(members)
    definitions = list(ENTITY_CATALOGUE.definitions)
    catalogue = EntityCatalogue(definitions)
    members.clear()
    definitions.clear()

    assert len(entities) == 3 and len(catalogue.definitions) == 4
    for target, name in (
        (entities, "members"), (entities["e1"], "location"), (catalogue, "definitions"),
        (catalogue.definitions[0], "opponent"), (catalogue.definitions[0].item, "category"),
        (HeldBy("p1"), "player_id"),
    ):
        with pytest.raises(FrozenInstanceError):
            setattr(target, name, None)
    hash((entities, catalogue))


class Text(str):
    pass


@pytest.mark.parametrize(
    "build",
    [
        lambda: EntityDefinition("", "n", item=ItemFace("c")),
        lambda: EntityDefinition("d", "n"),
        lambda: EntityDefinition(Text("d"), "n", item=ItemFace("c")),
        lambda: EntityDefinition("d", "n", opponent=OpponentFace(0)),
        lambda: EntityDefinition("d", "n", opponent=OpponentFace(True)),
        lambda: EntityDefinition("d", "n", opponent=3),
        lambda: EntityDefinition("d", "n", item=ItemFace(["c"])),
        lambda: EntityCatalogue((ENTITY_CATALOGUE.definitions[0],) * 2),
        lambda: EntityCatalogue(("d",)),
        lambda: Entity(1, "d"),
        lambda: Entity("e", Text("d")),
        lambda: Entity("e", "d", "t1"),
        lambda: Entity("e", "d", OnPlace(1)),
        lambda: Entity("e", "d", HeldBy(Text("p1"))),
        lambda: Entities((Entity("e", "d"),) * 2),
        lambda: Entities(("e",)),
        lambda: create({"nothing": 1}),
        lambda: create({"synthetic_item": -1}),
        lambda: create({"synthetic_item": 1.0}),
        lambda: create()["e9"],
        lambda: move(create(), "e9", Discarded()),
        lambda: move(create(), "e1", HeldBy("p9")),
        lambda: move(create(), "e1", OnPlace("t9")),
        lambda: move(create(), "e1", None),
        lambda: Entities((Entity("e", "nothing"),)).require_known(ENTITY_CATALOGUE, PLAYERS, PLACES),
    ],
)
def test_values_that_do_not_fit_are_refused(build):
    with pytest.raises(EntityError):
        build()


@pytest.mark.parametrize("count", [-1, 1.5, True])
def test_a_ruleset_refuses_a_count_that_is_not_a_whole_number(count):
    with pytest.raises(RulesetError):
        Ruleset("r", 2, 2, 4, (), entity_counts={"synthetic_item": count})


@pytest.mark.parametrize("key", [Text("synthetic_item"), "", 1], ids=["subclass", "empty", "number"])
@pytest.mark.parametrize("count", [0, 1])
def test_counts_are_keyed_by_plain_text_ids_even_when_zero(key, count):
    with pytest.raises(RulesetError):
        Ruleset("r", 2, 2, 4, (), entity_counts={key: count})
    with pytest.raises(EntityError):
        create({key: count})


def test_an_engine_refuses_a_ruleset_naming_an_unknown_definition():
    with pytest.raises(EntityError):
        PlaceholderEngine(ruleset=Ruleset("r", 2, 2, 4, (), entity_counts={"nothing": 1}))


def test_a_game_holds_its_own_entities_and_publishes_nothing_about_them():
    engines = [PlaceholderEngine(), PlaceholderEngine()]
    for engine in engines:
        engine.setup([SeatSpec("p1", "Ann"), SeatSpec("p2", "Bo")])
    ids = {e.entity_id for e in engines[0]._entities}

    assert len(ids) == 7 and not ids & {e.entity_id for e in engines[1]._entities}
    assert engines[0]._entities.at(InSupply()) == engines[0]._entities.members

    views = [
        engines[0].project(ViewerContext(frozenset(owned), host))
        for owned, host in ((("p1",), True), (("p2",), False), ((), False))
    ]
    assert views[0] == views[1] == views[2]
    published = json.dumps([views[0], engines[0].interaction().__repr__()])
    assert "synthetic_double" not in published and "Test entity" not in published
    assert not any(i in published for i in ids)
