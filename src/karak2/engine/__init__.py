"""Game-engine contract. Defines the boundary only; contains no game rules."""

from karak2.engine.contract import (
    Blocker,
    CommandRejected,
    CommandSpec,
    GameEngine,
    Interaction,
    PendingDecision,
    SeatSpec,
    ViewerContext,
)

__all__ = [
    "Blocker",
    "CommandRejected",
    "CommandSpec",
    "GameEngine",
    "Interaction",
    "PendingDecision",
    "SeatSpec",
    "ViewerContext",
]
