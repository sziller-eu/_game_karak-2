"""Configuration precedence and file parsing (acceptance test C1)."""

from __future__ import annotations

import pytest

from karak2.core.deployment import (
    CONFIG_FILE_KEY,
    ConfigError,
    DeploymentMode,
    load_config_file_values,
    load_deployment_config,
    unrecognized_environment_keys,
)


BASE = {"KARAK2_APP_AUTH": "disabled"}  # application authentication has no default


def test_defaults_are_safe_and_local():
    config = load_deployment_config(environ=BASE)

    assert config.mode is DeploymentMode.STANDALONE_LOCAL
    assert config.host == "127.0.0.1"
    assert config.port == 8002
    assert config.workers == 1
    assert config.reload is False
    assert config.advertised_origin is None
    assert config.public_base_path == ""
    assert config.instance_name == "karak2-local"
    assert config.game_creation.value == "local_operator"
    assert config.engine_id == "registry_board" and config.app_auth_provider is None


def test_precedence_defaults_file_environment_overrides(write_config):
    path = write_config(
        "KARAK2_PORT=9001\nKARAK2_INSTANCE_NAME=from-file\nKARAK2_PUBLIC_BASE_PATH=/from-file\n"
    )
    environ = {**BASE, CONFIG_FILE_KEY: str(path), "KARAK2_PORT": "9002", "KARAK2_INSTANCE_NAME": "from-env"}
    overrides = {"KARAK2_PORT": "9003"}

    config = load_deployment_config(environ=environ, overrides=overrides)

    assert config.port == 9003  # override beats environment and file
    assert config.instance_name == "from-env"  # environment beats file
    assert config.public_base_path == "/from-file"  # file beats default
    assert config.host == "127.0.0.1"  # default survives


def test_config_file_selected_by_override_beats_environment_selection(write_config):
    env_file = write_config("KARAK2_PORT=9001\n", "env.env")
    cli_file = write_config("KARAK2_PORT=9005\n", "cli.env")

    config = load_deployment_config(
        environ={**BASE, CONFIG_FILE_KEY: str(env_file)},
        overrides={CONFIG_FILE_KEY: str(cli_file)},
    )

    assert config.port == 9005


def test_file_syntax_comments_export_and_quotes(write_config):
    path = write_config(
        "# comment\n\nexport KARAK2_INSTANCE_NAME='quoted-name'\nKARAK2_PORT = 9100\n"
        'KARAK2_PUBLIC_BASE_PATH="/quoted"\n'
    )

    values = load_config_file_values(path)

    assert values == {
        "KARAK2_INSTANCE_NAME": "quoted-name",
        "KARAK2_PORT": "9100",
        "KARAK2_PUBLIC_BASE_PATH": "/quoted",
    }


def test_foreign_keys_in_file_are_syntax_checked_but_ignored(write_config):
    path = write_config("AUTH_SOMETHING=value\nKARAK2_PORT=9100\n")

    assert load_config_file_values(path) == {"KARAK2_PORT": "9100"}


@pytest.mark.parametrize(
    "text, fragment",
    [
        ("KARAK2_PROT=9000\n", "unknown setting KARAK2_PROT"),
        ("not a setting\n", "expected KEY=VALUE"),
        ("1BAD=x\n", "malformed key"),
        (f"{CONFIG_FILE_KEY}=/elsewhere.env\n", "cannot be set inside"),
    ],
)
def test_malformed_or_unknown_file_content_fails_clearly(write_config, text, fragment):
    path = write_config(text)

    with pytest.raises(ConfigError, match=fragment):
        load_config_file_values(path)


def test_missing_config_file_fails_clearly(tmp_path):
    with pytest.raises(ConfigError, match="does not exist"):
        load_deployment_config(environ={**BASE, CONFIG_FILE_KEY: str(tmp_path / "absent.env")})


def test_errors_name_the_offending_setting(write_config):
    path = write_config("KARAK2_PORT=not-a-number\n")

    with pytest.raises(ConfigError, match="KARAK2_PORT"):
        load_deployment_config(environ={**BASE, CONFIG_FILE_KEY: str(path)})


def test_unknown_override_is_rejected():
    with pytest.raises(ConfigError, match="Unknown override"):
        load_deployment_config(environ=BASE, overrides={"KARAK2_NOPE": "1"})


def test_unrecognized_environment_names_are_reported_not_fatal():
    environ = {**BASE, "KARAK2_PORT": "9000", "KARAK2_PROT": "9001", "UNRELATED": "x"}

    assert unrecognized_environment_keys(environ) == ["KARAK2_PROT"]
    assert load_deployment_config(environ=environ).port == 9000


def test_process_environment_is_used_when_no_mapping_is_given(monkeypatch):
    monkeypatch.setenv("KARAK2_PORT", "9123")
    monkeypatch.setenv("KARAK2_APP_AUTH", "disabled")

    assert load_deployment_config().port == 9123


@pytest.mark.parametrize("name", ["config/karak2.example.env", "config/profiles/local-pc.example.env"])
def test_shipped_standalone_examples_validate(name):
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    config = load_deployment_config(environ={CONFIG_FILE_KEY: str(root / name)})

    assert config.mode is DeploymentMode.STANDALONE_LOCAL


def test_shipped_trusted_lan_profile_validates():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    config = load_deployment_config(
        environ={CONFIG_FILE_KEY: str(root / "config/profiles/trusted-lan.example.env")}
    )

    assert config.mode is DeploymentMode.TRUSTED_LAN
    assert config.host == "0.0.0.0"
