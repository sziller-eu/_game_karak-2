"""Process-local registry of active runtimes and their room codes. One registry per application.

Concurrency design
------------------
The registry has one small lock guarding its two dictionaries. It is **never held
while a runtime method runs** (it may read a runtime's ``lifecycle``, a single
atomic attribute), and runtimes never touch the registry, so the two lock levels
cannot deadlock.

Closing is two steps: the runtime transitions to CLOSED under its own lock (so
only one concurrent closer succeeds), then the registry removes that exact
object if it is CLOSED (compare-and-remove, idempotent). A closed runtime is
never served: lookups prune it and report it as not found.

Room codes
----------
A Multiplayer game receives a code at creation. The code stays reserved for the
whole lobby, including while the lobby is full, and is released as soon as the
runtime leaves LOBBY or is removed. Release is both eager (closing through the
registry) and lazy (every lookup and listing prunes codes whose runtime is no
longer in LOBBY); because LOBBY has no incoming transitions, staleness is
monotonic and pruning is safe. A code held by a stale runtime counts as free for
allocation. Joining goes through :meth:`join_room`; the runtime itself enforces
that it is still a lobby, so a join that races a game start is refused.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass

from karak2.engine import GameEngine
from karak2.runtime.errors import Conflict, LifecycleConflict, MissingCredential, NotFound
from karak2.runtime.identity import new_game_id
from karak2.runtime.lifecycle import Lifecycle
from karak2.runtime.rooms import generate_room_code, normalize_room_code
from karak2.runtime.runtime import (
    Admission,
    GameRuntime,
    Mutation,
    ParticipationMode,
    RuntimeAccess,
)

_MAX_ALLOCATION_ATTEMPTS = 200


@dataclass(frozen=True)
class RoomListing:
    """One joinable room, as shown by discovery. No game id, token or revision."""

    room_code: str
    room_name: str
    host_display_name: str
    participant_count: int
    capacity: int


class RuntimeRegistry:
    def __init__(self, *, code_source: Callable[[], str] = generate_room_code) -> None:
        self._games: dict[str, GameRuntime] = {}
        self._codes: dict[str, GameRuntime] = {}
        self._code_source = code_source
        self._lock = threading.Lock()

    # -- creation --------------------------------------------------------------

    def create_game(
        self,
        *,
        participation_mode: ParticipationMode,
        host_display_name: str,
        engine: GameEngine,
        room_name: str | None = None,
    ) -> tuple[GameRuntime, Admission]:
        """Create and register a game. Multiplayer games also reserve a unique room code."""

        mode = ParticipationMode(participation_mode)
        for _ in range(_MAX_ALLOCATION_ATTEMPTS):
            game_id = new_game_id()
            code = self._code_source() if mode is ParticipationMode.MULTIPLAYER else None
            runtime, admission = GameRuntime.create(
                participation_mode=mode,
                host_display_name=host_display_name,
                engine=engine,
                game_id=game_id,
                room_name=room_name,
                room_code=code,
            )
            with self._lock:
                if game_id in self._games:
                    continue
                if code is not None and self._code_is_held_locked(code):
                    continue
                self._games[game_id] = runtime
                if code is not None:
                    self._codes[code] = runtime
                return runtime, admission
        raise Conflict("No free room code could be allocated.", code="room_codes_exhausted")

    def _code_is_held_locked(self, code: str) -> bool:
        holder = self._codes.get(code)
        if holder is None:
            return False
        if holder.lifecycle is Lifecycle.LOBBY:
            return True
        del self._codes[code]  # stale: its runtime has left the lobby
        return False

    # -- lookup ----------------------------------------------------------------

    def get(self, game_id: str) -> GameRuntime:
        with self._lock:
            runtime = self._games.get(game_id)
            if runtime is not None and runtime.lifecycle is Lifecycle.CLOSED:
                self._drop_locked(runtime)
                runtime = None
        if runtime is None:
            raise NotFound("Unknown game.", code="unknown_game")
        return runtime

    def resolve(self, game_id: str, token: str | None) -> tuple[GameRuntime, RuntimeAccess]:
        """Verify a participant token against a game.

        A missing token is reported before the game is looked up, so that
        "unknown game" and "known game" cannot be told apart without a token.
        """

        if token is None or token == "":
            raise MissingCredential("No participant credential was presented.")
        runtime = self.get(game_id)
        return runtime, runtime.authenticate(token)

    def game_ids(self) -> list[str]:
        """Identifiers of active games (closed ones are pruned)."""

        with self._lock:
            for runtime in [r for r in self._games.values() if r.lifecycle is Lifecycle.CLOSED]:
                self._drop_locked(runtime)
            return list(self._games)

    def __len__(self) -> int:
        return len(self.game_ids())

    # -- rooms -----------------------------------------------------------------

    def joinable_rooms(self) -> list[RoomListing]:
        """Rooms that are in LOBBY and not full, in creation order.

        A full lobby is omitted but keeps its code; it reappears when there is room again.
        """

        with self._lock:
            entries = list(self._codes.items())
        listings: list[RoomListing] = []
        stale: list[tuple[str, GameRuntime]] = []
        for code, runtime in entries:
            if runtime.lifecycle is not Lifecycle.LOBBY:
                stale.append((code, runtime))
                continue
            status = runtime.room_status()  # the registry lock is not held here
            if status is not None and status.accepting:
                listings.append(
                    RoomListing(
                        room_code=code,
                        room_name=status.room_name,
                        host_display_name=status.host_display_name,
                        participant_count=status.participant_count,
                        capacity=status.capacity,
                    )
                )
        self._forget_codes(stale)
        return listings

    def join_room(self, raw_code: str, display_name: str) -> tuple[GameRuntime, Mutation[Admission]]:
        """Join the lobby that holds ``raw_code``.

        Unknown, released and otherwise unavailable codes are indistinguishable
        (``room_not_found``), as is losing a race against game start or closure.
        """

        code = normalize_room_code(raw_code)
        with self._lock:
            runtime = self._codes.get(code)
        if runtime is None or runtime.lifecycle is not Lifecycle.LOBBY:
            if runtime is not None:
                self._forget_codes([(code, runtime)])
            raise _room_not_found()
        try:
            return runtime, runtime.join(display_name)
        except LifecycleConflict:  # started, closed or faulted between lookup and join
            raise _room_not_found() from None

    # -- closing and removal ---------------------------------------------------

    def close_game(self, game_id: str, access: RuntimeAccess, expected_revision: int | None) -> Mutation[None]:
        """Close one game (host only, see :meth:`GameRuntime.close`) and remove it."""

        runtime = self.get(game_id)
        mutation = runtime.close(access, expected_revision)
        self._remove_if_closed(runtime)
        return mutation

    def remove(self, game_id: str) -> None:
        """Remove a game that is already CLOSED. Refuses any other state."""

        with self._lock:
            runtime = self._games.get(game_id)
            if runtime is None:
                raise NotFound("Unknown game.", code="unknown_game")
            if runtime.lifecycle is not Lifecycle.CLOSED:
                raise Conflict("Only a closed game can be removed.", code="not_closed")
            self._drop_locked(runtime)

    def _remove_if_closed(self, runtime: GameRuntime) -> None:
        with self._lock:
            if self._games.get(runtime.game_id) is runtime and runtime.lifecycle is Lifecycle.CLOSED:
                self._drop_locked(runtime)

    def _drop_locked(self, runtime: GameRuntime) -> None:
        if self._games.get(runtime.game_id) is runtime:
            del self._games[runtime.game_id]
        code = runtime.room_code
        if code is not None and self._codes.get(code) is runtime:
            del self._codes[code]

    def _forget_codes(self, stale: list[tuple[str, GameRuntime]]) -> None:
        if not stale:
            return
        with self._lock:
            for code, runtime in stale:
                if self._codes.get(code) is runtime and runtime.lifecycle is not Lifecycle.LOBBY:
                    del self._codes[code]


def _room_not_found() -> NotFound:
    return NotFound("There is no joinable room with that code.", code="room_not_found")
