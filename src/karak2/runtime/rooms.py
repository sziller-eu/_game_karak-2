"""Room codes and room labels (pure functions).

A room code identifies a *joinable game*; it is not an identity and not a
credential. It is reserved for the whole lobby (including while the lobby is
temporarily full) and released when the runtime leaves LOBBY or is removed.
Room names are human-readable labels and need not be unique.
"""

from __future__ import annotations

import secrets

from karak2.runtime.errors import ValidationFailed
from karak2.runtime.identity import MAX_DISPLAY_NAME_LENGTH

#: 32 symbols, no I, O, 0 or 1 (easily confused when read aloud or typed).
ROOM_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
ROOM_CODE_LENGTH = 6
_SUFFIX = "'s game"


def generate_room_code() -> str:
    return "".join(secrets.choice(ROOM_CODE_ALPHABET) for _ in range(ROOM_CODE_LENGTH))


def is_valid_room_code(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == ROOM_CODE_LENGTH
        and all(ch in ROOM_CODE_ALPHABET for ch in value)
    )


def normalize_room_code(raw: object) -> str:
    """Trim, drop spaces and hyphens, upper-case; refuse anything that is not a well-formed code.

    The error never repeats the submitted text.
    """

    if not isinstance(raw, str):
        raise ValidationFailed("The room code is not well formed.", code="invalid_room_code")
    cleaned = "".join(ch for ch in raw.strip() if ch not in " -").upper()
    if not is_valid_room_code(cleaned):
        raise ValidationFailed("The room code is not well formed.", code="invalid_room_code")
    return cleaned


def default_room_name(host_display_name: str) -> str:
    room = f"{host_display_name}{_SUFFIX}"
    if len(room) > MAX_DISPLAY_NAME_LENGTH:
        room = host_display_name[: MAX_DISPLAY_NAME_LENGTH - len(_SUFFIX)].rstrip() + _SUFFIX
    return room
