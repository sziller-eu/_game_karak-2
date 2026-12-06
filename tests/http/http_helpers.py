"""Builders for HTTP tests: applications, clients with a chosen peer address, and request helpers."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fastapi.testclient import TestClient

from karak2.app import create_app
from karak2.core.deployment import load_deployment_config
from karak2.web.services import build_services

TOKEN = "X-Karak2-Participant-Token"
REVISION = "X-Karak2-Expected-Revision"


class PeerAddress:
    """ASGI wrapper that sets the TCP peer address, on every Starlette version."""

    def __init__(self, app, address: str | None, port: int = 50000) -> None:
        self.app = app
        self.client = (address, port) if address is not None else None

    def __getattr__(self, name):  # let TestClient reach openapi(), state, ...
        return getattr(self.app, name)

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            scope = {**scope, "client": self.client}
        await self.app(scope, receive, send)


def config(**overrides: str):
    """Build a configuration; short names (``app_auth="required"``) stand for ``KARAK2_*`` settings."""

    named = {k if k.startswith("KARAK2_") else f"KARAK2_{k.upper()}": v for k, v in overrides.items()}
    return load_deployment_config(environ={}, overrides={"KARAK2_APP_AUTH": "disabled", **named})


def make_app(cfg=None, *, authenticator=None, registry=None, creation_policy=None, providers=None, **overrides: str):
    cfg = cfg if cfg is not None else config(**overrides)
    services = build_services(
        cfg, registry=registry, authenticator=authenticator, creation_policy=creation_policy, providers=providers
    )
    return create_app(cfg, services=services)


def client_for(app, address: str | None = "127.0.0.1", **kwargs: Any) -> TestClient:
    return TestClient(PeerAddress(app, address), **kwargs)


def local_client(**overrides: str) -> TestClient:
    return client_for(make_app(**overrides))


def auth(token: str, revision: int | None = None) -> dict[str, str]:
    headers = {TOKEN: token}
    if revision is not None:
        headers[REVISION] = str(revision)
    return headers


def create_game(client: TestClient, mode: str = "multiplayer", name: str = "Hana", **extra: Any) -> dict[str, Any]:
    response = client.post("/api/games", json={"participation_mode": mode, "display_name": name, **extra})
    assert response.status_code == 201, response.text
    return response.json()


def join_game(client: TestClient, code: str, name: str = "Ben") -> dict[str, Any]:
    response = client.post("/api/games/join", json={"room_code": code, "display_name": name})
    assert response.status_code == 201, response.text
    return response.json()


def state(client: TestClient, game: Mapping[str, Any], **params: Any):
    return client.get(f"/api/games/{game['game_id']}/state", headers=auth(game["participant_token"]), params=params)


def error_of(response) -> dict[str, Any]:
    body = response.json()
    assert set(body) == {"error"}, body
    return body["error"]
