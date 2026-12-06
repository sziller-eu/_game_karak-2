"""The one authoritative seat table: player seats and who owns them.

* Player identifiers are ``p<n>``, assigned from a counter that never moves
  backwards, so an identifier is never reused within a table, even after the
  seat is removed.
* A seat's identifier and display name are immutable once created.
* Identifiers imply nothing: not a character, a turn order or a participant.
* After :meth:`lock` (game start) no seat may be added, removed or reassigned.
"""

from __future__ import annotations

from dataclasses import dataclass

from karak2.runtime.errors import Conflict, LifecycleConflict, NotFound
from karak2.runtime.identity import player_id_for_index


@dataclass(frozen=True)
class Seat:
    player_id: str
    display_name: str


class SeatTable:
    def __init__(self) -> None:
        self._seats: dict[str, Seat] = {}
        self._owner: dict[str, str | None] = {}
        self._issued = 0
        self._locked = False

    # -- queries ---------------------------------------------------------------

    def seats(self) -> list[Seat]:
        return list(self._seats.values())

    def get(self, player_id: str) -> Seat | None:
        return self._seats.get(player_id)

    def require(self, player_id: str) -> Seat:
        seat = self._seats.get(player_id)
        if seat is None:
            raise NotFound(f"Unknown player seat {player_id!r}.", code="unknown_seat")
        return seat

    def owner_of(self, player_id: str) -> str | None:
        self.require(player_id)
        return self._owner[player_id]

    def owned_by(self, participant_id: str) -> frozenset[str]:
        return frozenset(pid for pid, owner in self._owner.items() if owner == participant_id)

    def unowned(self) -> list[str]:
        return [pid for pid, owner in self._owner.items() if owner is None]

    def owner_ids(self) -> set[str]:
        return {owner for owner in self._owner.values() if owner is not None}

    @property
    def locked(self) -> bool:
        return self._locked

    def __len__(self) -> int:
        return len(self._seats)

    # -- mutations -------------------------------------------------------------

    def add(self, display_name: str | None = None, owner: str | None = None) -> Seat:
        """Create a seat. The default name is ``Player <n>`` for identifier ``p<n>``."""

        self._require_unlocked()
        self._issued += 1
        player_id = player_id_for_index(self._issued)
        seat = Seat(player_id, display_name if display_name is not None else f"Player {self._issued}")
        self._seats[seat.player_id] = seat
        self._owner[seat.player_id] = owner
        return seat

    def remove(self, player_id: str) -> Seat:
        self._require_unlocked()
        seat = self.require(player_id)
        del self._seats[player_id]
        del self._owner[player_id]
        return seat

    def assign(self, player_id: str, participant_id: str, *, reassign: bool = False) -> str | None:
        """Give a seat to a participant. Returns the previous owner, if any."""

        self._require_unlocked()
        self.require(player_id)
        current = self._owner[player_id]
        if current == participant_id:
            raise Conflict("The seat already belongs to this participant.", code="seat_already_assigned")
        if current is not None and not reassign:
            raise Conflict(
                "The seat is owned by another participant; reassignment must be explicit.",
                code="seat_already_owned",
            )
        self._owner[player_id] = participant_id
        return current

    def unassign(self, player_id: str) -> str:
        """Release a seat. Returns the previous owner."""

        self._require_unlocked()
        self.require(player_id)
        current = self._owner[player_id]
        if current is None:
            raise Conflict("The seat has no owner.", code="seat_not_assigned")
        self._owner[player_id] = None
        return current

    def release_participant(self, participant_id: str) -> list[str]:
        """Release every seat of a participant. Returns the released player ids."""

        self._require_unlocked()
        released = [pid for pid, owner in self._owner.items() if owner == participant_id]
        for player_id in released:
            self._owner[player_id] = None
        return released

    def lock(self) -> None:
        self._locked = True

    def _require_unlocked(self) -> None:
        if self._locked:
            raise LifecycleConflict("Seats can no longer change once the game has started.", code="seats_locked")
