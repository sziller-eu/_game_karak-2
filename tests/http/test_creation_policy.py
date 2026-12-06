"""Who may create games. Forwarded headers must never grant local-operator authority."""

from __future__ import annotations

import pytest
from http_helpers import client_for, config, create_game, error_of, join_game, make_app

from karak2.auth import AuthenticationRejected, AuthenticationRequired, Principal
from karak2.policy import (
    ClientContext,
    LocalOperatorPolicy,
    OpenPolicy,
    build_creation_policy,
    carries_forwarding_headers,
)

ANON = Principal("anonymous", False)
BODY = {"participation_mode": "multiplayer", "display_name": "Hana"}
# TEST-NET addresses (RFC 5737) and loopback forms
REMOTE = "192.0.2.50"
LOOPBACK = ["127.0.0.1", "127.0.0.2", "::1", "::ffff:127.0.0.1"]
FORWARDING = [
    "X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "X-Forwarded-Port", "X-Forwarded-Prefix",
    "X-Forwarded-Anything", "x-forwarded-for", "X-FORWARDED-FOR", "Forwarded", "Via", "X-Real-IP", "X-Client-IP",
    "True-Client-IP", "CF-Connecting-IP", "Fastly-Client-IP", "X-Original-Forwarded-For", "X-Cluster-Client-IP",
    "X-Originating-IP",
]


def decide(address, headers=None, policy=None) -> bool:
    return (policy or LocalOperatorPolicy()).permits(ClientContext(address, headers or {}), ANON)


# -- the policy in isolation -----------------------------------------------------------


@pytest.mark.parametrize("address", LOOPBACK)
def test_a_direct_loopback_client_may_create(address):
    assert decide(address) is True


@pytest.mark.parametrize("address", [REMOTE, "198.51.100.7", "203.0.113.9", "2001:db8::1", "0.0.0.0", "localhost", "", "testclient", None])
def test_anything_else_may_not_create(address):
    assert decide(address) is False


@pytest.mark.parametrize("header", FORWARDING)
@pytest.mark.parametrize("address", ["127.0.0.1", "::1"])
def test_a_forwarding_header_removes_local_operator_authority_even_from_loopback(header, address):
    assert decide(address, {header: "127.0.0.1"}) is False
    assert decide(address, {header: ""}) is False  # presence alone is enough
    assert carries_forwarding_headers({header: "x"}) is True


@pytest.mark.parametrize("header", FORWARDING)
def test_forwarded_headers_cannot_make_a_remote_client_local(header):
    assert decide(REMOTE, {header: "127.0.0.1"}) is False


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer x"}, {"X-Karak2-Participant-Token": "t"}, {"User-Agent": "x"}])
def test_unrelated_headers_do_not_matter(headers):
    assert decide("127.0.0.1", headers) is True


def test_the_open_policy_allows_every_client():
    for address in (REMOTE, "127.0.0.1", None):
        assert decide(address, {"X-Forwarded-For": "1.2.3.4"}, OpenPolicy()) is True


def test_the_policy_is_chosen_by_configuration():
    assert isinstance(build_creation_policy(config()), LocalOperatorPolicy)
    lan = config(deployment_mode="trusted_lan", host="0.0.0.0", game_creation="open")
    assert isinstance(build_creation_policy(lan), OpenPolicy)


# -- through HTTP --------------------------------------------------------------------------


def test_the_local_operator_creates_and_a_remote_client_may_not():
    app = make_app()

    created = client_for(app, "127.0.0.1").post("/api/games", json=BODY)
    refused = client_for(app, REMOTE).post("/api/games", json=BODY)

    assert created.status_code == 201
    assert (refused.status_code, error_of(refused)["code"]) == (403, "creation_not_permitted")
    assert len(app.state.services.registry) == 1


def test_a_remote_client_may_still_discover_and_join_but_not_create():
    app = make_app()
    host = create_game(client_for(app, "127.0.0.1"))
    remote = client_for(app, REMOTE)

    assert remote.get("/api/games/joinable").json()["rooms"][0]["room_code"] == host["room_code"]
    assert join_game(remote, host["room_code"], "Ben")["game_id"] == host["game_id"]
    assert remote.post("/api/games", json=BODY).status_code == 403


@pytest.mark.parametrize("header", ["X-Forwarded-For", "X-Real-IP", "Forwarded", "Via"])
def test_a_forged_forwarding_header_does_not_turn_a_remote_client_into_the_operator(header):
    app = make_app()

    response = client_for(app, REMOTE).post("/api/games", json=BODY, headers={header: "127.0.0.1"})

    assert response.status_code == 403 and len(app.state.services.registry) == 0


@pytest.mark.parametrize("header", ["X-Forwarded-For", "X-Forwarded-Host", "Forwarded", "X-Real-IP"])
def test_a_request_that_arrives_through_a_proxy_on_this_machine_is_not_the_operator(header):
    """Behind a reverse proxy the peer is always loopback; loopback alone proves nothing."""

    app = make_app()

    response = client_for(app, "127.0.0.1").post("/api/games", json=BODY, headers={header: REMOTE})

    assert (response.status_code, error_of(response)["code"]) == (403, "creation_not_permitted")


def test_an_unknown_peer_address_is_refused():
    assert client_for(make_app(), None).post("/api/games", json=BODY).status_code == 403


def test_the_policy_is_evaluated_before_the_body_is_validated():
    response = client_for(make_app(), REMOTE).post("/api/games", json={"garbage": True})

    assert response.status_code == 403  # a stranger learns nothing about the request schema


def test_open_creation_in_a_trusted_lan_lets_remote_clients_create():
    app = make_app(deployment_mode="trusted_lan", host="0.0.0.0", game_creation="open")

    assert client_for(app, REMOTE).post("/api/games", json=BODY).status_code == 201
    assert client_for(app, REMOTE).post("/api/games", json=BODY, headers={"X-Forwarded-For": "x"}).status_code == 201


def test_the_default_trusted_lan_policy_still_reserves_creation_for_the_operator():
    app = make_app(deployment_mode="trusted_lan", host="0.0.0.0")

    assert client_for(app, REMOTE).post("/api/games", json=BODY).status_code == 403
    assert client_for(app, "127.0.0.1").post("/api/games", json=BODY).status_code == 201


def test_creation_policy_and_application_authentication_are_independent_gates():
    class Bearer:
        def authenticate(self, headers):
            if headers.get("authorization") == "Bearer good":
                return Principal("alice", True)
            raise AuthenticationRequired() if "authorization" not in headers else AuthenticationRejected()

    app = make_app(app_auth="required", authenticator=Bearer())
    good = {"Authorization": "Bearer good"}

    local_ok = client_for(app, "127.0.0.1").post("/api/games", json=BODY, headers=good)
    remote_authenticated = client_for(app, REMOTE).post("/api/games", json=BODY, headers=good)
    local_unauthenticated = client_for(app, "127.0.0.1").post("/api/games", json=BODY)

    assert local_ok.status_code == 201  # both gates passed
    assert error_of(remote_authenticated)["code"] == "creation_not_permitted"  # authenticated is not the operator
    assert error_of(local_unauthenticated)["code"] == "application_authentication_required"


def test_the_creation_policy_is_not_part_of_the_runtime():
    import karak2.runtime as runtime_package

    assert not hasattr(runtime_package, "LocalOperatorPolicy") and not hasattr(runtime_package, "GameCreationPolicy")
