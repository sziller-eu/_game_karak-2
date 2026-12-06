"""Gameplay engines. Each engine implements :class:`karak2.engine.GameEngine`.

Only the placeholder engine exists at this stage. It is infrastructure
scaffolding and contains no Karak 2 rules.
"""

from __future__ import annotations

from collections.abc import Callable

from karak2.engine import GameEngine
from karak2.engines.placeholder import PlaceholderEngine

ENGINE_FACTORIES: dict[str, Callable[[], GameEngine]] = {
    PlaceholderEngine.engine_id: PlaceholderEngine,
}


def create_engine(engine_id: str) -> GameEngine:
    try:
        factory = ENGINE_FACTORIES[engine_id]
    except KeyError:
        known = ", ".join(sorted(ENGINE_FACTORIES))
        raise ValueError(f"Unknown engine {engine_id!r}; known engines: {known}.") from None
    return factory()
