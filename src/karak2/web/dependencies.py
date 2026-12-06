"""Request dependencies. Three independent checks, in this order:

1. application authentication  (who may use the application at all)
2. participant authentication  (membership of one game; header ``X-Karak2-Participant-Token``)
3. authority                   (decided inside the runtime from seat ownership and host status)

Revision preconditions travel in ``X-Karak2-Expected-Revision``.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from fastapi import Depends, Header, Request

from karak2.auth import (
    AuthenticationRejected,
    AuthenticationRequired,
    AuthenticationUnavailable,
    Principal,
)
from karak2.policy import ClientContext
from karak2.runtime import GameRuntime, InvalidCredential, NotFound, RuntimeAccess, ValidationFailed
from karak2.web.errors import ApiError
from karak2.web.services import Services

PARTICIPANT_TOKEN_HEADER = "X-Karak2-Participant-Token"
EXPECTED_REVISION_HEADER = "X-Karak2-Expected-Revision"

_REVISION_RE = re.compile(r"[0-9]{1,18}")
_log = logging.getLogger("karak2.web")


def get_services(request: Request) -> Services:
    return request.app.state.services


def application_access(request: Request) -> Principal:
    """Application authentication. Anything but a clean answer from the provider is a refusal."""

    authenticator = get_services(request).authenticator
    try:
        principal = authenticator.authenticate(request.headers)
    except (AuthenticationRequired, AuthenticationRejected):
        raise
    except Exception as exc:  # noqa: BLE001 - a failing provider must never mean "allowed"
        _log.error("Application authentication provider failed (%s).", type(exc).__name__)
        raise AuthenticationUnavailable() from None
    if not isinstance(principal, Principal):
        _log.error("Application authentication provider returned an invalid result.")
        raise AuthenticationUnavailable()
    request.state.principal = principal
    return principal


def creation_allowed(request: Request, principal: Principal) -> bool:
    """Whether the creation policy permits this client. The one place the policy is consulted."""

    client = ClientContext(address=request.client.host if request.client else None, headers=request.headers)
    return bool(get_services(request).creation_policy.permits(client, principal))


def creation_permitted(request: Request, principal: Principal = Depends(application_access)) -> Principal:
    """Game-creation policy. Runs before the request body is validated."""

    if not creation_allowed(request, principal):
        raise ApiError(403, "creation_not_permitted", "You may not create games on this server.")
    return principal


@dataclass(frozen=True)
class GameContext:
    game_id: str
    runtime: GameRuntime
    access: RuntimeAccess


def game_context(
    game_id: str,
    request: Request,
    principal: Principal = Depends(application_access),
    participant_token: str | None = Header(default=None, alias=PARTICIPANT_TOKEN_HEADER),
) -> GameContext:
    """Participant authentication. An unknown game and a wrong token are indistinguishable (403)."""

    try:
        runtime, access = get_services(request).registry.resolve(game_id, participant_token)
    except NotFound:
        raise InvalidCredential("The participant credential is not valid for this game.") from None
    request.state.expose_details = True  # the caller is now a verified member of this game
    return GameContext(game_id=game_id, runtime=runtime, access=access)


def expected_revision(
    value: str | None = Header(default=None, alias=EXPECTED_REVISION_HEADER),
) -> int | None:
    """Parse the revision precondition. Absence is reported by the runtime (428)."""

    if value is None:
        return None
    cleaned = value.strip()
    if not _REVISION_RE.fullmatch(cleaned):
        raise ValidationFailed("The expected revision must be a non-negative integer.", code="invalid_revision")
    return int(cleaned)
