"""The character catalogue: every character template and skill definition the engines know.

Static definitions only: nothing here belongs to a running game, and no number a ruleset
may change is decided here (see ``gameplay_config``). The characters have their stable
identifiers and codes and no skills yet. The skills are invented, marked ``syn``; none has
an implementation declaration or executable behaviour, so none is usable. None of this is
published game content.
"""

from __future__ import annotations

from karak2.engine.skills import (
    Activation,
    Availability,
    Category,
    CharacterTemplate,
    Freeze,
    Reset,
    SkillDefinition,
    SkillRegistry,
    Target,
)

# tag::character_roster[]
CHARACTERS: tuple[CharacterTemplate, ...] = tuple(
    CharacterTemplate(template_id, name, code=code)
    for template_id, code, name in (
        ("beasthunter", "bea", "Beastmaster"),
        ("acrobat", "acr", "Acrobat"),
        ("barbarian", "bar", "Barbarian"),
        ("warrior_princess", "pri", "Warrior Princess"),
        ("ranger", "ran", "Ranger"),
        ("warrior", "wrr", "Warrior"),
        ("wizard", "wiz", "Wizard"),
        ("thief", "thi", "Thief"),
        ("warlock", "wlk", "Warlock"),
        ("oracle", "ora", "Oracle"),
        ("alchemist", "alc", "Alchemist"),
        ("swordsman", "swo", "Swordmaster"),
        ("scout", "sco", "Scout"),
        ("samurai", "sam", "Samurai"),
    )
)
# end::character_roster[]

# tag::synthetic_catalogue[]
SKILLS: tuple[SkillDefinition, ...] = (
    SkillDefinition(
        "skill_syn_01",
        "Marker",
        "Has no effect. It only shows that a player owns a skill.",
        Category.HERO,
        Activation.PASSIVE,
    ),
    SkillDefinition(
        "skill_syn_02",
        "Longer turn",
        "Declared as the turn starts: {extra_combinations} more combination this turn.",
        Category.HERO,
        Activation.DECLARED,
        availability=Availability.TURN_START_ONLY,
        freeze=Freeze.AFTER_FIRST_PHASE,
        reset=Reset.TURN_END,
        parameters={"extra_combinations": 1},
    ),
    SkillDefinition(
        "skill_syn_03",
        "Point out",
        "Once a turn, puts the test marker on another player.",
        Category.HERO,
        Activation.DECLARED,
        target=Target.OTHER_PLAYER,
        reset=Reset.TURN_END,
    ),
    SkillDefinition(
        "skill_syn_04",
        "Company",
        "Applies while another player shares your position. It has no effect.",
        Category.MOUNT,
        Activation.PASSIVE,
        availability=Availability.SHARING_A_POSITION,
    ),
)

# The second template names the mount skill: category does not restrict a template.
SYNTHETIC_TEMPLATES: tuple[CharacterTemplate, ...] = (
    CharacterTemplate("synthetic_first", "Synthetic first", ("skill_syn_01", "skill_syn_02")),
    CharacterTemplate("synthetic_second", "Synthetic second", ("skill_syn_01", "skill_syn_03", "skill_syn_04")),
)
# end::synthetic_catalogue[]


def build_registry() -> SkillRegistry:
    """Every character and synthetic template over the catalogue's skills."""

    return SkillRegistry(SKILLS, (*CHARACTERS, *SYNTHETIC_TEMPLATES))
