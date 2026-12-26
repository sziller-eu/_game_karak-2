from __future__ import annotations

import os

import pytest


@pytest.fixture(autouse=True)
def isolated_karak2_environment(monkeypatch):
    """No KARAK2_* variable from the developer's shell may influence a test."""

    for key in list(os.environ):
        if key.startswith("KARAK2_"):
            monkeypatch.delenv(key)


@pytest.fixture
def write_config(tmp_path):
    def _write(text: str, name: str = "instance.env"):
        path = tmp_path / name
        path.write_text(text, encoding="utf-8")
        return path

    return _write


@pytest.fixture
def finishable_engine(monkeypatch):
    """Let applications built in a test use an engine whose game can be finished by a command."""

    from engines_for_tests import FinishableEngine

    monkeypatch.setattr("karak2.web.services.create_engine", lambda engine_id: FinishableEngine())
