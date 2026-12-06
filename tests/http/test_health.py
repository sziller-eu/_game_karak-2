"""Application factory and health endpoint."""

from __future__ import annotations

import importlib

from fastapi.testclient import TestClient

from karak2.app import create_app
from karak2.core.deployment import load_deployment_config


def make_client(**overrides: str) -> TestClient:
    config = load_deployment_config(environ={}, overrides={"KARAK2_APP_AUTH": "disabled", **overrides})
    return TestClient(create_app(config))


def test_health_needs_no_credentials_and_exposes_nothing_sensitive():
    response = make_client().get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "component": "karak2", "state_model": "process_local"}


def test_only_documented_routes_exist():
    client = make_client()

    assert sorted(client.app.openapi()["paths"]) == [
        "/api/games",
        "/api/games/capabilities",
        "/api/games/join",
        "/api/games/joinable",
        "/api/games/{game_id}/abort",
        "/api/games/{game_id}/close",
        "/api/games/{game_id}/commands",
        "/api/games/{game_id}/leave",
        "/api/games/{game_id}/seats",
        "/api/games/{game_id}/seats/{player_id}",
        "/api/games/{game_id}/seats/{player_id}/owner",
        "/api/games/{game_id}/start",
        "/api/games/{game_id}/state",
        "/api/health",
    ]


def test_interactive_docs_pages_are_disabled_to_avoid_cdn_assets():
    client = make_client()

    assert client.get("/api/docs").status_code == 404
    assert client.get("/api/redoc").status_code == 404
    assert client.get("/api/openapi.json").status_code == 200


def test_importing_the_module_creates_no_application():
    module = importlib.import_module("karak2.app")

    assert not hasattr(module, "app")


def test_each_application_instance_is_independent():
    base = {"KARAK2_APP_AUTH": "disabled"}
    first = create_app(load_deployment_config(environ={}, overrides={**base, "KARAK2_INSTANCE_NAME": "one"}))
    second = create_app(load_deployment_config(environ={}, overrides={**base, "KARAK2_INSTANCE_NAME": "two"}))

    assert first is not second
    assert first.state.config.instance_name == "one"
    assert second.state.config.instance_name == "two"


def test_factory_reads_the_process_environment_when_no_config_is_given(monkeypatch):
    monkeypatch.setenv("KARAK2_INSTANCE_NAME", "from-environment")
    monkeypatch.setenv("KARAK2_APP_AUTH", "disabled")

    assert create_app().state.config.instance_name == "from-environment"
