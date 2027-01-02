"""Lives, glory and resources of a player: starting values, limits and the scaffold that changes them."""

import dataclasses

import pytest

from karak2.engine import CommandRejected, SeatSpec, ViewerContext
from karak2.engine.player import Player, PlayerError
from karak2.engine.rules import RulesetError
from karak2.engines.gameplay_config import PROTOTYPE
from karak2.engines.placeholder import PlaceholderEngine

SEATS = [SeatSpec("p1", "Ada"), SeatSpec("p2", "Bea")]
START = {"lives": 5, "max_lives": 5, "glory": 0, "food": 0, "wood": 0, "stone": 0}


def game(**rules):
    engine = PlaceholderEngine(ruleset=dataclasses.replace(PROTOTYPE, **rules))
    engine.setup(SEATS)
    return engine


def values(engine, player_id="p1"):
    return engine.project(ViewerContext(frozenset(), False))["player_values"][player_id]


def adjust(engine, value, delta):
    return engine.apply("test_adjust", {"value": value, "delta": delta})


def offered(engine):
    return {(c.payload["value"], c.payload["delta"]) for c in engine.interaction().decision.choices if c.command == "test_adjust"}


def test_every_player_starts_with_the_rulesets_values():
    engine = game()

    assert values(engine) == values(engine, "p2") == START


def test_other_starting_values_come_from_the_ruleset():
    engine = game(max_lives=3, start_glory=2, start_resources={"wood": 4})

    assert values(engine) == {"lives": 3, "max_lives": 3, "glory": 2, "food": 0, "wood": 4, "stone": 0}


def test_the_turn_owner_changes_only_their_own_value():
    engine = game()

    assert adjust(engine, "food", 1) == {"player_id": "p1", "value": "food", "now": 1}
    adjust(engine, "lives", -1)

    assert values(engine) == {**START, "food": 1, "lives": 4}
    assert values(engine, "p2") == START


@pytest.mark.parametrize(("value", "delta"), [("lives", 1), ("food", -1), ("wood", -1), ("stone", -1)])
def test_a_value_does_not_pass_its_limit(value, delta):
    engine = game()

    assert (value, delta) not in offered(engine)
    with pytest.raises(CommandRejected) as refused:
        adjust(engine, value, delta)
    assert refused.value.code == "out_of_range" and values(engine) == START


def test_glory_stays_between_nothing_and_the_most():
    engine = game(max_glory=2)
    adjust(engine, "glory", 1)
    adjust(engine, "glory", 1)
    assert ("glory", 1) not in offered(engine)

    adjust(engine, "glory", -1)
    adjust(engine, "glory", -1)
    assert values(engine)["glory"] == 0 and ("glory", -1) not in offered(engine)


@pytest.mark.parametrize(
    "payload",
    [{}, {"value": "food"}, {"value": "gold", "delta": 1}, {"value": "food", "delta": 2}, {"value": "food", "delta": True}],
)
def test_a_malformed_adjustment_is_refused(payload):
    with pytest.raises(ValueError):
        game().commands()["test_adjust"].validate(payload)


@pytest.mark.parametrize("bad", [{"food": -1}, {"lives": 1.5}, {"glory": True}])
def test_a_player_value_is_a_whole_number_not_negative(bad):
    with pytest.raises(PlayerError):
        Player("p1", **bad)


@pytest.mark.parametrize(
    "bad",
    [{"max_lives": 0}, {"start_glory": 11}, {"start_glory": -1}, {"start_resources": {"gold": 1}}, {"start_resources": {"food": -1}}],
)
def test_a_ruleset_with_impossible_values_is_refused(bad):
    with pytest.raises(RulesetError):
        dataclasses.replace(PROTOTYPE, **bad)
