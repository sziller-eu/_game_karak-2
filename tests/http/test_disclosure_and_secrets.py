"""Nothing private leaks: not game existence, not state, not credentials, not submitted values."""

from __future__ import annotations

import logging

import pytest
from http_helpers import REVISION, TOKEN, auth, client_for, create_game, error_of, join_game, local_client, make_app, state

from karak2.auth import AuthenticationRejected, Principal


# -- authentication and authorisation failures disclose nothing -------------------------


def test_unknown_game_and_wrong_token_are_indistinguishable():
    client = local_client()
    real = create_game(client)
    unknown = "0" * 32

    wrong_token_on_real_game = client.get(f"/api/games/{real['game_id']}/state", headers={TOKEN: "wrong"})
    token_on_unknown_game = client.get(f"/api/games/{unknown}/state", headers={TOKEN: "wrong"})
    valid_token_on_unknown_game = client.get(f"/api/games/{unknown}/state", headers={TOKEN: real["participant_token"]})

    assert wrong_token_on_real_game.status_code == token_on_unknown_game.status_code == 403
    assert wrong_token_on_real_game.json() == token_on_unknown_game.json() == valid_token_on_unknown_game.json()


def test_a_missing_token_is_reported_identically_whether_or_not_the_game_exists():
    client = local_client()
    real = create_game(client)

    known = client.get(f"/api/games/{real['game_id']}/state")
    unknown = client.get(f"/api/games/{'0' * 32}/state")

    assert known.status_code == unknown.status_code == 401
    assert known.json() == unknown.json()


@pytest.mark.parametrize(
    "method, suffix",
    [("get", "state"), ("post", "leave"), ("post", "close")],
)
def test_every_game_route_answers_a_stranger_identically(method, suffix):
    client = local_client()
    real = create_game(client)
    answers = {
        gid: getattr(client, method)(f"/api/games/{gid}/{suffix}", headers={TOKEN: "stranger", REVISION: "0"})
        for gid in (real["game_id"], "f" * 32, "nonsense")
    }

    assert {r.status_code for r in answers.values()} == {403}
    assert len({r.text for r in answers.values()}) == 1


def test_runtime_details_reach_only_verified_members():
    client = local_client()
    host = create_game(client)

    member = client.post(f"/api/games/{host['game_id']}/close", headers=auth(host["participant_token"], 5))
    stranger = client.post(f"/api/games/{host['game_id']}/close", headers=auth("stranger", 5))

    assert error_of(member)["details"]["current_revision"] == 0
    assert "details" not in error_of(stranger)
    assert "current_revision" not in stranger.text and "revision" not in stranger.text.replace("revision_", "")


def test_errors_on_join_never_carry_details():
    client = local_client()
    host = create_game(client, name="Hana")
    for i in range(7):
        join_game(client, host["room_code"], f"Guest {i}")
    attempts = [
        {"room_code": host["room_code"], "display_name": "Hana"},  # duplicate
        {"room_code": host["room_code"], "display_name": "New"},  # full
        {"room_code": "ZZZZZZ", "display_name": "New"},  # unknown
        {"room_code": "short", "display_name": "New"},  # malformed
        {"room_code": host["room_code"], "display_name": ""},  # invalid name
    ]

    for body in attempts:
        response = client.post("/api/games/join", json=body)
        assert response.status_code >= 400
        assert "details" not in response.json()["error"], body


def test_the_failure_to_find_a_room_is_the_same_for_unknown_released_and_closed_rooms():
    app = make_app()
    client = client_for(app)
    closed = create_game(client)
    client.post(f"/api/games/{closed['game_id']}/close", headers=auth(closed["participant_token"], 0))
    started = create_game(client)
    runtime = app.state.services.registry.get(started["game_id"])
    access = runtime.authenticate(started["participant_token"])
    runtime.add_seat(access, runtime.revision)
    runtime.add_seat(access, runtime.revision)
    runtime.assign_seat(access, runtime.revision, "p1", started["participant"]["participant_id"])
    runtime.assign_seat(access, runtime.revision, "p2", started["participant"]["participant_id"])
    runtime.start(access, runtime.revision)

    answers = [
        client.post("/api/games/join", json={"room_code": code, "display_name": "Ben"})
        for code in (closed["room_code"], started["room_code"], "ZZZZZZ")
    ]

    assert {r.status_code for r in answers} == {404}
    assert len({r.text for r in answers}) == 1 and error_of(answers[0])["code"] == "room_not_found"


# -- validation never echoes what was submitted -------------------------------------------


def test_validation_errors_do_not_echo_submitted_values_or_unknown_field_names():
    client = local_client()
    secret = "S3CR3T-submitted-value-4242"
    payloads = [
        {"participation_mode": "multiplayer", "display_name": "Hana", f"field_{secret}": secret},
        {"participation_mode": secret, "display_name": "Hana"},
        {"participation_mode": "multiplayer", "display_name": secret * 10},
        {"participation_mode": "multiplayer", "display_name": ["x", secret]},
        {"participation_mode": "multiplayer", "display_name": "Hana", "participant_token": secret},
    ]

    for payload in payloads:
        response = client.post("/api/games", json=payload)
        assert response.status_code == 400
        assert secret not in response.text and "S3CR3T" not in response.text, payload


def test_domain_errors_do_not_echo_names_or_codes():
    client = local_client()
    host = create_game(client, name="Hana")
    marker = "ZXQ-marker"

    duplicate = client.post("/api/games/join", json={"room_code": host["room_code"], "display_name": "Hana"})
    bad_code = client.post("/api/games/join", json={"room_code": marker, "display_name": "Ben"})
    bad_name = client.post("/api/games", json={"participation_mode": "multiplayer", "display_name": marker * 20})

    for response in (duplicate, bad_code, bad_name):
        assert marker not in response.text
    assert "Hana" not in duplicate.text and host["room_code"] not in duplicate.text


def test_header_and_query_errors_do_not_echo_what_was_sent():
    client = local_client()
    host = create_game(client)
    marker = "HDR-MARKER-777"

    bad_revision = client.post(
        f"/api/games/{host['game_id']}/close", headers={TOKEN: host["participant_token"], REVISION: marker}
    )
    bad_query = client.get(
        f"/api/games/{host['game_id']}/state", headers=auth(host["participant_token"]), params={"since_revision": marker}
    )

    for response in (bad_revision, bad_query):
        assert response.status_code == 400 and marker not in response.text
        assert host["participant_token"] not in response.text


# -- credentials never appear where they must not ------------------------------------------


def test_tokens_are_never_part_of_a_url_in_the_documented_interface():
    paths = local_client().app.openapi()["paths"]

    for path, operations in paths.items():
        assert "token" not in path.lower()
        for operation in operations.values():
            for parameter in operation.get("parameters", []):
                if parameter["name"].lower() == "x-karak2-participant-token":
                    assert parameter["in"] == "header"
                assert not (parameter["in"] in ("query", "path") and "token" in parameter["name"].lower())


def test_the_token_is_shown_once_and_only_in_the_create_and_join_responses():
    client = local_client()
    host = create_game(client)
    ben = join_game(client, host["room_code"], "Ben")
    tokens = (host["participant_token"], ben["participant_token"])
    responses = [
        client.get("/api/games/joinable"),
        state(client, host),
        state(client, ben),
        state(client, host, since_revision=1),
        client.post(f"/api/games/{host['game_id']}/leave", headers=auth(ben["participant_token"], 1)),
        client.post(f"/api/games/{host['game_id']}/close", headers=auth(host["participant_token"], 2)),
        client.post(f"/api/games/{host['game_id']}/close", headers=auth(host["participant_token"], 2)),  # now an error
    ]

    for response in responses:
        assert not any(token in response.text for token in tokens)
        assert not any(token in str(response.headers) for token in tokens)
        assert "location" not in response.headers


def test_no_response_header_ever_carries_a_token_back():
    client = local_client()
    host = create_game(client)
    response = state(client, host)

    assert TOKEN.lower() not in {h.lower() for h in response.headers}


def test_tokens_never_reach_the_logs_even_when_things_go_wrong(caplog):
    class Failing:
        def authenticate(self, headers):
            raise RuntimeError(f"provider exploded for {headers.get('authorization')}")

    caplog.set_level(logging.DEBUG)
    app = make_app()
    client = client_for(app, raise_server_exceptions=False)
    host = create_game(client)
    ben = join_game(client, host["room_code"], "Ben")
    tokens = [host["participant_token"], ben["participant_token"]]
    # successes, refusals, a fault and a failing provider
    state(client, host)
    client.post(f"/api/games/{host['game_id']}/close", headers=auth(ben["participant_token"], 1))
    client.post(f"/api/games/{host['game_id']}/close", headers={TOKEN: host["participant_token"], REVISION: "bad"})
    client.get(f"/api/games/{host['game_id']}/state", headers={TOKEN: host["participant_token"] + "x"})
    failing = client_for(make_app(app_auth="required", authenticator=Failing()), raise_server_exceptions=False)
    failing.get("/api/games/joinable", headers={"Authorization": "Bearer " + "A" * 40})

    assert tokens[0] not in caplog.text and tokens[1] not in caplog.text
    assert "A" * 40 not in caplog.text
    assert "provider exploded" not in caplog.text  # exception text from a provider is never logged


def test_a_rejected_application_credential_is_not_logged_or_returned(caplog):
    class Rejecting:
        def authenticate(self, headers):
            raise AuthenticationRejected()

    caplog.set_level(logging.DEBUG)
    client = client_for(make_app(app_auth="required", authenticator=Rejecting()))

    response = client.get("/api/games/joinable", headers={"Authorization": "Bearer SUPER-SECRET-APP-CRED"})

    assert response.status_code == 403
    assert "SUPER-SECRET-APP-CRED" not in response.text and "SUPER-SECRET-APP-CRED" not in caplog.text
    assert isinstance(Principal("x", True), Principal)


# -- defence in depth for details and caching ---------------------------------------------------


def test_error_details_are_withheld_until_the_participant_is_verified_even_if_the_runtime_supplies_them():
    """The adapter, not the runtime, decides: a failing lookup must not release details."""

    from karak2.runtime import Conflict, InvalidCredential

    app = make_app()
    client = client_for(app)
    host = create_game(client)
    registry = app.state.services.registry
    original = registry.resolve

    def failing_with_details(game_id, token):
        raise InvalidCredential("The participant credential is not valid for this game.", details={"internal": "x"})

    registry.resolve = failing_with_details
    refused = state(client, host)
    registry.resolve = original
    assert refused.status_code == 403 and "details" not in refused.json()["error"]

    def join_with_details(raw_code, display_name):
        raise Conflict("The game is full.", code="game_full", details={"internal": "x"})

    registry.join_room = join_with_details
    joined = client.post("/api/games/join", json={"room_code": host["room_code"], "display_name": "Ben"})
    assert joined.status_code == 409 and "details" not in joined.json()["error"]


def test_every_successful_response_is_marked_no_store():
    client = local_client()
    host = create_game(client)
    ben = join_game(client, host["room_code"], "Ben")
    responses = [
        client.post("/api/games", json={"participation_mode": "hotseat", "display_name": "Solo"}),
        client.get("/api/health"),
        client.get("/api/openapi.json"),
        client.get("/api/games/joinable"),
        client.post("/api/games/join", json={"room_code": host["room_code"], "display_name": "Cleo"}),
        state(client, host),
        state(client, host, since_revision=2),  # 204
        client.post(f"/api/games/{host['game_id']}/leave", headers=auth(ben["participant_token"], 2)),
        client.post(f"/api/games/{host['game_id']}/close", headers=auth(host["participant_token"], 3)),
    ]

    assert [r.status_code for r in responses] == [201, 200, 200, 200, 201, 200, 204, 200, 200]
    for response in responses:
        assert response.headers.get("cache-control") == "no-store", response.request.url
