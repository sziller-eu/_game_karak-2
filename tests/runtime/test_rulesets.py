"""Rulesets: central gameplay values, and descriptions that follow them."""

from __future__ import annotations

import pytest

from karak2.engine.rules import Ruleset, RulesetError
from karak2.engine.skills import SkillImplementation, SkillRegistry, SkillRegistryError, Situation
from karak2.engines.character_catalog import CHARACTERS, SKILLS, SYNTHETIC_TEMPLATES, build_registry
from karak2.engines.gameplay_config import PROTOTYPE, PROTOTYPE_VARIANT
from karak2.engines.placeholder import PlaceholderEngine
from runtime_helpers import HOT, ready_game


def ruleset(**changes):
    values = {"ruleset_id": "r", "combination_allowance": 2, "min_seats": 2, "max_seats": 4, "template_ids": ()}
    return Ruleset(**{**values, **changes})


def test_a_ruleset_changes_magnitudes_and_descriptions_and_nothing_else():
    catalogue = build_registry()
    played = PROTOTYPE_VARIANT.apply(catalogue)

    assert catalogue.skills["skill_syn_02"].described().startswith("Declared as the turn starts: 1 more")
    assert played.skills["skill_syn_02"].described().startswith("Declared as the turn starts: 2 more")
    assert dict(played.templates) == dict(catalogue.templates)
    assert [s for s in played.skills if played.skills[s] != catalogue.skills[s]] == ["skill_syn_02"]
    assert not any(played.is_declared(s) or played.is_executable(s) for s in played.skills)


def test_a_declaration_survives_a_ruleset_and_makes_nothing_executable():
    skill = SKILLS[1]
    declared = SkillImplementation(
        skill.skill_id, skill.activation, skill.target, skill.availability, skill.freeze, skill.reset,
        frozenset(skill.parameters),
    )
    registry = SkillRegistry(SKILLS, SYNTHETIC_TEMPLATES, (declared,))

    played = PROTOTYPE_VARIANT.apply(registry)

    assert played.is_declared(skill.skill_id)
    assert not played.is_executable(skill.skill_id)
    status = played.status(skill.skill_id, Situation(starting_own_turn=True))
    assert (status.declared, status.condition_met, status.usable) == (True, True, False)


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"skill_syn_99": {"x": 1}}, "not a registered skill"),
        ({"skill_syn_02": {"x": 1}}, "no parameter"),
        ({"skill_syn_01": {"extra_combinations": 1}}, "no parameter"),
        ({"skill_syn_02": {"extra_combinations": 1.5}}, "invalid parameter"),
    ],
)
def test_a_ruleset_can_only_set_parameters_that_exist(overrides, message):
    with pytest.raises(SkillRegistryError, match=message):
        ruleset(skill_parameters=overrides).apply(build_registry())


@pytest.mark.parametrize(
    "changes",
    [{"ruleset_id": ""}, {"combination_allowance": 0}, {"combination_allowance": True}, {"min_seats": 5}, {"min_seats": 0}],
)
def test_impossible_values_are_refused(changes):
    with pytest.raises(RulesetError):
        ruleset(**changes)


def test_unknown_templates_are_refused():
    with pytest.raises(RulesetError, match="unknown templates"):
        ruleset(template_ids=("nobody",)).apply(build_registry())


def test_a_ruleset_cannot_be_changed_from_outside():
    values = {"skill_syn_02": {"extra_combinations": 2}}
    rules = ruleset(skill_parameters=values)
    values["skill_syn_02"]["extra_combinations"] = 9

    assert rules.skill_parameters["skill_syn_02"]["extra_combinations"] == 2
    with pytest.raises(TypeError):
        rules.skill_parameters["skill_syn_02"]["extra_combinations"] = 3


def test_the_catalogue_holds_each_character_and_skill_once():
    registry = build_registry()

    assert len(registry.skills) == len(SKILLS)
    assert len(registry.templates) == len(CHARACTERS) + len(SYNTHETIC_TEMPLATES)


@pytest.mark.parametrize(("rules", "allowance", "first"), [(PROTOTYPE, 2, "skill_syn_02"), (PROTOTYPE_VARIANT, 3, "skill_syn_03")])
def test_a_game_is_played_with_its_rulesets_values(rules, allowance, first):
    game = ready_game(HOT, guests=(), seats=2, engine=PlaceholderEngine(ruleset=rules))
    game.rt.start(game.ha, game.rev)
    state = game.rt.project(game.ha)["game"]

    assert state["turn_progress"]["allowance"] == allowance
    assert state["skills"]["p1"][1]["skill_id"] == first
    owned = {s["skill_id"]: s["description"] for skills in state["skills"].values() for s in skills}
    assert f"{rules.skill_parameters.get('skill_syn_02', {}).get('extra_combinations', 1)} more" in owned["skill_syn_02"]


def test_games_do_not_share_state_through_the_catalogue():
    first, second = PlaceholderEngine(), PlaceholderEngine(ruleset=PROTOTYPE_VARIANT)

    assert first.seat_limits() == second.seat_limits() == (2, 5)
    assert first._registry is not second._registry
