"""The tile supply of one game: registry, starting layout and the two draw pools.

Game-neutral and pure. The registry and the layout are checked and frozen when loaded.
:func:`set_up` then gives one game its own tiles: it adds up the enabled content sets, takes
out what the starting layout needs, and shuffles what is left of each pool once. Nothing
here is published; a caller decides what participants may see.
Documented in docs/20-architecture/board-and-tiles.adoc (B-09 to B-39).
"""

from __future__ import annotations

import random
import re
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from karak2.engine.board import (
    EDGES,
    GEOMETRIES,
    BoardError,
    Position,
    TileDefinition,
    TileInstance,
    check_position,
)

BASE_SET = "base"
"""The content set every game has."""

POOL_NUMBERS: tuple[int, int] = (1, 2)
"""Pool 1 is drawn until empty, then pool 2."""

_ARTWORK_ID = re.compile(r"(?=.{1,64}\Z)[a-z0-9]+(_[a-z0-9]+)*")


class TileSetupError(ValueError):
    """A registry, layout or selection that no game can be set up with."""


@dataclass(frozen=True)
class TileEntry:
    """One registered tile. Geometry and artwork are separate references."""

    tile_id: str
    geometry: str
    artwork_id: str
    populated: bool = True  # whether discovering it brings entities; the source pool says how many


@dataclass(frozen=True)
class ContentSet:
    set_id: str
    mandatory: bool
    counts: Mapping[str, tuple[int, int]]  # tile id -> (pool 1, pool 2)


@dataclass(frozen=True)
class TileRegistry:
    """A checked registry. Build it with :func:`load_registry`."""

    tiles: Mapping[str, TileEntry]
    content_sets: Mapping[str, ContentSet]
    definitions: Mapping[str, TileDefinition]  # for a board, keyed by tile id

    def select(self, enabled: Iterable[str]) -> tuple[ContentSet, ...]:
        """The enabled sets in registry order, after checking the selection."""

        if isinstance(enabled, str):
            raise TileSetupError("Enabled content sets are a collection of set ids, not one text.")
        chosen = list(enabled)
        unknown = [set_id for set_id in chosen if not isinstance(set_id, str) or set_id not in self.content_sets]
        if unknown:
            raise TileSetupError(f"Unknown content set: {unknown[0]!r}.")
        repeated = sorted(set_id for set_id, times in Counter(chosen).items() if times > 1)
        if repeated:
            raise TileSetupError(f"Content set selected more than once: {repeated[0]}.")
        missing = [s.set_id for s in self.content_sets.values() if s.mandatory and s.set_id not in chosen]
        if missing:
            raise TileSetupError(f"Content set {missing[0]} is mandatory.")
        return tuple(s for s in self.content_sets.values() if s.set_id in chosen)

    def totals(self, enabled: Iterable[str]) -> Mapping[str, tuple[int, int]]:
        """Registered copies per tile and pool; the enabled sets add up."""

        chosen = self.select(enabled)
        return MappingProxyType(
            {
                tile_id: tuple(sum(s.counts.get(tile_id, (0, 0))[i] for s in chosen) for i in (0, 1))
                for tile_id in self.tiles
            }
        )


def _fields(value: Any, names: set[str], what: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != names:
        raise TileSetupError(f"{what} holds exactly: {', '.join(sorted(names))}.")
    return value


def _is_count(value: object) -> bool:
    return type(value) is int and value >= 0


def load_registry(
    tiles: Mapping[str, Any],
    content_sets: Mapping[str, Any],
    geometries: Mapping[str, tuple[int, ...]] = GEOMETRIES,
) -> TileRegistry:
    """Check hand-written registry data and return it frozen. The data is not changed."""

    entries: dict[str, TileEntry] = {}
    definitions: dict[str, TileDefinition] = {}
    pictured: dict[str, str] = {}
    for tile_id, raw in tiles.items():
        what = f"Tile {tile_id!r}"
        # ``populated`` may be left out; it is then true.
        given = dict(raw) if isinstance(raw, Mapping) else raw
        populated = given.pop("populated", True) if isinstance(given, dict) else True
        raw = _fields(given, {"geometry", "artwork_id"}, what)
        geometry, artwork_id = raw["geometry"], raw["artwork_id"]
        if type(populated) is not bool:
            raise TileSetupError(f"{what}: 'populated' is true or false.")
        if not isinstance(tile_id, str) or not tile_id:
            raise TileSetupError("A tile needs an id.")
        if not isinstance(geometry, str) or geometry not in geometries:
            raise TileSetupError(f"{what}: unknown geometry {geometry!r}.")
        if not geometries[geometry]:
            raise TileSetupError(f"{what}: a playable tile has at least one exit.")
        if not isinstance(artwork_id, str) or not _ARTWORK_ID.fullmatch(artwork_id):
            raise TileSetupError(f"{what}: malformed artwork id {artwork_id!r}.")
        if artwork_id in pictured:
            raise TileSetupError(f"{what}: artwork id {artwork_id} already belongs to {pictured[artwork_id]}.")
        pictured[artwork_id] = tile_id
        entries[tile_id] = TileEntry(tile_id, geometry, artwork_id, populated)
        definitions[tile_id] = TileDefinition(tile_id, geometries[geometry], geometry, artwork_id)

    sets: dict[str, ContentSet] = {}
    for set_id, raw in content_sets.items():
        what = f"Content set {set_id!r}"
        raw = _fields(raw, {"mandatory", "pools"}, what)
        if not isinstance(set_id, str) or not set_id:
            raise TileSetupError("A content set needs an id.")
        if type(raw["mandatory"]) is not bool or not isinstance(raw["pools"], Mapping):
            raise TileSetupError(f"{what}: 'mandatory' is true or false and 'pools' lists tiles.")
        counts: dict[str, tuple[int, int]] = {}
        for tile_id, pair in raw["pools"].items():
            if tile_id not in entries:
                raise TileSetupError(f"{what}: unknown tile {tile_id!r}.")
            if not (isinstance(pair, (tuple, list)) and len(pair) == 2 and all(map(_is_count, pair))):
                raise TileSetupError(
                    f"{what}, {tile_id}: counts are two whole numbers, 0 or more, not {pair!r}."
                )
            counts[tile_id] = (pair[0], pair[1])
        sets[set_id] = ContentSet(set_id, raw["mandatory"], MappingProxyType(counts))
    if BASE_SET not in sets or not sets[BASE_SET].mandatory:
        raise TileSetupError(f"The registry needs a mandatory content set {BASE_SET!r}.")
    return TileRegistry(MappingProxyType(entries), MappingProxyType(sets), MappingProxyType(definitions))


@dataclass(frozen=True)
class Placement:
    tile_id: str
    position: Position
    rotation: int


@dataclass(frozen=True)
class StartingLayout:
    """A checked layout. Build it with :func:`load_layout`."""

    placements: tuple[Placement, ...]
    start_position: Position


def load_layout(
    placements: Iterable[Mapping[str, Any]], start_position: Position, registry: TileRegistry
) -> StartingLayout:
    """Check a hand-written layout against the registry. It declares no counts."""

    found: dict[Position, Placement] = {}
    for number, raw in enumerate(placements, start=1):
        what = f"Layout placement {number}"
        raw = _fields(raw, {"tile", "q", "r", "rotation"}, what)
        tile_id, rotation = raw["tile"], raw["rotation"]
        if not isinstance(tile_id, str) or tile_id not in registry.tiles:
            raise TileSetupError(f"{what}: unknown tile {tile_id!r}.")
        try:
            position = check_position((raw["q"], raw["r"]))
        except BoardError as exc:
            raise TileSetupError(f"{what}: {exc}") from exc
        if type(rotation) is not int or rotation not in EDGES:
            raise TileSetupError(f"{what}: a rotation is an integer from 0 to 5, not {rotation!r}.")
        if position in found:
            raise TileSetupError(f"{what}: position {position} is used twice.")
        found[position] = Placement(tile_id, position, rotation)
    try:
        start = check_position(start_position)
    except BoardError as exc:
        raise TileSetupError(f"Start position: {exc}") from exc
    if start not in found:
        raise TileSetupError(f"Start position {start} holds no tile of the layout.")
    return StartingLayout(tuple(found.values()), start)


@dataclass(frozen=True)
class TileSetup:
    """One game's tiles. Every copy is its own instance and remembers its pool."""

    placed: Mapping[Position, TileInstance]
    stacks: tuple[tuple[TileInstance, ...], tuple[TileInstance, ...]]  # index 0 is the top
    source_pools: Mapping[str, int]  # instance id -> 1 or 2, placed tiles included
    start_position: Position

    def remaining(self) -> tuple[int, int]:
        return (len(self.stacks[0]), len(self.stacks[1]))


def set_up(
    registry: TileRegistry,
    layout: StartingLayout,
    enabled: Iterable[str],
    rng: random.Random | None = None,
) -> TileSetup:
    """Give one game its tiles. ``rng`` defaults to an unpredictable source."""

    totals = registry.totals(enabled)
    needed = Counter(placement.tile_id for placement in layout.placements)
    for tile_id, count in needed.items():
        available = sum(totals.get(tile_id, (0, 0)))
        if count > available:
            raise TileSetupError(
                f"The starting layout needs {count} of {tile_id}; the enabled content sets register {available}."
            )

    # Instances are numbered in registry order, before any shuffle.
    pools: list[list[TileInstance]] = [[], []]
    source_pools: dict[str, int] = {}
    for index, number in enumerate(POOL_NUMBERS):
        for tile_id, counts in totals.items():
            for _ in range(counts[index]):
                instance = TileInstance(f"t{len(source_pools) + 1}", tile_id)
                source_pools[instance.instance_id] = number
                pools[index].append(instance)

    placed: dict[Position, TileInstance] = {}
    for placement in layout.placements:
        pool = next(p for p in pools if any(t.tile_id == placement.tile_id for t in p))  # pool 1 first
        taken = pool.pop(next(i for i, t in enumerate(pool) if t.tile_id == placement.tile_id))
        placed[placement.position] = TileInstance(taken.instance_id, taken.tile_id, placement.rotation)

    source = rng if rng is not None else random.SystemRandom()
    for pool in pools:
        source.shuffle(pool)
    return TileSetup(
        MappingProxyType(placed),
        (tuple(pools[0]), tuple(pools[1])),
        MappingProxyType(source_pools),
        layout.start_position,
    )
