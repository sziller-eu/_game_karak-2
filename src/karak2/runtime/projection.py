"""State projection: one envelope shape for every lifecycle.

Pure function of explicit inputs; it reads nothing from the runtime itself and
never includes credentials, digests or engine internals. Keys are always
present; a section that does not apply to the lifecycle is ``None``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict
from typing import Any

from karak2.engine import Blocker, BoardSnapshot, Interaction, ViewerContext
from karak2.runtime.commands import holds_control
from karak2.runtime.lifecycle import Lifecycle
from karak2.runtime.participants import Participant
from karak2.runtime.seats import Seat


def build_projection(
    *,
    game_id: str,
    revision: int,
    lifecycle: Lifecycle,
    participation_mode: str,
    engine_id: str,
    room: Mapping[str, Any] | None,
    viewer: Participant,
    participants: Sequence[Participant],
    seats: Sequence[Seat],
    owner_of: Callable[[str], str | None],
    seat_limits: tuple[int, int],
    blockers: Sequence[Blocker],
    available_commands: Sequence[str],
    fault: Mapping[str, Any] | None,
    outcome: Mapping[str, Any] | None,
    project_game: Callable[[ViewerContext], dict[str, Any]],
    interaction: Interaction | None,
    board: BoardSnapshot | None,
) -> dict[str, Any]:
    owned_by: dict[str, list[str]] = {p.participant_id: [] for p in participants}
    for seat in seats:
        owner = owner_of(seat.player_id)
        if owner in owned_by:
            owned_by[owner].append(seat.player_id)

    def describe(participant: Participant) -> dict[str, Any]:
        return {
            "participant_id": participant.participant_id,
            "display_name": participant.display_name,
            "is_host": participant.is_host,
            "owned_player_ids": list(owned_by[participant.participant_id]),
        }

    host = viewer.is_host
    in_lobby = lifecycle is Lifecycle.LOBBY
    owned = frozenset(owned_by[viewer.participant_id])

    permissions = {
        "can_add_seat": host and in_lobby and len(seats) < seat_limits[1],
        "can_remove_seat": host and in_lobby,
        "can_assign_seat": host and in_lobby,
        "can_unassign_seat": host and in_lobby,
        "can_start": host and in_lobby and not blockers,
        "can_leave": (not host) and in_lobby,
        "can_abort": host and lifecycle is Lifecycle.IN_GAME,
        "can_close": host and lifecycle in (Lifecycle.LOBBY, Lifecycle.RESULTS, Lifecycle.FAULTED),
        "can_issue_commands": interaction is not None and holds_control(interaction.control_owner, owned),
    }

    return {
        "game_id": game_id,
        "revision": revision,
        "lifecycle": lifecycle.value,
        "participation_mode": participation_mode,
        "engine_id": engine_id,
        "room": dict(room) if room is not None else None,
        "self": describe(viewer),
        "participants": [describe(p) for p in participants],
        "seats": [
            {
                "player_id": seat.player_id,
                "display_name": seat.display_name,
                "owner_participant_id": owner_of(seat.player_id),
            }
            for seat in seats
        ],
        "seat_limits": {"minimum": seat_limits[0], "maximum": seat_limits[1]},
        "permissions": permissions,
        "available_commands": list(available_commands),
        # The same for every participant: it describes the game, not the viewer.
        "interaction": _describe_interaction(interaction),
        "board": board.describe() if board is not None else None,
        "start_readiness": (
            {"ready": not blockers, "blockers": [asdict(b) for b in blockers]} if in_lobby else None
        ),
        "fault": dict(fault) if fault is not None else None,
        "game": project_game(ViewerContext(owned_player_ids=owned, is_host=host))
        if lifecycle is Lifecycle.IN_GAME
        else None,
        "results": dict(outcome) if lifecycle is Lifecycle.RESULTS and outcome is not None else None,
    }


def _describe_interaction(interaction: Interaction | None) -> dict[str, Any] | None:
    if interaction is None:
        return None
    return {
        "turn_owner": interaction.turn_owner,
        "control_owner": interaction.control_owner,
        "turn_number": interaction.turn_number,
        "round_number": interaction.round_number,
        "decision": {
            "kind": interaction.decision.kind,
            "prompt": interaction.decision.prompt,
            "context": interaction.decision.context,
            "commands": sorted(interaction.decision.commands),
            "choices": [
                {"command": choice.command, "label": choice.label, "payload": dict(choice.payload)}
                for choice in interaction.decision.choices
            ],
        },
    }
