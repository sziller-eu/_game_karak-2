"""Gameplay engines. Each engine implements :class:`karak2.engine.GameEngine`.

There is one body of gameplay logic, the placeholder's: infrastructure scaffolding with no
Karak 2 turn rules. It is registered twice, with the synthetic test board and with the
starting board built from the registry.
"""

from __future__ import annotations

from collections.abc import Callable

from karak2.engine import GameEngine
from karak2.engines.placeholder import PlaceholderEngine
from karak2.engines.registry_board import RegistryBoard

ENGINE_FACTORIES: dict[str, Callable[[], GameEngine]] = {
    PlaceholderEngine.engine_id: PlaceholderEngine,
    RegistryBoard.engine_id: lambda: PlaceholderEngine(board_source=RegistryBoard()),
}


def create_engine(engine_id: str) -> GameEngine:
    try:
        factory = ENGINE_FACTORIES[engine_id]
    except KeyError:
        known = ", ".join(sorted(ENGINE_FACTORIES))
        raise ValueError(f"Unknown engine {engine_id!r}; known engines: {known}.") from None
    return factory()
