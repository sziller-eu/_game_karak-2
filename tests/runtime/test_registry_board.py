"""The registry_board engine: the shared gameplay logic on a board from the registry (issue 54, B)."""

from __future__ import annotations

import dataclasses
import itertools
import json
import random
import re
from collections import Counter

import pytest

from karak2.engine import SeatSpec, ViewerContext
from karak2.engine.rules import RulesetError
from karak2.engine.tiles import TileSetupError, load_registry
from karak2.engines import create_engine, tile_registry
from karak2.engines.content_loader import load_tiles
from karak2.engines.gameplay_config import PROTOTYPE
from karak2.engines.placeholder import PlaceholderEngine
from karak2.engines.registry_board import RegistryBoard

MAINTAINED = load_tiles()

SEATS = [SeatSpec("p1", "Ada"), SeatSpec("p2", "Bea")]
REGISTRY = load_registry(MAINTAINED, tile_registry.CONTENT_SETS)
OPTIONAL = ("imperium", "chaos", "inferno")
SELECTIONS = [("base", *extra) for n in range(4) for extra in itertools.combinations(OPTIONAL, n)]


def game(content_sets=("base",), seed=1, **source):
    engine = PlaceholderEngine(
        ruleset=dataclasses.replace(PROTOTYPE, content_sets=content_sets),
        board_source=RegistryBoard(rng=random.Random(seed), **source),
    )
    engine.setup(SEATS)
    return engine


def view(engine, *owned, host=False):
    return engine.project(ViewerContext(owned_player_ids=frozenset(owned), is_host=host))


def board(engine):
    return engine.board().describe()


def tiles_at(engine):
    return {(t["q"], t["r"]): t for t in board(engine)["tiles"]}


def stacks(engine):
    return (engine._pools.first, engine._pools.second)


def step(engine, position):
    target = tiles_at(engine)[position]["instance_id"]
    engine.apply("move", {"instance_id": target})


def test_the_default_game_is_the_three_layout_tiles_with_everyone_on_the_fountain():
    engine = game()
    tiles = tiles_at(engine)
    start = tiles[(0, 0)]["instance_id"]

    assert engine.engine_id == "registry_board"
    assert {at: t["tile_id"] for at, t in tiles.items()} == {
        (-1, 0): "HEX6A_w_terrain",
        (0, 0): "HEX6A_h_start",
        (1, 0): "HEX6A_w_terrain",
    }
    assert {t["geometry"] for t in tiles.values()} == {"HEX_6A"}
    assert [tiles[at]["artwork_id"] for at in ((-1, 0), (0, 0), (1, 0))] == [
        "hex6a_w_terrain",
        "hex6a_h_start",
        "hex6a_w_terrain",
    ]
    assert board(engine)["player_tiles"] == {"p1": start, "p2": start}
    assert tiles[(-1, 0)]["instance_id"] != tiles[(1, 0)]["instance_id"]


def test_the_fountain_has_two_connections_and_each_wood_tile_one():
    engine = game()
    tiles = tiles_at(engine)
    degree = Counter(end for pair in board(engine)["connections"] for end in pair)

    assert [degree[tiles[at]["instance_id"]] for at in ((-1, 0), (0, 0), (1, 0))] == [1, 2, 1]


@pytest.mark.parametrize("enabled", SELECTIONS, ids="+".join)
def test_every_content_selection_can_be_configured_and_publishes_its_two_counts(enabled):
    totals = REGISTRY.totals(enabled)
    placed = 3
    pools = view(game(enabled))["draw_pools"]

    assert set(pools) == {"pool_1", "pool_2"}
    assert pools["pool_1"] + pools["pool_2"] == sum(sum(pair) for pair in totals.values()) - placed
    assert pools["pool_2"] == sum(pair[1] for pair in totals.values())  # the layout came from pool 1


def test_base_is_the_configured_default():
    engine = create_engine("registry_board")
    engine.setup(SEATS)

    assert PROTOTYPE.content_sets == ("base",)
    assert view(engine)["draw_pools"] == view(game(("base",)))["draw_pools"]


def test_every_participant_gets_the_same_counts_and_nothing_about_the_order():
    engine = game()
    views = [view(engine, "p1", host=True), view(engine, "p2"), view(engine)]
    hidden = [tile for stack in stacks(engine) for tile in stack]
    text = json.dumps([views, board(engine)])

    assert all(v["draw_pools"] == views[0]["draw_pools"] for v in views)
    assert not [t for t in hidden if re.search(f'"{t.instance_id}"', text)]
    for tile_id in {t.tile_id for t in hidden} - {t["tile_id"] for t in board(engine)["tiles"]}:
        assert tile_id not in text


def test_what_is_published_does_not_depend_on_the_order_of_the_stacks():
    one, two = game(seed=1), game(seed=2)

    assert stacks(one) != stacks(two)
    assert (view(one), board(one)) == (view(two), board(two))


def test_looking_and_playing_never_change_a_stack():
    engine = game()
    before = stacks(engine)
    for _ in range(3):
        view(engine, "p1")
        board(engine)
        engine.interaction()
    step(engine, (1, 0))
    engine.apply("skip_action", {})
    step(engine, (0, 0))
    engine.apply("pass_turn", {})
    step(engine, (-1, 0))

    assert stacks(engine) == before
    assert view(engine)["draw_pools"] == {"pool_1": len(before[0]), "pool_2": len(before[1])}


def test_games_are_independent():
    first = game(seed=1)
    before = (stacks(first), board(first))
    second = game(seed=2)
    step(second, (1, 0))

    assert (stacks(first), board(first)) == before
    one, two = create_engine("registry_board"), create_engine("registry_board")
    one.setup(SEATS)
    two.setup(SEATS)
    assert stacks(one) != stacks(two)


def test_the_synthetic_interaction_cannot_happen_on_this_board():
    # One tile per place, so that "t2", the marked id of the synthetic board, is a neighbour.
    tiles = {"a": {"geometry": "HEX_6A", "artwork_id": "a"}}
    content = {"base": {"mandatory": True, "pools": {"a": (2, 0)}}}
    layout = [{"tile": "a", "q": q, "r": 0, "rotation": 0} for q in (0, 1)]
    engine = PlaceholderEngine(
        board_source=RegistryBoard(tiles=tiles, content_sets=content, layout=layout)
    )
    engine.setup(SEATS)
    assert tiles_at(engine)[(1, 0)]["instance_id"] == "t2"
    step(engine, (1, 0))

    assert view(engine)["turn_progress"]["phase"] == "action"
    assert "test_resolve" not in engine.interaction().decision.commands


def test_the_synthetic_engine_is_as_before():
    engine = create_engine("placeholder")
    engine.setup(SEATS)

    assert "draw_pools" not in view(engine)
    assert len(board(engine)["tiles"]) == 19
    assert all(not {"geometry", "artwork_id"} & set(tile) for tile in board(engine)["tiles"])


@pytest.mark.parametrize("content_sets", [("imperium",), ("base", "dragons"), ("base", "base")])
def test_a_bad_selection_fails_when_the_engine_is_built(content_sets):
    with pytest.raises(TileSetupError):
        game(content_sets)


def test_a_layout_the_supply_cannot_cover_fails_when_the_engine_is_built():
    layout = [{"tile": "HEX6A_h_start", "q": q, "r": 0, "rotation": 0} for q in (0, 1)]

    with pytest.raises(TileSetupError, match="needs 2 of HEX6A_h_start"):
        game(layout=layout)


def test_content_sets_are_a_collection_in_the_ruleset():
    with pytest.raises(RulesetError):
        dataclasses.replace(PROTOTYPE, content_sets="base")
