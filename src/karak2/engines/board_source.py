"""Where a game's starting board comes from: what differs between the engines.

The gameplay logic is in ``placeholder`` and is the same for every source.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol

from karak2.engine.board import BoardSnapshot
from karak2.engine.discovery import DrawPools
from karak2.engine.holdings import Item
from karak2.engine.population import Population
from karak2.engine.rules import Ruleset
from karak2.engines.synthetic_board import TEST_INTERACTION_AT, starting_board


@dataclass(frozen=True)
class PreparedBoard:
    """One game's starting board and what belongs to it. The engine owns both from then on."""

    snapshot: BoardSnapshot
    # Arriving at this instance raises the synthetic mandatory interaction.
    interaction_at: str | None = None
    # What is left to draw, in order; ``None`` where the board cannot grow.
    pools: DrawPools | None = None
    # The entities that discovered places are populated from; ``None`` for no population.
    population: Population | None = None
    # What the item face of each token is, by item id.
    items: Mapping[str, Item] = field(default_factory=dict)


class BoardSource(Protocol):
    engine_id: str
    # Whether its boards come with draw pools, so that new places can be discovered.
    discovers: bool

    def check(self, rules: Ruleset) -> None:
        """Fail, when the application starts, if no game could be given a board."""

    def create(self, player_ids: tuple[str, ...], rules: Ruleset) -> PreparedBoard: ...


class SyntheticBoard:
    """The fixed synthetic test board, with its one marked place."""

    engine_id = "placeholder"
    discovers = False

    def check(self, rules: Ruleset) -> None:
        pass

    def create(self, player_ids: tuple[str, ...], rules: Ruleset) -> PreparedBoard:
        return PreparedBoard(starting_board(player_ids), interaction_at=TEST_INTERACTION_AT)
