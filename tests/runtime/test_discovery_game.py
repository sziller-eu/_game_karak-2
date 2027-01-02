"""Discovery in the running engine (issue 58, PR B): commands, turns, ownership and disclosure.

The rules themselves are covered in test_discovery.py. Small registries with one tile per pool
make the draws certain.
"""

from __future__ import annotations

import json
import random

import pytest

from karak2.engine import CommandRejected, SeatSpec, ViewerContext
from karak2.engine.board import DIRECTIONS, neighbor, positions_within
from karak2.engine.discovery import check_conservation
from karak2.engines import tile_registry
from karak2.engines.content_loader import load_tiles
from karak2.engines.placeholder import DISCOVERY_COMMANDS, PlaceholderEngine
from karak2.engines.registry_board import RegistryBoard

MAINTAINED = load_tiles()

SEATS = [SeatSpec("p1", "Ada"), SeatSpec("p2", "Bea")]
TILES = {name: {"geometry": geometry, "artwork_id": name} for name, geometry in
         (("open", "HEX_6A"), ("road", "HEX_2C"), ("end", "HEX_1A"))}


def small(pool_1, pool_2=()):
    """An engine whose only laid tile is fully open; ``pool_1``/``pool_2`` map tile to copies."""

    counts = {name: (dict(pool_1).get(name, 0), dict(pool_2).get(name, 0)) for name in TILES}
    counts["open"] = (counts["open"][0] + 1, counts["open"][1])  # the one the layout takes
    source = RegistryBoard(
        tiles=TILES,
        content_sets={"base": {"mandatory": True, "pools": counts}},
        layout=({"tile": "open", "q": 0, "r": 0, "rotation": 0},),
        rng=random.Random(1),
    )
    engine = PlaceholderEngine(board_source=source)
    engine.setup(SEATS)
    return engine


def project(engine):
    return engine.project(ViewerContext(owned_player_ids=frozenset(), is_host=False))


def everything(engine):
    """All that a refused command has to leave as it was."""

    return (project(engine), engine.board().describe(), engine.interaction(), engine._pools, engine._pending)


def offered(engine):
    return {(c.payload["q"], c.payload["r"]) for c in engine.interaction().decision.choices if c.command == "discover"}


def refused(engine, code, command, payload=None):
    before = everything(engine)
    with pytest.raises(CommandRejected) as caught:
        engine.apply(command, payload or {})
    assert caught.value.code == code
    assert everything(engine) == before


def at(q, r):
    return {"q": q, "r": r}


def test_discovery_is_offered_beside_movement_and_skipping():
    engine = small({"open": 2})
    commands = engine.interaction().decision.commands

    assert {"move", "skip_movement", "discover"} <= commands
    assert offered(engine) == set(DIRECTIONS)
    assert project(engine)["draw_pools"] == {"pool_1": 2, "pool_2": 0} and project(engine)["pending_placement"] is None


def test_a_discovery_waits_for_placement_and_allows_nothing_else():
    engine = small({"road": 1}, {"open": 1})
    start = engine.board().player_tiles["p1"]

    engine.apply("discover", at(1, 0))
    state = project(engine)
    pending = state["pending_placement"]

    assert state["draw_pools"] == {"pool_1": 0, "pool_2": 1}  # counted at once
    assert pending == {
        "player_id": "p1", "instance_id": pending["instance_id"], "tile_id": "road", "geometry": "HEX_2C",
        "artwork_id": "road", "source_pool": 1, "q": 1, "r": 0, "rotation": 0, "board_exits": [0, 3],
        "origin": {"q": 0, "r": 0}, "direction": 0, "entry_edge": 3,
    }
    assert engine.board().player_tiles["p1"] == start and len(engine.board().describe()["tiles"]) == 1
    decision = engine.interaction().decision
    assert decision.commands == {"rotate_placement", "confirm_placement"}
    assert [c.label for c in decision.choices] == ["Rotate left", "Confirm placement", "Rotate right"]
    assert engine.interaction().control_owner == "p1" and state["turn_progress"]["phase"] == "movement"
    for command in sorted(engine.commands()):
        if command not in decision.commands:
            own = {"test_response": "no_response_pending"}.get(command, "not_in_this_phase")
            refused(engine, own, command, {"q": -1, "r": 0})


def test_rotating_consumes_nothing_and_confirming_moves_the_discoverer_only():
    engine = small({"road": 1})
    start = engine.board().player_tiles["p1"]
    engine.apply("discover", at(1, 0))
    drawn = project(engine)["pending_placement"]["instance_id"]
    progress = project(engine)["turn_progress"]

    assert [engine.apply("rotate_placement", {"turn": turn})["rotation"] for turn in ("left", "left", "right")] == [3, 0, 3]
    assert project(engine)["turn_progress"] == progress and project(engine)["draw_pools"] == {"pool_1": 0, "pool_2": 0}
    engine.apply("confirm_placement", {})

    board = engine.board().describe()
    placed = next(t for t in board["tiles"] if t["instance_id"] == drawn)
    assert (placed["q"], placed["r"], placed["rotation"]) == (1, 0, 3)
    assert sorted((start, drawn)) in board["connections"]
    assert board["player_tiles"] == {"p1": drawn, "p2": start}
    assert project(engine)["pending_placement"] is None
    assert project(engine)["turn_progress"] == {"phase": "action", "completed": 0, "allowance": 2}
    refused(engine, "not_in_this_phase", "confirm_placement")
    refused(engine, "not_in_this_phase", "rotate_placement", {"turn": "left"})


def test_a_fully_open_tile_turns_through_all_six():
    engine = small({"open": 1})
    engine.apply("discover", at(1, 0))

    assert [engine.apply("rotate_placement", {"turn": "left"})["rotation"] for _ in range(6)] == [1, 2, 3, 4, 5, 0]
    assert engine.apply("rotate_placement", {"turn": "right"})["rotation"] == 5


def test_a_tile_with_one_valid_rotation_stays_there():
    engine = small({"end": 1})
    engine.apply("discover", at(1, 0))

    for turn in ("left", "right"):
        assert engine.apply("rotate_placement", {"turn": turn})["rotation"] == 3


def test_discovery_from_an_optional_action_phase_starts_the_next_combination():
    engine = small({"open": 3})
    engine.apply("skip_movement", {})

    refused(engine, "not_adjacent", "discover", at(5, 5))
    assert project(engine)["turn_progress"] == {"phase": "action", "completed": 0, "allowance": 2}
    assert "skip_action" in engine.interaction().decision.commands  # the optional action is still there

    engine.apply("discover", at(1, 0))
    assert project(engine)["turn_progress"] == {"phase": "movement", "completed": 1, "allowance": 2}
    engine.apply("confirm_placement", {})
    assert project(engine)["turn_progress"] == {"phase": "action", "completed": 1, "allowance": 2}
    # No combination is left to start.
    assert offered(engine) == set() and "discover" not in engine.interaction().decision.commands
    refused(engine, "not_in_this_phase", "discover", at(2, 0))


def test_refusals_change_nothing():
    engine = small({"open": 2})
    engine.apply("discover", at(1, 0))
    engine.apply("confirm_placement", {})
    engine.apply("pass_turn", {})

    refused(engine, "occupied", "discover", at(1, 0))
    refused(engine, "not_adjacent", "discover", at(0, 0))
    refused(engine, "not_adjacent", "discover", at(10**30, 0))


@pytest.mark.parametrize("command,payload", [
    ("discover", {}), ("discover", {"q": 1}), ("discover", {"q": 1.0, "r": 0}), ("discover", {"q": True, "r": 0}),
    ("discover", {"q": 1, "r": 0, "tile_id": "open"}), ("rotate_placement", {"turn": "up"}),
    ("rotate_placement", {"rotation": 3}), ("confirm_placement", {"rotation": 3}),
])
def test_a_client_states_nothing_but_the_place_and_the_turn(command, payload):
    with pytest.raises(ValueError):
        small({"open": 1}).commands()[command].validate(payload)


def test_the_last_tile_of_each_pool_and_movement_after_exhaustion():
    engine = small({"open": 1}, {"road": 1})
    for target, pools, source in (((1, 0), (0, 1), 1), ((2, 0), (0, 0), 2)):
        engine.apply("discover", at(*target))
        assert tuple(project(engine)["draw_pools"].values()) == pools
        assert project(engine)["pending_placement"]["source_pool"] == source
        engine.apply("confirm_placement", {})
        engine.apply("pass_turn", {})
        engine.apply("pass_turn", {})

    assert offered(engine) == set() and "discover" not in engine.interaction().decision.commands
    assert project(engine)["draw_pools"] == {"pool_1": 0, "pool_2": 0}
    refused(engine, "not_in_this_phase", "discover", at(3, 0))
    assert {"move", "skip_movement", "pass_turn"} <= engine.interaction().decision.commands
    back = next(c for c in engine.interaction().decision.choices if c.command == "move")
    engine.apply("move", dict(back.payload))


def test_the_final_tile_is_still_placed_while_both_counts_are_zero():
    engine = small({"road": 1})
    engine.apply("discover", at(1, 0))

    assert project(engine)["draw_pools"] == {"pool_1": 0, "pool_2": 0}
    assert project(engine)["pending_placement"]["tile_id"] == "road"
    assert engine.interaction().decision.commands == {"rotate_placement", "confirm_placement"}
    assert engine.apply("rotate_placement", {"turn": "left"})["rotation"] == 3
    assert engine.apply("rotate_placement", {"turn": "right"})["rotation"] == 0
    refused(engine, "not_in_this_phase", "skip_movement")
    engine.apply("confirm_placement", {})

    assert project(engine)["pending_placement"] is None and len(engine.board().board.tiles) == 2
    decision = engine.interaction().decision
    assert "discover" not in decision.commands and offered(engine) == set()
    assert "move" in decision.commands  # from the optional action, into the next combination
    engine.apply("move", {"instance_id": next(iter(engine.board().destinations("p1")))})


def test_a_board_without_a_target_is_not_an_empty_inventory():
    closed = RegistryBoard(
        tiles=TILES,
        content_sets={"base": {"mandatory": True, "pools": {"end": (2, 0), "open": (1, 0)}}},
        layout=({"tile": "end", "q": 0, "r": 0, "rotation": 0}, {"tile": "end", "q": 1, "r": 0, "rotation": 3}),
        rng=random.Random(1),
    )
    engine = PlaceholderEngine(board_source=closed)
    engine.setup(SEATS)

    assert project(engine)["draw_pools"] == {"pool_1": 1, "pool_2": 0}
    assert offered(engine) == set() and "discover" in engine.interaction().decision.commands
    refused(engine, "blocked", "discover", at(0, 1))


@pytest.mark.parametrize("direction", range(6))
def test_discovery_goes_on_past_the_first_drawn_area(direction):
    steps = 12
    engine = small({"open": steps})
    here = (0, 0)
    for _ in range(steps):
        here = neighbor(here, direction)
        assert here in offered(engine)
        engine.apply("discover", at(*here))
        engine.apply("confirm_placement", {})
        engine.apply("pass_turn", {})
        engine.apply("pass_turn", {})

    drawn = set(engine.board().display_positions)
    assert set(positions_within(4)) <= drawn and here not in positions_within(4)
    for position in engine.board().board.tiles:
        assert {position, *(neighbor(position, edge) for edge in range(6))} <= drawn
    assert len(drawn) < len(positions_within(steps))  # no bounding area is filled
    assert engine.board().position_of("p1") == here


@pytest.mark.parametrize("seed", range(8))
def test_whole_games_conserve_every_tile(seed):
    source = RegistryBoard(rng=random.Random(seed))
    engine = PlaceholderEngine(board_source=source)
    engine.setup(SEATS)
    totals = source._registry.totals(("base",))
    registered = {name: sum(pair) for name, pair in totals.items()}
    rng = random.Random(seed)
    for _ in range(400):
        choices = engine.interaction().decision.choices
        pick = [c for c in choices if c.command in (DISCOVERY_COMMANDS | {"move", "pass_turn"})]
        choice = rng.choice([c for c in pick if c.command == "discover"] or pick)
        engine.apply(choice.command, dict(choice.payload))
        waiting = engine._pending[1] if engine._pending else None
        check_conservation(registered, engine.board().board, engine._pools, waiting)

    assert len(engine.board().board.tiles) > 3


def test_nothing_undrawn_is_published():
    engine = PlaceholderEngine(board_source=RegistryBoard(rng=random.Random(3)))
    engine.setup(SEATS)
    q, r = sorted(offered(engine))[0]
    engine.apply("discover", {"q": q, "r": r})

    hidden = {t.instance_id for t in (*engine._pools.first, *engine._pools.second)}
    text = json.dumps([project(engine), engine.board().describe()])
    assert not hidden & {word for word in text.replace('"', " ").split()}
    drawn = project(engine)["pending_placement"]["tile_id"]
    on_board = {t["tile_id"] for t in engine.board().describe()["tiles"]}
    assert all(name not in text for name in MAINTAINED if name not in on_board | {drawn})


def test_the_synthetic_engine_has_no_discovery():
    engine = PlaceholderEngine()
    engine.setup(SEATS)

    assert not DISCOVERY_COMMANDS & set(engine.commands())
    assert not DISCOVERY_COMMANDS & engine.interaction().decision.commands
    assert "draw_pools" not in project(engine) and "pending_placement" not in project(engine)
