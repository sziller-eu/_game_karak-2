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
from karak2.runtime.registry import RuntimeRegistry
from karak2.runtime.runtime import (
    Admission,
    CommandResult,
    GameOutcome,
    GameRuntime,
    Mutation,
    OutcomeReason,
    ParticipationMode,
    RuntimeAccess,
)

__all__ = [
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
    "RevisionConflict",
    "RevisionRequired",
    "RuntimeAccess",
    "RuntimeClosed",
    "RuntimeFaulted",
    "RuntimeRegistry",
    "TRANSITIONS",
    "ValidationFailed",
]
