"""The characters of the game: stable identifiers and codes, with no skills yet.

The codes name their skills (``skill_<code>_NN``). No character skill is defined so far,
and no engine uses this roster yet.
"""

from __future__ import annotations

from karak2.engine.skills import CharacterTemplate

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
