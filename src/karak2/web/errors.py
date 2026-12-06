"""One machine-readable error envelope for every error response.

::

    {"error": {"code": "revision_conflict", "message": "…", "details": {…}}}

``details`` is omitted when empty. Rules:

* Codes are stable; messages are fixed text and never repeat submitted values.
* ``details`` from the runtime are emitted only after the participant credential
  has been verified (``request.state.expose_details``), so a failed login or an
  unauthenticated join cannot learn anything about a game.
* Internal exception text, credentials and tracebacks never reach a response.
* The same envelope covers the framework's own errors (validation, unknown
  route, wrong method) and unexpected failures.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from karak2.auth import AuthenticationRejected, AuthenticationRequired, AuthenticationUnavailable
from karak2.runtime import (
    AuthorizationDenied,
    Conflict,
    InvalidCredential,
    Karak2Error,
    MissingCredential,
    NotFound,
    RevisionConflict,
    RevisionRequired,
    ValidationFailed,
)

_log = logging.getLogger("karak2.web")

#: Runtime error class -> HTTP status. First match wins; ``Conflict`` covers every lifecycle conflict.
STATUS_BY_ERROR: tuple[tuple[type[Karak2Error], int], ...] = (
    (ValidationFailed, 400),
    (MissingCredential, 401),
    (InvalidCredential, 403),
    (AuthorizationDenied, 403),
    (RevisionRequired, 428),
    (RevisionConflict, 409),
    (NotFound, 404),
    (Conflict, 409),
)

_HTTP_ERRORS = {
    404: ("not_found", "The requested resource does not exist."),
    405: ("method_not_allowed", "This method is not allowed for this resource."),
}


class ApiError(Exception):
    """An error raised by the HTTP layer itself, with an explicit status."""

    def __init__(self, status_code: int, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(code)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


def error_body(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"code": code, "message": message}
    if details:
        body["details"] = details
    return {"error": body}


def _respond(status: int, code: str, message: str, details: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> JSONResponse:
    response = JSONResponse(error_body(code, message, details), status_code=status, headers=headers)
    response.headers["Cache-Control"] = "no-store"
    return response


def status_for(exc: Karak2Error) -> int:
    for error_type, status in STATUS_BY_ERROR:
        if isinstance(exc, error_type):
            return status
    return 500


# -- handlers ---------------------------------------------------------------------


def _api_error(request: Request, exc: ApiError) -> JSONResponse:
    return _respond(exc.status_code, exc.code, exc.message, exc.details)


def _runtime_error(request: Request, exc: Karak2Error) -> JSONResponse:
    status = status_for(exc)
    if status == 500:
        return _internal(request, exc)
    details = exc.details if getattr(request.state, "expose_details", False) else None
    return _respond(status, exc.code, exc.message, details)


def _authentication_required(request: Request, exc: AuthenticationRequired) -> JSONResponse:
    return _respond(401, "application_authentication_required", "Application authentication is required.")


def _authentication_rejected(request: Request, exc: AuthenticationRejected) -> JSONResponse:
    return _respond(403, "application_access_denied", "Application access was denied.")


def _authentication_unavailable(request: Request, exc: AuthenticationUnavailable) -> JSONResponse:
    return _respond(503, "authentication_unavailable", "Application authentication is unavailable.")


def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Name the offending fields and the kind of problem. Never echo submitted values or key names."""

    fields: list[dict[str, str]] = []
    for error in exc.errors():
        kind = str(error.get("type", "invalid"))
        if kind == "extra_forbidden":
            fields.append({"location": "body", "problem": "unknown_field"})
            continue
        location = ".".join(str(part) for part in error.get("loc", ()) if isinstance(part, str))
        fields.append({"location": location or "request", "problem": kind})
    return _respond(400, "validation_failed", "The request is invalid.", {"fields": fields})


def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code, message = _HTTP_ERRORS.get(exc.status_code, ("http_error", "The request could not be processed."))
    headers = {k: v for k, v in (exc.headers or {}).items() if k.lower() == "allow"}
    return _respond(exc.status_code, code, message, headers=headers or None)


def _internal(request: Request, exc: Exception) -> JSONResponse:
    _log.error("Unhandled %s on %s %s", type(exc).__name__, request.method, request.url.path, exc_info=exc)
    return _respond(500, "internal_error", "An internal error occurred.")


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)  # type: ignore[arg-type]
    app.add_exception_handler(Karak2Error, _runtime_error)  # type: ignore[arg-type]
    app.add_exception_handler(AuthenticationRequired, _authentication_required)  # type: ignore[arg-type]
    app.add_exception_handler(AuthenticationRejected, _authentication_rejected)  # type: ignore[arg-type]
    app.add_exception_handler(AuthenticationUnavailable, _authentication_unavailable)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, _validation)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, _http)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, _internal)


class NoStoreMiddleware:
    """Mark every HTTP response ``Cache-Control: no-store`` unless a route chose otherwise.

    Responses carry participant tokens and live state; neither may be cached.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_header(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message).setdefault("cache-control", "no-store")
            await send(message)

        await self.app(scope, receive, send_with_header)
