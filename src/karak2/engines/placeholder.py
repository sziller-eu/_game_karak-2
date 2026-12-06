"""Placeholder engine: test scaffolding for the session infrastructure.

It exists to exercise the runtime (lifecycle, authority, revisions, results)
and contains NO Karak 2 game rules. Its two commands are scaffolding and must
never become part of a production ruleset:

``pass_turn``
    Passes the turn to the next seat. Allowed for the owner of the active seat.
``finish_game``
    Ends the game. Allowed for the host only.

A test fails if any other registered engine declares either command name.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from karak2.engine import (
    AllowedActors,
    Blocker,
    CommandRejected,
    CommandSpec,
    SeatSpec,
    ViewerContext,
)

SCAFFOLD_COMMANDS: frozenset[str] = frozenset({"pass_turn", "finish_game"})

MIN_SEATS = 2
MAX_SEATS = 8


def _no_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    if payload:
        raise ValueError("this command takes no payload.")
    return {}


class PlaceholderEngine:
    engine_id = "placeholder"

    def __init__(self) -> None:
        self._player_ids: list[str] = []
        self._active_index = 0
        self._turns_passed = 0
        self._started = False
        self._finished = False
        self._commands: dict[str, CommandSpec] = {
            "pass_turn": CommandSpec(
                "pass_turn", "Scaffold: pass the turn to the next seat.", _no_payload
            ),
            "finish_game": CommandSpec(
                "finish_game", "Scaffold: end the game (host only).", _no_payload
            ),
        }

    # -- setup -----------------------------------------------------------------

    def seat_limits(self) -> tuple[int, int]:
        return (MIN_SEATS, MAX_SEATS)

    def start_blockers(self, seats: Sequence[SeatSpec]) -> list[Blocker]:
        return []

    def setup(self, seats: Sequence[SeatSpec]) -> None:
        if self._started:
            raise CommandRejected("The game has already been set up.", code="already_started")
        if not seats:
            raise CommandRejected("At least one seat is required.", code="no_seats")
        self._player_ids = [seat.player_id for seat in seats]
        self._active_index = 0
        self._turns_passed = 0
        self._started = True

    # -- commands --------------------------------------------------------------

    def commands(self) -> Mapping[str, CommandSpec]:
        return self._commands

    def allowed_actors(self, command: str, payload: Mapping[str, Any]) -> AllowedActors:
        if not self._started or self._finished:
            return AllowedActors.nobody()
        if command == "pass_turn":
            return AllowedActors.owners_of(self._player_ids[self._active_index])
        if command == "finish_game":
            return AllowedActors.host()
        return AllowedActors.nobody()

    def apply(self, command: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        if not self._started or self._finished:
            raise CommandRejected("The game is not running.", code="not_running")
        if command == "pass_turn":
            previous = self._player_ids[self._active_index]
            self._active_index = (self._active_index + 1) % len(self._player_ids)
            self._turns_passed += 1
            return {"passed_by": previous, "active_player_id": self._player_ids[self._active_index]}
        if command == "finish_game":
            self._finished = True
            return {"finished": True}
        raise CommandRejected(f"Unknown command {command!r}.", code="unknown_command")

    # -- state -----------------------------------------------------------------

    def is_finished(self) -> bool:
        return self._finished

    def project(self, viewer: ViewerContext) -> dict[str, Any]:
        return {
            "engine": self.engine_id,
            "player_ids": list(self._player_ids),
            "active_player_id": self._player_ids[self._active_index] if self._started else None,
            "turns_passed": self._turns_passed,
            "finished": self._finished,
            "commands": sorted(self._commands),
        }

    def results(self) -> dict[str, Any]:
        return {"engine": self.engine_id, "turns_passed": self._turns_passed}
