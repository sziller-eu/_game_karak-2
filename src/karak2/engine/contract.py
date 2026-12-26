"""The only interface between session management and a gameplay engine.

Rules of the boundary:

* The engine sees player identifiers (``p<n>``) and nothing else about people.
  It never sees participants, credentials, tokens, revisions or HTTP.
* The runtime never reads engine internals. It asks :meth:`GameEngine.interaction`
  which player holds control, calls :meth:`GameEngine.apply`, then asks
  :meth:`GameEngine.is_finished`.
* Gameplay *authority* and action *legality* are separate. The runtime accepts a
  player's command only from the participant who owns the control owner's seat.
  The engine alone decides whether that command and payload are legal now.
* Every method is called with the runtime lock held, so an engine needs no
  locking of its own and must never call back into the runtime.
* ``apply`` and ``setup`` must validate completely *before* changing state. A
  :class:`CommandRejected` leaves the engine unchanged. Any other exception is
  treated as an engine defect and faults the runtime.
* ``project`` and ``results`` must not mutate engine state.

This module imports nothing from the runtime (enforced by a test).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from karak2.engine.board import BoardSnapshot


class CommandRejected(Exception):
    """The command is well-formed but not allowed by the game rules.

    Raised by an engine, before any state change. Not a fault.
    """

    def __init__(self, message: str, *, code: str = "command_rejected") -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class SeatSpec:
    """A player seat as the engine sees it. No participant information."""

    player_id: str
    display_name: str


@dataclass(frozen=True)
class Blocker:
    """A reason why the game cannot start yet."""

    code: str
    message: str


@dataclass(frozen=True)
class Choice:
    """One enumerated answer to a pending decision: a command, its payload and a label.

    Public like the rest of the decision. Seeing a choice grants no authority to issue it.
    """

    command: str
    label: str
    payload: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PendingDecision:
    """The input the game is waiting for from the control owner. Public to all participants.

    ``commands`` names every command type that may answer the decision. It is what
    permits a command, independently of how the input is given. ``choices`` enumerate
    ready-made answers where that suits; a decision that takes structured or
    interactive input names its commands and may offer no choice at all.
    """

    kind: str
    prompt: str
    commands: frozenset[str]
    choices: tuple[Choice, ...] = ()
    context: str = ""
    """Public explanation of why the decision is needed."""

    def __post_init__(self) -> None:
        unpermitted = sorted({c.command for c in self.choices} - self.commands)
        if unpermitted:
            raise ValueError(f"Choices name commands the decision does not permit: {unpermitted}")


@dataclass(frozen=True)
class Interaction:
    """Whose turn it is, who holds control, and what that player must decide.

    ``turn_owner`` and ``control_owner`` are separate properties: a ruleset may give
    control to another player during a turn.
    """

    turn_owner: str
    control_owner: str
    turn_number: int
    round_number: int
    decision: PendingDecision


@dataclass(frozen=True)
class CommandSpec:
    """Declaration of one gameplay command.

    ``validate`` receives the raw payload and returns a normalised copy. It
    raises :class:`ValueError` for malformed input and must not mutate anything.
    """

    name: str
    description: str
    validate: Callable[[Mapping[str, Any]], dict[str, Any]]


@dataclass(frozen=True)
class ViewerContext:
    """Who is looking, for engines with hidden information."""

    owned_player_ids: frozenset[str]
    is_host: bool


@runtime_checkable
class GameEngine(Protocol):
    engine_id: str

    def seat_limits(self) -> tuple[int, int]:
        """Return ``(minimum, maximum)`` number of seats."""

    def start_blockers(self, seats: Sequence[SeatSpec]) -> list[Blocker]:
        """Engine-specific reasons the game cannot start with these seats."""

    def setup(self, seats: Sequence[SeatSpec]) -> None:
        """Initialise a new game. Called once, atomically (see module docs)."""

    def commands(self) -> Mapping[str, CommandSpec]:
        """All commands this engine accepts, by name."""

    def interaction(self) -> Interaction | None:
        """The current turn, control and pending decision. Read-only.

        Must not be ``None`` while a game is set up and not finished.
        """

    def board(self) -> BoardSnapshot | None:
        """The current board, the same for every participant, or ``None``. Read-only."""

    def apply(self, command: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Execute a validated, authorised command and return a result payload.

        Raises :class:`CommandRejected`, leaving the game unchanged, if the command or
        payload is not legal in the current state.
        """

    def is_finished(self) -> bool:
        """Whether the game has ended."""

    def project(self, viewer: ViewerContext) -> dict[str, Any]:
        """Read-only view of the game for one viewer."""

    def results(self) -> dict[str, Any]:
        """Read-only final results. Meaningful once :meth:`is_finished` is true."""
