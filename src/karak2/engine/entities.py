"""Entities: the individual objects of a game, and where each one is.

Game-neutral: immutable values and no rules. The only randomness is in new instance ids. A definition says what
a kind of entity is; an entity is one instance of it with its own identity and exactly one
location. That location is the only record of who has it.

Everything checked here is structural: ids, references and shapes. Whether a move is
allowed in play is not decided by this module.
Documented in docs/20-architecture/domain-catalogue.adoc.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from typing import Union


class EntityError(ValueError):
    """Entity values that do not fit together."""


def _is_id(value: object) -> bool:
    # Exactly ``str``: a subclass or another type could carry state that changes later.
    return type(value) is str and value != ""


def _require_id(value: object, what: str) -> None:
    if not _is_id(value):
        raise EntityError(f"{what} is not an id: {value!r}.")


# -- definitions ---------------------------------------------------------------


# tag::entity_definition[]
@dataclass(frozen=True)
class OpponentFace:
    strength: int


@dataclass(frozen=True)
class ItemFace:
    category: str  # data only; what a category allows is a later rule


@dataclass(frozen=True)
class EntityDefinition:
    """A kind of entity, with one face or two."""

    definition_id: str
    name: str
    opponent: OpponentFace | None = None
    item: ItemFace | None = None
    # end::entity_definition[]

    def __post_init__(self) -> None:
        _require_id(self.definition_id, "A definition")
        _require_id(self.name, f"The name of {self.definition_id!r}")
        if self.opponent is None and self.item is None:
            raise EntityError(f"{self.definition_id!r} needs at least one face.")
        if self.opponent is not None:
            if type(self.opponent) is not OpponentFace:
                raise EntityError(f"{self.definition_id!r} has no proper opponent face.")
            if type(self.opponent.strength) is not int or self.opponent.strength < 1:
                raise EntityError(f"{self.definition_id!r} needs a whole strength of at least 1.")
        if self.item is not None:
            if type(self.item) is not ItemFace:
                raise EntityError(f"{self.definition_id!r} has no proper item face.")
            _require_id(self.item.category, f"The category of {self.definition_id!r}")


@dataclass(frozen=True)
class EntityCatalogue:
    definitions: tuple[EntityDefinition, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "definitions", tuple(self.definitions))
        if not all(type(d) is EntityDefinition for d in self.definitions):
            raise EntityError("A catalogue holds entity definitions only.")
        if len({d.definition_id for d in self.definitions}) != len(self.definitions):
            raise EntityError("A definition is given twice.")

    def __getitem__(self, definition_id: str) -> EntityDefinition:
        _require_id(definition_id, "A definition reference")
        for definition in self.definitions:
            if definition.definition_id == definition_id:
                return definition
        raise EntityError(f"Unknown entity definition: {definition_id!r}.")

    def require_known(self, definition_ids: Iterable[str]) -> None:
        for definition_id in definition_ids:
            self[definition_id]


# -- locations -----------------------------------------------------------------


# tag::entity_location[]
@dataclass(frozen=True)
class InSupply:
    """Not yet in play."""


@dataclass(frozen=True)
class OnPlace:
    place_id: str  # the instance id of a place on the board


@dataclass(frozen=True)
class HeldBy:
    player_id: str


@dataclass(frozen=True)
class Discarded:
    """Out of the game; not part of the supply again."""


Location = Union[InSupply, OnPlace, HeldBy, Discarded]
# end::entity_location[]


# -- instances -----------------------------------------------------------------


# tag::entity[]
@dataclass(frozen=True)
class Entity:
    entity_id: str  # opaque: it says nothing about the definition
    definition_id: str
    location: Location = InSupply()
    item_up: bool = False  # which face of a two-faced token is up
    # end::entity[]

    def __post_init__(self) -> None:
        _require_id(self.entity_id, "An entity")
        _require_id(self.definition_id, f"The definition of {self.entity_id!r}")
        if type(self.location) not in (InSupply, OnPlace, HeldBy, Discarded):
            raise EntityError(f"{self.entity_id!r} has no proper location.")
        if type(self.location) is OnPlace:
            _require_id(self.location.place_id, f"The place of {self.entity_id!r}")
        if type(self.location) is HeldBy:
            _require_id(self.location.player_id, f"The holder of {self.entity_id!r}")
        if type(self.item_up) is not bool:
            raise EntityError(f"{self.entity_id!r} has no proper face.")


def _opaque_id() -> str:
    return secrets.token_hex(8)


@dataclass(frozen=True)
class Entities:
    """Every entity of one game. A change returns a new collection."""

    members: tuple[Entity, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "members", tuple(self.members))
        if not all(type(entity) is Entity for entity in self.members):
            raise EntityError("Only entities can be members.")
        if len({entity.entity_id for entity in self.members}) != len(self.members):
            raise EntityError("Two entities have the same id.")

    @classmethod
    def create(
        cls,
        catalogue: EntityCatalogue,
        counts: Mapping[str, int],
        new_id: Callable[[], str] = _opaque_id,
    ) -> Entities:
        """As many instances of each definition as ``counts`` says, all in the supply."""

        catalogue.require_known(counts)
        if not all(type(count) is int and count >= 0 for count in counts.values()):
            raise EntityError("A count is a whole number, not negative.")
        return cls(
            tuple(
                Entity(new_id(), definition_id)
                for definition_id, count in counts.items()
                for _ in range(count)
            )
        )

    def require_known(
        self, catalogue: EntityCatalogue, player_ids: Collection[str], place_ids: Collection[str]
    ) -> Entities:
        """For the engine: every referenced definition, player and place exists."""

        for entity in self.members:
            catalogue.require_known((entity.definition_id,))
            location = entity.location
            if type(location) is HeldBy and location.player_id not in player_ids:
                raise EntityError(f"Unknown player: {location.player_id!r}.")
            if type(location) is OnPlace and location.place_id not in place_ids:
                raise EntityError(f"Unknown place: {location.place_id!r}.")
        return self

    def __len__(self) -> int:
        return len(self.members)

    def __iter__(self) -> Iterator[Entity]:
        return iter(self.members)

    def __getitem__(self, entity_id: str) -> Entity:
        for entity in self.members:
            if entity.entity_id == entity_id:
                return entity
        raise EntityError(f"There is no entity {entity_id!r}.")

    def at(self, location: Location) -> tuple[Entity, ...]:
        return tuple(entity for entity in self.members if entity.location == location)

    def held_by(self, player_id: str) -> tuple[Entity, ...]:
        """What a player has: derived from the locations, never stored."""

        return self.at(HeldBy(player_id))

    def turned(self, entity_id: str) -> Entities:
        """The same entity with its item face up."""

        changed = replace(self[entity_id], item_up=True)
        return Entities(tuple(changed if e.entity_id == entity_id else e for e in self.members))

    def moved(
        self,
        entity_id: str,
        location: Location,
        *,
        catalogue: EntityCatalogue,
        player_ids: Collection[str],
        place_ids: Collection[str],
    ) -> Entities:
        """The same entity somewhere else. Its identity and definition stay."""

        changed = replace(self[entity_id], location=location)
        return Entities(
            tuple(changed if e.entity_id == entity_id else e for e in self.members)
        ).require_known(catalogue, player_ids, place_ids)
