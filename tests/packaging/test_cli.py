"""``karak2-server`` command line, without starting a server."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from karak2.cli import main
from karak2.core.deployment import CONFIG_FILE_KEY
from karak2.version import get_package_version


@pytest.fixture(autouse=True)
def explicit_app_auth(request, monkeypatch):
    """Application authentication has no default; tests not about it choose ``disabled``."""

    if "no_app_auth" not in request.keywords:
        monkeypatch.setenv("KARAK2_APP_AUTH", "disabled")


def test_check_config_prints_summary_and_exits_zero(capsys):
    assert main(["--check-config"]) == 0

    out = capsys.readouterr().out
    assert "Karak 2 server configuration" in out
    assert "mode     : standalone_local" in out
    assert "bind     : 127.0.0.1:8002" in out
    assert "process-local" in out


def test_version_flag(capsys):
    assert main(["--version"]) == 0

    assert capsys.readouterr().out.strip() == get_package_version()


def test_options_override_file_and_environment(write_config, monkeypatch, capsys):
    path = write_config("KARAK2_PORT=9001\nKARAK2_INSTANCE_NAME=from-file\n")
    monkeypatch.setenv("KARAK2_PORT", "9002")

    assert main(["--config", str(path), "--port", "9003", "--check-config"]) == 0

    out = capsys.readouterr().out
    assert "bind     : 127.0.0.1:9003" in out
    assert "instance : from-file" in out


def test_check_config_does_not_modify_the_environment(monkeypatch):
    monkeypatch.delenv("KARAK2_PORT", raising=False)

    main(["--port", "9100", "--check-config"])

    assert "KARAK2_PORT" not in os.environ


def test_missing_config_file_is_a_clean_error(tmp_path, capsys):
    assert main(["--config", str(tmp_path / "absent.env"), "--check-config"]) == 2

    err = capsys.readouterr().err
    assert "configuration error" in err and "does not exist" in err
    assert "Traceback" not in err


def test_unsafe_bind_is_refused_before_anything_starts(capsys):
    assert main(["--host", "0.0.0.0", "--check-config"]) == 2

    assert "trusted_lan" in capsys.readouterr().err


def test_unrecognized_environment_setting_warns_but_continues(monkeypatch, capsys):
    monkeypatch.setenv("KARAK2_PROT", "9000")

    assert main(["--check-config"]) == 0

    assert "KARAK2_PROT" in capsys.readouterr().err


def test_module_entry_point_runs_from_an_unrelated_directory(tmp_path):
    env = {key: value for key, value in os.environ.items() if not key.startswith("KARAK2_")}
    result = subprocess.run(
        [sys.executable, "-m", "karak2", "--check-config", "--app-auth", "disabled"],
        cwd=tmp_path,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "Karak 2 server configuration" in result.stdout


def test_explicit_config_file_key_is_not_an_environment_leak(write_config, capsys):
    path = write_config("KARAK2_PORT=9400\n")

    assert main(["--config", str(path), "--check-config"]) == 0

    assert CONFIG_FILE_KEY not in os.environ
    assert "bind     : 127.0.0.1:9400" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [["--port", "notanumber"], ["--bogus"]])
def test_usage_errors_exit_with_status_two(argv):
    with pytest.raises(SystemExit) as exc:
        main(argv)

    assert exc.value.code == 2


def test_base_path_note_is_printed_only_when_a_prefix_is_configured(write_config, capsys):
    main(["--check-config"])
    assert "reverse proxy" not in capsys.readouterr().out

    path = write_config("KARAK2_PUBLIC_BASE_PATH=/karak2\n")
    main(["--config", str(path), "--check-config"])
    out = capsys.readouterr().out
    assert "public   : http://127.0.0.1:8002/karak2/" in out
    assert "reverse proxy" in out
