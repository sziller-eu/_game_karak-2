"""Skill definitions, character templates and the registry that validates them.

Game-neutral and pure: no state of a running game. A definition says what a skill is and
how it is meant to behave, so a definition may come first. Two things are recorded apart
from it: a matching implementation *declaration*, and *executable* behaviour. A declaration
is not proof that code runs, and no skill has executable behaviour yet.
Documented in docs/20-architecture/skills.adoc.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from enum import Enum
from string import Formatter
from types import MappingProxyType
from typing import Any

# tag::skill_values[]
# A skill id is ``skill_<code>_NN``. The code is a naming label: nothing reads meaning
# from it, and any template may reference any skill.
SKILL_ID = re.compile(r"skill_[a-z]{3}_[0-9]{2}")
TEMPLATE_ID = re.compile(r"[a-z]+(_[a-z]+)*")
TEMPLATE_CODE = re.compile(r"[a-z]{3}")
PARAMETER_NAME = re.compile(r"[a-z]+(_[a-z]+)*")


class Category(str, Enum):
    """Where a skill comes from in the story."""

    HERO = "hero"
    MOUNT = "mount"  # says nothing about who may own it or how it is acquired


class Activation(str, Enum):
    PASSIVE = "passive"  # applies without being declared
    DECLARED = "declared"  # the player declares it


class Target(str, Enum):
    NONE = "none"
    OTHER_PLAYER = "other_player"


class Availability(str, Enum):
    ALWAYS = "always"
    TURN_START_ONLY = "turn_start_only"
    SHARING_A_POSITION = "sharing_a_position"


class Freeze(str, Enum):
    """When a declaration can no longer be changed. This is not suppression."""

    NONE = "none"
    AFTER_FIRST_PHASE = "after_first_phase"


class Reset(str, Enum):
    NONE = "none"
    TURN_END = "turn_end"
# end::skill_values[]


class SkillRegistryError(ValueError):
    """Definitions, templates or implementations that do not fit together."""

    def __init__(self, problems: Iterable[str]) -> None:
        self.problems = tuple(problems)
        super().__init__("Invalid skill registry: " + " ".join(self.problems))


# tag::skill_definition[]
@dataclass(frozen=True)
class SkillDefinition:
    skill_id: str
    name: str
    # May hold ``{parameter}`` placeholders, so the text cannot drift from the numbers.
    description: str
    category: Category
    activation: Activation
    target: Target = Target.NONE
    availability: Availability = Availability.ALWAYS
    freeze: Freeze = Freeze.NONE
    reset: Reset = Reset.NONE
    # Effect magnitudes, as defaults. Designer point values are a different thing and are
    # not part of a definition.
    parameters: Mapping[str, int] = field(default_factory=dict)
    # end::skill_definition[]

    def __post_init__(self) -> None:
        object.__setattr__(self, "parameters", MappingProxyType(dict(self.parameters)))

    def described(self) -> str:
        """The description with its parameters filled in."""

        return self.description.format_map(self.parameters)


@dataclass(frozen=True)
class SkillImplementation:
    """A declaration that code handles one skill, matching its definition.

    It is metadata only: it holds nothing that runs and proves no behaviour. Whatever
    later switches a skill on during play must have the executable behaviour itself.
    """

    skill_id: str
    activation: Activation
    target: Target = Target.NONE
    availability: Availability = Availability.ALWAYS
    freeze: Freeze = Freeze.NONE
    reset: Reset = Reset.NONE
    parameters: frozenset[str] = frozenset()


@dataclass(frozen=True)
class CharacterTemplate:
    """A character's starting skills, as references. Ownership in a game is separate."""

    template_id: str
    name: str
    skill_ids: tuple[str, ...] = ()
    code: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "skill_ids", tuple(self.skill_ids))


_CONTRACT = ("activation", "target", "availability", "freeze", "reset")
_VALUE_TYPES = {
    "category": Category,
    "activation": Activation,
    "target": Target,
    "availability": Availability,
    "freeze": Freeze,
    "reset": Reset,
}


def _placeholders(description: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(description) if name is not None}


def _definition_problems(skill: SkillDefinition) -> list[str]:
    who = f"{skill.skill_id!r}"
    problems = []
    if not SKILL_ID.fullmatch(skill.skill_id):
        problems.append(f"{who} is not of the form skill_<code>_NN.")
    if not skill.name.strip() or not skill.description.strip():
        problems.append(f"{who} needs a name and a description.")
    for attribute, kind in _VALUE_TYPES.items():
        if not isinstance(getattr(skill, attribute), kind):
            problems.append(f"{who} has an unknown {attribute}: {getattr(skill, attribute)!r}.")
    if skill.activation is Activation.PASSIVE and (
        skill.target is not Target.NONE or skill.freeze is not Freeze.NONE or skill.reset is not Reset.NONE
    ):
        problems.append(f"{who} is passive, so it has no target, freeze or reset.")
    if skill.activation is Activation.DECLARED and skill.reset is Reset.NONE:
        problems.append(f"{who} is declared, so it needs a reset.")
    for name, value in skill.parameters.items():
        if not PARAMETER_NAME.fullmatch(name) or type(value) is not int:
            problems.append(f"{who} has an invalid parameter: {name!r}.")
    try:
        named = _placeholders(skill.description)
    except ValueError:
        problems.append(f"{who} has a malformed description.")
    else:
        if named != set(skill.parameters):
            problems.append(f"{who} must name exactly its parameters in its description.")
        else:
            try:
                skill.described()
            except (ValueError, TypeError, KeyError, AttributeError, IndexError):
                problems.append(f"{who} has a malformed description.")
    return problems


@dataclass(frozen=True)
class Situation:
    """The facts about one player that availability conditions are judged by."""

    starting_own_turn: bool = False
    sharing_a_position: bool = False


# tag::skill_conditions[]
_CONDITIONS: Mapping[Availability, Callable[[Situation], bool]] = MappingProxyType(
    {
        Availability.ALWAYS: lambda situation: True,
        Availability.TURN_START_ONLY: lambda situation: situation.starting_own_turn,
        Availability.SHARING_A_POSITION: lambda situation: situation.sharing_a_position,
    }
)
# end::skill_conditions[]


@dataclass(frozen=True)
class SkillStatus:
    """One owned skill as it stands now. The facts are kept apart; usability follows from them."""

    skill: SkillDefinition
    suppressed: bool
    condition_met: bool
    declared: bool  # a matching implementation declaration exists
    executable: bool  # behaviour exists that can be run

    # tag::skill_usable[]
    @property
    def usable(self) -> bool:
        return self.declared and self.executable and self.condition_met and not self.suppressed
    # end::skill_usable[]

    def public(self) -> dict[str, Any]:
        """The status as every participant is shown it."""

        return {
            "skill_id": self.skill.skill_id,
            "name": self.skill.name,
            "description": self.skill.described(),
            "category": self.skill.category.value,
            "activation": self.skill.activation.value,
            "condition": self.skill.availability.value,
            "condition_met": self.condition_met,
            "suppressed": self.suppressed,
            "declared": self.declared,
            "executable": self.executable,
            "usable": self.usable,
        }


class SkillRegistry:
    """A validated, unchangeable set of definitions, templates and implementations."""

    __slots__ = ("skills", "templates", "_declared")

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("A skill registry cannot be changed.")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("A skill registry cannot be changed.")

    def __init__(
        self,
        definitions: Iterable[SkillDefinition],
        templates: Iterable[CharacterTemplate] = (),
        implementations: Iterable[SkillImplementation] = (),
    ) -> None:
        problems: list[str] = []

        skills: dict[str, SkillDefinition] = {}
        for skill in definitions:
            if skill.skill_id in skills:
                problems.append(f"{skill.skill_id!r} is defined twice.")
            skills[skill.skill_id] = skill
            problems.extend(_definition_problems(skill))

        characters: dict[str, CharacterTemplate] = {}
        codes: set[str] = set()
        for template in templates:
            who = f"Template {template.template_id!r}"
            if template.template_id in characters:
                problems.append(f"{who} is defined twice.")
            characters[template.template_id] = template
            if not TEMPLATE_ID.fullmatch(template.template_id) or not template.name.strip():
                problems.append(f"{who} needs a lower-case id and a name.")
            if template.code is not None:
                if not TEMPLATE_CODE.fullmatch(template.code) or template.code in codes:
                    problems.append(f"{who} needs its own three-letter code.")
                codes.add(template.code)
            if len(set(template.skill_ids)) != len(template.skill_ids):
                problems.append(f"{who} names a skill twice.")
            problems.extend(
                f"{who} names an unknown skill: {skill_id!r}."
                for skill_id in template.skill_ids
                if skill_id not in skills
            )

        declared: dict[str, SkillImplementation] = {}
        for implementation in implementations:
            who = f"The implementation of {implementation.skill_id!r}"
            if implementation.skill_id in declared:
                problems.append(f"{who} is given twice.")
            declared[implementation.skill_id] = implementation
            skill = skills.get(implementation.skill_id)
            if skill is None:
                problems.append(f"{who} has no definition.")
                continue
            differing = [a for a in _CONTRACT if getattr(skill, a) != getattr(implementation, a)]
            if set(skill.parameters) != set(implementation.parameters):
                differing.append("parameters")
            if differing:
                problems.append(f"{who} differs from its definition in: {', '.join(differing)}.")

        if problems:
            raise SkillRegistryError(problems)
        self.skills: Mapping[str, SkillDefinition]
        self.templates: Mapping[str, CharacterTemplate]
        self._declared: Mapping[str, SkillImplementation]
        object.__setattr__(self, "skills", MappingProxyType(skills))
        object.__setattr__(self, "templates", MappingProxyType(characters))
        object.__setattr__(self, "_declared", MappingProxyType(declared))

    def with_parameters(self, overrides: Mapping[str, Mapping[str, int]]) -> SkillRegistry:
        """A registry with other effect magnitudes, validated again. Nothing else changes.

        Only parameters a definition already has can be set, so a description, which
        names every parameter, always shows the value in force.
        """

        problems = []
        for skill_id, values in overrides.items():
            if skill_id not in self.skills:
                problems.append(f"{skill_id!r} is not a registered skill.")
            else:
                problems.extend(
                    f"{skill_id!r} has no parameter {name!r}."
                    for name in values
                    if name not in self.skills[skill_id].parameters
                )
        if problems:
            raise SkillRegistryError(problems)
        return SkillRegistry(
            (
                replace(skill, parameters={**skill.parameters, **overrides.get(skill_id, {})})
                for skill_id, skill in self.skills.items()
            ),
            self.templates.values(),
            self._declared.values(),
        )

    def is_declared(self, skill_id: str) -> bool:
        """Whether the skill has a matching implementation declaration."""

        self._known(skill_id)
        return skill_id in self._declared

    def require_declared(self, skill_id: str) -> SkillDefinition:
        """The definition of a skill with a matching declaration, or an error saying why not.

        Passing this check is necessary to switch a skill on, not sufficient.
        """

        skill = self._known(skill_id)
        if skill_id not in self._declared:
            raise SkillRegistryError([f"{skill_id!r} has no matching implementation declaration."])
        return skill

    def is_executable(self, skill_id: str) -> bool:
        """Whether behaviour exists that can be run. None does: nothing here executes skills."""

        self._known(skill_id)
        return False

    def status(self, skill_id: str, situation: Situation, *, suppressed: bool = False) -> SkillStatus:
        """Evaluate one skill that a player owns. Ownership is the caller's to know."""

        skill = self._known(skill_id)
        return SkillStatus(
            skill,
            suppressed=suppressed,
            condition_met=_CONDITIONS[skill.availability](situation),
            declared=self.is_declared(skill_id),
            executable=self.is_executable(skill_id),
        )

    def _known(self, skill_id: str) -> SkillDefinition:
        try:
            return self.skills[skill_id]
        except KeyError:
            raise SkillRegistryError([f"{skill_id!r} is not a registered skill."]) from None
