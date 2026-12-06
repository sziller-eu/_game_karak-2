"""The only interface between session management and a gameplay engine.

Rules of the boundary:

* The engine sees player identifiers (``p<n>``) and nothing else about people.
  It never sees participants, credentials, tokens, revisions or HTTP.
* The runtime never reads engine internals. It asks who may issue a command,
  calls :meth:`GameEngine.apply`, then asks :meth:`GameEngine.is_finished`.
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
class AllowedActors:
    """Who may issue one specific command right now (union of the criteria).

    A participant is authorised when any one criterion holds:

    * ``seats``: the participant owns at least one of these players,
    * ``host_only``: the participant is the host,
    * ``anyone``: any participant of this game.

    All criteria empty means that nobody may issue the command.
    """

    seats: frozenset[str] = frozenset()
    host_only: bool = False
    anyone: bool = False

    @classmethod
    def owners_of(cls, *player_ids: str) -> AllowedActors:
        return cls(seats=frozenset(player_ids))

    @classmethod
    def host(cls) -> AllowedActors:
        return cls(host_only=True)

    @classmethod
    def any_participant(cls) -> AllowedActors:
        return cls(anyone=True)

    @classmethod
    def nobody(cls) -> AllowedActors:
        return cls()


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

    def allowed_actors(self, command: str, payload: Mapping[str, Any]) -> AllowedActors:
        """Who may issue ``command`` with this validated ``payload`` now."""

    def apply(self, command: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Execute a validated, authorised command and return a result payload."""

    def is_finished(self) -> bool:
        """Whether the game has ended."""

    def project(self, viewer: ViewerContext) -> dict[str, Any]:
        """Read-only view of the game for one viewer."""

    def results(self) -> dict[str, Any]:
        """Read-only final results. Meaningful once :meth:`is_finished` is true."""
