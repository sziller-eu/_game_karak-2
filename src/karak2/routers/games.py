"""Session endpoints: create, discover, join, read state, leave, close.

Authentication requirements, in order of evaluation:

====================  ===============  ==================  ===================
endpoint              application      participant token   expected revision
====================  ===============  ==================  ===================
POST /api/games       yes + policy     no                  no
GET  …/joinable       yes              no                  no
POST …/join           yes              no                  no
GET  …/{id}/state     yes              **yes**             no
POST …/{id}/leave     yes              **yes**             **yes**
POST …/{id}/close     yes              **yes**             **yes**
====================  ===============  ==================  ===================

Lobby and gameplay operations (Stage 01B-3) all need application authentication, a
participant token and ``X-Karak2-Expected-Revision``; authority is decided by the runtime:

====================================  =====================================================
POST   …/{id}/seats                   host, lobby: add a seat (optional name)
DELETE …/{id}/seats/{player_id}       host, lobby: remove a seat
PUT    …/{id}/seats/{player_id}/owner host, lobby: assign; ``reassign`` must be explicit
DELETE …/{id}/seats/{player_id}/owner host, lobby: unassign
POST   …/{id}/start                   host, lobby: start when the state says it is ready
POST   …/{id}/abort                   host, running game: end it without results
POST   …/{id}/commands                issue one gameplay command; the engine says who may
====================================  =====================================================

``GET …/capabilities`` tells a client whether the server lets it create games.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Depends, Path, Query, Request, Response

from karak2.auth import Principal
from karak2.runtime import CREATION_REVISION, ParticipationMode
from karak2.web.dependencies import (
    GameContext,
    application_access,
    creation_allowed,
    creation_permitted,
    expected_revision,
    game_context,
    get_services,
)
from karak2.web.schemas import (
    AddSeatRequest,
    AdmissionResponse,
    AssignSeatRequest,
    CapabilitiesResponse,
    CloseResponse,
    CommandRequest,
    CommandResponse,
    CreateGameRequest,
    JoinableRoomsResponse,
    JoinGameRequest,
    LeaveResponse,
    LifecycleResponse,
    SeatOwnerResponse,
    SeatResponse,
)

#: Seat identifiers are issued by the runtime; this only bounds what a path may contain.
SeatId = Path(pattern=r"^[A-Za-z0-9_]{1,32}$")


def _participant(admission) -> dict[str, Any]:
    participant = admission.participant
    return {
        "participant_id": participant.participant_id,
        "display_name": participant.display_name,
        "is_host": participant.is_host,
    }


def build_games_router() -> APIRouter:
    router = APIRouter(prefix="/api/games", tags=["Karak2 - games"])

    @router.post(
        "",
        status_code=201,
        response_model=AdmissionResponse,
        summary="Create a game",
        description="Creates a game and its host membership. The participant token is shown exactly once.",
    )
    def create_game(
        body: CreateGameRequest,
        request: Request,
        principal: Principal = Depends(creation_permitted),
    ) -> dict[str, Any]:
        services = get_services(request)
        runtime, admission = services.registry.create_game(
            participation_mode=ParticipationMode(body.participation_mode),
            host_display_name=body.display_name,
            engine=services.engine_factory(),
            room_name=body.room_name,
        )
        return {
            "game_id": runtime.game_id,
            "participant_token": admission.token,
            "participant": _participant(admission),
            "participation_mode": runtime.participation_mode.value,
            "room_code": runtime.room_code,
            "room_name": runtime.room_name,
            "lifecycle": "lobby",
            "revision": CREATION_REVISION,
        }

    @router.get(
        "/capabilities",
        response_model=CapabilitiesResponse,
        summary="What this client may do",
        description="Server-decided capabilities, so a client never assumes a policy.",
    )
    def capabilities(request: Request, principal: Principal = Depends(application_access)) -> dict[str, Any]:
        return {"can_create_games": creation_allowed(request, principal)}

    @router.get(
        "/joinable",
        response_model=JoinableRoomsResponse,
        summary="List joinable rooms",
        description="Multiplayer lobbies that are open and not full. Exposes no game id, token, revision or state.",
    )
    def joinable(request: Request, principal: Principal = Depends(application_access)) -> dict[str, Any]:
        rooms = get_services(request).registry.joinable_rooms()
        return {"rooms": [asdict(room) for room in rooms]}

    @router.post(
        "/join",
        status_code=201,
        response_model=AdmissionResponse,
        summary="Join a game by room code",
        description="Creates a new participant membership and credential. The revision reported is the one this join produced.",
    )
    def join_game(
        body: JoinGameRequest,
        request: Request,
        principal: Principal = Depends(application_access),
    ) -> dict[str, Any]:
        runtime, mutation = get_services(request).registry.join_room(body.room_code, body.display_name)
        admission = mutation.value
        return {
            "game_id": runtime.game_id,
            "participant_token": admission.token,
            "participant": _participant(admission),
            "participation_mode": runtime.participation_mode.value,
            "room_code": runtime.room_code,
            "room_name": runtime.room_name,
            "lifecycle": "lobby",
            "revision": mutation.revision,
        }

    @router.get(
        "/{game_id}/state",
        response_model=None,
        summary="Read the game state",
        description="The canonical, per-participant state projection. 204 when `since_revision` equals the current revision.",
    )
    def read_state(
        context: GameContext = Depends(game_context),
        since_revision: int | None = Query(default=None, ge=0),
    ):
        state = context.runtime.project(context.access, since_revision)
        if state is None:
            return Response(status_code=204)
        return state

    @router.post(
        "/{game_id}/leave",
        response_model=LeaveResponse,
        summary="Leave the lobby",
        description="A non-host participant explicitly leaves. Their seats are released and their credential revoked.",
    )
    def leave_game(
        context: GameContext = Depends(game_context),
        revision: int | None = Depends(expected_revision),
    ) -> dict[str, Any]:
        mutation = context.runtime.leave(context.access, revision)
        return {"revision": mutation.revision, "released_player_ids": mutation.value}

    @router.post(
        "/{game_id}/close",
        response_model=CloseResponse,
        summary="Close the game",
        description="Host only. Revokes every credential, releases the room code and removes the game.",
    )
    def close_game(
        request: Request,
        context: GameContext = Depends(game_context),
        revision: int | None = Depends(expected_revision),
    ) -> dict[str, Any]:
        mutation = get_services(request).registry.close_game(context.game_id, context.access, revision)
        return {"revision": mutation.revision, "lifecycle": "closed"}

    # -- lobby: seats -------------------------------------------------------------------

    @router.post(
        "/{game_id}/seats",
        status_code=201,
        response_model=SeatResponse,
        summary="Add a player seat",
        description="Host only, lobby only. Hotseat seats belong to the host automatically.",
    )
    def add_seat(
        body: AddSeatRequest | None = None,
        context: GameContext = Depends(game_context),
        revision: int | None = Depends(expected_revision),
    ) -> dict[str, Any]:
        name = body.display_name if body is not None else None
        mutation = context.runtime.add_seat(context.access, revision, name)
        return {"revision": mutation.revision, "seat": _seat(mutation.value)}

    @router.delete(
        "/{game_id}/seats/{player_id}",
        response_model=SeatResponse,
        summary="Remove a player seat",
        description="Host only, lobby only. The identifier is never reused.",
    )
    def remove_seat(
        player_id: str = SeatId,
        context: GameContext = Depends(game_context),
        revision: int | None = Depends(expected_revision),
    ) -> dict[str, Any]:
        mutation = context.runtime.remove_seat(context.access, revision, player_id)
        return {"revision": mutation.revision, "seat": _seat(mutation.value)}

    @router.put(
        "/{game_id}/seats/{player_id}/owner",
        response_model=SeatOwnerResponse,
        summary="Assign or reassign a seat",
        description="Host only, lobby only. Taking a seat from its owner needs `reassign: true`.",
    )
    def assign_seat(
        body: AssignSeatRequest,
        player_id: str = SeatId,
        context: GameContext = Depends(game_context),
        revision: int | None = Depends(expected_revision),
    ) -> dict[str, Any]:
        mutation = context.runtime.assign_seat(
            context.access, revision, player_id, body.participant_id, reassign=body.reassign
        )
        return {"revision": mutation.revision, "player_id": player_id, "previous_owner_participant_id": mutation.value}

    @router.delete(
        "/{game_id}/seats/{player_id}/owner",
        response_model=SeatOwnerResponse,
        summary="Unassign a seat",
        description="Host only, lobby only.",
    )
    def unassign_seat(
        player_id: str = SeatId,
        context: GameContext = Depends(game_context),
        revision: int | None = Depends(expected_revision),
    ) -> dict[str, Any]:
        mutation = context.runtime.unassign_seat(context.access, revision, player_id)
        return {"revision": mutation.revision, "player_id": player_id, "previous_owner_participant_id": mutation.value}

    # -- lifecycle ------------------------------------------------------------------------

    @router.post(
        "/{game_id}/start",
        response_model=LifecycleResponse,
        summary="Start the game",
        description="Host only. Refused with the readiness blockers' reasons until the state reports ready.",
    )
    def start_game(
        context: GameContext = Depends(game_context),
        revision: int | None = Depends(expected_revision),
    ) -> dict[str, Any]:
        mutation = context.runtime.start(context.access, revision)
        return {"revision": mutation.revision, "lifecycle": "in_game"}

    @router.post(
        "/{game_id}/abort",
        response_model=LifecycleResponse,
        summary="Abort the running game",
        description="Host only. The game moves to results with an `aborted` outcome and no engine results.",
    )
    def abort_game(
        context: GameContext = Depends(game_context),
        revision: int | None = Depends(expected_revision),
    ) -> dict[str, Any]:
        mutation = context.runtime.abort(context.access, revision)
        return {"revision": mutation.revision, "lifecycle": "results"}

    @router.post(
        "/{game_id}/commands",
        response_model=CommandResponse,
        summary="Issue a gameplay command",
        description=(
            "The engine declares the commands and who may issue them; the runtime enforces it. "
            "A game that finishes through a command moves to results in the same revision."
        ),
    )
    def issue_command(
        body: CommandRequest,
        context: GameContext = Depends(game_context),
        revision: int | None = Depends(expected_revision),
    ) -> dict[str, Any]:
        mutation = context.runtime.execute_command(context.access, revision, body.command, body.payload)
        outcome = mutation.value
        return {
            "revision": mutation.revision,
            "result": outcome.result,
            "finished": outcome.game_finished,
            "lifecycle": "results" if outcome.game_finished else "in_game",
        }

    return router


def _seat(seat) -> dict[str, str]:
    return {"player_id": seat.player_id, "display_name": seat.display_name}
