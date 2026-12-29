"""The skill registry: validation, implementation status and naming."""

from __future__ import annotations

from dataclasses import FrozenInstanceError, replace

import pytest

from karak2.engine.skills import (
    Activation,
    Availability,
    Category,
    CharacterTemplate,
    Freeze,
    Reset,
    SkillDefinition,
    SkillImplementation,
    Situation,
    SkillRegistry,
    SkillRegistryError,
    Target,
)
from karak2.engines.character_roster import CHARACTERS
from karak2.engines.synthetic_skills import SKILLS, TEMPLATES, build_registry

PASSIVE = SkillDefinition("skill_syn_01", "One", "Does nothing.", Category.HERO, Activation.PASSIVE)
DECLARED = SkillDefinition(
    "skill_syn_02",
    "Two",
    "Adds {amount}.",
    Category.HERO,
    Activation.DECLARED,
    freeze=Freeze.AFTER_FIRST_PHASE,
    reset=Reset.TURN_END,
    parameters={"amount": 1},
)
MATCHING = SkillImplementation(
    "skill_syn_02",
    Activation.DECLARED,
    freeze=Freeze.AFTER_FIRST_PHASE,
    reset=Reset.TURN_END,
    parameters=frozenset({"amount"}),
)


def problems(definitions=(PASSIVE, DECLARED), templates=(), implementations=()) -> str:
    with pytest.raises(SkillRegistryError) as caught:
        SkillRegistry(definitions, templates, implementations)
    return " ".join(caught.value.problems)


def test_the_synthetic_catalogue_is_valid_and_wholly_undeclared():
    registry = build_registry()

    assert set(registry.skills) == {skill.skill_id for skill in SKILLS}
    assert set(registry.templates) == {template.template_id for template in TEMPLATES}
    assert not any(registry.is_declared(skill_id) or registry.is_executable(skill_id) for skill_id in registry.skills)
    for skill_id in registry.skills:
        with pytest.raises(SkillRegistryError, match="no matching implementation declaration"):
            registry.require_declared(skill_id)


def test_a_matching_declaration_declares_one_skill_and_makes_nothing_executable():
    registry = SkillRegistry((PASSIVE, DECLARED), implementations=(MATCHING,))

    assert registry.require_declared("skill_syn_02") is DECLARED
    assert not registry.is_declared("skill_syn_01")
    assert not registry.is_executable("skill_syn_02")
    status = registry.status("skill_syn_02", Situation(starting_own_turn=True))
    assert (status.declared, status.condition_met, status.executable, status.usable) == (True, True, False, False)


@pytest.mark.parametrize("call", ["is_declared", "require_declared", "is_executable"])
def test_an_unregistered_skill_is_an_error_not_merely_undeclared(call):
    with pytest.raises(SkillRegistryError, match="not a registered skill"):
        getattr(build_registry(), call)("skill_syn_99")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"skill_id": "syn_02"}, "skill_<code>_NN"),
        ({"skill_id": "skill_syn_2"}, "skill_<code>_NN"),
        ({"name": "  "}, "needs a name"),
        ({"category": "hero"}, "unknown category"),
        ({"availability": "whenever"}, "unknown availability"),
        ({"reset": Reset.NONE}, "needs a reset"),
        ({"activation": Activation.PASSIVE}, "is passive"),
        ({"parameters": {"amount": 1.5}}, "invalid parameter"),
        ({"parameters": {"amount": True}}, "invalid parameter"),
        ({"parameters": {}}, "exactly its parameters"),
        ({"description": "Adds one."}, "exactly its parameters"),
        ({"description": "Adds {amount} {"}, "malformed description"),
        ({"description": "Adds {amount.real.nope}."}, "exactly its parameters"),
        ({"description": "Adds {amount:s}."}, "malformed description"),
    ],
)
def test_an_invalid_definition_is_refused_with_its_reason(change, message):
    assert message in problems((replace(DECLARED, **change),))


def test_a_skill_cannot_be_defined_twice():
    assert "defined twice" in problems((PASSIVE, PASSIVE))


@pytest.mark.parametrize(
    ("templates", "message"),
    [
        ((CharacterTemplate("a", "A", ("skill_syn_09",)),), "unknown skill"),
        ((CharacterTemplate("a", "A", ("skill_syn_01", "skill_syn_01")),), "skill twice"),
        ((CharacterTemplate("a", "A"), CharacterTemplate("a", "B")), "defined twice"),
        ((CharacterTemplate("A b", "A"),), "lower-case id"),
        ((CharacterTemplate("a", ""),), "lower-case id"),
        ((CharacterTemplate("a", "A", code="ab"),), "three-letter code"),
        ((CharacterTemplate("a", "A", code="abc"), CharacterTemplate("b", "B", code="abc")), "three-letter code"),
    ],
)
def test_an_invalid_template_is_refused_with_its_reason(templates, message):
    assert message in problems(templates=templates)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"skill_id": "skill_syn_09"}, "no definition"),
        ({"target": Target.OTHER_PLAYER}, "differs from its definition in: target"),
        ({"availability": Availability.TURN_START_ONLY}, "in: availability"),
        ({"freeze": Freeze.NONE}, "in: freeze"),
        ({"parameters": frozenset()}, "in: parameters"),
    ],
)
def test_an_implementation_that_disagrees_with_its_definition_is_refused(change, message):
    assert message in problems(implementations=(replace(MATCHING, **change),))


def test_every_problem_is_reported_at_once():
    found = problems((replace(PASSIVE, name=""), replace(DECLARED, skill_id="x")))

    assert "needs a name" in found and "skill_<code>_NN" in found


def test_a_description_follows_its_parameters():
    assert DECLARED.described() == "Adds 1."
    assert replace(DECLARED, parameters={"amount": 3}).described() == "Adds 3."


def test_any_template_may_reference_any_skill_whatever_its_code():
    definition = replace(PASSIVE, skill_id="skill_wiz_01")
    registry = SkillRegistry(
        (definition,),
        (CharacterTemplate("warrior", "Warrior", ("skill_wiz_01",), code="wrr"), CharacterTemplate("b", "B", ("skill_wiz_01",))),
    )

    assert registry.templates["warrior"].skill_ids == registry.templates["b"].skill_ids


def test_definitions_and_the_registry_cannot_be_changed():
    registry = build_registry()

    with pytest.raises(TypeError):
        registry.skills["skill_syn_01"] = PASSIVE
    with pytest.raises(FrozenInstanceError):
        PASSIVE.name = "Other"
    with pytest.raises(TypeError):
        DECLARED.parameters["amount"] = 2


def test_a_template_keeps_its_own_copy_of_the_skill_list():
    skill_ids = ["skill_syn_01"]
    registry = SkillRegistry((PASSIVE,), (CharacterTemplate("a", "A", skill_ids),))

    skill_ids.append("skill_syn_09")

    assert registry.templates["a"].skill_ids == ("skill_syn_01",)


@pytest.mark.parametrize("attribute", ["skills", "templates", "_declared", "added"])
def test_the_registry_collections_cannot_be_reassigned_or_removed(attribute):
    registry = build_registry()

    with pytest.raises(AttributeError, match="cannot be changed"):
        setattr(registry, attribute, {})
    with pytest.raises(AttributeError, match="cannot be changed"):
        delattr(registry, attribute)

    assert set(registry.skills) == {skill.skill_id for skill in SKILLS}
    assert not registry.is_declared("skill_syn_01")


def test_a_skill_category_does_not_restrict_which_templates_name_it():
    mount_skill = replace(PASSIVE, category=Category.MOUNT)
    registry = SkillRegistry((mount_skill,), (CharacterTemplate("a", "A", (mount_skill.skill_id,)),))

    assert registry.templates["a"].skill_ids == (mount_skill.skill_id,)


def test_the_roster_has_the_agreed_codes_and_no_skills_yet():
    registry = SkillRegistry((), CHARACTERS)

    assert sorted(template.code for template in registry.templates.values()) == sorted(
        "bea acr bar pri ran wrr wiz thi wlk ora alc swo sco sam".split()
    )
    assert all(template.skill_ids == () for template in CHARACTERS)
