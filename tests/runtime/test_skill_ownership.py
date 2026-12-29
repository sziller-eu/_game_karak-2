"""Skill ownership, availability and suppression in a running game."""

from __future__ import annotations

import itertools
from dataclasses import replace

import pytest

from karak2.engine.skills import (
    Availability,
    Situation,
    SkillImplementation,
    SkillStatus,
    SkillRegistry,
    _CONDITIONS,
)
from karak2.engines.placeholder import PlaceholderEngine
from karak2.engines.character_catalog import SKILLS, SYNTHETIC_TEMPLATES, build_registry
from karak2.runtime import AuthorizationDenied, Conflict
from runtime_helpers import HOT, MULTI, ready_game

FIRST = ["skill_syn_01", "skill_syn_02"]
SECOND = ["skill_syn_01", "skill_syn_03", "skill_syn_04"]


def start(mode=HOT, seats=3, engine=None):
    guests = ("Bo", "Cy")[: seats - 1] if mode is MULTI else ()
    game = ready_game(mode, guests=guests, seats=seats, engine=engine or PlaceholderEngine())
    game.rt.start(game.ha, game.rev)
    return game


def do(game, command, access=None, **payload):
    return game.rt.execute_command(access or game.ha, game.rev, command, payload)


def skills(game, access=None):
    return game.rt.project(access or game.ha)["game"]["skills"]


def fact(game, player_id, skill_id, key):
    return next(s for s in skills(game)[player_id] if s["skill_id"] == skill_id)[key]


def test_templates_are_assigned_in_turn_by_seat_order():
    for _ in range(2):
        owned = {p: [s["skill_id"] for s in states] for p, states in skills(start()).items()}

        assert owned == {"p1": FIRST, "p2": SECOND, "p3": FIRST}


def test_ownership_is_a_players_own_and_leaves_the_template_alone():
    engine = PlaceholderEngine()
    game = start(engine=engine)

    engine._players = engine._players.updated(replace(engine._players["p1"], skill_ids=("skill_syn_03",)), engine._registry)

    assert [s["skill_id"] for s in skills(game)["p3"]] == FIRST
    assert list(engine._registry.templates["synthetic_first"].skill_ids) == FIRST


def test_a_turn_start_condition_holds_only_until_the_turn_is_under_way():
    game = start()
    assert fact(game, "p1", "skill_syn_02", "condition_met")
    assert not fact(game, "p3", "skill_syn_02", "condition_met"), "not that player's turn"

    do(game, "skip_movement")
    assert not fact(game, "p1", "skill_syn_02", "condition_met")

    for _ in range(3):
        do(game, "pass_turn")
    assert fact(game, "p1", "skill_syn_02", "condition_met")


def test_sharing_a_position_follows_the_board():
    game = start(seats=2)
    assert fact(game, "p2", "skill_syn_04", "condition_met")

    destination = next(
        c["payload"]["instance_id"]
        for c in game.rt.project(game.ha)["interaction"]["decision"]["choices"]
        if c["command"] == "move"
    )
    do(game, "move", instance_id=destination)

    assert not fact(game, "p2", "skill_syn_04", "condition_met")


def declarations() -> list[SkillImplementation]:
    """A matching declaration for every synthetic skill. Metadata only: nothing runs."""

    return [
        SkillImplementation(s.skill_id, s.activation, s.target, s.availability, s.freeze, s.reset, frozenset(s.parameters))
        for s in SKILLS
    ]


def test_no_skill_is_declared_executable_or_usable_however_its_condition_stands():
    states = [s for player in skills(start()).values() for s in player]

    assert any(s["condition_met"] for s in states)
    assert not any(s["declared"] or s["executable"] or s["usable"] for s in states)


def test_matching_declarations_alone_make_no_skill_usable_in_a_game():
    engine = PlaceholderEngine(SkillRegistry(SKILLS, SYNTHETIC_TEMPLATES, declarations()))
    states = [s for player in skills(start(engine=engine)).values() for s in player]

    assert all(s["declared"] for s in states)
    assert any(s["condition_met"] and not s["suppressed"] for s in states)
    assert not any(s["executable"] or s["usable"] for s in states)


def test_usability_needs_declaration_execution_condition_and_no_suppression():
    # The rule itself, on statuses built by hand: the registry never reports execution.
    for declared, executable, met, suppressed in itertools.product((False, True), repeat=4):
        status = SkillStatus(SKILLS[1], suppressed=suppressed, condition_met=met, declared=declared, executable=executable)

        assert status.usable is (declared and executable and met and not suppressed)


def test_every_availability_value_has_one_evaluator():
    assert set(_CONDITIONS) == set(Availability)


def test_suppression_blocks_and_restores_only_that_players_skill():
    game = start()
    before = skills(game)

    do(game, "test_suppress", skill_id="skill_syn_01")
    assert fact(game, "p1", "skill_syn_01", "suppressed")
    assert not fact(game, "p2", "skill_syn_01", "suppressed")
    for key in ("condition_met", "declared", "executable"):
        assert fact(game, "p1", "skill_syn_01", key) == before["p1"][0][key]

    do(game, "pass_turn")
    assert fact(game, "p1", "skill_syn_01", "suppressed"), "it outlasts the turn"
    for _ in range(2):
        do(game, "pass_turn")
    do(game, "test_suppress", skill_id="skill_syn_01")
    assert skills(game)["p1"][0]["suppressed"] is False


@pytest.mark.parametrize("skill_id", ["skill_syn_03", "skill_syn_99"])
def test_only_an_owned_skill_can_be_suppressed_and_a_refusal_changes_nothing(skill_id):
    game = start()
    before, revision = skills(game), game.rev

    with pytest.raises(Conflict):
        do(game, "test_suppress", skill_id=skill_id)

    assert (skills(game), game.rev) == (before, revision)


def test_everyone_sees_the_same_skills_and_only_the_controller_may_change_them():
    game = start(MULTI)
    guests = [guest.access for guest in game.guests]
    views = [skills(game, access) for access in (game.ha, *guests)]

    assert all(view == views[0] for view in views)

    with pytest.raises(AuthorizationDenied):
        do(game, "test_suppress", guests[0], skill_id="skill_syn_01")
    assert skills(game) == views[0]


def test_suppression_is_not_offered_while_a_response_is_pending():
    game = start()
    do(game, "test_request", player_id="p2")

    with pytest.raises(Conflict):
        do(game, "test_suppress", skill_id="skill_syn_01")
