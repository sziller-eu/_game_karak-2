from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

PACKAGE_NAME = "karak2-game"


def get_package_version() -> str:
    """Return the installed distribution version, or a marker when not installed."""

    try:
        return version(PACKAGE_NAME)
    except PackageNotFoundError:
        return "0+unknown"
