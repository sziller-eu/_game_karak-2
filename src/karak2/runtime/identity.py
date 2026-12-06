"""Identifier generation and input validation (pure functions)."""

from __future__ import annotations

import re
import unicodedata
import uuid

from karak2.runtime.errors import ValidationFailed

MAX_DISPLAY_NAME_LENGTH = 64
_PLAYER_ID_RE = re.compile(r"p[1-9][0-9]*")


def new_game_id() -> str:
    return uuid.uuid4().hex


def new_participant_id() -> str:
    return uuid.uuid4().hex


def player_id_for_index(index: int) -> str:
    """``p<n>`` for a positive index."""

    if isinstance(index, bool) or not isinstance(index, int) or index < 1:
        raise ValueError("player index must be a positive integer.")
    return f"p{index}"


def is_valid_player_id(value: object) -> bool:
    return isinstance(value, str) and _PLAYER_ID_RE.fullmatch(value) is not None


def clean_display_name(value: object, *, what: str = "display name") -> str:
    """Return the trimmed name or raise :class:`ValidationFailed`."""

    if not isinstance(value, str):
        raise ValidationFailed(f"{what.capitalize()} must be text.", code="invalid_display_name")
    cleaned = value.strip()
    if not cleaned:
        raise ValidationFailed(f"{what.capitalize()} must not be empty.", code="invalid_display_name")
    if len(cleaned) > MAX_DISPLAY_NAME_LENGTH:
        raise ValidationFailed(
            f"{what.capitalize()} must be at most {MAX_DISPLAY_NAME_LENGTH} characters.",
            code="invalid_display_name",
        )
    if any(unicodedata.category(ch).startswith("C") for ch in cleaned):
        raise ValidationFailed(
            f"{what.capitalize()} must not contain control characters.", code="invalid_display_name"
        )
    return cleaned


def name_key(name: str) -> str:
    """Comparison key for uniqueness: Unicode-normalised and case-folded."""

    return unicodedata.normalize("NFKC", name).casefold()


def validate_expected_revision(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValidationFailed("Expected revision must be a non-negative integer.", code="invalid_revision")
    return value
