"""Shared builders and test engines for the runtime tests."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from engines_for_tests import FinishableEngine
from karak2.engine import Blocker, Choice, CommandRejected, CommandSpec, Interaction, PendingDecision, SeatSpec, ViewerContext
from karak2.runtime import Admission, GameRuntime, ParticipationMode, RuntimeAccess

MULTI = ParticipationMode.MULTIPLAYER
HOT = ParticipationMode.HOTSEAT


class HookedEngine(FinishableEngine):
    """Placeholder engine with injection points for failure and timing tests."""

    def __init__(self) -> None:
        super().__init__()
        self.on_apply: Callable[[str], None] | None = None
        self.on_setup: Callable[[], None] | None = None
        self.extra_blockers: list[Blocker] = []
        self.finish_after_passes: int | None = None

    def start_blockers(self, seats: Sequence[SeatSpec]) -> list[Blocker]:
        return list(self.extra_blockers)

    def setup(self, seats: Sequence[SeatSpec]) -> None:
        if self.on_setup:
            self.on_setup()
        super().setup(seats)

    def apply(self, command: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        if self.on_apply:
            self.on_apply(command)
        result = super().apply(command, payload)
        if self.finish_after_passes is not None and self._turns_passed >= self.finish_after_passes:
            self._finished = True
        return result


def _amount(payload: Mapping[str, Any]) -> dict[str, Any]:
    amount = payload.get("amount")
    if isinstance(amount, bool) or not isinstance(amount, int) or amount < 1:
        raise ValueError("amount must be a positive integer.")
    return {"amount": amount}


def _empty(payload: Mapping[str, Any]) -> dict[str, Any]:
    return {}


class CounterEngine:
    """A second, unrelated engine: proves the runtime does not depend on the placeholder.

    ``add`` (payload ``amount``) and ``reset`` are legal for the control owner, ``sealed`` is
    never legal. Control stays with the first seat. Finishes when the total reaches the target.
    """

    engine_id = "counter"

    def __init__(self, target: int = 10) -> None:
        self.target = target
        self.total = 0
        self.player_ids: list[str] = []
        self._commands = {
            "add": CommandSpec("add", "Add to the total.", _amount),
            "reset": CommandSpec("reset", "Reset the total.", _empty),
            "sealed": CommandSpec("sealed", "Nobody may issue this.", _empty),
        }

    def seat_limits(self) -> tuple[int, int]:
        return (1, 3)

    def start_blockers(self, seats: Sequence[SeatSpec]) -> list[Blocker]:
        return []

    def setup(self, seats: Sequence[SeatSpec]) -> None:
        self.player_ids = [s.player_id for s in seats]

    def commands(self) -> Mapping[str, CommandSpec]:
        return self._commands

    def board(self):
        return None

    def interaction(self) -> Interaction | None:
        if not self.player_ids or self.is_finished():
            return None
        first = self.player_ids[0]
        return Interaction(first, first, 1, 1, PendingDecision("act", "Act.", frozenset({"add", "reset"}), (Choice("reset", "Reset"),)))

    def apply(self, command: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        if command == "sealed":
            raise CommandRejected("That is never allowed.", code="sealed")
        if command == "add":
            self.total += payload["amount"]
        elif command == "reset":
            self.total = 0
        return {"total": self.total}

    def is_finished(self) -> bool:
        return self.total >= self.target

    def project(self, viewer: ViewerContext) -> dict[str, Any]:
        return {"total": self.total, "viewer_owns": sorted(viewer.owned_player_ids)}

    def results(self) -> dict[str, Any]:
        return {"total": self.total}


@dataclass
class Game:
    runtime: GameRuntime
    host: Admission
    guests: list[Admission] = field(default_factory=list)

    @property
    def rt(self) -> GameRuntime:
        return self.runtime

    @property
    def ha(self) -> RuntimeAccess:
        return self.host.access

    @property
    def rev(self) -> int:
        return self.runtime.revision

    @property
    def tokens(self) -> list[str]:
        return [self.host.token, *(g.token for g in self.guests)]


def new_game(mode=MULTI, host_name: str = "Hana", engine=None) -> Game:
    runtime, host = GameRuntime.create(
        participation_mode=mode, host_display_name=host_name, engine=engine or FinishableEngine()
    )
    return Game(runtime, host)


def ready_game(mode=MULTI, guests: Sequence[str] = ("Ben",), seats: int | None = None, engine=None) -> Game:
    """A lobby that is ready to start. Seat ``p<k>`` goes to participant ``k`` in order."""

    game = new_game(mode, engine=engine)
    if mode is MULTI:
        for name in guests:
            game.guests.append(game.rt.join(name).value)
    count = seats if seats is not None else max(2, 1 + len(game.guests))
    for _ in range(count):
        game.rt.add_seat(game.ha, game.rev)
    if mode is MULTI:
        owners = [game.host, *game.guests]
        for index, admission in enumerate(owners, start=1):
            game.rt.assign_seat(game.ha, game.rev, f"p{index}", admission.participant.participant_id)
        for index in range(len(owners) + 1, count + 1):  # surplus seats go to the host
            game.rt.assign_seat(game.ha, game.rev, f"p{index}", game.host.participant.participant_id)
    return game


def started_game(mode=MULTI, guests: Sequence[str] = ("Ben",), engine=None) -> Game:
    game = ready_game(mode, guests, engine=engine)
    game.rt.start(game.ha, game.rev)
    return game
