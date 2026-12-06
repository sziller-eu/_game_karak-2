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

MACHINE_SPECIFIC = [
    (re.compile(r"\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"), "private IPv4 (10/8)"),
    (re.compile(r"\b192\.168\.\d{1,3}\.\d{1,3}\b"), "private IPv4 (192.168/16)"),
    (re.compile(r"\b172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}\b"), "private IPv4 (172.16/12)"),
    (re.compile(r"/home/|/Users/|[A-Za-z]:\\\\"), "absolute user path"),
    (re.compile(r"(?i)(password|secret|token)\s*=\s*[^\s#]+"), "assigned secret-like value"),
]


def _violations(patterns):
    found = []
    for path in SCANNED:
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


def test_core_package_knows_no_game_or_session_concepts():
    forbidden = re.compile(r"(?i)\b(participant|seat|lobby|dungeon|tile|hero|room_code)\b")
    hits = [
        str(path.relative_to(ROOT))
        for path in (ROOT / "src" / "karak2").rglob("*.py")
        if forbidden.search(path.read_text(encoding="utf-8"))
    ]

    assert hits == []
