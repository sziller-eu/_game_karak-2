"""The discovery domain model (issue 58, PR A): criteria 1 to 4, and no boundary (12).

Expected rotations are worked out here from the exits, not taken from the module.
"""

from __future__ import annotations

import random

import pytest

from karak2.engine.board import (
    DIRECTIONS,
    GEOMETRIES,
    Board,
    BoardSnapshot,
    TileDefinition,
    TileInstance,
    neighbor,
    positions_within,
)
from karak2.engine.discovery import (
    DiscoveryError,
    DrawPools,
    PendingDiscovery,
    check_conservation,
    confirm,
    discover,
    eligible_targets,
    expansion_sites,
    pending_exits,
    rotate,
    valid_rotations,
)
from karak2.engine.tiles import load_layout, load_registry, set_up
from karak2.engines import tile_registry
from karak2.engines.content_loader import load_tiles
from karak2.engines.starting_layout import START_POSITION, STARTING_LAYOUT

MAINTAINED = load_tiles()

DEFINITIONS = {name: TileDefinition(name, exits) for name, exits in GEOMETRIES.items()}
PLAYABLE = [name for name, exits in GEOMETRIES.items() if exits]


def tile(instance_id, name="HEX_6A", rotation=0):
    return TileInstance(instance_id, name, rotation)


def board_of(*placed):
    """``placed`` is ((q, r), instance) pairs."""

    return Board(DEFINITIONS, dict(placed))


START = board_of(((0, 0), tile("start")))
ONE = DrawPools((tile("t1"),))


def refused(code, action, *args):
    with pytest.raises(DiscoveryError) as caught:
        action(*args)
    assert caught.value.code == code


# -- 1: targets ------------------------------------------------------------------


def test_every_open_side_of_the_origin_is_a_target():
    assert set(eligible_targets(START, ONE, (0, 0))) == set(DIRECTIONS)


def test_occupied_blocked_and_distant_targets_are_refused():
    board = board_of(((0, 0), tile("a", "HEX_2C")), ((1, 0), tile("b")))  # exits east and west

    assert eligible_targets(board, ONE, (0, 0)) == ((-1, 0),)
    refused("occupied", discover, board, ONE, (0, 0), (1, 0))
    refused("blocked", discover, board, ONE, (0, 0), (0, 1))
    refused("not_adjacent", discover, board, ONE, (0, 0), (-2, 0))
    refused("not_adjacent", discover, board, ONE, (0, 0), (0, 0))
    refused("no_origin", discover, board, ONE, (5, 5), (6, 5))
    assert board.tiles.keys() == {(0, 0), (1, 0)} and ONE.remaining() == (1, 0)


def test_with_both_pools_empty_nothing_is_eligible():
    empty = DrawPools()

    assert eligible_targets(START, empty, (0, 0)) == ()
    refused("no_tiles", discover, START, empty, (0, 0), (1, 0))
    refused("no_tiles", empty.draw)


def test_a_closed_board_cannot_grow_although_tiles_remain():
    closed = board_of(((0, 0), tile("a", "HEX_1A", 0)), ((1, 0), tile("b", "HEX_1A", 3)))

    assert expansion_sites(closed) == ()
    assert eligible_targets(closed, ONE, (0, 0)) == eligible_targets(closed, ONE, (1, 0)) == ()
    assert not ONE.is_empty()
    assert set(expansion_sites(START)) == set(DIRECTIONS)


# -- 2: the draw -----------------------------------------------------------------


def test_the_top_tile_is_drawn_from_the_first_pool_then_the_second():
    pools = DrawPools((tile("a1"), tile("a2")), (tile("b1"), tile("b2")))
    drawn = []
    while not pools.is_empty():
        instance, number, after = pools.draw()
        drawn.append((instance.instance_id, number, after.remaining()))
        pools = after

    assert drawn == [("a1", 1, (1, 2)), ("a2", 1, (0, 2)), ("b1", 2, (0, 1)), ("b2", 2, (0, 0))]


def test_a_discovery_keeps_identity_pool_and_the_order_of_the_rest():
    pools = DrawPools((), (tile("b1", "HEX_2C"), tile("b2"), tile("b3")))

    pending, after = discover(START, pools, (0, 0), (1, 0))

    assert (pending.instance.instance_id, pending.instance.tile_id, pending.source_pool) == ("b1", "HEX_2C", 2)
    assert (pending.origin, pending.position, pending.entry_edge) == ((0, 0), (1, 0), 3)
    assert after.second == pools.second[1:] and pools.remaining() == (0, 3)
    assert (1, 0) not in START.tiles


def test_only_one_discovery_is_pending_at_a_time():
    pools = DrawPools((tile("t1"), tile("t2")))
    pending, after = discover(START, pools, (0, 0), (1, 0))

    refused("placement_pending", discover, START, after, (0, 0), (-1, 0), pending)


def test_a_tile_without_exits_is_never_left_pending():
    refused("unplaceable", discover, START, DrawPools((tile("t", "HEX_0A"),)), (0, 0), (1, 0))


# -- 3: rotations ----------------------------------------------------------------


@pytest.mark.parametrize("name", PLAYABLE)
@pytest.mark.parametrize("direction", range(6))
def test_rotations_for_every_topology_and_entry_direction(name, direction):
    entry = (direction + 3) % 6
    expected = sorted({(entry - edge) % 6 for edge in GEOMETRIES[name]})

    pending, _ = discover(START, DrawPools((tile("t", name),)), (0, 0), neighbor((0, 0), direction))

    assert list(valid_rotations(GEOMETRIES[name], entry)) == expected
    assert len(expected) == len(GEOMETRIES[name])  # look-alikes are all kept
    assert pending.instance.rotation == expected[0]
    for turn, order in (("left", expected), ("right", expected[::-1])):
        current, seen = pending, []
        for _ in expected:
            current = rotate(DEFINITIONS, current, turn)
            seen.append(current.instance.rotation)
            assert entry in pending_exits(DEFINITIONS, current)
            assert current.instance.instance_id == "t"
        start = order.index(expected[0])
        assert seen == order[start + 1 :] + order[: start + 1]
        assert current == pending  # a full cycle returns to the start


def test_left_counts_up_and_right_counts_down():
    pending = PendingDiscovery(tile("t", "HEX_6A", 0), 1, (0, 0), (1, 0))

    assert rotate(DEFINITIONS, pending, "left").instance.rotation == 1
    assert rotate(DEFINITIONS, pending, "right").instance.rotation == 5
    refused("invalid_turn", rotate, DEFINITIONS, pending, "up")


def test_a_single_valid_rotation_stays_where_it_is():
    pending, _ = discover(START, DrawPools((tile("t", "HEX_1A"),)), (0, 0), (1, 0))

    assert rotate(DEFINITIONS, pending, "left") == rotate(DEFINITIONS, pending, "right") == pending


# -- confirmation ----------------------------------------------------------------


def snapshot_of(board, **standing):
    return BoardSnapshot(board, positions_within(1), standing)


def test_confirming_places_that_instance_connects_it_and_moves_the_player():
    pending, _ = discover(START, DrawPools((tile("t", "HEX_2C"),)), (0, 0), (1, 0))
    before = snapshot_of(START, ada="start", bea="start")

    after = confirm(before, "ada", pending)

    assert after.board.tiles[(1, 0)] == pending.instance
    assert after.board.connections() == (("start", "t"),)
    assert dict(after.player_tiles) == {"ada": "t", "bea": "start"}
    assert after.display_positions == before.display_positions
    assert (1, 0) not in before.board.tiles and before.player_tiles["ada"] == "start"


def test_confirming_is_checked_again():
    pending = PendingDiscovery(tile("t", "HEX_1A", 3), 1, (0, 0), (1, 0))

    refused("blocked_entry", confirm, snapshot_of(START, ada="start"), "ada",
            PendingDiscovery(tile("t", "HEX_1A", 0), 1, (0, 0), (1, 0)))
    taken = board_of(((0, 0), tile("start")), ((1, 0), tile("other")))
    refused("occupied", confirm, snapshot_of(taken, ada="start"), "ada", pending)
    refused("not_at_origin", confirm, snapshot_of(taken, ada="other"), "ada", pending)
    refused("not_at_origin", confirm, snapshot_of(START, ada="start"), "bea", pending)
    shut = board_of(((0, 0), tile("start", "HEX_1A", 3)))
    refused("blocked", confirm, snapshot_of(shut, ada="start"), "ada", pending)


# -- 12: no boundary -------------------------------------------------------------


@pytest.mark.parametrize("direction", range(6))
def test_the_board_grows_without_limit(direction):
    steps = 300
    pools = DrawPools(tuple(tile(f"t{n}") for n in range(steps)))
    snapshot, here = snapshot_of(START, ada="start"), (0, 0)
    for _ in range(steps):
        ahead = neighbor(here, direction)
        pending, pools = discover(snapshot.board, pools, here, ahead)
        snapshot, here = confirm(snapshot, "ada", pending), ahead

    assert here == (DIRECTIONS[direction][0] * steps, DIRECTIONS[direction][1] * steps)
    assert snapshot.position_of("ada") == here


# -- 4: conservation, and games from the registry --------------------------------

REGISTRY = load_registry(MAINTAINED, tile_registry.CONTENT_SETS)
LAYOUT = load_layout(STARTING_LAYOUT, START_POSITION, REGISTRY)
SELECTIONS = [("base",), ("base", "imperium"), ("base", "imperium", "chaos", "inferno")]


def game(enabled, seed):
    setup = set_up(REGISTRY, LAYOUT, enabled, random.Random(seed))
    board = Board(REGISTRY.definitions, setup.placed)
    registered = {tile_id: sum(pair) for tile_id, pair in REGISTRY.totals(enabled).items()}
    start = setup.placed[setup.start_position].instance_id
    return registered, BoardSnapshot(board, (), {"ada": start}), DrawPools(*setup.stacks)


def walk(enabled, seed):
    """Discover until nothing can be discovered, checking the counts after every step."""

    registered, snapshot, pools = game(enabled, seed)
    rng, drawn, order = random.Random(seed), [], [*pools.first, *pools.second]
    while not pools.is_empty():
        board = snapshot.board
        sites = [
            (position, target)
            for position in board.tiles
            for target in eligible_targets(board, pools, position)
        ]
        if not sites:
            break
        origin, target = rng.choice(sites)
        standing = {"ada": board.tiles[origin].instance_id}
        snapshot = BoardSnapshot(board, (), standing)
        pending, pools = discover(board, pools, origin, target)
        check_conservation(registered, board, pools, pending)
        pending = rotate(board.definitions, pending, rng.choice(("left", "right")))
        check_conservation(registered, board, pools, pending)
        snapshot = confirm(snapshot, "ada", pending)
        check_conservation(registered, snapshot.board, pools)
        assert snapshot.board.tiles[target] == pending.instance
        drawn.append(pending.instance.instance_id)
    return drawn, order, pools


@pytest.mark.parametrize("enabled", SELECTIONS, ids="+".join)
@pytest.mark.parametrize("seed", range(10))
def test_whole_games_conserve_every_tile_and_follow_the_stacked_order(enabled, seed):
    drawn, order, pools = walk(enabled, seed)

    assert drawn == [instance.instance_id for instance in order[: len(drawn)]]
    assert len(drawn) + sum(pools.remaining()) == len(order)


def test_some_game_draws_its_last_tile():
    drawn, order, pools = next(found for seed in range(50) if (found := walk(("base",), seed))[2].is_empty())

    assert len(drawn) == len(order) and pools.remaining() == (0, 0)


def test_a_refused_request_leaves_the_counts_as_they_were():
    registered, snapshot, pools = game(("base",), 1)
    before = (dict(snapshot.board.tiles), pools)

    refused("not_adjacent", discover, snapshot.board, pools, (0, 0), (9, 9))

    assert (dict(snapshot.board.tiles), pools) == before
    check_conservation(registered, snapshot.board, pools)


def test_a_lost_extra_or_doubled_tile_is_detected():
    registered, snapshot, pools = game(("base",), 1)
    board = snapshot.board

    refused("not_conserved", check_conservation, registered, board, DrawPools(pools.first[1:], pools.second))
    refused("not_conserved", check_conservation, registered, board, DrawPools(pools.first + pools.first[:1], pools.second))


def test_games_do_not_share_their_tiles():
    _, _, first = game(("base",), 7)
    _, snapshot, second = game(("base",), 7)

    discover(snapshot.board, first, (0, 0), eligible_targets(snapshot.board, first, (0, 0))[0])

    assert first == second and first.remaining() == second.remaining()
