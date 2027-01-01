"""Movement-action combinations: phases, the allowance and the synthetic mandatory case."""

from __future__ import annotations

import pytest
from runtime_helpers import HOT, MULTI, ready_game

from karak2.engines.placeholder import PlaceholderEngine
from karak2.runtime import AuthorizationDenied, Conflict

# Synthetic board: t1 (0,0) joins t2 (1,0, raises the mandatory case) and t3 (1,-1); t2 joins t7,
# t3 does not.


def start(mode=HOT):
    game = ready_game(mode, guests=("Ben",) if mode is MULTI else (), seats=2, engine=PlaceholderEngine())
    game.rt.start(game.ha, game.rev)
    return game


def do(game, command, access=None, **payload):
    return game.rt.execute_command(access or game.ha, game.rev, command, payload)


def move(game, target):
    return do(game, "move", instance_id=target)


def view(game, access=None):
    return game.rt.project(access or game.ha)


def progress(game, access=None):
    p = view(game, access)["game"]["turn_progress"]
    return p["phase"], p["completed"], p["allowance"]


def commands(game):
    return set(view(game)["interaction"]["decision"]["commands"])


ALWAYS = {"pass_turn", "test_request", "test_mark", "test_extra", "test_suppress", "test_adjust"}


def test_each_phase_offers_its_own_commands():
    game = start()
    assert progress(game) == ("movement", 0, 2)
    assert commands(game) == ALWAYS | {"move", "skip_movement"}

    do(game, "skip_movement")
    assert progress(game) == ("action", 0, 2)
    assert commands(game) == ALWAYS | {"test_action", "skip_action", "move"}

    do(game, "test_action")
    assert progress(game) == ("movement", 1, 2)
    move(game, "t3")
    assert progress(game) == ("action", 1, 2)
    assert commands(game) == ALWAYS | {"test_action", "skip_action"}  # the last one: no next move

    do(game, "skip_action")
    assert progress(game) == ("spent", 2, 2)
    assert commands(game) == ALWAYS
    assert view(game)["interaction"]["turn_number"] == 1  # nothing ended by itself


def test_moving_from_an_optional_action_phase_skips_it():
    game = start()
    move(game, "t3")
    before = view(game)
    with pytest.raises(Conflict):
        move(game, "t7")
    assert view(game) == before  # a refused move skips nothing

    move(game, "t1")
    assert progress(game) == ("action", 1, 2)


def test_the_mandatory_interaction_blocks_everything_and_concludes_its_combination():
    game = start()
    move(game, "t2")
    assert progress(game) == ("mandatory", 0, 2)
    assert commands(game) == {"test_resolve"}

    revision = game.rev
    for command, payload in [
        ("pass_turn", {}), ("skip_action", {}), ("test_action", {}), ("skip_movement", {}), ("test_extra", {}),
        ("move", {"instance_id": "t7"}), ("test_mark", {"player_id": "p2"}), ("test_request", {"player_id": "p2"}),
    ]:
        with pytest.raises(Conflict):
            do(game, command, **payload)
    assert game.rev == revision

    do(game, "test_resolve")
    assert progress(game) == ("movement", 1, 2)
    move(game, "t7")
    assert progress(game) == ("action", 1, 2)


def test_an_extra_combination_reopens_movement_for_this_turn_only():
    game = start()
    for command in ("skip_movement", "skip_action", "skip_movement", "skip_action"):
        do(game, command)
    do(game, "test_extra")
    assert progress(game) == ("movement", 2, 3)
    assert "move" in commands(game)

    do(game, "pass_turn")
    assert progress(game) == ("movement", 0, 2)


def test_ending_early_discards_what_is_unused():
    game = start()
    do(game, "test_extra")
    move(game, "t3")
    do(game, "pass_turn")

    assert progress(game) == ("movement", 0, 2)
    assert view(game)["interaction"]["turn_owner"] == "p2"


def test_a_control_transfer_keeps_the_progress_and_only_the_controller_acts():
    game = start(MULTI)
    ben = game.guests[0].access
    do(game, "test_extra")
    do(game, "skip_movement")
    do(game, "skip_action")
    do(game, "skip_movement")
    assert progress(game) == progress(game, ben) == ("action", 1, 3)
    with pytest.raises(AuthorizationDenied):
        do(game, "test_action", ben)

    do(game, "test_request", player_id="p2")
    assert progress(game) == ("action", 1, 3)
    with pytest.raises((AuthorizationDenied, Conflict)):
        do(game, "test_action", ben)
    do(game, "test_response", ben)

    assert progress(game) == ("action", 1, 3)
    assert view(game)["interaction"]["control_owner"] == "p1"
