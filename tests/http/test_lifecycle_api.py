"""Seats, readiness, start, abort and gameplay commands over HTTP (Stage 01B-3)."""

from __future__ import annotations

import threading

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

from karak2.auth import AuthenticationRejected, AuthenticationRequired, Principal


def url(game, tail=""):
    return f"/api/games/{game['game_id']}{tail}"


def call(client, method, game, tail, who=None, *, revision="current", **kwargs):
    """Issue a request as ``who`` (default: the creator). ``revision="current"`` reads the live revision."""

    who = who or game
    if revision == "current":
        revision = state(client, who).json()["revision"] if state(client, who).status_code == 200 else None
    return client.request(method, url(game, tail), headers=auth(who["participant_token"], revision), **kwargs)


def ok(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def code(response):
    return error_of(response)["code"]


@pytest.fixture
def client():
    return local_client()


@pytest.fixture
def lobby(client):
    """A multiplayer lobby with a host and one guest, no seats yet."""

    host = create_game(client, name="Hana")
    guest = join_game(client, host["room_code"], "Ben")
    return client, host, guest


def seats_of(client, game):
    return state(client, game).json()["seats"]


def running(client, host, guest):
    """Two seats, one each, started. Returns the (host seat, guest seat) identifiers."""

    mine = ok(call(client, "POST", host, "/seats"), 201)["seat"]["player_id"]
    theirs = ok(call(client, "POST", host, "/seats", json={"display_name": "Blue"}), 201)["seat"]["player_id"]
    ok(call(client, "PUT", host, f"/seats/{mine}/owner", json={"participant_id": host["participant"]["participant_id"]}))
    ok(call(client, "PUT", host, f"/seats/{theirs}/owner", json={"participant_id": guest["participant"]["participant_id"]}))
    ok(call(client, "POST", host, "/start"))
    return mine, theirs


# -- capabilities ---------------------------------------------------------------------------


def test_capabilities_reflect_the_creation_policy_for_this_client():
    app = make_app()

    local = client_for(app, "127.0.0.1").get("/api/games/capabilities")
    remote = client_for(app, "192.0.2.50").get("/api/games/capabilities")
    proxied = client_for(app, "127.0.0.1").get("/api/games/capabilities", headers={"X-Forwarded-For": "192.0.2.50"})

    assert local.json() == {"can_create_games": True}
    assert remote.json() == {"can_create_games": False}
    assert proxied.json() == {"can_create_games": False}


def test_capabilities_follow_an_explicit_open_policy_and_agree_with_creation():
    app = make_app(deployment_mode="trusted_lan", host="0.0.0.0", game_creation="open")
    remote = client_for(app, "192.0.2.50")

    assert remote.get("/api/games/capabilities").json() == {"can_create_games": True}
    assert remote.post("/api/games", json={"participation_mode": "hotseat", "display_name": "Hana"}).status_code == 201


@pytest.mark.parametrize("address", ["127.0.0.1", "192.0.2.50", None])
def test_what_capabilities_promise_creation_delivers(address):
    client = client_for(make_app(), address)
    promised = client.get("/api/games/capabilities").json()["can_create_games"]

    created = client.post("/api/games", json={"participation_mode": "hotseat", "display_name": "Hana"})

    assert (created.status_code == 201) is promised


def test_capabilities_need_application_authentication_when_enabled():
    class Strict:
        def authenticate(self, headers):
            if "authorization" not in headers:
                raise AuthenticationRequired()
            if headers["authorization"] != "Bearer ok":
                raise AuthenticationRejected()
            return Principal("alice", True)

    client = client_for(make_app(app_auth="required", authenticator=Strict()))

    assert client.get("/api/games/capabilities").status_code == 401
    assert client.get("/api/games/capabilities", headers={"Authorization": "Bearer ok"}).json() == {"can_create_games": True}


# -- seats --------------------------------------------------------------------------------------


def test_the_host_adds_named_and_default_seats_and_identifiers_are_not_reused(lobby):
    client, host, guest = lobby

    first = ok(call(client, "POST", host, "/seats", json={"display_name": " Red "}), 201)
    second = ok(call(client, "POST", host, "/seats"), 201)
    removed = ok(call(client, "DELETE", host, f"/seats/{first['seat']['player_id']}"))
    third = ok(call(client, "POST", host, "/seats"), 201)

    assert first["seat"] == {"player_id": "p1", "display_name": "Red"}
    assert second["seat"]["player_id"] == "p2" and second["seat"]["display_name"]
    assert removed["seat"]["player_id"] == "p1"
    assert third["seat"]["player_id"] == "p3"  # p1 is never handed out again
    assert [s["player_id"] for s in seats_of(client, host)] == ["p2", "p3"]
    assert [first["revision"], second["revision"], removed["revision"], third["revision"]] == [2, 3, 4, 5]


def test_a_hotseat_seat_belongs_to_the_host_and_a_multiplayer_seat_to_nobody(client):
    hot = create_game(client, "hotseat", "Hana")
    multi = create_game(client, "multiplayer", "Ivo")

    ok(call(client, "POST", hot, "/seats"), 201)
    ok(call(client, "POST", multi, "/seats"), 201)

    assert state(client, hot).json()["seats"][0]["owner_participant_id"] == hot["participant"]["participant_id"]
    assert state(client, multi).json()["seats"][0]["owner_participant_id"] is None


def test_only_the_host_manages_seats_and_a_refusal_changes_nothing(lobby):
    client, host, guest = lobby
    seat = ok(call(client, "POST", host, "/seats"), 201)["seat"]["player_id"]
    before = state(client, host).json()

    attempts = [
        call(client, "POST", host, "/seats", guest),
        call(client, "DELETE", host, f"/seats/{seat}", guest),
        call(client, "PUT", host, f"/seats/{seat}/owner", guest, json={"participant_id": guest["participant"]["participant_id"]}),
        call(client, "DELETE", host, f"/seats/{seat}/owner", guest),
        call(client, "POST", host, "/start", guest),
    ]

    assert [(r.status_code, code(r)) for r in attempts] == [(403, "host_only")] * 5
    assert state(client, host).json() == before


def test_the_seat_limit_is_the_engines_and_is_reported(lobby):
    client, host, guest = lobby
    maximum = state(client, host).json()["seat_limits"]["maximum"]
    for _ in range(maximum):
        ok(call(client, "POST", host, "/seats"), 201)

    response = call(client, "POST", host, "/seats")

    assert (response.status_code, code(response)) == (409, "seat_limit_reached")
    assert state(client, host).json()["permissions"]["can_add_seat"] is False


@pytest.mark.parametrize("name", ["", "   ", "x" * 65, "bad\x00name"])
def test_invalid_seat_names_are_validation_errors(lobby, name):
    client, host, guest = lobby

    response = call(client, "POST", host, "/seats", json={"display_name": name})

    assert (response.status_code, code(response)) == (400, "invalid_display_name")
    assert "details" not in response.json()["error"]
    assert not name.strip() or name not in response.text


def test_removing_an_unknown_seat_is_404_and_does_not_echo_the_identifier(lobby):
    client, host, guest = lobby

    response = call(client, "DELETE", host, "/seats/p999")

    assert (response.status_code, code(response)) == (404, "unknown_seat") and "p999" not in response.text


@pytest.mark.parametrize("bad", ["p 1", "p-1", "x" * 33, "p.1", "p%00"])
def test_a_malformed_seat_identifier_is_a_validation_error_and_is_not_echoed(lobby, bad):
    client, host, guest = lobby

    response = call(client, "DELETE", host, f"/seats/{bad}")

    assert response.status_code == 400 and code(response) == "validation_failed"
    assert bad not in response.text


def test_seat_changes_need_the_expected_revision(lobby):
    client, host, guest = lobby
    seat = ok(call(client, "POST", host, "/seats"), 201)["seat"]["player_id"]
    requests = [
        ("POST", "/seats", {}),
        ("DELETE", f"/seats/{seat}", {}),
        ("PUT", f"/seats/{seat}/owner", {"json": {"participant_id": guest["participant"]["participant_id"]}}),
        ("DELETE", f"/seats/{seat}/owner", {}),
        ("POST", "/start", {}),
    ]

    for method, tail, kwargs in requests:
        missing = call(client, method, host, tail, revision=None, **kwargs)
        stale = call(client, method, host, tail, revision=0, **kwargs)
        assert (missing.status_code, code(missing)) == (428, "revision_required"), (method, tail)
        assert (stale.status_code, code(stale)) == (409, "revision_conflict"), (method, tail)
        assert error_of(stale)["details"]["current_revision"] == 2


def test_abort_and_commands_need_the_expected_revision_in_a_running_game(lobby):
    """The lifecycle is checked before the revision, so these are only meaningful once running."""

    client, host, guest = lobby
    running(client, host, guest)
    current = state(client, host).json()["revision"]
    requests = [("POST", "/abort", {}), ("POST", "/commands", {"json": {"command": "pass_turn"}})]

    for method, tail, kwargs in requests:
        missing = call(client, method, host, tail, revision=None, **kwargs)
        stale = call(client, method, host, tail, revision=current - 1, **kwargs)
        assert (missing.status_code, code(missing)) == (428, "revision_required"), tail
        assert (stale.status_code, code(stale)) == (409, "revision_conflict"), tail
    assert state(client, host).json()["revision"] == current


def test_in_a_lobby_abort_and_commands_are_lifecycle_conflicts_whatever_the_revision(lobby):
    client, host, guest = lobby

    for tail, kwargs in (("/abort", {}), ("/commands", {"json": {"command": "pass_turn"}})):
        for revision in (None, 0, 99):
            response = call(client, "POST", host, tail, revision=revision, **kwargs)
            assert (response.status_code, code(response)) == (409, "lifecycle_conflict")


@pytest.mark.parametrize("bad", ["p%2F1", ".."])
def test_path_tricks_in_a_seat_identifier_reach_no_handler(lobby, bad):
    client, host, guest = lobby
    ok(call(client, "POST", host, "/seats"), 201)
    before = state(client, host).json()

    response = call(client, "DELETE", host, f"/seats/{bad}")

    assert response.status_code in (400, 404, 405)  # no route matches, or validation refuses
    assert state(client, host).json() == before


# -- assignment ------------------------------------------------------------------------------------


def test_assign_reassign_and_unassign(lobby):
    client, host, guest = lobby
    seat = ok(call(client, "POST", host, "/seats"), 201)["seat"]["player_id"]
    hana, ben = host["participant"]["participant_id"], guest["participant"]["participant_id"]

    assigned = ok(call(client, "PUT", host, f"/seats/{seat}/owner", json={"participant_id": hana}))
    refused = call(client, "PUT", host, f"/seats/{seat}/owner", json={"participant_id": ben})
    same = call(client, "PUT", host, f"/seats/{seat}/owner", json={"participant_id": hana, "reassign": True})
    moved = ok(call(client, "PUT", host, f"/seats/{seat}/owner", json={"participant_id": ben, "reassign": True}))
    freed = ok(call(client, "DELETE", host, f"/seats/{seat}/owner"))
    again = call(client, "DELETE", host, f"/seats/{seat}/owner")

    assert assigned["previous_owner_participant_id"] is None and assigned["player_id"] == seat
    assert (refused.status_code, code(refused)) == (409, "seat_already_owned")
    assert (same.status_code, code(same)) == (409, "seat_already_assigned")  # no vacuous revision bump
    assert moved["previous_owner_participant_id"] == hana
    assert freed["previous_owner_participant_id"] == ben
    assert (again.status_code, code(again)) == (409, "seat_not_assigned")
    assert state(client, host).json()["seats"][0]["owner_participant_id"] is None


def test_a_seat_can_only_go_to_a_participant_of_this_game(lobby):
    client, host, guest = lobby
    seat = ok(call(client, "POST", host, "/seats"), 201)["seat"]["player_id"]
    other = create_game(client, name="Stranger")

    unknown = call(client, "PUT", host, f"/seats/{seat}/owner", json={"participant_id": "0" * 32})
    foreign = call(client, "PUT", host, f"/seats/{seat}/owner", json={"participant_id": other["participant"]["participant_id"]})

    for response in (unknown, foreign):
        assert response.status_code == 404
        assert "0" * 32 not in response.text and other["participant"]["participant_id"] not in response.text
    assert state(client, host).json()["seats"][0]["owner_participant_id"] is None


def test_assignment_bodies_reject_unknown_fields(lobby):
    client, host, guest = lobby
    seat = ok(call(client, "POST", host, "/seats"), 201)["seat"]["player_id"]

    response = call(client, "PUT", host, f"/seats/{seat}/owner", json={"participant_id": "x", "owner": "y"})

    assert response.status_code == 400 and code(response) == "validation_failed"


def test_leaving_releases_the_seats_a_participant_owned(lobby):
    client, host, guest = lobby
    seat = ok(call(client, "POST", host, "/seats"), 201)["seat"]["player_id"]
    ok(call(client, "PUT", host, f"/seats/{seat}/owner", json={"participant_id": guest["participant"]["participant_id"]}))

    left = ok(call(client, "POST", host, "/leave", guest))

    assert left["released_player_ids"] == [seat]
    assert state(client, host).json()["seats"][0]["owner_participant_id"] is None


# -- readiness and start ------------------------------------------------------------------------------


def test_readiness_comes_from_the_canonical_state_and_start_is_refused_until_ready(lobby):
    client, host, guest = lobby
    view = state(client, host).json()
    assert view["start_readiness"]["ready"] is False and view["permissions"]["can_start"] is False
    assert {b["code"] for b in view["start_readiness"]["blockers"]} == {"too_few_seats", "host_without_seat", "participant_without_seat"}

    refused = call(client, "POST", host, "/start")

    assert (refused.status_code, code(refused)) == (409, "not_ready")
    assert {b["code"] for b in error_of(refused)["details"]["blockers"]} == {b["code"] for b in view["start_readiness"]["blockers"]}
    assert state(client, host).json()["lifecycle"] == "lobby"


def test_start_succeeds_exactly_when_the_state_says_ready(lobby):
    client, host, guest = lobby
    mine = ok(call(client, "POST", host, "/seats"), 201)["seat"]["player_id"]
    theirs = ok(call(client, "POST", host, "/seats"), 201)["seat"]["player_id"]
    ok(call(client, "PUT", host, f"/seats/{mine}/owner", json={"participant_id": host["participant"]["participant_id"]}))
    assert state(client, host).json()["permissions"]["can_start"] is False  # one seat is still unowned
    ok(call(client, "PUT", host, f"/seats/{theirs}/owner", json={"participant_id": guest["participant"]["participant_id"]}))
    view = state(client, host).json()
    assert view["start_readiness"] == {"ready": True, "blockers": []} and view["permissions"]["can_start"] is True

    started = ok(call(client, "POST", host, "/start"))

    assert started["lifecycle"] == "in_game" and started["revision"] == view["revision"] + 1
    after = state(client, guest).json()
    assert after["lifecycle"] == "in_game" and after["start_readiness"] is None and after["room"]["code"] is None
    assert after["game"]["engine"] == "registry_board" and after["game"]["active_player_id"] == mine


def test_after_start_the_lobby_closes_to_everyone(lobby):
    client, host, guest = lobby
    running(client, host, guest)

    late_join = client.post("/api/games/join", json={"room_code": host["room_code"], "display_name": "Late"})
    add = call(client, "POST", host, "/seats")
    start_again = call(client, "POST", host, "/start")
    leave = call(client, "POST", host, "/leave", guest)

    assert (late_join.status_code, code(late_join)) == (404, "room_not_found")
    assert [(r.status_code, code(r)) for r in (add, start_again, leave)] == [(409, "lifecycle_conflict")] * 3
    assert client.get("/api/games/joinable").json() == {"rooms": []}


def test_hotseat_needs_no_assignment_and_starts_when_seats_suffice(client):
    host = create_game(client, "hotseat", "Hana")
    ok(call(client, "POST", host, "/seats"), 201)
    assert state(client, host).json()["permissions"]["can_start"] is False  # below the minimum
    ok(call(client, "POST", host, "/seats"), 201)

    assert state(client, host).json()["start_readiness"]["ready"] is True
    assert ok(call(client, "POST", host, "/start"))["lifecycle"] == "in_game"


# -- commands -------------------------------------------------------------------------------------------


def test_only_the_active_seats_owner_may_pass_the_turn(lobby):
    client, host, guest = lobby
    mine, theirs = running(client, host, guest)
    assert state(client, host).json()["game"]["active_player_id"] == mine

    wrong = call(client, "POST", host, "/commands", guest, json={"command": "pass_turn"})
    right = ok(call(client, "POST", host, "/commands", json={"command": "pass_turn"}))
    now_wrong = call(client, "POST", host, "/commands", json={"command": "pass_turn"})
    now_right = ok(call(client, "POST", host, "/commands", guest, json={"command": "pass_turn"}))

    assert (wrong.status_code, code(wrong)) == (403, "command_not_allowed")
    assert right["result"] == {"passed_by": mine, "active_player_id": theirs} and right["finished"] is False
    assert (now_wrong.status_code, code(now_wrong)) == (403, "command_not_allowed")
    assert now_right["result"]["active_player_id"] == mine
    assert state(client, host).json()["game"]["turns_passed"] == 2


@pytest.mark.usefixtures("finishable_engine")
def test_the_state_tells_each_viewer_which_commands_they_may_issue(lobby):
    client, host, guest = lobby
    mine, theirs = running(client, host, guest)

    assert state(client, host).json()["available_commands"] == ["finish_game", "move", "pass_turn", "skip_movement", "test_adjust", "test_extra", "test_mark", "test_request", "test_suppress"]
    assert state(client, guest).json()["available_commands"] == []  # not the active seat, not the host
    ok(call(client, "POST", host, "/commands", json={"command": "pass_turn"}))
    assert state(client, host).json()["available_commands"] == []
    assert state(client, guest).json()["available_commands"] == ["finish_game", "move", "pass_turn", "skip_movement", "test_adjust", "test_extra", "test_mark", "test_request", "test_suppress"]


@pytest.mark.usefixtures("finishable_engine")
def test_available_commands_are_advisory_only_the_runtime_decides(lobby):
    client, host, guest = lobby
    running(client, host, guest)

    response = call(client, "POST", host, "/commands", guest, json={"command": "finish_game"})

    assert (response.status_code, code(response)) == (403, "command_not_allowed")
    assert "finish_game" not in state(client, guest).json()["available_commands"]


@pytest.mark.usefixtures("finishable_engine")
def test_a_lobby_or_finished_game_offers_no_commands(lobby):
    client, host, guest = lobby
    assert state(client, host).json()["available_commands"] == []
    running(client, host, guest)
    ok(call(client, "POST", host, "/commands", json={"command": "finish_game"}))
    assert state(client, host).json()["available_commands"] == []


@pytest.mark.usefixtures("finishable_engine")
def test_finishing_moves_to_results_in_the_same_revision_and_results_are_for_everyone(lobby):
    client, host, guest = lobby
    running(client, host, guest)
    ok(call(client, "POST", host, "/commands", json={"command": "pass_turn"}))
    before = state(client, host).json()["revision"]

    finished = ok(call(client, "POST", host, "/commands", guest, json={"command": "finish_game"}))

    assert finished["finished"] is True and finished["lifecycle"] == "results" and finished["revision"] == before + 1
    for who in (host, guest):
        view = state(client, who).json()
        assert view["lifecycle"] == "results" and view["game"] is None and view["revision"] == before + 1
        assert view["results"] == {"reason": "completed", "engine": {"engine": "placeholder", "turns_passed": 1}}


@pytest.mark.usefixtures("finishable_engine")
def test_commands_stop_once_the_game_has_ended(lobby):
    client, host, guest = lobby
    running(client, host, guest)
    ok(call(client, "POST", host, "/commands", json={"command": "finish_game"}))

    after = call(client, "POST", host, "/commands", json={"command": "pass_turn"})

    assert (after.status_code, code(after)) == (409, "lifecycle_conflict")


def test_commands_are_refused_in_the_lobby(lobby):
    client, host, guest = lobby

    response = call(client, "POST", host, "/commands", json={"command": "pass_turn"})

    assert (response.status_code, code(response)) == (409, "lifecycle_conflict")


def test_unknown_commands_and_bad_payloads_are_rejected_without_echo(lobby):
    client, host, guest = lobby
    running(client, host, guest)
    marker = "ZXQ-MARKER-31"

    unknown = call(client, "POST", host, "/commands", json={"command": marker})
    payload = call(client, "POST", host, "/commands", json={"command": "pass_turn", "payload": {marker: marker}})
    shape = call(client, "POST", host, "/commands", json={"command": "pass_turn", "payload": [marker]})
    extra = call(client, "POST", host, "/commands", json={"command": "pass_turn", marker: 1})
    empty = call(client, "POST", host, "/commands", json={"command": ""})
    long_name = call(client, "POST", host, "/commands", json={"command": "x" * 65})

    assert (unknown.status_code, code(unknown)) == (404, "unknown_command")
    assert (payload.status_code, code(payload)) == (400, "invalid_payload")
    assert [r.status_code for r in (shape, extra, empty, long_name)] == [400] * 4
    for response in (unknown, payload, shape, extra, empty, long_name):
        assert marker not in response.text
    assert state(client, host).json()["game"]["turns_passed"] == 0  # nothing happened


def test_a_rejected_command_never_moves_the_revision(lobby):
    client, host, guest = lobby
    running(client, host, guest)
    before = state(client, host).json()

    call(client, "POST", host, "/commands", guest, json={"command": "pass_turn"})
    call(client, "POST", host, "/commands", json={"command": "nope"})

    assert state(client, host).json() == before


# -- abort and close ----------------------------------------------------------------------------------------


def test_the_host_aborts_a_running_game_and_the_outcome_says_so(lobby):
    client, host, guest = lobby
    running(client, host, guest)
    ok(call(client, "POST", host, "/commands", json={"command": "pass_turn"}))

    refused = call(client, "POST", host, "/abort", guest)
    aborted = ok(call(client, "POST", host, "/abort"))

    assert (refused.status_code, code(refused)) == (403, "host_only")
    assert aborted["lifecycle"] == "results"
    view = state(client, guest).json()
    assert view["lifecycle"] == "results" and view["results"] == {"reason": "aborted", "engine": None}
    assert view["permissions"]["can_close"] is False and state(client, host).json()["permissions"]["can_close"] is True


def test_abort_is_only_for_a_running_game(lobby):
    client, host, guest = lobby
    in_lobby = call(client, "POST", host, "/abort")
    running(client, host, guest)
    ok(call(client, "POST", host, "/abort"))
    in_results = call(client, "POST", host, "/abort")

    assert [(r.status_code, code(r)) for r in (in_lobby, in_results)] == [(409, "lifecycle_conflict")] * 2


def test_a_running_game_cannot_be_closed_but_results_can(lobby):
    client, host, guest = lobby
    running(client, host, guest)

    refused = call(client, "POST", host, "/close")
    ok(call(client, "POST", host, "/abort"))
    closed = ok(call(client, "POST", host, "/close"))

    assert (refused.status_code, code(refused)) == (409, "lifecycle_conflict")
    assert closed["lifecycle"] == "closed"
    assert state(client, host).status_code == 403 and state(client, guest).status_code == 403


# -- the whole journey --------------------------------------------------------------------------------------------


@pytest.mark.usefixtures("finishable_engine")
def test_the_complete_multiplayer_journey_bootstrap_lobby_game_results_and_back():
    app = make_app()
    host_client, guest_client = client_for(app, "127.0.0.1"), client_for(app, "192.0.2.77")

    assert host_client.get("/api/games/capabilities").json()["can_create_games"] is True
    assert guest_client.get("/api/games/capabilities").json()["can_create_games"] is False
    host = create_game(host_client, name="Hana", room_name="Friday")
    room = guest_client.get("/api/games/joinable").json()["rooms"][0]
    guest = join_game(guest_client, room["room_code"], "Ben")
    mine = ok(call(host_client, "POST", host, "/seats"), 201)["seat"]["player_id"]
    theirs = ok(call(host_client, "POST", host, "/seats"), 201)["seat"]["player_id"]
    ok(call(host_client, "PUT", host, f"/seats/{mine}/owner", json={"participant_id": host["participant"]["participant_id"]}))
    ok(call(host_client, "PUT", host, f"/seats/{theirs}/owner", json={"participant_id": guest["participant"]["participant_id"]}))
    assert state(guest_client, guest).json()["start_readiness"]["ready"] is True
    ok(call(host_client, "POST", host, "/start"))
    ok(call(host_client, "POST", host, "/commands", json={"command": "pass_turn"}))
    ok(call(guest_client, "POST", host, "/commands", guest, json={"command": "pass_turn"}))
    ok(call(host_client, "POST", host, "/commands", json={"command": "finish_game"}))
    results = state(guest_client, guest).json()["results"]
    ok(call(host_client, "POST", host, "/close"))

    assert results["reason"] == "completed" and results["engine"]["turns_passed"] == 2
    assert state(host_client, host).status_code == 403
    assert len(app.state.services.registry) == 0 and guest_client.get("/api/games/joinable").json() == {"rooms": []}


# -- authentication and disclosure on the new routes ------------------------------------------------------------------


def new_routes(game_id):
    base = f"/api/games/{game_id}"
    return [
        ("post", f"{base}/seats", {}),
        ("delete", f"{base}/seats/p1", {}),
        ("put", f"{base}/seats/p1/owner", {"json": {"participant_id": "x"}}),
        ("delete", f"{base}/seats/p1/owner", {}),
        ("post", f"{base}/start", {}),
        ("post", f"{base}/abort", {}),
        ("post", f"{base}/commands", {"json": {"command": "pass_turn"}}),
    ]


def test_every_new_route_answers_a_stranger_identically_for_real_and_unknown_games(lobby):
    client, host, guest = lobby
    answers = []
    for game_id in (host["game_id"], "f" * 32):
        for method, path, kwargs in new_routes(game_id):
            response = getattr(client, method)(path, headers={TOKEN: "stranger", REVISION: "0"}, **kwargs)
            assert response.status_code == 403, path
            answers.append(response.text)

    assert len(set(answers)) == 1


def test_a_missing_token_is_401_on_every_new_route(lobby):
    client, host, guest = lobby

    for method, path, kwargs in new_routes(host["game_id"]):
        response = getattr(client, method)(path, **kwargs)
        assert (response.status_code, code(response)) == (401, "missing_credential"), path


def test_authentication_is_checked_before_the_body_so_a_stranger_learns_nothing_about_the_schema(lobby):
    client, host, guest = lobby

    response = client.post(url(host, "/commands"), json={"garbage": True}, headers={TOKEN: "stranger", REVISION: "0"})

    assert response.status_code == 403


def test_every_new_route_needs_application_authentication_when_enabled():
    class Strict:
        def authenticate(self, headers):
            raise AuthenticationRequired()

    client = client_for(make_app(app_auth="required", authenticator=Strict()))

    for method, path, kwargs in new_routes("a" * 32):
        response = getattr(client, method)(path, **kwargs)
        assert (response.status_code, code(response)) == (401, "application_authentication_required"), path


def test_a_participant_of_one_game_has_no_authority_in_another(client):
    first = create_game(client, name="Hana")
    second = create_game(client, name="Ivo")

    response = client.post(url(second, "/seats"), headers=auth(first["participant_token"], 0))

    assert response.status_code == 403 and code(response) == "invalid_credential"
    assert state(client, second).json()["seats"] == []


def test_new_responses_carry_no_tokens_and_are_not_cacheable(lobby):
    client, host, guest = lobby
    tokens = (host["participant_token"], guest["participant_token"])
    responses = [
        call(client, "POST", host, "/seats"),
        call(client, "POST", host, "/start"),  # refused
        call(client, "POST", host, "/commands", json={"command": "nope"}),
        client.get("/api/games/capabilities"),
    ]

    for response in responses:
        assert response.headers["cache-control"] == "no-store"
        assert not any(token in response.text or token in str(response.headers) for token in tokens)


# -- concurrency -------------------------------------------------------------------------------------------------------------


def test_concurrent_commands_with_the_same_revision_let_exactly_one_win(lobby):
    client, host, guest = lobby
    running(client, host, guest)
    app = client.app
    revision = state(client, host).json()["revision"]
    results, barrier = [], threading.Barrier(8)

    def worker():
        own = client_for(app.app if hasattr(app, "app") else app)
        barrier.wait()
        response = own.post(
            url(host, "/commands"), json={"command": "pass_turn"}, headers=auth(host["participant_token"], revision)
        )
        results.append((response.status_code, response.json()))

    threads = [threading.Thread(target=worker) for _ in range(8)]
    [t.start() for t in threads]
    [t.join(timeout=60) for t in threads]

    statuses = sorted(status for status, _ in results)
    assert statuses == [200] + [409] * 7
    assert {body["error"]["code"] for status, body in results if status == 409} == {"revision_conflict"}
    view = state(client, host).json()
    assert view["revision"] == revision + 1 and view["game"]["turns_passed"] == 1


def test_concurrent_seat_additions_never_exceed_the_limit_or_reuse_identifiers(lobby):
    client, host, guest = lobby
    app = client.app
    maximum = state(client, host).json()["seat_limits"]["maximum"]
    barrier, results = threading.Barrier(12), []

    def worker():
        own = client_for(app.app if hasattr(app, "app") else app)
        barrier.wait()
        for _ in range(20):  # retry on conflicts: the revision moves under us
            current = own.get(url(host, "/state"), headers=auth(host["participant_token"])).json()["revision"]
            response = own.post(url(host, "/seats"), headers=auth(host["participant_token"], current))
            if response.status_code in (201, 409) and not (
                response.status_code == 409 and response.json()["error"]["code"] == "revision_conflict"
            ):
                results.append(response)
                return

    threads = [threading.Thread(target=worker) for _ in range(12)]
    [t.start() for t in threads]
    [t.join(timeout=120) for t in threads]

    ids = [s["player_id"] for s in seats_of(client, host)]
    assert len(ids) == len(set(ids)) == maximum
    assert sorted(r.status_code for r in results).count(201) == maximum


def test_the_public_interface_cannot_finish_a_game(lobby):
    client, host, guest = lobby
    running(client, host, guest)

    for who in (host, guest):
        response = call(client, "POST", host, "/commands", who, json={"command": "finish_game"})
        assert (response.status_code, code(response)) == (404, "unknown_command")

    view = state(client, host).json()
    assert view["lifecycle"] == "in_game"
    assert view["interaction"] == state(client, guest).json()["interaction"]
    assert view["interaction"]["turn_owner"] == view["interaction"]["control_owner"]


def test_a_control_transfer_over_http(lobby):
    client, host, guest = lobby
    mine, theirs = running(client, host, guest)
    offered = state(client, host).json()["interaction"]["decision"]["choices"]
    request = next(c for c in offered if c["command"] == "test_request")
    assert request["payload"] == {"player_id": theirs}

    ok(call(client, "POST", host, "/commands", json={"command": request["command"], "payload": request["payload"]}))
    view = state(client, guest).json()
    assert (view["interaction"]["turn_owner"], view["interaction"]["control_owner"]) == (mine, theirs)
    assert view["available_commands"] == ["test_response"]
    blocked = call(client, "POST", host, "/commands", json={"command": "pass_turn"})
    assert (blocked.status_code, code(blocked)) == (403, "command_not_allowed")

    ok(call(client, "POST", host, "/commands", guest, json={"command": "test_response"}))
    assert state(client, host).json()["interaction"]["control_owner"] == mine
