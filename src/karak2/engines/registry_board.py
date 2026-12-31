"""The starting board built from the tile registry and the starting layout.

Everything about the supply is ``karak2.engine.tiles``. The two ordered draw pools stay in
this process; only their sizes are published. Nothing draws from them yet.
"""

from __future__ import annotations

import random
from collections.abc import Iterable, Mapping
from typing import Any

from karak2.engine.board import Board, BoardSnapshot, Position, positions_within
from karak2.engine.rules import Ruleset
from karak2.engine.tiles import TileSetup, load_layout, load_registry, set_up
from karak2.engines import tile_registry
from karak2.engines.board_source import PreparedBoard
from karak2.engines.starting_layout import START_POSITION, STARTING_LAYOUT

DISPLAY_RADIUS = 4
"""How far around the origin empty positions are drawn. Not a board limit."""


class RegistryBoard:
    engine_id = "registry_board"

    def __init__(
        self,
        tiles: Mapping[str, Any] = tile_registry.TILES,
        content_sets: Mapping[str, Any] = tile_registry.CONTENT_SETS,
        layout: Iterable[Mapping[str, Any]] = STARTING_LAYOUT,
        start_position: Position = START_POSITION,
        rng: random.Random | None = None,
    ) -> None:
        self._registry = load_registry(tiles, content_sets)
        self._layout = load_layout(layout, start_position, self._registry)
        self._rng = rng

    def _set_up(self, rules: Ruleset, rng: random.Random | None) -> TileSetup:
        return set_up(self._registry, self._layout, rules.content_sets, rng)

    def check(self, rules: Ruleset) -> None:
        self._set_up(rules, random.Random(0))  # a trial that no game sees

    def create(self, player_ids: tuple[str, ...], rules: Ruleset) -> PreparedBoard:
        supply = self._set_up(rules, self._rng)
        board = Board(self._registry.definitions, supply.placed)
        start = supply.placed[supply.start_position].instance_id
        snapshot = BoardSnapshot(board, positions_within(DISPLAY_RADIUS), dict.fromkeys(player_ids, start))

        def public() -> Mapping[str, Any]:
            first, second = supply.remaining()
            return {"draw_pools": {"pool_1": first, "pool_2": second}}

        return PreparedBoard(snapshot.require_players(player_ids), public=public, supply=supply)
