"""Application authentication: independent of participant tokens and seat authority; fails closed."""

from __future__ import annotations

import pytest
from http_helpers import TOKEN, auth, client_for, config, create_game, error_of, local_client, make_app

from karak2 import auth as auth_module
from karak2.app import create_app
from karak2.auth import (
    ApplicationAuthenticator,
    AuthenticationRejected,
    AuthenticationRequired,
    DisabledAuthenticator,
    Principal,
    build_authenticator,
)
from karak2.core.deployment import ConfigError, load_deployment_config
from karak2.web.services import build_services

GOOD = {"Authorization": "Bearer good"}


class Bearer:
    """A stand-in provider used only by tests: accepts the literal credential ``good``."""

    def authenticate(self, headers):
        value = headers.get("authorization")
        if value is None:
            raise AuthenticationRequired()
        if value != "Bearer good":
            raise AuthenticationRejected()
        return Principal(subject="alice", authenticated=True)


def required_client(authenticator=None, **kwargs):
    app = make_app(app_auth="required", authenticator=authenticator or Bearer())
    return client_for(app, **kwargs), app


SESSION_ROUTES = [
    ("post", "/api/games", {"json": {"participation_mode": "hotseat", "display_name": "Hana"}}),
    ("get", "/api/games/joinable", {}),
    ("post", "/api/games/join", {"json": {"room_code": "ABCDEF", "display_name": "Ben"}}),
    ("get", f"/api/games/{'a' * 32}/state", {}),
    ("post", f"/api/games/{'a' * 32}/leave", {}),
    ("post", f"/api/games/{'a' * 32}/close", {}),
]


@pytest.mark.parametrize("method, path, kwargs", SESSION_ROUTES, ids=lambda v: v if isinstance(v, str) else "")
def test_every_session_route_requires_application_authentication_when_enabled(method, path, kwargs):
    client, app = required_client()

    missing = getattr(client, method)(path, **kwargs)
    wrong = getattr(client, method)(path, headers={"Authorization": "Bearer bad"}, **kwargs)

    assert (missing.status_code, error_of(missing)["code"]) == (401, "application_authentication_required")
    assert (wrong.status_code, error_of(wrong)["code"]) == (403, "application_access_denied")
    assert len(app.state.services.registry) == 0


def test_health_stays_open_without_application_authentication():
    client, _ = required_client()

    assert client.get("/api/health").status_code == 200


def test_application_authentication_is_checked_before_the_body_is_validated():
    client, _ = required_client()

    response = client.post("/api/games", json={"nonsense": True})

    assert response.status_code == 401  # an anonymous caller learns nothing about the request schema


def test_a_valid_participant_token_does_not_replace_application_authentication():
    app = make_app(app_auth="required", authenticator=Bearer())
    client = client_for(app)
    created = client.post("/api/games", json={"participation_mode": "multiplayer", "display_name": "Hana"}, headers=GOOD)
    host = created.json()

    without_app_credentials = client.get(f"/api/games/{host['game_id']}/state", headers={TOKEN: host["participant_token"]})
    with_both = client.get(f"/api/games/{host['game_id']}/state", headers={**GOOD, TOKEN: host["participant_token"]})

    assert created.status_code == 201
    assert without_app_credentials.status_code == 401
    assert with_both.status_code == 200


def test_application_credentials_alone_never_grant_access_to_a_game():
    client, _ = required_client()
    host = client.post("/api/games", json={"participation_mode": "multiplayer", "display_name": "Hana"}, headers=GOOD).json()

    without_token = client.get(f"/api/games/{host['game_id']}/state", headers=GOOD)
    wrong_token = client.get(f"/api/games/{host['game_id']}/state", headers={**GOOD, TOKEN: "wrong"})

    assert (without_token.status_code, error_of(without_token)["code"]) == (401, "missing_credential")
    assert (wrong_token.status_code, error_of(wrong_token)["code"]) == (403, "invalid_credential")


def test_player_authority_is_independent_of_both_credentials():
    client, _ = required_client()
    host = client.post("/api/games", json={"participation_mode": "multiplayer", "display_name": "Hana"}, headers=GOOD).json()
    ben = client.post(
        "/api/games/join", json={"room_code": host["room_code"], "display_name": "Ben"}, headers=GOOD
    ).json()

    refused = client.post(
        f"/api/games/{host['game_id']}/close", headers={**GOOD, **auth(ben["participant_token"], 1)}
    )

    assert (refused.status_code, error_of(refused)["code"]) == (403, "host_only")  # both credentials valid, still no authority


def test_with_authentication_disabled_participant_authentication_is_still_mandatory():
    client = local_client()
    host = create_game(client)
    url = f"/api/games/{host['game_id']}/state"

    assert client.get(url).status_code == 401
    assert client.get(url, headers={TOKEN: "wrong"}).status_code == 403
    assert client.get(url, headers={TOKEN: host["participant_token"]}).status_code == 200


def test_the_principal_is_made_available_to_the_policy_not_to_the_runtime():
    seen = []

    class Recording:
        def permits(self, client, principal):
            seen.append(principal)
            return True

    app = make_app(app_auth="required", authenticator=Bearer(), creation_policy=Recording())
    client_for(app).post(
        "/api/games", json={"participation_mode": "hotseat", "display_name": "Hana"}, headers=GOOD
    )

    assert seen == [Principal("alice", True)]


# -- a failing provider is never "allowed" ----------------------------------------------------


@pytest.mark.parametrize(
    "behaviour",
    [
        lambda headers: (_ for _ in ()).throw(RuntimeError("boom")),
        lambda headers: (_ for _ in ()).throw(KeyError("x")),
        lambda headers: None,
        lambda headers: True,
        lambda headers: "alice",
        lambda headers: {"subject": "alice"},
    ],
    ids=["raises-runtime", "raises-key", "returns-none", "returns-true", "returns-str", "returns-dict"],
)
def test_a_misbehaving_provider_yields_503_and_never_lets_a_request_through(behaviour):
    class Misbehaving:
        authenticate = staticmethod(behaviour)

    client, app = required_client(Misbehaving(), raise_server_exceptions=False)

    for method, path, kwargs in SESSION_ROUTES:
        response = getattr(client, method)(path, headers=GOOD, **kwargs)
        assert (response.status_code, error_of(response)["code"]) == (503, "authentication_unavailable"), path
    assert len(app.state.services.registry) == 0


# -- startup fails closed ------------------------------------------------------------------------


def test_required_authentication_without_a_provider_refuses_to_build_the_application():
    cfg = config(app_auth="required")

    with pytest.raises(ConfigError, match="needs KARAK2_APP_AUTH_PROVIDER"):
        build_services(cfg)
    with pytest.raises(ConfigError):
        create_app(cfg)


def test_an_unknown_provider_refuses_to_build_the_application():
    cfg = config(app_auth="required", app_auth_provider="shmc")

    with pytest.raises(ConfigError, match="Unknown application authentication provider 'shmc'"):
        create_app(cfg)


def test_a_provider_that_cannot_initialise_refuses_to_build_the_application():
    def factory(cfg):
        raise OSError("key file /srv/secret.pem not readable")

    cfg = config(app_auth="required", app_auth_provider="demo")

    with pytest.raises(ConfigError, match="could not be initialised") as err:
        build_services(cfg, providers={"demo": factory})
    assert "secret.pem" not in str(err.value)  # the underlying text is not copied into the message


def test_a_provider_without_an_authenticate_method_refuses_to_build_the_application():
    cfg = config(app_auth="required", app_auth_provider="demo")

    with pytest.raises(ConfigError, match="no authenticate"):
        build_services(cfg, providers={"demo": lambda cfg: object()})


def test_a_registered_provider_is_used():
    cfg = config(app_auth="required", app_auth_provider="demo")
    client = client_for(create_app(cfg, services=build_services(cfg, providers={"demo": lambda cfg: Bearer()})))

    assert client.get("/api/games/joinable").status_code == 401
    assert client.get("/api/games/joinable", headers=GOOD).status_code == 200


def test_an_injected_authenticator_cannot_be_combined_with_disabled_authentication():
    with pytest.raises(ConfigError, match="KARAK2_APP_AUTH=disabled"):
        build_services(config(app_auth="disabled"), authenticator=Bearer())


def test_disabled_is_only_ever_produced_by_an_explicit_disabled_setting():
    assert isinstance(build_authenticator(config(app_auth="disabled")), DisabledAuthenticator)
    for cfg in (config(app_auth="required"), config(app_auth="required", app_auth_provider="nope")):
        with pytest.raises(ConfigError):
            build_authenticator(cfg)


def test_no_provider_ships_and_none_is_silently_registered():
    assert auth_module.PROVIDERS == {}


def test_the_application_cannot_be_created_from_an_environment_that_lacks_the_setting(monkeypatch):
    monkeypatch.delenv("KARAK2_APP_AUTH", raising=False)

    with pytest.raises(ConfigError, match="must be set explicitly"):
        create_app()


@pytest.mark.parametrize("value", ["", "off", "none", "false", "0", "optional"])
def test_no_misspelling_of_the_setting_ever_yields_an_open_application(value, monkeypatch):
    monkeypatch.setenv("KARAK2_APP_AUTH", value)

    with pytest.raises(ConfigError):
        create_app()


def test_a_provider_is_given_headers_only_and_may_not_see_the_body_or_tokens():
    seen = {}

    class Spy:
        def authenticate(self, headers):
            seen["headers"] = dict(headers)
            return Principal("alice", True)

    client, _ = required_client(Spy())
    client.post("/api/games", json={"participation_mode": "hotseat", "display_name": "Hana"}, headers=GOOD)

    assert set(seen) == {"headers"} and "display_name" not in str(seen)


def test_the_protocol_is_satisfied_structurally():
    assert isinstance(Bearer(), object) and callable(Bearer().authenticate)
    _: ApplicationAuthenticator = Bearer()
    assert load_deployment_config(environ={"KARAK2_APP_AUTH": "required"}).app_auth_provider is None
