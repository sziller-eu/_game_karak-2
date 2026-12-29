"""A small invented catalogue that exercises the skill architecture.

None of this is game content. The code ``syn`` marks synthetic skills. Nothing here is
implemented yet, so the registry reports every one of them as unimplemented.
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
TEMPLATES: tuple[CharacterTemplate, ...] = (
    CharacterTemplate("synthetic_first", "Synthetic first", ("skill_syn_01", "skill_syn_02")),
    CharacterTemplate("synthetic_second", "Synthetic second", ("skill_syn_01", "skill_syn_03", "skill_syn_04")),
)
# end::synthetic_catalogue[]


def build_registry() -> SkillRegistry:
    return SkillRegistry(SKILLS, TEMPLATES)
