"""Runtime error taxonomy.

Errors carry a stable machine-readable ``code`` and a human message. They carry
no HTTP status: the mapping to responses belongs to the HTTP layer (Stage 01B-2).
A raised :class:`Karak2Error` means the operation was rejected *before* any
state change, so it never increments the revision and never faults the runtime.
"""

from __future__ import annotations

from typing import Any


class Karak2Error(Exception):
    """Base class for every rejection produced by the runtime."""

    default_code = "error"

    def __init__(self, message: str, *, code: str | None = None, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code or self.default_code
        self.details: dict[str, Any] = dict(details or {})


class ValidationFailed(Karak2Error):
    """Malformed input."""

    default_code = "validation_failed"


class NotFound(Karak2Error):
    """A game, participant or seat does not exist."""

    default_code = "not_found"


class MissingCredential(Karak2Error):
    """No participant credential was presented."""

    default_code = "missing_credential"


class InvalidCredential(Karak2Error):
    """The presented credential does not identify a member of this game."""

    default_code = "invalid_credential"


class AuthorizationDenied(Karak2Error):
    """The participant is known but may not perform this operation."""

    default_code = "authorization_denied"


class RevisionRequired(Karak2Error):
    """A mutation was attempted without stating the revision it is based on."""

    default_code = "revision_required"


class RevisionConflict(Karak2Error):
    """The stated revision is stale. ``details['current_revision']`` is current."""

    default_code = "revision_conflict"

    def __init__(self, expected: int, current: int) -> None:
        super().__init__(
            f"Stale revision: expected {expected}, current is {current}.",
            details={"expected_revision": expected, "current_revision": current},
        )
        self.expected = expected
        self.current = current


class Conflict(Karak2Error):
    """The operation conflicts with the current state."""

    default_code = "conflict"


class LifecycleConflict(Conflict):
    """The operation is not allowed in the current lifecycle state."""

    default_code = "lifecycle_conflict"


class RuntimeClosed(LifecycleConflict):
    """The runtime has been closed."""

    default_code = "runtime_closed"


class RuntimeFaulted(LifecycleConflict):
    """The runtime hit an internal fault and accepts no further mutation but close."""

    default_code = "runtime_faulted"


class ReentrantMutation(RuntimeError):
    """A runtime mutation was started from inside another mutation of the same runtime.

    A programming error (typically an engine calling back into the runtime), not
    a rejection: it is raised instead of deadlocking.
    """
