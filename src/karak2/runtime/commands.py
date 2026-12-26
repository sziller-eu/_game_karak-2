"""Gameplay authority: a pure function, independent of any engine or storage.

The engine names the one player holding control; the runtime decides whether a
participant owns that seat. Host status plays no part. Whether a command is legal
is the engine's decision, made separately.
"""

from __future__ import annotations

from collections.abc import Collection


def holds_control(control_owner: str | None, owned_player_ids: Collection[str]) -> bool:
    """True when the participant owns the seat that currently holds control."""

    return control_owner is not None and control_owner in owned_player_ids
