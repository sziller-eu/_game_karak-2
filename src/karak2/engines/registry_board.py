"""The starting board built from the tile registry and the starting layout.

Everything about the supply is ``karak2.engine.tiles``. The two ordered draw pools stay in
the engine; only their sizes and a drawn tile are ever published.
"""

from __future__ import annotations

import random
from collections.abc import Iterable, Mapping
from typing import Any

from karak2.engine.board import Board, BoardSnapshot, Position, positions_within
from karak2.engine.discovery import DrawPools, widened
from karak2.engine.entities import Entities
from karak2.engine.holdings import Item
from karak2.engine.population import Population, entity_pool, load_entity_registry, load_per_pool
from karak2.engine.rules import Ruleset
from karak2.engine.tiles import TileSetup, load_layout, load_registry, set_up
from karak2.engines import entity_registry, tile_registry, trade_registry
from karak2.engines.board_source import PreparedBoard
from karak2.engines.content_loader import load_content, load_tiles, require_stock
from karak2.engines.starting_layout import START_POSITION, STARTING_LAYOUT

DISPLAY_RADIUS = 4
"""How far around the origin empty positions are drawn at first. Not a board limit: the drawn
area also takes in every neighbour of every placed tile."""


class RegistryBoard:
    engine_id = "registry_board"
    discovers = True

    def __init__(
        self,
        tiles: Mapping[str, Any] | None = None,
        content_sets: Mapping[str, Any] = tile_registry.CONTENT_SETS,
        layout: Iterable[Mapping[str, Any]] = STARTING_LAYOUT,
        start_position: Position = START_POSITION,
        rng: random.Random | None = None,
    ) -> None:
        self._registry = load_registry(load_tiles() if tiles is None else tiles, content_sets)
        self._layout = load_layout(layout, start_position, self._registry)
        self._rng = rng
        definitions, items = load_content()
        require_stock(trade_registry.CONTENT_SETS, items)
        self._items = {k: Item(k, v["name"], v["item_type"], v["mobile"]) for k, v in items.items()}
        self._entities = load_entity_registry(
            {k: {f: v[f] for f in ("name", "strength", "loot_id")} for k, v in definitions.items()},
            entity_registry.CONTENT_SETS,
        )
        self._per_pool = load_per_pool(entity_registry.ENTITIES_PER_POOL)

    def _population(self, rules: Ruleset) -> Population:
        counts = self._entities.counts(rules.content_sets)
        catalogue = self._entities.catalogue
        rng = self._rng or random.SystemRandom()
        return Population(
            catalogue,
            entity_pool(Entities.create(catalogue, counts), counts, rng),
            self._per_pool,
            frozenset(t for t, entry in self._registry.tiles.items() if not entry.populated),
        )

    def _set_up(self, rules: Ruleset, rng: random.Random | None) -> TileSetup:
        return set_up(self._registry, self._layout, rules.content_sets, rng)

    def check(self, rules: Ruleset) -> None:
        self._set_up(rules, random.Random(0))  # a trial that no game sees
        self._entities.counts(rules.content_sets)

    def create(self, player_ids: tuple[str, ...], rules: Ruleset) -> PreparedBoard:
        supply = self._set_up(rules, self._rng)
        board = Board(self._registry.definitions, supply.placed)
        start = supply.placed[supply.start_position].instance_id
        snapshot = BoardSnapshot(board, positions_within(DISPLAY_RADIUS), dict.fromkeys(player_ids, start))

        return PreparedBoard(
            widened(snapshot.require_players(player_ids)),
            pools=DrawPools(*supply.stacks),
            population=self._population(rules),
            items=self._items,
        )
