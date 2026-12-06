"""Request and response bodies. Requests reject unknown fields; nothing is echoed back on error."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CreateGameRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    participation_mode: Literal["hotseat", "multiplayer"]
    display_name: str
    room_name: str | None = None


class JoinGameRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    room_code: str
    display_name: str


class ParticipantBody(BaseModel):
    participant_id: str
    display_name: str
    is_host: bool


class AdmissionResponse(BaseModel):
    """Create and join. ``participant_token`` is shown exactly once and is never repeated."""

    game_id: str
    participant_token: str = Field(repr=False)
    participant: ParticipantBody
    participation_mode: Literal["hotseat", "multiplayer"]
    room_code: str | None
    room_name: str | None
    lifecycle: Literal["lobby"]
    revision: int


class RoomBody(BaseModel):
    room_code: str
    room_name: str
    host_display_name: str
    participant_count: int
    capacity: int


class JoinableRoomsResponse(BaseModel):
    rooms: list[RoomBody]


class LeaveResponse(BaseModel):
    revision: int
    released_player_ids: list[str]


class CloseResponse(BaseModel):
    revision: int
    lifecycle: Literal["closed"]
