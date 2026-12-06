"""Game-engine contract. Defines the boundary only; contains no game rules."""

from karak2.engine.contract import (
    AllowedActors,
    Blocker,
    CommandRejected,
    CommandSpec,
    GameEngine,
    SeatSpec,
    ViewerContext,
)

__all__ = [
    "AllowedActors",
    "Blocker",
    "CommandRejected",
    "CommandSpec",
    "GameEngine",
    "SeatSpec",
    "ViewerContext",
]
