"""The session endpoints: create, discover, join, state, leave, close."""

from __future__ import annotations

import pytest
from http_helpers import (
    REVISION,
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

PARTICIPANT_KEYS = {"participant_id", "display_name", "is_host"}
ADMISSION_KEYS = {
    "game_id", "participant_token", "participant", "participation_mode", "room_code", "room_name", "lifecycle", "revision",
}


# -- create ---------------------------------------------------------------------------


def test_creating_a_multiplayer_game_returns_the_documented_shape():
    client = local_client()

    response = client.post("/api/games", json={"participation_mode": "multiplayer", "display_name": " Hana "})
    body = response.json()

    assert response.status_code == 201
    assert set(body) == ADMISSION_KEYS
    assert set(body["participant"]) == PARTICIPANT_KEYS
    assert body["participant"]["display_name"] == "Hana" and body["participant"]["is_host"] is True
    assert body["participation_mode"] == "multiplayer" and body["lifecycle"] == "lobby"
    assert len(body["room_code"]) == 6 and body["room_name"] == "Hana's game"
    assert len(body["participant_token"]) >= 43 and len(body["game_id"]) == 32


def test_the_create_response_reports_the_authoritative_revision():
    client = local_client()
    game = create_game(client)

    assert game["revision"] == 0
    assert state(client, game).json()["revision"] == game["revision"]


def test_a_hotseat_game_has_no_room_code_or_name_and_is_not_listed():
    client = local_client()

    game = create_game(client, "hotseat", "Hana")

    assert game["room_code"] is None and game["room_name"] is None
    assert client.get("/api/games/joinable").json() == {"rooms": []}
    assert state(client, game).json()["room"] is None


def test_a_hotseat_game_refuses_room_labels():
    client = local_client()

    response = client.post(
        "/api/games", json={"participation_mode": "hotseat", "display_name": "Hana", "room_name": "Mine"}
    )

    assert response.status_code == 400 and error_of(response)["code"] == "room_not_applicable"


def test_a_custom_room_name_is_used_as_given():
    client = local_client()

    game = create_game(client, room_name="  Friday night  ")

    assert game["room_name"] == "Friday night"


def test_each_created_game_has_its_own_identity_token_and_code():
    client = local_client()

    games = [create_game(client, name=f"Host {i}") for i in range(5)]

    for key in ("game_id", "participant_token", "room_code"):
        assert len({g[key] for g in games}) == 5


# -- discovery ------------------------------------------------------------------------


def test_discovery_lists_open_lobbies_with_public_facts_only():
    client = local_client()
    first = create_game(client, name="Hana", room_name="Alpha")
    second = create_game(client, name="Ivo", room_name="Beta")
    join_game(client, second["room_code"], "Ben")

    rooms = client.get("/api/games/joinable").json()["rooms"]

    assert rooms == [
        {"room_code": first["room_code"], "room_name": "Alpha", "host_display_name": "Hana", "participant_count": 1, "capacity": 8},
        {"room_code": second["room_code"], "room_name": "Beta", "host_display_name": "Ivo", "participant_count": 2, "capacity": 8},
    ]


def test_discovery_never_exposes_identities_credentials_or_state():
    client = local_client()
    game = create_game(client)
    join_game(client, game["room_code"], "Ben")
    text = client.get("/api/games/joinable").text

    for secret in (game["game_id"], game["participant_token"], game["participant"]["participant_id"], "revision", "token", "participants"):
        assert secret not in text


def test_discovery_needs_no_participant_token():
    client = local_client()
    create_game(client)

    assert client.get("/api/games/joinable").status_code == 200


# -- join -----------------------------------------------------------------------------


def test_joining_creates_a_new_membership_and_reports_the_revision_it_produced():
    client = local_client()
    host = create_game(client)

    ben = join_game(client, host["room_code"], "Ben")
    cleo = join_game(client, host["room_code"], "Cleo")

    assert set(ben) == ADMISSION_KEYS
    assert ben["participant"]["is_host"] is False and ben["game_id"] == host["game_id"]
    assert (ben["revision"], cleo["revision"]) == (1, 2)
    assert len({host["participant_token"], ben["participant_token"], cleo["participant_token"]}) == 3
    assert state(client, host).json()["revision"] == 2


def test_the_join_response_revision_matches_the_state_the_joiner_then_reads():
    client = local_client()
    host = create_game(client)

    ben = join_game(client, host["room_code"], "Ben")

    assert state(client, ben).json()["revision"] == ben["revision"]


def test_a_room_code_is_normalised_before_use():
    client = local_client()
    host = create_game(client)
    code = host["room_code"]
    messy = f"  {code[:3].lower()}-{code[3:].lower()} "

    assert join_game(client, messy, "Ben")["game_id"] == host["game_id"]


def test_joining_does_not_need_a_participant_token_and_ignores_one():
    client = local_client()
    host = create_game(client)

    response = client.post(
        "/api/games/join", json={"room_code": host["room_code"], "display_name": "Ben"}, headers={TOKEN: "garbage"}
    )

    assert response.status_code == 201


# -- state ----------------------------------------------------------------------------


def test_state_is_the_canonical_runtime_projection():
    client = local_client()
    host = create_game(client)
    ben = join_game(client, host["room_code"], "Ben")

    seen_by_host = state(client, host).json()
    seen_by_ben = state(client, ben).json()

    assert seen_by_host["self"]["participant_id"] == host["participant"]["participant_id"]
    assert seen_by_ben["self"]["participant_id"] == ben["participant"]["participant_id"]
    assert {p["display_name"] for p in seen_by_host["participants"]} == {"Hana", "Ben"}
    assert seen_by_host["lifecycle"] == "lobby" and seen_by_host["room"] == {"name": "Hana's game", "code": host["room_code"]}
    assert seen_by_host["permissions"]["can_close"] is True and seen_by_ben["permissions"]["can_leave"] is True
    for key in ("game", "results", "fault"):
        assert seen_by_host[key] is None


def test_state_returns_204_when_nothing_changed_and_the_state_otherwise():
    client = local_client()
    host = create_game(client)
    join_game(client, host["room_code"], "Ben")

    assert state(client, host, since_revision=1).status_code == 204
    assert state(client, host, since_revision=1).content == b""
    assert state(client, host, since_revision=0).json()["revision"] == 1
    assert state(client, host, since_revision=99).json()["revision"] == 1  # client ahead of the server


@pytest.mark.parametrize("value", ["-1", "abc", "1.5", ""])
def test_a_malformed_since_revision_is_a_validation_error(value):
    client = local_client()
    host = create_game(client)

    response = state(client, host, since_revision=value)

    assert response.status_code == 400 and error_of(response)["code"] == "validation_failed"


def test_reading_state_never_changes_anything():
    client = local_client()
    host = create_game(client)
    before = state(client, host).json()

    for _ in range(10):
        state(client, host)

    assert state(client, host).json() == before


# -- leave ----------------------------------------------------------------------------


def test_a_participant_leaves_and_is_then_locked_out():
    client = local_client()
    host = create_game(client)
    ben = join_game(client, host["room_code"], "Ben")

    response = client.post(f"/api/games/{host['game_id']}/leave", headers=auth(ben["participant_token"], 1))

    assert response.status_code == 200 and response.json() == {"revision": 2, "released_player_ids": []}
    assert state(client, ben).status_code == 403
    assert [p["display_name"] for p in state(client, host).json()["participants"]] == ["Hana"]


def test_leaving_requires_the_expected_revision():
    client = local_client()
    host = create_game(client)
    ben = join_game(client, host["room_code"], "Ben")
    url = f"/api/games/{host['game_id']}/leave"

    missing = client.post(url, headers=auth(ben["participant_token"]))
    stale = client.post(url, headers=auth(ben["participant_token"], 0))

    assert (missing.status_code, error_of(missing)["code"]) == (428, "revision_required")
    assert (stale.status_code, error_of(stale)["code"]) == (409, "revision_conflict")
    assert error_of(stale)["details"] == {"expected_revision": 0, "current_revision": 1}


def test_the_host_cannot_leave():
    client = local_client()
    host = create_game(client)

    response = client.post(f"/api/games/{host['game_id']}/leave", headers=auth(host["participant_token"], 0))

    assert response.status_code == 409 and error_of(response)["code"] == "host_cannot_leave"
    assert state(client, host).status_code == 200


# -- close ----------------------------------------------------------------------------


def test_the_host_closes_the_game_which_disappears_for_everyone():
    client = local_client()
    host = create_game(client)
    ben = join_game(client, host["room_code"], "Ben")

    response = client.post(f"/api/games/{host['game_id']}/close", headers=auth(host["participant_token"], 1))

    assert response.status_code == 200 and response.json() == {"revision": 2, "lifecycle": "closed"}
    for who in (host, ben):
        assert state(client, who).status_code == 403
    assert client.get("/api/games/joinable").json() == {"rooms": []}
    joined = client.post("/api/games/join", json={"room_code": host["room_code"], "display_name": "Late"})
    assert error_of(joined)["code"] == "room_not_found"


def test_only_the_host_can_close_and_a_refusal_changes_nothing():
    client = local_client()
    host = create_game(client)
    ben = join_game(client, host["room_code"], "Ben")

    response = client.post(f"/api/games/{host['game_id']}/close", headers=auth(ben["participant_token"], 1))

    assert response.status_code == 403 and error_of(response)["code"] == "host_only"
    assert state(client, host).json()["revision"] == 1 and len(client.get("/api/games/joinable").json()["rooms"]) == 1


def test_closing_requires_the_expected_revision():
    client = local_client()
    host = create_game(client)
    url = f"/api/games/{host['game_id']}/close"

    assert client.post(url, headers=auth(host["participant_token"])).status_code == 428
    assert client.post(url, headers=auth(host["participant_token"], 7)).status_code == 409
    assert state(client, host).status_code == 200


@pytest.mark.parametrize("value", ["abc", "-1", "1.0", " ", "99999999999999999999", "0x1"])
def test_a_malformed_revision_header_is_a_validation_error(value):
    client = local_client()
    host = create_game(client)

    response = client.post(
        f"/api/games/{host['game_id']}/close", headers={TOKEN: host["participant_token"], REVISION: value}
    )

    assert response.status_code == 400 and error_of(response)["code"] == "invalid_revision"


def test_a_game_in_progress_must_be_aborted_before_it_is_closed_through_http():
    # No start endpoint exists yet: drive the runtime directly and observe through HTTP.
    app = make_app()
    client = client_for(app)
    host = create_game(client, "hotseat", "Hana")
    registry = app.state.services.registry
    runtime = registry.get(host["game_id"])
    access = runtime.authenticate(host["participant_token"])
    runtime.add_seat(access, runtime.revision)
    runtime.add_seat(access, runtime.revision)
    runtime.start(access, runtime.revision)

    seen = state(client, host).json()
    refused = client.post(f"/api/games/{host['game_id']}/close", headers=auth(host["participant_token"], seen["revision"]))

    assert seen["lifecycle"] == "in_game" and seen["game"]["engine"] == "registry_board"
    assert refused.status_code == 409 and error_of(refused)["code"] == "lifecycle_conflict"
    assert error_of(refused)["details"]["lifecycle"] == "in_game"  # authenticated callers may see this


@pytest.mark.usefixtures("finishable_engine")
def test_completed_and_aborted_games_are_distinguishable_through_http():
    app = make_app()
    client = client_for(app)
    results = {}
    for label, finish in (("completed", True), ("aborted", False)):
        host = create_game(client, "hotseat", "Hana")
        runtime = app.state.services.registry.get(host["game_id"])
        access = runtime.authenticate(host["participant_token"])
        runtime.add_seat(access, runtime.revision)
        runtime.add_seat(access, runtime.revision)
        runtime.start(access, runtime.revision)
        if finish:
            runtime.execute_command(access, runtime.revision, "finish_game")
        else:
            runtime.abort(access, runtime.revision)
        results[label] = state(client, host).json()

    assert results["completed"]["lifecycle"] == results["aborted"]["lifecycle"] == "results"
    assert results["completed"]["results"]["reason"] == "completed"
    assert results["aborted"]["results"] == {"reason": "aborted", "engine": None}


@pytest.mark.usefixtures("finishable_engine")
def test_results_stay_readable_until_the_host_closes_through_http():
    app = make_app()
    client = client_for(app)
    host = create_game(client, "hotseat", "Hana")
    runtime = app.state.services.registry.get(host["game_id"])
    access = runtime.authenticate(host["participant_token"])
    runtime.add_seat(access, runtime.revision)
    runtime.add_seat(access, runtime.revision)
    runtime.start(access, runtime.revision)
    runtime.execute_command(access, runtime.revision, "finish_game")

    for _ in range(3):
        assert state(client, host).json()["results"]["reason"] == "completed"
    closed = client.post(f"/api/games/{host['game_id']}/close", headers=auth(host["participant_token"], runtime.revision))

    assert closed.status_code == 200 and state(client, host).status_code == 403
