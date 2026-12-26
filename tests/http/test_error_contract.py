"""One machine-readable error envelope; the exact status mapping."""

from __future__ import annotations

import dataclasses

import pytest
from http_helpers import (
    TOKEN,
    auth,
    client_for,
    create_game,
    error_of,
    join_game,
    local_client,
    make_app,
    state,
)

from karak2.auth import AuthenticationRejected, AuthenticationRequired, Principal
from karak2.engines.placeholder import PlaceholderEngine
from karak2.policy import ClientContext


def assert_envelope(response, status, code):
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"}
    error = body["error"]
    assert set(error) <= {"code", "message", "details"}
    assert error["code"] == code and isinstance(error["message"], str) and error["message"]
    assert response.headers["content-type"].startswith("application/json")
    assert response.headers["cache-control"] == "no-store"
    return error


def test_validation_errors_use_the_envelope_and_name_fields_only():
    client = local_client()

    response = client.post("/api/games", json={"participation_mode": "solo"})
    error = assert_envelope(response, 400, "validation_failed")

    assert {"location": "body.participation_mode", "problem": "literal_error"} in error["details"]["fields"]
    assert {"location": "body.display_name", "problem": "missing"} in error["details"]["fields"]


@pytest.mark.parametrize(
    "payload",
    [
        {"participation_mode": "multiplayer", "display_name": 5},
        {"participation_mode": "multiplayer", "display_name": "Hana", "room_name": ["x"]},
        {"participation_mode": "multiplayer", "display_name": None},
        [],
        "text",
    ],
)
def test_wrongly_typed_bodies_are_validation_errors(payload):
    assert_envelope(local_client().post("/api/games", json=payload), 400, "validation_failed")


def test_a_body_that_is_not_json_is_a_validation_error():
    response = local_client().post("/api/games", content=b"{not json", headers={"content-type": "application/json"})

    assert_envelope(response, 400, "validation_failed")


@pytest.mark.parametrize("name", ["", "   ", "x" * 65, "bad\x00name"])
def test_domain_validation_failures_are_400_with_a_stable_code(name):
    response = local_client().post("/api/games", json={"participation_mode": "multiplayer", "display_name": name})

    assert assert_envelope(response, 400, "invalid_display_name")


def test_unknown_routes_and_wrong_methods_use_the_envelope():
    client = local_client()

    assert_envelope(client.get("/api/nothing"), 404, "not_found")
    assert_envelope(client.get("/index.html"), 404, "not_found")
    assert_envelope(client.get("/assets"), 404, "not_found")
    wrong = client.get("/api/games/join")
    assert_envelope(wrong, 405, "method_not_allowed")
    assert "POST" in wrong.headers["allow"]


def test_a_missing_participant_token_is_401_and_a_wrong_one_is_403():
    client = local_client()
    host = create_game(client)
    url = f"/api/games/{host['game_id']}/state"

    assert_envelope(client.get(url), 401, "missing_credential")
    assert_envelope(client.get(url, headers={TOKEN: ""}), 401, "missing_credential")
    assert_envelope(client.get(url, headers={TOKEN: "wrong"}), 403, "invalid_credential")


def test_authority_is_403_and_carries_the_specific_code():
    client = local_client()
    host = create_game(client)
    ben = join_game(client, host["room_code"], "Ben")

    response = client.post(f"/api/games/{host['game_id']}/close", headers=auth(ben["participant_token"], 1))

    assert_envelope(response, 403, "host_only")


def test_conflicts_are_409_with_stable_codes():
    client = local_client()
    host = create_game(client, name="Hana")

    duplicate = client.post("/api/games/join", json={"room_code": host["room_code"], "display_name": "hana"})
    stale = client.post(f"/api/games/{host['game_id']}/close", headers=auth(host["participant_token"], 9))

    assert_envelope(duplicate, 409, "duplicate_display_name")
    assert assert_envelope(stale, 409, "revision_conflict")["details"]["current_revision"] == 0


def test_a_full_game_is_a_409():
    client = local_client()
    host = create_game(client)
    for i in range(7):
        join_game(client, host["room_code"], f"Guest {i}")

    response = client.post("/api/games/join", json={"room_code": host["room_code"], "display_name": "One too many"})

    assert_envelope(response, 409, "game_full")


def test_the_revision_precondition_is_428_when_absent():
    client = local_client()
    host = create_game(client)

    response = client.post(f"/api/games/{host['game_id']}/close", headers=auth(host["participant_token"]))

    assert_envelope(response, 428, "revision_required")


def test_a_faulted_game_is_409_runtime_faulted_for_mutations_and_still_readable():
    app = make_app()
    client = client_for(app)
    host = create_game(client, "hotseat", "Hana")
    runtime = app.state.services.registry.get(host["game_id"])
    access = runtime.authenticate(host["participant_token"])
    runtime.add_seat(access, runtime.revision)
    runtime.add_seat(access, runtime.revision)
    runtime.start(access, runtime.revision)
    runtime._engine.apply = lambda command, payload: (_ for _ in ()).throw(RuntimeError("defect"))
    with pytest.raises(RuntimeError):
        runtime.execute_command(access, runtime.revision, "pass_turn")

    view = state(client, host).json()
    leave = client.post(f"/api/games/{host['game_id']}/leave", headers=auth(host["participant_token"], view["revision"]))

    assert view["lifecycle"] == "faulted" and view["fault"]["code"] == "internal_error"
    assert "defect" not in str(view)
    assert_envelope(leave, 409, "runtime_faulted")
    # a faulted game can still be closed by its host
    closed = client.post(f"/api/games/{host['game_id']}/close", headers=auth(host["participant_token"], view["revision"]))
    assert closed.status_code == 200


def test_an_unexpected_exception_is_a_generic_500_without_details():
    class Exploding:
        def permits(self, client: ClientContext, principal: Principal) -> bool:
            raise RuntimeError("secret internal detail /srv/karak2/db.password")

    client = client_for(make_app(creation_policy=Exploding()), raise_server_exceptions=False)

    response = client.post("/api/games", json={"participation_mode": "hotseat", "display_name": "Hana"})

    error = assert_envelope(response, 500, "internal_error")
    assert "details" not in error
    assert "secret" not in response.text and "password" not in response.text and "Traceback" not in response.text


def test_application_authentication_statuses():
    class Strict:
        def authenticate(self, headers):
            if "authorization" not in headers:
                raise AuthenticationRequired()
            if headers["authorization"] != "Bearer ok":
                raise AuthenticationRejected()
            return Principal("alice", True)

    client = client_for(make_app(app_auth="required", authenticator=Strict()))

    assert_envelope(client.get("/api/games/joinable"), 401, "application_authentication_required")
    assert_envelope(client.get("/api/games/joinable", headers={"Authorization": "Bearer no"}), 403, "application_access_denied")
    assert client.get("/api/games/joinable", headers={"Authorization": "Bearer ok"}).status_code == 200


def test_the_status_mapping_covers_every_runtime_error_class():
    from karak2.runtime import errors as e
    from karak2.web.errors import status_for

    expected = {
        e.ValidationFailed("x"): 400,
        e.MissingCredential("x"): 401,
        e.InvalidCredential("x"): 403,
        e.AuthorizationDenied("x"): 403,
        e.NotFound("x"): 404,
        e.Conflict("x"): 409,
        e.LifecycleConflict("x"): 409,
        e.RuntimeClosed("x"): 409,
        e.RuntimeFaulted("x"): 409,
        e.RevisionConflict(1, 2): 409,
        e.RevisionRequired("x"): 428,
    }

    assert {type(k).__name__: status_for(k) for k in expected} == {type(k).__name__: v for k, v in expected.items()}
    assert status_for(e.Karak2Error("unmapped subclass")) == 500  # fail safe: never guess a client error


def test_exactly_the_documented_routes_exist():
    paths = local_client().app.openapi()["paths"]

    assert {(p, m) for p, ops in paths.items() for m in ops} == {
        ("/api/health", "get"),
        ("/api/games", "post"),
        ("/api/games/capabilities", "get"),
        ("/api/games/joinable", "get"),
        ("/api/games/join", "post"),
        ("/api/games/{game_id}/state", "get"),
        ("/api/games/{game_id}/leave", "post"),
        ("/api/games/{game_id}/close", "post"),
        ("/api/games/{game_id}/seats", "post"),
        ("/api/games/{game_id}/seats/{player_id}", "delete"),
        ("/api/games/{game_id}/seats/{player_id}/owner", "put"),
        ("/api/games/{game_id}/seats/{player_id}/owner", "delete"),
        ("/api/games/{game_id}/start", "post"),
        ("/api/games/{game_id}/abort", "post"),
        ("/api/games/{game_id}/commands", "post"),
    }
