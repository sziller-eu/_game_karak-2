"""Per-game participant credentials.

A raw token is returned exactly once, at issue time. Only its SHA-256 digest is
stored. Tokens carry 256 bits of randomness, so a digest lookup is safe against
timing attacks (an attacker cannot steer the digest). Every runtime owns its own
store, so a token can never resolve in another game.
"""

from __future__ import annotations

import hashlib
import secrets


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class CredentialStore:
    def __init__(self) -> None:
        self._participant_by_digest: dict[str, str] = {}
        self._digest_by_participant: dict[str, str] = {}

    def issue(self, participant_id: str) -> str:
        """Create a new credential, replacing any earlier one for this participant."""

        self.revoke(participant_id)
        token = secrets.token_urlsafe(32)
        digest = _digest(token)
        self._participant_by_digest[digest] = participant_id
        self._digest_by_participant[participant_id] = digest
        return token

    def resolve(self, token: str) -> str | None:
        """Return the participant id for a raw token, or ``None``."""

        if not isinstance(token, str) or not token:
            return None
        return self._participant_by_digest.get(_digest(token))

    def revoke(self, participant_id: str) -> bool:
        digest = self._digest_by_participant.pop(participant_id, None)
        if digest is None:
            return False
        self._participant_by_digest.pop(digest, None)
        return True

    def revoke_all(self) -> None:
        self._participant_by_digest.clear()
        self._digest_by_participant.clear()

    def has_credential(self, participant_id: str) -> bool:
        return participant_id in self._digest_by_participant

    def __len__(self) -> int:
        return len(self._digest_by_participant)

    def __repr__(self) -> str:  # never expose digests
        return f"CredentialStore(credentials={len(self)})"
