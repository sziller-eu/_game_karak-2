"""Populating a discovered tile: the entity registry, the entity pool and the draw.

Game-neutral and pure. The entity pool is every entity still ``InSupply``, in the order set at
setup; populating takes from the front of it. Every function returns new values.
Documented in docs/20-architecture/domain-catalogue.adoc.
"""

from __future__ import annotations

import random
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from karak2.engine.entities import (
    Entities,
    EntityCatalogue,
    EntityDefinition,
    EntityError,
    InSupply,
    ItemFace,
    OnPlace,
    OpponentFace,
)
from karak2.engine.tiles import POOL_NUMBERS


@dataclass(frozen=True)
class EntityRegistry:
    catalogue: EntityCatalogue
    content_sets: Mapping[str, Mapping[str, int]]

    def counts(self, enabled: Sequence[str]) -> dict[str, int]:
        """How many of each entity the enabled content sets add up to."""

        total: dict[str, int] = {}
        for set_id in enabled:
            if set_id not in self.content_sets:
                raise EntityError(f"Unknown content set: {set_id!r}.")
            for definition_id, count in self.content_sets[set_id].items():
                total[definition_id] = total.get(definition_id, 0) + count
        return total


def load_entity_registry(entities: Mapping[str, Any], content_sets: Mapping[str, Any]) -> EntityRegistry:
    """Check hand-written registry data and return it frozen. The data is not changed."""

    definitions = []
    for definition_id, raw in entities.items():
        if not isinstance(raw, Mapping) or set(raw) != {"name", "strength", "loot_id"}:
            raise EntityError(f"Entity {definition_id!r} takes exactly name, strength and loot_id.")
        definitions.append(
            EntityDefinition(
                definition_id, raw["name"], OpponentFace(raw["strength"]), ItemFace(raw["loot_id"])
            )
        )
    catalogue = EntityCatalogue(tuple(definitions))

    sets = {}
    for set_id, counts in content_sets.items():
        if not isinstance(counts, Mapping):
            raise EntityError(f"Content set {set_id!r} lists entities and their counts.")
        catalogue.require_known(counts)
        if not all(type(count) is int and count >= 0 for count in counts.values()):
            raise EntityError(f"Content set {set_id!r}: a count is a whole number, 0 or more.")
        sets[set_id] = MappingProxyType(dict(counts))
    return EntityRegistry(catalogue, MappingProxyType(sets))


def load_per_pool(per_pool: Mapping[int, int]) -> Mapping[int, int]:
    """Check how many entities a tile of each draw pool gets; return a frozen copy."""

    if not isinstance(per_pool, Mapping):
        raise EntityError("Entities per pool is a mapping from pool number to quantity.")
    if not all(type(pool) is int for pool in per_pool) or set(per_pool) != set(POOL_NUMBERS):
        raise EntityError(f"Entities per pool names exactly the pools {POOL_NUMBERS}, not {list(per_pool)}.")
    if not all(type(count) is int and count >= 0 for count in per_pool.values()):
        raise EntityError("A quantity per pool is a whole number, 0 or more.")
    return MappingProxyType(dict(per_pool))


@dataclass(frozen=True)
class Population:
    """One game's entities and the rule for what a discovered tile gets."""

    catalogue: EntityCatalogue
    entities: Entities
    per_pool: Mapping[int, int]
    unpopulated: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        object.__setattr__(self, "per_pool", load_per_pool(self.per_pool))
        object.__setattr__(self, "unpopulated", frozenset(self.unpopulated))

    def wanted(self, tile_id: str, source_pool: int) -> int:
        return 0 if tile_id in self.unpopulated else self.per_pool[source_pool]


def entity_pool(entities: Entities, counts: Mapping[str, int], rng: random.Random) -> Entities:
    """The same entities in a random order: the order they will be drawn in."""

    if len(entities) != sum(counts.values()):
        raise EntityError("The entities do not match the registry counts.")
    members = list(entities.members)
    rng.shuffle(members)
    return Entities(tuple(members))


def populate(
    entities: Entities,
    catalogue: EntityCatalogue,
    place_id: str,
    wanted: int,
    player_ids: Collection[str],
    place_ids: Collection[str],
) -> Entities:
    """Put the next ``wanted`` entities of the pool on a place; fewer if the pool runs out."""

    for entity in entities.at(InSupply())[:wanted]:
        entities = entities.moved(
            entity.entity_id,
            OnPlace(place_id),
            catalogue=catalogue,
            player_ids=player_ids,
            place_ids=place_ids,
        )
    return entities


def describe_entities(
    entities: Entities, catalogue: EntityCatalogue, items: Mapping[str, Any] | None = None
) -> list[dict[str, Any]]:
    """What everyone sees of the entities on places, never the pool: both faces of a token whose
    army stands, and the item alone once its item face is up."""

    items = items or {}
    return [
        {
            "entity_id": entity.entity_id,
            "place_id": entity.location.place_id,
            "name": items[catalogue[entity.definition_id].item.category].name,
            "item_type": items[catalogue[entity.definition_id].item.category].item_type,
            "loot_id": catalogue[entity.definition_id].item.category,
        }
        if entity.item_up
        else {
            "entity_id": entity.entity_id,
            "place_id": entity.location.place_id,
            "name": catalogue[entity.definition_id].name,
            "strength": catalogue[entity.definition_id].opponent.strength,
            "loot_id": catalogue[entity.definition_id].item.category,
        }
        for entity in entities
        if type(entity.location) is OnPlace
    ]
