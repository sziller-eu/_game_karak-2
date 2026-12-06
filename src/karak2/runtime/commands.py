"""Command authorisation: a pure function, independent of any engine or storage.

The engine states who may issue a command (:class:`AllowedActors`); the runtime
decides whether a given participant is among them.
"""

from __future__ import annotations

from collections.abc import Collection

from karak2.engine import AllowedActors


def is_authorized(allowed: AllowedActors, *, is_host: bool, owned_player_ids: Collection[str]) -> bool:
    """A participant is authorised when any one criterion of ``allowed`` holds.

    The host gains no authority over other participants' seats: ``host_only`` is
    the only host criterion, and seat criteria are checked against owned seats.
    """

    if allowed.anyone:
        return True
    if allowed.host_only and is_host:
        return True
    return any(player_id in allowed.seats for player_id in owned_player_ids)
