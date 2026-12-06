"""Application authentication, game creation and game-module settings (Stage 01B-2)."""

from __future__ import annotations

import pytest

from karak2.cli import main
from karak2.core.deployment import (
    AppAuthMode,
    ConfigError,
    DeploymentMode,
    GameCreationMode,
    load_deployment_config,
)

pytestmark = pytest.mark.no_app_auth


def load(**values: str):
    return load_deployment_config(environ={}, overrides={f"KARAK2_{k.upper()}": v for k, v in values.items()})


def test_application_authentication_has_no_default():
    with pytest.raises(ConfigError, match="KARAK2_APP_AUTH must be set explicitly"):
        load_deployment_config(environ={})


@pytest.mark.parametrize("value", ["", " ", "off", "none", "false", "0", "no", "optional", "enabled", "disable", "auth", "true"])
def test_an_invalid_application_authentication_setting_never_enables_open_access(value):
    with pytest.raises(ConfigError, match="KARAK2_APP_AUTH: must be one of: disabled, required"):
        load(app_auth=value)


@pytest.mark.parametrize("value, mode", [("disabled", AppAuthMode.DISABLED), (" Required ", AppAuthMode.REQUIRED), ("DISABLED", AppAuthMode.DISABLED)])
def test_the_two_explicit_choices_are_accepted(value, mode):
    assert load(app_auth=value).app_auth is mode


def test_the_setting_is_taken_from_a_file_or_the_environment_too(write_config):
    path = write_config("KARAK2_APP_AUTH=disabled\n")

    assert load_deployment_config(environ={"KARAK2_CONFIG_FILE": str(path)}).app_auth is AppAuthMode.DISABLED
    assert load_deployment_config(environ={"KARAK2_APP_AUTH": "required"}).app_auth is AppAuthMode.REQUIRED


def test_a_config_file_that_forgets_the_setting_fails_rather_than_defaulting(write_config):
    path = write_config("KARAK2_PORT=9000\n")

    with pytest.raises(ConfigError, match="must be set explicitly"):
        load_deployment_config(environ={"KARAK2_CONFIG_FILE": str(path)})


def test_a_provider_name_with_disabled_authentication_is_refused_as_misleading():
    with pytest.raises(ConfigError, match="looks protected but is not"):
        load(app_auth="disabled", app_auth_provider="shmc")


@pytest.mark.parametrize("name", ["Shmc", "has space", "x" * 33, "1abc", "a-b", "a/b"])
def test_provider_names_are_restricted_identifiers(name):
    with pytest.raises(ConfigError, match="KARAK2_APP_AUTH_PROVIDER"):
        load(app_auth="required", app_auth_provider=name)


def test_required_authentication_accepts_a_provider_name_and_an_empty_one_means_none():
    assert load(app_auth="required", app_auth_provider="shmc").app_auth_provider == "shmc"
    assert load(app_auth="required", app_auth_provider="").app_auth_provider is None


def test_game_creation_defaults_to_the_local_operator():
    assert load(app_auth="disabled").game_creation is GameCreationMode.LOCAL_OPERATOR


@pytest.mark.parametrize("value", ["anyone", "", "everyone", "local"])
def test_unknown_creation_policies_are_refused(value):
    with pytest.raises(ConfigError, match="KARAK2_GAME_CREATION"):
        load(app_auth="disabled", game_creation=value)


def test_open_creation_is_an_opt_in_for_trusted_lan_only():
    lan = load(app_auth="disabled", game_creation="open", deployment_mode="trusted_lan", host="0.0.0.0")
    assert lan.game_creation is GameCreationMode.OPEN
    with pytest.raises(ConfigError, match="requires KARAK2_DEPLOYMENT_MODE=trusted_lan"):
        load(app_auth="disabled", game_creation="open")


def test_central_hosted_stays_unavailable_until_real_authentication_exists():
    with pytest.raises(ConfigError, match="standalone_local, trusted_lan"):
        load(app_auth="required", app_auth_provider="shmc", deployment_mode="central_hosted")


@pytest.mark.parametrize("value", ["Placeholder", "9x", "", "a b", "x" * 33])
def test_game_module_names_are_restricted_identifiers(value):
    with pytest.raises(ConfigError, match="KARAK2_ENGINE"):
        load(app_auth="disabled", engine=value)


def test_shipped_example_configurations_choose_authentication_explicitly():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2] / "config"
    for name in ("karak2.example.env", "profiles/local-pc.example.env", "profiles/trusted-lan.example.env"):
        text = (root / name).read_text(encoding="utf-8")
        assert "\nKARAK2_APP_AUTH=disabled\n" in "\n" + text, name
        assert load_deployment_config(environ={"KARAK2_CONFIG_FILE": str(root / name)}).app_auth is AppAuthMode.DISABLED


def test_the_trusted_lan_example_keeps_creation_with_the_local_operator():
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "config/profiles/trusted-lan.example.env"
    config = load_deployment_config(environ={"KARAK2_CONFIG_FILE": str(path)})

    assert config.mode is DeploymentMode.TRUSTED_LAN and config.game_creation is GameCreationMode.LOCAL_OPERATOR


# -- the command line fails explicitly too ------------------------------------------


def test_the_command_line_refuses_to_start_without_an_explicit_authentication_choice(capsys, monkeypatch):
    monkeypatch.delenv("KARAK2_APP_AUTH", raising=False)

    assert main(["--check-config"]) == 2

    assert "KARAK2_APP_AUTH must be set explicitly" in capsys.readouterr().err


def test_the_command_line_option_supplies_the_choice(capsys):
    assert main(["--check-config", "--app-auth", "disabled"]) == 0

    assert "app auth : disabled" in capsys.readouterr().out


def test_required_authentication_without_a_provider_stops_the_command_line(capsys):
    assert main(["--check-config", "--app-auth", "required"]) == 2

    err = capsys.readouterr().err
    assert "KARAK2_APP_AUTH_PROVIDER" in err and "refusing to start unauthenticated" in err


def test_an_unknown_provider_stops_the_command_line(capsys, monkeypatch):
    monkeypatch.setenv("KARAK2_APP_AUTH_PROVIDER", "shmc")

    assert main(["--check-config", "--app-auth", "required"]) == 2

    assert "Unknown application authentication provider" in capsys.readouterr().err


def test_an_unknown_game_module_stops_the_command_line(capsys, monkeypatch):
    monkeypatch.setenv("KARAK2_ENGINE", "nonexistent")

    assert main(["--check-config", "--app-auth", "disabled"]) == 2

    assert "unknown game module" in capsys.readouterr().err


def test_the_summary_warns_when_a_trusted_lan_runs_without_application_authentication(capsys):
    main(["--check-config", "--app-auth", "disabled", "--host", "0.0.0.0", "--config", str(__import__("pathlib").Path(__file__).resolve().parents[2] / "config/profiles/trusted-lan.example.env")])

    assert "application authentication is disabled" in capsys.readouterr().out
