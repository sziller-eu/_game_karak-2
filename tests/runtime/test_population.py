"""The entity registry and the population of discovered tiles (issue 62)."""

from __future__ import annotations

import json
import random

import pytest

from karak2.engine import CommandRejected, SeatSpec, ViewerContext
from karak2.engine.entities import Entities, EntityError, InSupply, OnPlace
from karak2.engine.population import Population, load_entity_registry, load_per_pool
from karak2.engine.tiles import TileSetupError, load_registry
from karak2.engines import entity_registry, tile_registry, trade_registry
from karak2.engines.content_loader import ENTITY_FIELDS, ITEM_FIELDS, load_content, load_tiles, parse, require_items, require_stock
from karak2.engines.gameplay_config import PROTOTYPE
from karak2.engines.placeholder import PlaceholderEngine
from karak2.engines.registry_board import RegistryBoard
from karak2.engines.starting_layout import STARTING_LAYOUT

MAINTAINED = load_tiles()

SEATS = [SeatSpec("p1", "Ada"), SeatSpec("p2", "Bea")]
ENTITIES, ITEMS = load_content()
REGISTRY = load_entity_registry(
    {k: {f: v[f] for f in ("name", "strength", "loot_id")} for k, v in ENTITIES.items()},
    entity_registry.CONTENT_SETS,
)


def game(pool_1=0, pool_2=0, tile="open", seed=1):
    """A board with one open start tile and the given number of ``tile`` in each pool."""

    geometry = "HEX_6A"
    names = {"start", tile}
    tiles = {name: {"geometry": geometry, "artwork_id": name.lower().replace("-", "_")} for name in names}
    if tile in MAINTAINED:
        tiles[tile]["populated"] = MAINTAINED[tile].get("populated", True)
    counts = {"start": (1, 0), tile: (pool_1, pool_2)}
    source = RegistryBoard(
        tiles=tiles,
        content_sets={"base": {"mandatory": True, "pools": counts}},
        layout=({"tile": "start", "q": 0, "r": 0, "rotation": 0},),
        rng=random.Random(seed),
    )
    engine = PlaceholderEngine(board_source=source)
    engine.setup(SEATS)
    return engine


def view(engine):
    return engine.project(ViewerContext(owned_player_ids=frozenset(), is_host=False))


def discover(engine, q=1, r=0):
    engine.apply("discover", {"q": q, "r": r})
    engine.apply("confirm_placement", {})
    return engine.board().describe()


def test_each_set_holds_its_registered_armies():
    assert REGISTRY.counts(("base",)) == {"SkeletonWarriors": 7, "FireEaters": 6, "ShadowEaters": 5, "EnvoyOfDeath": 4, "HammerFollowers": 1, "DryadOfAction": 1, "DryadOfGlory": 1, "DryadOfProtection": 1, "DryadOfResources": 1, "DryadOfTitan": 1, "SkeletalHulks": 3, "SkeletonRiders": 5}
    assert REGISTRY.counts(("imperium",)) == {"Ghosts": 3, "LordOfTime": 1}
    assert set(REGISTRY.counts(("base", "imperium"))) == set(ENTITIES)


def test_entities_and_tiles_name_the_same_game_modes():
    assert set(entity_registry.CONTENT_SETS) == set(tile_registry.CONTENT_SETS)


def test_a_mode_can_add_a_new_kind_and_more_of_an_existing_one():
    registry = load_entity_registry(
        {k: {"name": k, "strength": 1, "loot_id": "x"} for k in ("A", "B")},
        {"base": {"A": 2}, "extra": {"A": 1, "B": 3}},
    )

    assert registry.counts(("base",)) == {"A": 2}
    assert registry.counts(("base", "extra")) == {"A": 3, "B": 3}


GOOD = "A: {name: A, strength: 1, loot_id: x, sort: UND, hp: 1, injury_modes: [combat], img_file: a.png}"


@pytest.mark.parametrize(
    "text",
    [
        GOOD.replace("img_file", "count: 3, img_file"),  # a count belongs to a mode, not a definition
        GOOD.replace("sort: UND, ", ""),
        GOOD.replace("sort: UND", "sort: ZZZ"),
        GOOD.replace("strength: 1", "strength:"),
        GOOD + "\n" + GOOD,
        "A: [",
        "- A",
    ],
)
def test_a_malformed_definition_file_is_refused(text):
    with pytest.raises(EntityError):
        parse(text, ENTITY_FIELDS, "test")


def test_loot_must_name_a_defined_item():
    assert {e["loot_id"] for e in ENTITIES.values()} <= set(ITEMS)
    assert all(set(item) == set(ITEM_FIELDS) for item in ITEMS.values())
    with pytest.raises(EntityError):
        require_items({"A": {"loot_id": "nothing"}}, ITEMS)


def test_the_shop_stock_is_the_merchant_modules_twelve_tokens():
    require_stock(trade_registry.CONTENT_SETS, ITEMS)
    assert set(trade_registry.CONTENT_SETS) == set(tile_registry.CONTENT_SETS)
    assert sum(trade_registry.CONTENT_SETS["chaos"].values()) == 12


@pytest.mark.parametrize("stock", [{"nothing": 1}, {"pickpocket": 1}, {"sword": -1}, {"sword": True}])
def test_a_stock_that_cannot_be_sold_is_refused(stock):
    with pytest.raises(EntityError):
        require_stock({"chaos": stock}, ITEMS)


SPECIAL = tuple(t for t, entry in MAINTAINED.items() if not entry.get("populated", True))


def test_the_tiles_that_take_no_token_are_declared_in_the_tile_registry():
    assert set(SPECIAL) == {f"HEX6A_x_{name}" for name in ("goblins", "stoneeater", "rift-max", "rift-min", "hell")}


def test_population_is_a_declared_tile_property_and_must_be_true_or_false():
    with pytest.raises(TileSetupError):
        load_registry({"a": {"geometry": "HEX_6A", "artwork_id": "a", "populated": "no"}}, tile_registry.CONTENT_SETS)


@pytest.mark.parametrize(
    "entry", [{"name": "A", "strength": 0, "loot_id": "x"}, {"name": "A", "strength": 1}, {"name": "", "strength": 1, "loot_id": "x"}]
)
def test_malformed_entries_and_counts_are_refused(entry):
    with pytest.raises(EntityError):
        load_entity_registry({"A": entry}, {})
    good = {"A": {"name": "A", "strength": 1, "loot_id": "x"}}
    for counts in ({"A": -1}, {"A": True}, {"B": 1}):
        with pytest.raises(EntityError):
            load_entity_registry(good, {"base": counts})


def test_a_new_game_has_everything_in_the_pool():
    engine = game(pool_1=1)

    assert view(engine)["entity_pool"] == 36 and view(engine)["entities"] == []
    assert len(engine._entities.at(InSupply())) == 36


@pytest.mark.parametrize("pools,expected", [({"pool_1": 1}, 1), ({"pool_2": 1}, 2)])
def test_a_confirmed_tile_is_populated_by_its_pool(pools, expected):
    engine = game(**pools)
    next_up = [e.entity_id for e in engine._entities.at(InSupply())][:expected]
    engine.apply("discover", {"q": 1, "r": 0})

    assert view(engine)["entities"] == []  # nothing is drawn before the placement is confirmed

    engine.apply("confirm_placement", {})
    place = engine._board.player_tiles["p1"]

    assert [e["entity_id"] for e in view(engine)["entities"]] == [e for e in (x.entity_id for x in engine._entities) if e in next_up]
    assert {e["place_id"] for e in view(engine)["entities"]} == {place}
    assert {e.entity_id for e in engine._entities.at(OnPlace(place))} == set(next_up)
    assert view(engine)["entity_pool"] == 36 - expected and len(engine._entities) == 36


@pytest.mark.parametrize("tile", SPECIAL)
def test_special_tiles_take_no_token(tile):
    engine = game(pool_2=1, tile=tile)
    discover(engine)

    assert view(engine)["entities"] == [] and view(engine)["entity_pool"] == 36


def test_an_emptying_pool_gives_what_it_has_and_discovery_goes_on(monkeypatch):
    monkeypatch.setitem(entity_registry.CONTENT_SETS, "base", {"SkeletonWarriors": 1})
    engine = game(pool_2=2)
    discover(engine, 1, 0)

    assert len(view(engine)["entities"]) == 1 and view(engine)["entity_pool"] == 0

    engine.apply("pass_turn", {})
    discover(engine, -1, 0)

    assert len(view(engine)["entities"]) == 1 and len(engine.board().describe()["tiles"]) == 3


LOOT = {k: v["loot_id"] for k, v in ENTITIES.items()}


def test_each_token_on_the_board_is_published_with_its_own_loot_before_any_combat():
    engine = game(pool_2=1)
    discover(engine)

    for shown in view(engine)["entities"]:
        definition = engine._entities[shown["entity_id"]].definition_id
        assert set(shown) == {"entity_id", "place_id", "name", "strength", "loot_id"}
        assert shown["loot_id"] == LOOT[definition]


def test_undrawn_loot_stays_hidden(monkeypatch):
    monkeypatch.setitem(entity_registry.CONTENT_SETS, "base", dict.fromkeys(LOOT, 1))
    engine = game(pool_2=1)

    assert not any(loot in json.dumps(view(engine)) for loot in LOOT.values())  # nothing drawn yet

    discover(engine)
    shown = view(engine)["entities"]
    published = json.dumps(view(engine))
    waiting = [LOOT[e.definition_id] for e in engine._entities.at(InSupply())]

    assert len(shown) == 2
    assert {e["loot_id"] for e in shown} == {LOOT[engine._entities[e["entity_id"]].definition_id] for e in shown}
    assert len(waiting) == len(LOOT) - 2 and not any(loot in published for loot in waiting)
    assert not any(e.entity_id in published for e in engine._entities.at(InSupply()))
    assert view(engine)["entity_pool"] == len(LOOT) - 2


def test_every_participant_sees_the_same_monsters():
    engine = game(pool_2=1)
    discover(engine)
    views = [
        engine.project(ViewerContext(owned_player_ids=frozenset(owned), is_host=host))
        for owned, host in ((set(), False), ({"p1"}, True), ({"p2"}, False))
    ]

    assert all(v["entities"] == views[0]["entities"] and v["entity_pool"] == views[0]["entity_pool"] for v in views)


@pytest.mark.parametrize(
    "per_pool",
    [
        {1: 1},
        {2: 2},
        {},
        {1: 1, 2: 2, 3: 1},
        {True: 1, 2: 2},
        {"1": 1, "2": 2},
        {1: -1, 2: 2},
        {1: True, 2: 2},
        {1: 1, 2: False},
        {1: 1.0, 2: 2},
        {1: "1", 2: 2},
        [1, 2],
    ],
)
def test_a_malformed_population_configuration_is_refused(per_pool, monkeypatch):
    with pytest.raises(EntityError):
        load_per_pool(per_pool)
    with pytest.raises(EntityError):
        Population(REGISTRY.catalogue, Entities(), per_pool)
    monkeypatch.setattr(entity_registry, "ENTITIES_PER_POOL", per_pool)
    with pytest.raises(EntityError):  # at construction, so before any game
        RegistryBoard()


@pytest.mark.parametrize("per_pool", [{1: 1, 2: 2}, {1: 0, 2: 0}, {1: 3, 2: 0}])
def test_a_valid_configuration_is_copied_and_frozen(per_pool):
    given = dict(per_pool)
    frozen = load_per_pool(given)
    given[1] = 99

    assert dict(frozen) == per_pool
    with pytest.raises(TypeError):
        frozen[1] = 5


def test_zero_populates_nothing(monkeypatch):
    monkeypatch.setattr(entity_registry, "ENTITIES_PER_POOL", {1: 0, 2: 2})
    engine = game(pool_1=1)
    discover(engine)

    assert view(engine)["entities"] == [] and view(engine)["entity_pool"] == 36


def test_changing_the_configuration_afterwards_does_not_touch_a_game(monkeypatch):
    original = {1: 1, 2: 2}
    monkeypatch.setattr(entity_registry, "ENTITIES_PER_POOL", original)
    engine = game(pool_1=1)
    original[1] = 7
    discover(engine)

    assert len(view(engine)["entities"]) == 1


def test_the_order_follows_the_random_source_and_games_are_independent():
    def order(seed):
        return [e.definition_id for e in game(pool_1=1, seed=seed)._entities]

    assert order(1) == order(1) and order(1) != order(2)


def test_the_synthetic_engine_is_unchanged():
    engine = PlaceholderEngine()
    engine.setup(SEATS)

    assert "entities" not in view(engine) and "entity_pool" not in view(engine)
    assert len(engine._entities) == sum(PROTOTYPE.entity_counts.values())


def held(engine):
    return (view(engine), engine._entities, engine._pools, engine._pending)


def test_two_tokens_of_one_kind_are_two_entities(monkeypatch):
    monkeypatch.setitem(entity_registry.CONTENT_SETS, "base", {"SkeletonWarriors": 2})
    engine = game(pool_2=1)
    discover(engine)
    first, second = view(engine)["entities"]

    assert first["entity_id"] != second["entity_id"] and first["place_id"] == second["place_id"]
    assert {k: v for k, v in first.items() if k != "entity_id"} == {k: v for k, v in second.items() if k != "entity_id"}


def test_the_inventory_is_the_same_after_many_discoveries():
    engine = game(pool_1=3, pool_2=2)
    registered = sorted((e.entity_id, e.definition_id) for e in engine._entities)
    for q in range(1, 6):
        discover(engine, q, 0)
        engine.apply("pass_turn", {})
        engine.apply("pass_turn", {})

    assert sorted((e.entity_id, e.definition_id) for e in engine._entities) == registered
    assert len(engine._entities.at(InSupply())) == 36 - 7 == view(engine)["entity_pool"]
    assert len({e["entity_id"] for e in view(engine)["entities"]}) == 7


def test_refused_and_rotating_commands_draw_no_entity():
    engine = game(pool_2=2)
    for command, payload in (("discover", {"q": 5, "r": 0}), ("confirm_placement", {})):
        before = held(engine)
        with pytest.raises(CommandRejected):
            engine.apply(command, payload)
        assert held(engine) == before
    engine.apply("discover", {"q": 1, "r": 0})
    drawn = engine._entities
    engine.apply("rotate_placement", {"turn": "left"})
    for command, payload in (("discover", {"q": -1, "r": 0}), ("move", {"instance_id": "x"})):
        with pytest.raises(CommandRejected):
            engine.apply(command, payload)

    assert engine._entities is drawn and view(engine)["entities"] == []


def test_a_second_confirmation_and_later_movement_populate_nothing():
    engine = game(pool_2=1)
    start = engine.board().player_tiles["p1"]
    discover(engine)
    populated = engine._entities
    with pytest.raises(CommandRejected):
        engine.apply("confirm_placement", {})
    found = engine.board().player_tiles["p1"]
    for target in (start, found):
        engine.apply("pass_turn", {})
        engine.apply("pass_turn", {})
        engine.apply("move", {"instance_id": target})

    assert engine._entities == populated


def test_games_from_one_source_have_their_own_entities():
    source = RegistryBoard()
    first, second = (PlaceholderEngine(board_source=source) for _ in range(2))
    first.setup(SEATS)
    second.setup(SEATS)
    untouched = second._entities
    discover(first, 0, 1)

    assert second._entities is untouched and view(second)["entity_pool"] == 36
    assert not {e.entity_id for e in first._entities} & {e.entity_id for e in second._entities}
