"""Game-engine contract. Defines the boundary only; contains no game rules."""

from karak2.engine.board import Board, BoardError, BoardSnapshot, TileDefinition, TileInstance
from karak2.engine.contract import (
    Blocker,
    Choice,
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
    "Board",
    "BoardError",
    "BoardSnapshot",
    "TileDefinition",
    "TileInstance",
    "Choice",
    "CommandRejected",
    "CommandSpec",
    "GameEngine",
    "Interaction",
    "PendingDecision",
    "SeatSpec",
    "ViewerContext",
]
