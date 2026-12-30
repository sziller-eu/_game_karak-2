"""Safety rules (acceptance tests C2 and C5, network part)."""

from __future__ import annotations

import pytest

from karak2.core.deployment import ConfigError, DeploymentMode, load_deployment_config
from karak2.core.network import (
    is_loopback_host,
    normalize_base_path,
    normalize_origin,
    parse_port,
    validate_bind_host,
)


def load(**values: str):
    overrides = {"KARAK2_APP_AUTH": "disabled", **{f"KARAK2_{k.upper()}": v for k, v in values.items()}}
    return load_deployment_config(environ={}, overrides=overrides)


def test_exactly_one_worker_is_allowed():
    with pytest.raises(ConfigError, match="must be 1"):
        load(workers="2")
    with pytest.raises(ConfigError, match="must be 1"):
        load(workers="0")


@pytest.mark.parametrize("host", ["0.0.0.0", "192.0.2.10", "::", "example.invalid"])
def test_non_loopback_bind_requires_trusted_lan_mode(host):
    with pytest.raises(ConfigError, match="trusted_lan"):
        load(host=host)
    assert load(host=host, deployment_mode="trusted_lan").host == host


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1", "[::1]"])
def test_loopback_bind_is_always_allowed(host):
    assert load(host=host).mode is DeploymentMode.STANDALONE_LOCAL
    assert load(host=host, deployment_mode="trusted_lan").mode is DeploymentMode.TRUSTED_LAN


def test_central_hosted_is_not_available_yet():
    with pytest.raises(ConfigError, match="must be one of: standalone_local, trusted_lan"):
        load(deployment_mode="central_hosted")


def test_mode_is_case_insensitive_but_must_be_known():
    assert load(deployment_mode="Trusted_LAN").mode is DeploymentMode.TRUSTED_LAN
    with pytest.raises(ConfigError, match="KARAK2_DEPLOYMENT_MODE"):
        load(deployment_mode="public")


@pytest.mark.parametrize("value", ["", "abc", "0", "65536", "-1", "80.5", "１２"])
def test_invalid_ports_are_rejected(value):
    with pytest.raises(ConfigError, match="KARAK2_PORT"):
        load(port=value)


@pytest.mark.parametrize("value", ["", "a b", "http://host", "host/path", "a@b"])
def test_invalid_hosts_are_rejected(value):
    with pytest.raises(ConfigError, match="KARAK2_HOST"):
        load(host=value)


@pytest.mark.parametrize("value", ["", "-leading", "has space", "x" * 65, "slash/name"])
def test_invalid_instance_names_are_rejected(value):
    with pytest.raises(ConfigError, match="KARAK2_INSTANCE_NAME"):
        load(instance_name=value)


@pytest.mark.parametrize("value", ["maybe", "2", "tru"])
def test_booleans_are_strict(value):
    with pytest.raises(ConfigError, match="KARAK2_RELOAD"):
        load(reload=value)


@pytest.mark.parametrize("value, expected", [("1", True), ("YES", True), ("on", True), ("0", False), ("Off", False)])
def test_boolean_spellings(value, expected):
    assert load(reload=value).reload is expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("http://192.0.2.10:8002", "http://192.0.2.10:8002"),
        ("HTTP://Example.Invalid:8002/", "http://example.invalid:8002"),
        ("https://games.example.invalid", "https://games.example.invalid"),
        ("http://[2001:db8::1]:8002", "http://[2001:db8::1]:8002"),
    ],
)
def test_origins_are_normalised(raw, expected):
    assert normalize_origin(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "ftp://host",
        "host:8002",
        "http://user:pw@host",
        "http://user@host",
        "http://host/karak2",
        "http://host?x=1",
        "http://host#frag",
        "http://0.0.0.0:8002",
        "http://[::]:8002",
        "http://host:99999",
    ],
)
def test_unsafe_or_prefixed_origins_are_rejected(raw):
    with pytest.raises(ValueError):
        normalize_origin(raw)


def test_empty_origin_means_not_set():
    assert load(advertised_origin="").advertised_origin is None
    assert load(advertised_origin="   ").advertised_origin is None


@pytest.mark.parametrize(
    "raw, expected",
    [("", ""), ("/", ""), ("karak2", "/karak2"), ("/karak2/", "/karak2"), ("/games/karak2", "/games/karak2")],
)
def test_base_paths_are_normalised(raw, expected):
    assert normalize_base_path(raw) == expected


@pytest.mark.parametrize(
    "raw", ["https://x.invalid/a", "/a?x=1", "/a#b", "/a//b", "/a/../b", "/a/./b", "/a b", "/a\\b", "/%2e%2e"]
)
def test_unsafe_base_paths_are_rejected(raw):
    with pytest.raises(ValueError):
        normalize_base_path(raw)


def test_origin_and_base_path_are_independent_settings():
    config = load(
        deployment_mode="trusted_lan",
        host="0.0.0.0",
        advertised_origin="http://192.0.2.10:8002",
        public_base_path="/games/karak2",
    )

    assert config.advertised_origin == "http://192.0.2.10:8002"
    assert config.public_base_path == "/games/karak2"
    assert config.browser_url == "http://192.0.2.10:8002/games/karak2"


def test_browser_url_falls_back_to_a_reachable_local_address():
    assert load().browser_url == "http://127.0.0.1:8002"
    lan = load(deployment_mode="trusted_lan", host="0.0.0.0", port="9000")
    assert lan.browser_url == "http://127.0.0.1:9000"
    assert load(host="::1").bind_url == "http://[::1]:8002"


def test_origin_in_configuration_may_not_carry_a_prefix():
    with pytest.raises(ConfigError, match="KARAK2_ADVERTISED_ORIGIN"):
        load(advertised_origin="https://games.example.invalid/karak2")


def test_safe_dict_lists_every_setting_and_no_extras():
    data = load().to_safe_dict()

    assert set(data) == {
        "instance_name", "mode", "host", "port", "workers", "reload", "advertised_origin", "public_base_path",
        "app_auth", "app_auth_provider", "game_creation", "engine_id", "artwork",
    }


def test_network_helpers_directly():
    assert is_loopback_host("127.0.0.2") and is_loopback_host("LOCALHOST")
    assert not is_loopback_host("0.0.0.0") and not is_loopback_host("192.0.2.1")
    assert validate_bind_host(" [::1] ") == "::1"
    assert parse_port(" 8002 ") == 8002
