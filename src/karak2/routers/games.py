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

Seat management, game start and gameplay commands arrive in later stages.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response

from karak2.auth import Principal
from karak2.runtime import CREATION_REVISION, ParticipationMode
from karak2.web.dependencies import (
    GameContext,
    application_access,
    creation_permitted,
    expected_revision,
    game_context,
    get_services,
)
from karak2.web.schemas import (
    AdmissionResponse,
    CloseResponse,
    CreateGameRequest,
    JoinableRoomsResponse,
    JoinGameRequest,
    LeaveResponse,
)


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

    return router
