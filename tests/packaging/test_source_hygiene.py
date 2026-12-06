"""Namespace separation from Karak 1 and absence of machine-specific values (K2)."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCANNED = [*sorted((ROOT / "src").rglob("*")), *sorted((ROOT / "config").rglob("*")), ROOT / "pyproject.toml", ROOT / "README.md"]
SCANNED = [path for path in SCANNED if path.is_file() and path.suffix not in {".pyc"} and "__pycache__" not in path.parts]

KARAK1_NAMES = [
    (re.compile(r"(?<![A-Za-z0-9])KARAK_[A-Z]"), "Karak 1 environment prefix KARAK_"),
    (re.compile(r"X-Karak-"), "Karak 1 header prefix"),
    (re.compile(r"karak\.(game_id|participant_token|jwt)"), "Karak 1 browser storage key"),
    (re.compile(r"^\s*(from|import)\s+(app|karak_shmc|shmc_routers)\b", re.M), "Karak 1 top-level module"),
]

# A name containing password/secret/token assigned a non-trivial string LITERAL.
# Assigning the result of a call (``token = secrets.token_urlsafe(32)``) is fine.
# Names ending in ``_HEADER`` hold an HTTP header NAME (``PARTICIPANT_TOKEN_HEADER = "X-Karak2-..."``), not a value.
SECRET_LITERAL_PY = re.compile(r"""(?i)\b(?!\w*_HEADER\b)\w*(password|secret|token)\w*\s*(:\s*\w+\s*)?=\s*[rb]?["'][^"'\s]{6,}["']""")
# KEY=value lines in env-style files where the key names a secret and the value is not empty.
SECRET_ENV_LINE = re.compile(r"(?im)^\s*(export\s+)?\w*(PASSWORD|SECRET|TOKEN|API_KEY|PRIVATE_KEY)\w*\s*=\s*[^\s#]+")

MACHINE_SPECIFIC = [
    (re.compile(r"\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"), "private IPv4 (10/8)"),
    (re.compile(r"\b192\.168\.\d{1,3}\.\d{1,3}\b"), "private IPv4 (192.168/16)"),
    (re.compile(r"\b172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}\b"), "private IPv4 (172.16/12)"),
    (re.compile(r"/home/|/Users/|[A-Za-z]:\\\\"), "absolute user path"),
    (SECRET_LITERAL_PY, "hard-coded secret-like string literal"),
]


def _violations(patterns, *, only_suffix: str | None = None):
    found = []
    for path in SCANNED:
        if only_suffix is not None and path.suffix != only_suffix:
            continue
        text = path.read_text(encoding="utf-8")
        for pattern, label in patterns:
            if pattern.search(text):
                found.append(f"{path.relative_to(ROOT)}: {label}")
    return found


def test_scan_covers_the_expected_files():
    names = {path.name for path in SCANNED}

    assert {"deployment.py", "network.py", "cli.py", "app.py", "pyproject.toml", "karak2.example.env"} <= names


def test_no_karak1_names_are_reused():
    assert _violations(KARAK1_NAMES) == []


def test_no_machine_specific_values_in_shipped_files():
    assert _violations(MACHINE_SPECIFIC) == []


def test_only_one_top_level_package_exists_in_the_source_tree():
    top_level = sorted(p.name for p in (ROOT / "src").iterdir() if p.is_dir() and not p.name.endswith(".egg-info"))

    assert top_level == ["karak2"]


def test_no_secret_values_in_env_style_files():
    assert _violations([(SECRET_ENV_LINE, "env-style secret-like value")], only_suffix=".env") == []


def test_detectors_flag_real_hard_coded_secrets_and_ignore_calls():
    flagged = [
        'secret = "hunter2hunter2"',
        "API_TOKEN: str = 'abcdef123456'",
        'password="correct horse"'.replace(" ", ""),
        'TOKEN_SECRET = "abcdef123456"',
        'HEADER_TOKEN = "abcdef123456"',
    ]
    ignored = [
        "token = secrets.token_urlsafe(32)",
        "token = runtime._credentials.issue(host.participant_id)",
        'if token is None or token == "":',
        "participant_token: str | None = None",
        'PARTICIPANT_TOKEN_HEADER = "X-Karak2-Participant-Token"',
    ]

    assert all(SECRET_LITERAL_PY.search(line) for line in flagged)
    assert not any(SECRET_LITERAL_PY.search(line) for line in ignored)
    assert SECRET_ENV_LINE.search("KARAK2_SECRET=abc") and SECRET_ENV_LINE.search("export AUTH_TOKEN=xyz")
    assert not SECRET_ENV_LINE.search("KARAK2_PORT=8002") and not SECRET_ENV_LINE.search("# TOKEN=commented")


def test_application_infrastructure_knows_no_game_or_session_concepts():
    """Configuration, command line and version are separate from the runtime and engines."""

    forbidden = re.compile(r"(?i)\b(participant|seat|lobby|dungeon|tile|hero|room_code|lifecycle|engine)\b")
    package = ROOT / "src" / "karak2"
    infrastructure = [*sorted((package / "core").rglob("*.py")), package / "cli.py", package / "version.py"]
    hits = [str(path.relative_to(ROOT)) for path in infrastructure if forbidden.search(path.read_text(encoding="utf-8"))]

    assert hits == []
