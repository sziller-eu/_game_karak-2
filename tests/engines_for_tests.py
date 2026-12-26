"""Test-only engines shared by the runtime and HTTP tests. Never registered in the application."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from karak2.engine import Choice, CommandSpec, Interaction, PendingDecision
from karak2.engines.placeholder import PlaceholderEngine


class FinishableEngine(PlaceholderEngine):
    """The placeholder plus a ``finish_game`` decision, to reach RESULTS in lifecycle tests."""

    def __init__(self) -> None:
        super().__init__()
        self._commands["finish_game"] = CommandSpec("finish_game", "Test only: finish the game.", self._commands["pass_turn"].validate)

    def interaction(self) -> Interaction | None:
        current = super().interaction()
        if current is None:
            return None
        choices = (*current.decision.choices, Choice("finish_game", "Finish (test only)"))
        base = current.decision
        decision = PendingDecision(base.kind, base.prompt, base.commands | {"finish_game"}, choices, base.context)
        return Interaction(current.turn_owner, current.control_owner, current.turn_number, current.round_number, decision)

    def apply(self, command: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        if command == "finish_game" and self._started and not self._finished:
            self._finished = True
            return {"finished": True}
        return super().apply(command, payload)
