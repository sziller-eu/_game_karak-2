"""Game-neutral runtime and session management. Pure Python: no HTTP, no engine rules."""

from karak2.runtime.errors import (
    AuthorizationDenied,
    Conflict,
    InvalidCredential,
    Karak2Error,
    LifecycleConflict,
    MissingCredential,
    NotFound,
    ReentrantMutation,
    RevisionConflict,
    RevisionRequired,
    RuntimeClosed,
    RuntimeFaulted,
    ValidationFailed,
)
from karak2.runtime.lifecycle import TRANSITIONS, Lifecycle
from karak2.runtime.registry import RoomListing, RuntimeRegistry
from karak2.runtime.rooms import normalize_room_code
from karak2.runtime.runtime import (
    CREATION_REVISION,
    Admission,
    CommandResult,
    GameOutcome,
    GameRuntime,
    Mutation,
    OutcomeReason,
    ParticipationMode,
    RoomStatus,
    RuntimeAccess,
)

__all__ = [
    "CREATION_REVISION",
    "Admission",
    "AuthorizationDenied",
    "CommandResult",
    "Conflict",
    "GameOutcome",
    "GameRuntime",
    "InvalidCredential",
    "Karak2Error",
    "Lifecycle",
    "LifecycleConflict",
    "MissingCredential",
    "Mutation",
    "NotFound",
    "OutcomeReason",
    "ParticipationMode",
    "ReentrantMutation",
    "RoomListing",
    "RoomStatus",
    "RevisionConflict",
    "RevisionRequired",
    "RuntimeAccess",
    "RuntimeClosed",
    "RuntimeFaulted",
    "RuntimeRegistry",
    "TRANSITIONS",
    "ValidationFailed",
    "normalize_room_code",
]
