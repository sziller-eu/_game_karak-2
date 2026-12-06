"""Process-local registry of active runtimes. One registry per application.

Concurrency design: the registry has its own small lock that guards only the
dictionary. It is never held while a runtime method runs, and runtimes never
touch the registry, so the two lock levels cannot deadlock.

Closing is two steps: the runtime transitions to CLOSED under its own lock (so
only one concurrent closer succeeds), then the registry removes that exact
object if it is CLOSED (compare-and-remove, idempotent). A closed runtime is
never served: lookups prune it and report it as not found.
"""

from __future__ import annotations

import threading

from karak2.engine import GameEngine
from karak2.runtime.errors import Conflict, MissingCredential, NotFound
from karak2.runtime.identity import new_game_id
from karak2.runtime.lifecycle import Lifecycle
from karak2.runtime.runtime import Admission, GameRuntime, Mutation, ParticipationMode, RuntimeAccess


class RuntimeRegistry:
    def __init__(self) -> None:
        self._games: dict[str, GameRuntime] = {}
        self._lock = threading.Lock()

    def create_game(
        self,
        *,
        participation_mode: ParticipationMode,
        host_display_name: str,
        engine: GameEngine,
    ) -> tuple[GameRuntime, Admission]:
        while True:
            game_id = new_game_id()
            runtime, admission = GameRuntime.create(
                participation_mode=participation_mode,
                host_display_name=host_display_name,
                engine=engine,
                game_id=game_id,
            )
            with self._lock:
                if game_id not in self._games:
                    self._games[game_id] = runtime
                    return runtime, admission

    def get(self, game_id: str) -> GameRuntime:
        with self._lock:
            runtime = self._games.get(game_id)
            if runtime is not None and runtime.lifecycle is Lifecycle.CLOSED:
                del self._games[game_id]
                runtime = None
        if runtime is None:
            raise NotFound("Unknown game.", code="unknown_game")
        return runtime

    def resolve(self, game_id: str, token: str | None) -> tuple[GameRuntime, RuntimeAccess]:
        """Find a game and verify a participant token against it."""

        runtime = self.get(game_id)
        if token is None or token == "":
            raise MissingCredential("No participant credential was presented.")
        return runtime, runtime.authenticate(token)

    def close_game(
        self, game_id: str, access: RuntimeAccess, expected_revision: int | None
    ) -> Mutation[None]:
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
            del self._games[game_id]

    def _remove_if_closed(self, runtime: GameRuntime) -> None:
        with self._lock:
            if self._games.get(runtime.game_id) is runtime and runtime.lifecycle is Lifecycle.CLOSED:
                del self._games[runtime.game_id]

    def game_ids(self) -> list[str]:
        """Identifiers of active games (closed ones are pruned)."""

        with self._lock:
            for game_id in [g for g, r in self._games.items() if r.lifecycle is Lifecycle.CLOSED]:
                del self._games[game_id]
            return list(self._games)

    def __len__(self) -> int:
        return len(self.game_ids())
