"""Rulesets: the gameplay values a game is played with, apart from the definitions.

Game-neutral and pure. A ruleset changes numbers and chooses which templates are in play;
it defines no skill and no behaviour, and it is unrelated to deployment configuration.
Documented in docs/20-architecture/domain-catalogue.adoc.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from karak2.engine.skills import SkillRegistry


class RulesetError(ValueError):
    """Values that no game can be played with."""


def _is_count(value: object) -> bool:
    return type(value) is int and value >= 1


# tag::ruleset[]
@dataclass(frozen=True)
class Ruleset:
    ruleset_id: str
    combination_allowance: int
    min_seats: int
    max_seats: int
    # The templates assigned to seats, in turn, in this order.
    template_ids: tuple[str, ...]
    # Effect magnitudes that differ from a definition's default, by skill id. These are
    # not designer point values.
    skill_parameters: Mapping[str, Mapping[str, int]] = field(default_factory=dict)
    # How many instances of each entity definition a game has.
    entity_counts: Mapping[str, int] = field(default_factory=dict)
    # The content sets a game is played with. Which sets exist is checked by whatever uses them.
    content_sets: tuple[str, ...] = ("base",)
    # end::ruleset[]

    def __post_init__(self) -> None:
        object.__setattr__(self, "template_ids", tuple(self.template_ids))
        if isinstance(self.content_sets, str):
            raise RulesetError("Content sets are a collection of ids, not one text.")
        object.__setattr__(self, "content_sets", tuple(self.content_sets))
        object.__setattr__(
            self,
            "skill_parameters",
            MappingProxyType({k: MappingProxyType(dict(v)) for k, v in self.skill_parameters.items()}),
        )
        object.__setattr__(self, "entity_counts", MappingProxyType(dict(self.entity_counts)))
        if not all(type(key) is str and key for key in self.entity_counts):
            raise RulesetError("Entity counts are keyed by definition ids in plain text.")
        if not all(type(count) is int and count >= 0 for count in self.entity_counts.values()):
            raise RulesetError("Entity counts are whole numbers, not negative.")
        if not self.ruleset_id:
            raise RulesetError("A ruleset needs an id.")
        if not _is_count(self.combination_allowance):
            raise RulesetError("The combination allowance is a whole number of at least 1.")
        if not (_is_count(self.min_seats) and _is_count(self.max_seats) and self.min_seats <= self.max_seats):
            raise RulesetError("Seat limits are whole numbers with 1 <= minimum <= maximum.")

    def apply(self, registry: SkillRegistry) -> SkillRegistry:
        """The registry as this ruleset plays it. The given one is left as it was."""

        unknown = [t for t in self.template_ids if t not in registry.templates]
        if unknown:
            raise RulesetError(f"Ruleset {self.ruleset_id!r} names unknown templates: {unknown}.")
        return registry.with_parameters(self.skill_parameters)
