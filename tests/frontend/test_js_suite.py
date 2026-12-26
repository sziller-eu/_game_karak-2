"""Runs the JavaScript tests with Node's built-in test runner, when Node is available.

Node.js is a development tool only. The application, the wheel and the server never need it,
so this test is skipped (not failed) where Node is not installed. Set ``NODE_BINARY`` to a Node
executable that is not on ``PATH``.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent


def _node() -> str | None:
    configured = os.environ.get("NODE_BINARY")
    if configured:
        return configured if Path(configured).is_file() else None
    return shutil.which("node")


def test_the_javascript_suite_passes():
    node = _node()
    if node is None:
        pytest.skip("Node.js not found (development tool only; set NODE_BINARY to use one outside PATH)")
    files = sorted(str(p) for p in HERE.glob("*.test.mjs"))
    assert files, "no JavaScript tests found"

    result = subprocess.run([node, "--test", *files], capture_output=True, text=True, timeout=300, cwd=HERE)

    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-2000:]
    assert "# fail 0" in result.stdout
