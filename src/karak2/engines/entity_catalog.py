"""Synthetic entity definitions: test data for the model.

None of this is Karak 2 content. The names, strengths and categories are invented and
exist only to cover two faces, one face and more than one category. How many of each are
in a game is a ruleset value (``gameplay_config``).
"""

from __future__ import annotations

from karak2.engine.entities import EntityCatalogue, EntityDefinition, ItemFace, OpponentFace

ENTITY_CATALOGUE = EntityCatalogue(
    (
        EntityDefinition("synthetic_double_a", "Test entity A", OpponentFace(1), ItemFace("synthetic_alpha")),
        EntityDefinition("synthetic_double_b", "Test entity B", OpponentFace(2), ItemFace("synthetic_beta")),
        EntityDefinition("synthetic_item", "Test entity C", item=ItemFace("synthetic_alpha")),
        EntityDefinition("synthetic_opponent", "Test entity D", opponent=OpponentFace(3)),
    )
)
