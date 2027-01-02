"""The players of one game: who they are, which skills they own, and what they count.

Game-neutral and pure: immutable values holding no rules. Names and seat ownership belong
to the session, positions to the board, and turn progress to the engine; none of them is
repeated here. A skill's status is evaluated by the registry and never stored on a player.
Documented in docs/20-architecture/domain-catalogue.adoc.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace

from karak2.engine.skills import SkillRegistry


class PlayerError(ValueError):
    """Player values that do not fit together."""


def _is_id(value: object) -> bool:
    # Exactly ``str``: a subclass or another type could carry state that changes later.
    return type(value) is str and value != ""


# The whole-number values a player has. Their limits belong to the ruleset, not here.
VALUE_NAMES = ("lives", "glory", "food", "wood", "stone")


# tag::player[]
@dataclass(frozen=True)
class Player:
    player_id: str  # the seat id
    # Where the skills came from. A record only: nothing derives skills from it again.
    template_id: str | None = None
    skill_ids: tuple[str, ...] = ()  # owned by this player
    suppressed: frozenset[str] = frozenset()  # owned skills that are blocked
    lives: int = 0
    glory: int = 0
    food: int = 0
    wood: int = 0
    stone: int = 0
    # end::player[]

    def __post_init__(self) -> None:
        # Copies, so that nothing the caller keeps can change a player afterwards.
        if isinstance(self.skill_ids, str) or isinstance(self.suppressed, str):
            raise PlayerError("Skill ids are given as a collection, not as one text.")
        skill_ids, suppressed = tuple(self.skill_ids), tuple(self.suppressed)
        if not _is_id(self.player_id):
            raise PlayerError("A player needs an id.")
        if self.template_id is not None and not _is_id(self.template_id):
            raise PlayerError(f"Player {self.player_id!r} has a template reference that is not an id.")
        if not all(map(_is_id, skill_ids + suppressed)):
            raise PlayerError(f"Player {self.player_id!r} has a skill reference that is not an id.")
        object.__setattr__(self, "skill_ids", skill_ids)
        object.__setattr__(self, "suppressed", frozenset(suppressed))
        for name in VALUE_NAMES:
            value = getattr(self, name)
            if type(value) is not int or value < 0:
                raise PlayerError(f"Player {self.player_id!r}: {name} is a whole number, not negative.")
        if len(set(self.skill_ids)) != len(self.skill_ids):
            raise PlayerError(f"Player {self.player_id!r} owns a skill twice.")
        if not self.suppressed <= set(self.skill_ids):
            raise PlayerError(f"Player {self.player_id!r} can only have owned skills suppressed.")

    def with_value(self, name: str, value: int) -> Player:
        """The same player with one of the counted values set."""

        if name not in VALUE_NAMES:
            raise PlayerError(f"There is no player value {name!r}.")
        return replace(self, **{name: value})

    def with_suppression_toggled(self, skill_id: str) -> Player:
        """The same player with an owned skill blocked, or restored."""

        if skill_id not in self.skill_ids:
            raise PlayerError(f"Player {self.player_id!r} does not own {skill_id!r}.")
        return replace(self, suppressed=self.suppressed ^ {skill_id})


@dataclass(frozen=True)
class Players:
    """The players of a game in seat order. A change returns a new collection."""

    members: tuple[Player, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "members", tuple(self.members))
        if not all(type(player) is Player for player in self.members):
            raise PlayerError("Only players can be members.")
        if len(set(self.ids)) != len(self.members):
            raise PlayerError("Two players have the same id.")

    @classmethod
    def create(
        cls,
        player_ids: Iterable[str],
        registry: SkillRegistry,
        template_ids: Sequence[str],
        values: Mapping[str, int] | None = None,
    ) -> Players:
        """Players at setup: the templates in turn, in seat order, each copied once."""

        unknown = [t for t in template_ids if t not in registry.templates]
        if unknown:
            raise PlayerError(f"Unknown templates: {unknown}.")
        templates = [registry.templates[t] for t in template_ids]
        values = dict(values or {})
        if not set(values) <= set(VALUE_NAMES):
            raise PlayerError(f"Unknown player values: {sorted(set(values) - set(VALUE_NAMES))}.")
        members = []
        for seat, player_id in enumerate(player_ids):
            if templates:
                template = templates[seat % len(templates)]
                members.append(Player(player_id, template.template_id, template.skill_ids, **values))
            else:
                members.append(Player(player_id, **values))
        return cls(tuple(members))

    def require_known(self, registry: SkillRegistry) -> Players:
        """For the engine: every referenced skill and template exists. Returns the players."""

        for player in self.members:
            if player.template_id is not None and player.template_id not in registry.templates:
                raise PlayerError(f"Unknown template: {player.template_id!r}.")
            unknown = [s for s in player.skill_ids if s not in registry.skills]
            if unknown:
                raise PlayerError(f"Unknown skills: {unknown}.")
        return self

    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(player.player_id for player in self.members)

    def __len__(self) -> int:
        return len(self.members)

    def __iter__(self) -> Iterator[Player]:
        return iter(self.members)

    def __getitem__(self, player_id: str) -> Player:
        for player in self.members:
            if player.player_id == player_id:
                return player
        raise PlayerError(f"There is no player {player_id!r}.")

    def updated(self, changed: Player, registry: SkillRegistry) -> Players:
        """The collection with one existing player's value exchanged, in the same seat.

        Refused if it would refer to a skill or template the registry does not have.
        """

        self[changed.player_id]  # refuses a player who is not there
        return Players(
            tuple(changed if p.player_id == changed.player_id else p for p in self.members)
        ).require_known(registry)
