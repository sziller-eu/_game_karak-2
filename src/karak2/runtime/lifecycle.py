"""Authoritative runtime lifecycle. The only place transitions are defined.

``Bootstrap`` is an application-level view, not a lifecycle state: no runtime
exists before a game is created.
"""

from __future__ import annotations

from enum import Enum

from karak2.runtime.errors import LifecycleConflict


class Lifecycle(str, Enum):
    LOBBY = "lobby"
    IN_GAME = "in_game"
    RESULTS = "results"
    CLOSED = "closed"
    FAULTED = "faulted"


#: Complete transition table. ``CLOSED`` is terminal.
#:
#: LOBBY   -> IN_GAME  host starts a ready game
#: IN_GAME -> RESULTS  engine reports the game finished, or host aborts it
#: LOBBY / RESULTS / FAULTED -> CLOSED  host closes the runtime
#: any state but CLOSED -> FAULTED      unexpected internal exception
#:
#: There is deliberately no IN_GAME -> CLOSED: an active game is first aborted
#: (-> RESULTS with an "aborted" outcome) and then closed.
TRANSITIONS: dict[Lifecycle, frozenset[Lifecycle]] = {
    Lifecycle.LOBBY: frozenset({Lifecycle.IN_GAME, Lifecycle.CLOSED, Lifecycle.FAULTED}),
    Lifecycle.IN_GAME: frozenset({Lifecycle.RESULTS, Lifecycle.FAULTED}),
    Lifecycle.RESULTS: frozenset({Lifecycle.CLOSED, Lifecycle.FAULTED}),
    Lifecycle.FAULTED: frozenset({Lifecycle.CLOSED}),
    Lifecycle.CLOSED: frozenset(),
}


def can_transition(current: Lifecycle, target: Lifecycle) -> bool:
    return target in TRANSITIONS[current]


def require_transition(current: Lifecycle, target: Lifecycle) -> None:
    if not can_transition(current, target):
        raise LifecycleConflict(
            f"Transition {current.value} -> {target.value} is not allowed.",
            code="invalid_transition",
            details={"from": current.value, "to": target.value},
        )
