"""Where a game's starting board comes from: what differs between the engines.

The gameplay logic is in ``placeholder`` and is the same for every source.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from karak2.engine.board import BoardSnapshot
from karak2.engine.rules import Ruleset
from karak2.engines.synthetic_board import TEST_INTERACTION_AT, starting_board


def _nothing() -> Mapping[str, Any]:
    return {}


@dataclass(frozen=True)
class PreparedBoard:
    """One game's starting board and what belongs to it."""

    snapshot: BoardSnapshot
    # Arriving at this instance raises the synthetic mandatory interaction.
    interaction_at: str | None = None
    # Added to the game's projection, the same for every participant.
    public: Callable[[], Mapping[str, Any]] = field(default=_nothing)
    # Server-side state of the source. Never published.
    supply: Any = None


class BoardSource(Protocol):
    engine_id: str

    def check(self, rules: Ruleset) -> None:
        """Fail, when the application starts, if no game could be given a board."""

    def create(self, player_ids: tuple[str, ...], rules: Ruleset) -> PreparedBoard: ...


class SyntheticBoard:
    """The fixed synthetic test board, with its one marked place."""

    engine_id = "placeholder"

    def check(self, rules: Ruleset) -> None:
        pass

    def create(self, player_ids: tuple[str, ...], rules: Ruleset) -> PreparedBoard:
        return PreparedBoard(starting_board(player_ids), interaction_at=TEST_INTERACTION_AT)
