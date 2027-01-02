"""The tile registry, the starting layout and one game's draw pools (issue 54, increment A).

Expected quantities are computed from the registry, so that it can be edited without
editing tests. Cases that need particular counts use small registries of their own.
"""

from __future__ import annotations

import ast
import copy
import dataclasses
import itertools
import random
from collections import Counter
from pathlib import Path

import pytest

from karak2.engine.board import GEOMETRIES, Board
from karak2.engine.tiles import TileSetupError, load_layout, load_registry, set_up
from karak2.engines import tile_registry
from karak2.engines.content_loader import load_tiles, read_mapping
from karak2.engines.starting_layout import START_POSITION, STARTING_LAYOUT

MAINTAINED = load_tiles()

REGISTRY = load_registry(MAINTAINED, tile_registry.CONTENT_SETS)
LAYOUT = load_layout(STARTING_LAYOUT, START_POSITION, REGISTRY)
OPTIONAL = ("imperium", "chaos", "inferno")
SELECTIONS = [("base", *extra) for n in range(4) for extra in itertools.combinations(OPTIONAL, n)]

TILES = {
    "a": {"geometry": "HEX_6A", "artwork_id": "a"},
    "b": {"geometry": "HEX_2C", "artwork_id": "b"},
}


def sets(base, **others):
    found = {"base": {"mandatory": True, "pools": base}}
    found.update({name: {"mandatory": False, "pools": pools} for name, pools in others.items()})
    return found


def place(tile, q=0, r=0, rotation=0):
    return {"tile": tile, "q": q, "r": r, "rotation": rotation}


def small(base, layout=(place("a"),), **others):
    registry = load_registry(TILES, sets(base, **others))
    return registry, load_layout(layout, (0, 0), registry)


def every_tile(setup):
    return [*setup.placed.values(), *setup.stacks[0], *setup.stacks[1]]


class Recording(random.Random):
    """Counts shuffles and keeps what each was given."""

    def __init__(self, seed=0):
        super().__init__(seed)
        self.given = []

    def shuffle(self, items):
        self.given.append([tile.instance_id for tile in items])
        super().shuffle(items)


# -- the registry and layout as maintained ---------------------------------------


def test_the_registry_file_repeats_no_key():
    # Python would silently keep the last of two equal keys, losing a hand-entered count.
    tree = ast.parse(Path(tile_registry.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            keys = [key.value for key in node.keys]
            assert len(keys) == len(set(keys)), [k for k, n in Counter(keys).items() if n > 1]


def test_a_tile_written_twice_in_the_definitions_is_refused():
    line = "a: {geometry: HEX_6A, artwork_id: a}\n"
    with pytest.raises(TileSetupError, match="written twice"):
        read_mapping(line + line, "tiles.yaml", TileSetupError)


def test_artwork_is_referred_to_by_id_only():
    assert all(set(raw) - {"populated"} == {"geometry", "artwork_id"} for raw in MAINTAINED.values())


def test_the_default_layout_is_three_connected_tiles_with_the_start_in_the_middle():
    setup = set_up(REGISTRY, LAYOUT, ["base"], random.Random(1))
    board = Board(REGISTRY.definitions, setup.placed)

    assert {position: tile.tile_id for position, tile in setup.placed.items()} == {
        (-1, 0): "HEX6A_w_terrain",
        (0, 0): "HEX6A_h_start",
        (1, 0): "HEX6A_w_terrain",
    }
    assert setup.start_position == (0, 0)
    assert len(board.connections()) == 2
    assert len({tile.instance_id for tile in setup.placed.values()}) == 3


@pytest.mark.parametrize("enabled", SELECTIONS, ids="+".join)
def test_every_tile_is_conserved_for_every_selection(enabled):
    totals = REGISTRY.totals(enabled)
    setup = set_up(REGISTRY, LAYOUT, enabled, random.Random(1))
    tiles = every_tile(setup)

    assert len(tiles) == sum(sum(pair) for pair in totals.values())
    assert len({tile.instance_id for tile in tiles}) == len(tiles)
    assert Counter(tile.tile_id for tile in tiles) == +Counter({t: sum(pair) for t, pair in totals.items()})
    placed = Counter(tile.tile_id for tile in setup.placed.values())
    for number, stack in enumerate(setup.stacks, start=1):
        assert all(setup.source_pools[tile.instance_id] == number for tile in stack)
    for index, number in enumerate((1, 2)):
        from_pool = Counter(t.tile_id for t in tiles if setup.source_pools[t.instance_id] == number)
        assert from_pool == +Counter({t: pair[index] for t, pair in totals.items()})
    assert sum(setup.remaining()) == len(tiles) - sum(placed.values())


def test_enabled_sets_add_up_for_a_picture_they_share():
    shared = "HEX4C_sw_terrain"
    base = tile_registry.CONTENT_SETS["base"]["pools"][shared]
    extra = tile_registry.CONTENT_SETS["imperium"]["pools"][shared]

    assert REGISTRY.totals(["base", "imperium"])[shared] == (base[0] + extra[0], base[1] + extra[1])


def test_the_order_of_the_selection_does_not_matter():
    first = set_up(REGISTRY, LAYOUT, ["base", "imperium"], random.Random(5))
    second = set_up(REGISTRY, LAYOUT, ["imperium", "base"], random.Random(5))

    assert first.stacks == second.stacks


# -- extraction ------------------------------------------------------------------


def test_extraction_takes_pool_1_first_then_pool_2():
    registry, layout = small({"a": (1, 2)}, layout=(place("a"), place("a", q=1)))
    setup = set_up(registry, layout, ["base"], random.Random(0))

    assert [setup.source_pools[setup.placed[p].instance_id] for p in ((0, 0), (1, 0))] == [1, 2]
    assert setup.remaining() == (0, 1)


def test_the_contributing_set_has_no_say_in_extraction():
    registry, layout = small({"a": (0, 1)}, extra={"a": (1, 0)})
    setup = set_up(registry, layout, ["base", "extra"], random.Random(0))

    assert setup.source_pools[setup.placed[(0, 0)].instance_id] == 1  # pool 1, although base gave pool 2
    assert setup.remaining() == (0, 1)


def test_a_layout_that_needs_too_many_fails_and_says_why():
    registry, layout = small({"a": (1, 0)}, layout=(place("a"), place("a", q=1)), extra={"a": (1, 0)})

    with pytest.raises(TileSetupError, match="needs 2 of a; .* register 1"):
        set_up(registry, layout, ["base"])
    assert set_up(registry, layout, ["base", "extra"]).remaining() == (0, 0)


def test_a_tile_the_layout_omits_stays_in_its_pool():
    registry = load_registry(MAINTAINED, tile_registry.CONTENT_SETS)
    without_start = load_layout([place("HEX6A_w_terrain")], (0, 0), registry)
    setup = set_up(registry, without_start, ["base"], random.Random(0))

    assert [t.tile_id for t in setup.stacks[0]].count("HEX6A_h_start") == registry.totals(["base"])["HEX6A_h_start"][0]


def test_the_placement_rotation_is_kept():
    registry, layout = small({"b": (1, 0)}, layout=(place("b", rotation=2),))

    assert set_up(registry, layout, ["base"]).placed[(0, 0)].rotation == 2


# -- shuffling and independence --------------------------------------------------


def test_each_pool_is_shuffled_once_after_extraction():
    source = Recording()
    setup = set_up(REGISTRY, LAYOUT, ["base"], source)
    taken = {tile.instance_id for tile in setup.placed.values()}

    assert len(source.given) == 2
    assert [len(given) for given in source.given] == list(setup.remaining())
    assert not taken & {instance_id for given in source.given for instance_id in given}


def test_the_same_seed_gives_the_same_order_and_another_seed_a_different_one():
    one, two, other = (set_up(REGISTRY, LAYOUT, ["base"], random.Random(seed)) for seed in (7, 7, 8))

    assert one.stacks == two.stacks
    assert one.stacks != other.stacks


def test_without_a_given_source_games_differ():
    orders = {set_up(REGISTRY, LAYOUT, ["base"]).stacks for _ in range(3)}

    assert len(orders) > 1


def test_setting_up_games_changes_neither_the_registry_nor_its_data():
    before = copy.deepcopy((MAINTAINED, tile_registry.CONTENT_SETS, STARTING_LAYOUT))
    totals = dict(REGISTRY.totals(["base", "imperium"]))

    first = set_up(REGISTRY, LAYOUT, ["base", "imperium"], random.Random(1))
    second = set_up(REGISTRY, LAYOUT, ["base", "imperium"], random.Random(1))

    assert first is not second and first.stacks == second.stacks
    assert (MAINTAINED, tile_registry.CONTENT_SETS, STARTING_LAYOUT) == before
    assert dict(REGISTRY.totals(["base", "imperium"])) == totals


def test_the_loaded_registry_and_a_game_cannot_be_altered():
    setup = set_up(REGISTRY, LAYOUT, ["base"])

    with pytest.raises(TypeError):
        REGISTRY.content_sets["base"].counts["HEX6A_w_terrain"] = (9, 9)
    with pytest.raises(TypeError):
        REGISTRY.tiles["new"] = None
    with pytest.raises(TypeError):
        setup.placed[(5, 5)] = None
    with pytest.raises(dataclasses.FrozenInstanceError):
        setup.stacks = ((), ())


def test_later_edits_of_the_given_data_do_not_reach_a_loaded_registry():
    data = sets({"a": [1, 0]})
    registry = load_registry(TILES, data)
    data["base"]["pools"]["a"][0] = 50

    assert registry.totals(["base"])["a"] == (1, 0)


# -- refusals --------------------------------------------------------------------


@pytest.mark.parametrize("pair", [(-1, 0), (0, -2), (1.0, 0), ("1", 0), (True, 0), (None, 0), (1,), (1, 0, 0), 1])
def test_counts_are_two_non_negative_integers(pair):
    with pytest.raises(TileSetupError, match="counts are two whole numbers"):
        load_registry(TILES, sets({"a": pair}))


@pytest.mark.parametrize(
    "tiles,content,message",
    [
        ({"a": {"geometry": "HEX_9Z", "artwork_id": "a"}}, sets({}), "unknown geometry"),
        ({"a": {"geometry": "HEX_0A", "artwork_id": "a"}}, sets({}), "at least one exit"),
        ({"a": {"geometry": "HEX_6A", "artwork_id": "A.png"}}, sets({}), "malformed artwork id"),
        ({"a": {"geometry": "HEX_6A"}}, sets({}), "holds exactly"),
        ({**TILES, "c": {"geometry": "HEX_6A", "artwork_id": "a"}}, sets({}), "already belongs to a"),
        (TILES, sets({"z": (1, 0)}), "unknown tile"),
        (TILES, {"extra": {"mandatory": False, "pools": {}}}, "mandatory content set 'base'"),
        (TILES, {"base": {"mandatory": False, "pools": {}}}, "mandatory content set 'base'"),
        (TILES, {"base": {"mandatory": 1, "pools": {}}}, "true or false"),
    ],
)
def test_an_invalid_registry_is_refused(tiles, content, message):
    with pytest.raises(TileSetupError, match=message):
        load_registry(tiles, content)


@pytest.mark.parametrize(
    "enabled,message",
    [
        (["base", "dragons"], "Unknown content set: 'dragons'"),
        (["base", 3], "Unknown content set"),
        (["base", "imperium", "imperium"], "more than once: imperium"),
        (["base", "base"], "more than once: base"),
        (["imperium"], "base is mandatory"),
        ([], "base is mandatory"),
        ("base", "not one text"),
    ],
)
def test_an_invalid_selection_is_refused(enabled, message):
    with pytest.raises(TileSetupError, match=message):
        set_up(REGISTRY, LAYOUT, enabled)


@pytest.mark.parametrize(
    "layout,start,message",
    [
        ([place("a"), place("b")], (0, 0), "used twice"),
        ([place("z")], (0, 0), "unknown tile"),
        ([place("a", rotation=6)], (0, 0), "rotation"),
        ([place("a", rotation=True)], (0, 0), "rotation"),
        ([place("a", q=0.5)], (0, 0), "pair of integers"),
        ([{"tile": "a"}], (0, 0), "holds exactly"),
        ([place("a")], (1, 0), "holds no tile"),
        ([place("a")], None, "Start position"),
        ([], (0, 0), "holds no tile"),
    ],
)
def test_an_invalid_layout_is_refused(layout, start, message):
    registry = load_registry(TILES, sets({"a": (2, 0), "b": (2, 0)}))

    with pytest.raises(TileSetupError, match=message):
        load_layout(layout, start, registry)


def test_every_registered_geometry_is_a_known_exit_pattern():
    assert {entry.geometry for entry in REGISTRY.tiles.values()} <= set(GEOMETRIES)
