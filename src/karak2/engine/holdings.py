"""What players hold: turning an army's token to its item side, taking it up and putting it down.

Game-neutral and pure. Possession is an entity's location; no list is kept for a player. Every
function returns new values and changes nothing when it refuses.
Documented in docs/20-architecture/domain-catalogue.adoc.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass

from karak2.engine.entities import Discarded, Entities, Entity, EntityCatalogue, HeldBy, OnPlace

# An item of this type is never taken up: its token leaves the game when it would appear.
SPENT_TYPE = "dice"


class HoldingError(ValueError):
    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.message, self.code = message, code


@dataclass(frozen=True)
class Item:
    item_id: str
    name: str
    item_type: str
    mobile: bool


@dataclass(frozen=True)
class Holdings:
    """The rules of one game. ``limits`` names every type a player can hold; ``None`` is no limit."""

    catalogue: EntityCatalogue
    items: Mapping[str, Item]
    limits: Mapping[str, int | None]
    player_ids: Collection[str]
    place_ids: Collection[str]
    shared: Mapping[str, str]  # item types that use another type's slots

    def slot_of(self, item: Item) -> str:
        return self.shared.get(item.item_type, item.item_type)

    def item_of(self, entity: Entity) -> Item:
        return self.items[self.catalogue[entity.definition_id].item.category]

    def _move(self, entities: Entities, entity_id: str, location) -> Entities:
        return entities.moved(
            entity_id, location, catalogue=self.catalogue, player_ids=self.player_ids, place_ids=self.place_ids
        )

    def _there(self, entities: Entities, entity_id: str, location, *, item_up: bool) -> Entity:
        for entity in entities.at(location):
            if entity.entity_id == entity_id and entity.item_up is item_up:
                return entity
        raise HoldingError("That is not there.", "not_there")

    def defeat(self, entities: Entities, place_id: str, entity_id: str) -> Entities:
        """The army on a place is beaten: its token stays there, item side up."""

        entity = self._there(entities, entity_id, OnPlace(place_id), item_up=False)
        entities = entities.turned(entity_id)
        if self.item_of(entity).item_type == SPENT_TYPE:
            entities = self._move(entities, entity_id, Discarded())
        return entities

    def room_for(self, entities: Entities, player_id: str, item: Item) -> bool:
        slot = self.slot_of(item)
        limit = self.limits[slot]
        held = sum(1 for e in entities.held_by(player_id) if self.slot_of(self.item_of(e)) == slot)
        return limit is None or held < limit

    def can_hold(self, item: Item) -> bool:
        slot = self.slot_of(item)
        return item.mobile and slot in self.limits and self.limits[slot] != 0

    def pick_up(
        self, entities: Entities, player_id: str, place_id: str, entity_id: str, drop_id: str | None = None
    ) -> Entities:
        """Take an item from a place. With no room, ``drop_id`` names one from its slots left there."""

        item = self.item_of(self._there(entities, entity_id, OnPlace(place_id), item_up=True))
        if not self.can_hold(item):
            raise HoldingError("That cannot be carried.", "not_holdable")
        if self.room_for(entities, player_id, item):
            if drop_id is not None:
                raise HoldingError("There is room: nothing has to be left.", "nothing_to_drop")
        else:
            if drop_id is None:
                raise HoldingError("There is no room: choose one to leave here.", "no_room")
            dropped = self._there(entities, drop_id, HeldBy(player_id), item_up=True)
            if self.slot_of(self.item_of(dropped)) != self.slot_of(item):
                raise HoldingError("Leave one from the same slots.", "wrong_type")
            entities = self._move(entities, drop_id, OnPlace(place_id))
        return self._move(entities, entity_id, HeldBy(player_id))

    def drop(self, entities: Entities, player_id: str, place_id: str, entity_id: str) -> Entities:
        self._there(entities, entity_id, HeldBy(player_id), item_up=True)
        return self._move(entities, entity_id, OnPlace(place_id))
