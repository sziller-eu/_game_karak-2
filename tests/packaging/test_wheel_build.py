"""Clean build of the distribution and operation outside the source tree (K1, K2)."""

from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.packaging


@pytest.fixture(scope="module")
def wheel(tmp_path_factory) -> Path:
    import build  # noqa: F401  (declared in the dev extra; absence must fail, not skip)

    work = tmp_path_factory.mktemp("wheel_build")
    source = work / "source"
    source.mkdir()
    for name in ("pyproject.toml", "README.md", "LICENSE"):
        shutil.copy2(ROOT / name, source / name)
    shutil.copytree(ROOT / "src", source / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))

    out = work / "dist"
    result = subprocess.run(
        [sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", str(out), str(source)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    wheels = list(out.glob("karak2_game-*-py3-none-any.whl"))
    assert len(wheels) == 1, wheels
    return wheels[0]


def test_wheel_contains_only_the_karak2_namespace(wheel):
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()

    top_level = {name.split("/", 1)[0] for name in names}
    assert top_level == {"karak2", next(n for n in top_level if n.endswith(".dist-info"))}
    assert not any(name.startswith(("tests/", "app/", "config/", "docs/")) for name in names)
    assert "karak2/app.py" in names and "karak2/cli.py" in names
    assert {"karak2/content/buildings.yaml", "karak2/content/dice.yaml", "karak2/content/dice_graphics.yaml", "karak2/content/entities.yaml", "karak2/content/items.yaml", "karak2/content/tiles.yaml"} <= set(names)


def test_wheel_ships_the_runtime_engine_contract_and_placeholder_engine(wheel):
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())

    expected = {
        "karak2/engine/__init__.py", "karak2/engine/contract.py",
        "karak2/engines/__init__.py", "karak2/engines/placeholder.py",
        "karak2/runtime/__init__.py", "karak2/runtime/runtime.py", "karak2/runtime/registry.py",
        "karak2/runtime/lifecycle.py", "karak2/runtime/seats.py", "karak2/runtime/credentials.py",
        "karak2/runtime/projection.py", "karak2/runtime/commands.py", "karak2/runtime/errors.py",
        "karak2/runtime/identity.py", "karak2/runtime/participants.py",
    }
    assert expected <= names, sorted(expected - names)
    assert not any(n.startswith(("karak2/runtime/", "karak2/engine")) and "test" in n for n in names)


def test_wheel_metadata_declares_minimal_runtime_dependencies(wheel):
    with zipfile.ZipFile(wheel) as archive:
        metadata = archive.read(next(n for n in archive.namelist() if n.endswith("METADATA"))).decode()

    assert "Name: karak2-game" in metadata
    assert "Requires-Python: >=3.10" in metadata
    assert "License-Expression: MIT" in metadata
    runtime = [line for line in metadata.splitlines() if line.startswith("Requires-Dist:") and "extra ==" not in line]
    assert sorted(line.split()[1].split(">")[0].split("<")[0] for line in runtime) == ["PyYAML", "fastapi", "uvicorn"]


def test_wheel_declares_console_script_and_ships_the_licence(wheel):
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        entry_points = archive.read(next(n for n in names if n.endswith("entry_points.txt"))).decode()

    assert "karak2-server = karak2.cli:main" in entry_points
    assert any(name.endswith("licenses/LICENSE") for name in names)


def test_extracted_wheel_runs_outside_the_source_tree(wheel, tmp_path):
    site = tmp_path / "site"
    with zipfile.ZipFile(wheel) as archive:
        archive.extractall(site)
    runner = tmp_path / "run.py"
    runner.write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(site)!r})\n"
        "import karak2, karak2.cli\n"
        "print('LOCATION', karak2.__file__)\n"
        "raise SystemExit(karak2.cli.main(['--check-config', '--app-auth', 'disabled']))\n",
        encoding="utf-8",
    )
    work = tmp_path / "elsewhere"
    work.mkdir()

    result = subprocess.run([sys.executable, str(runner)], cwd=work, capture_output=True, text=True, check=False)

    assert result.returncode == 0, result.stderr
    location = next(line for line in result.stdout.splitlines() if line.startswith("LOCATION"))
    assert str(site) in location
    assert str(ROOT) not in location


def test_wheel_ships_the_complete_browser_application(wheel):
    """Installing the package must be enough to open Karak 2 in a browser."""

    from karak2.routers.frontend import STATIC_DIR

    expected = {"karak2/static/" + p.relative_to(STATIC_DIR).as_posix() for p in STATIC_DIR.rglob("*") if p.is_file()}
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
        shipped_index = archive.read("karak2/static/index.html").decode()

    assert "karak2/static/index.html" in names and "karak2/static/assets/js/main.js" in names
    assert "karak2/static/assets/css/app.css" in names
    assert expected <= names, sorted(expected - names)
    assert "assets/js/main.js" in shipped_index
    assert not any(n.endswith((".map", ".ts", ".scss")) or "node_modules" in n for n in names)


def test_the_application_served_from_the_extracted_wheel_delivers_the_page_and_its_scripts(wheel, tmp_path):
    """Not the source tree: the wheel's own files, found through the package, served over HTTP."""

    site = tmp_path / "site"
    with zipfile.ZipFile(wheel) as archive:
        archive.extractall(site)
    runner = tmp_path / "serve.py"
    runner.write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(site)!r})\n"
        "import karak2\n"
        "from fastapi.testclient import TestClient\n"
        "from karak2.app import create_app\n"
        "from karak2.core.deployment import load_deployment_config\n"
        "assert karak2.__file__.startswith(sys.path[0]), karak2.__file__\n"
        "app = create_app(load_deployment_config(environ={}, overrides={'KARAK2_APP_AUTH': 'disabled'}))\n"
        "client = TestClient(app)\n"
        "page = client.get('/')\n"
        "assert page.status_code == 200 and '<title>Karak 2</title>' in page.text, page.status_code\n"
        "assert 'default-src' in page.headers['content-security-policy']\n"
        "for path in ('assets/js/main.js', 'assets/js/api.js', 'assets/js/store.js', 'assets/css/app.css'):\n"
        "    response = client.get('/' + path)\n"
        "    assert response.status_code == 200 and len(response.content) > 100, path\n"
        "assert client.get('/assets/js/main.js').headers['content-type'].startswith('text/javascript')\n"
        "print('SERVED-FROM-WHEEL')\n",
        encoding="utf-8",
    )
    work = tmp_path / "elsewhere"
    work.mkdir()

    result = subprocess.run([sys.executable, str(runner)], cwd=work, capture_output=True, text=True, check=False)

    assert result.returncode == 0, result.stderr
    assert "SERVED-FROM-WHEEL" in result.stdout
