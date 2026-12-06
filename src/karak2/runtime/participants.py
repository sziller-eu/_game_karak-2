"""Participants: the human memberships of one game. Not seats, not players."""

from __future__ import annotations

from dataclasses import dataclass

from karak2.runtime.errors import Conflict, NotFound
from karak2.runtime.identity import name_key


@dataclass(frozen=True)
class Participant:
    participant_id: str
    display_name: str
    is_host: bool


class ParticipantRoster:
    """Ordered participants with unique names and exactly one host."""

    def __init__(self) -> None:
        self._participants: dict[str, Participant] = {}
        self._names: dict[str, str] = {}

    def add(self, participant: Participant) -> None:
        key = name_key(participant.display_name)
        if key in self._names:
            raise Conflict(
                f"The display name {participant.display_name!r} is already used in this game.",
                code="duplicate_display_name",
            )
        if participant.is_host and self.host() is not None:
            raise Conflict("This game already has a host.", code="host_exists")
        self._participants[participant.participant_id] = participant
        self._names[key] = participant.participant_id

    def remove(self, participant_id: str) -> Participant:
        participant = self._participants.get(participant_id)
        if participant is None:
            raise NotFound("Unknown participant.", code="unknown_participant")
        if participant.is_host:
            raise Conflict("The host cannot be removed.", code="host_cannot_leave")
        del self._participants[participant_id]
        self._names.pop(name_key(participant.display_name), None)
        return participant

    def get(self, participant_id: str) -> Participant | None:
        return self._participants.get(participant_id)

    def require(self, participant_id: str) -> Participant:
        participant = self._participants.get(participant_id)
        if participant is None:
            raise NotFound("Unknown participant.", code="unknown_participant")
        return participant

    def host(self) -> Participant | None:
        return next((p for p in self._participants.values() if p.is_host), None)

    def host_count(self) -> int:
        return sum(1 for p in self._participants.values() if p.is_host)

    def all(self) -> list[Participant]:
        return list(self._participants.values())

    def __contains__(self, participant_id: object) -> bool:
        return participant_id in self._participants

    def __len__(self) -> int:
        return len(self._participants)
