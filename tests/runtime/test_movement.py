"""Elementary movement: the engine offers and checks connected neighbouring tiles."""

from __future__ import annotations

import pytest
from runtime_helpers import HOT, MULTI, ready_game

from karak2.engines.placeholder import PlaceholderEngine
from karak2.runtime import AuthorizationDenied, Conflict, RevisionConflict, ValidationFailed

# Synthetic board: t1 (0,0) joins t2, t3, t4, t5; a wall separates it from t15 (0,1),
# and t6 (-1,1) is open only on its own side.


def game_of_three(mode=MULTI):
    guests = ("Ben", "Cleo") if mode is MULTI else ()
    game = ready_game(mode, guests=guests, seats=3, engine=PlaceholderEngine())
    game.rt.start(game.ha, game.rev)
    accesses = [game.ha, *(g.access for g in game.guests)] if mode is MULTI else [game.ha] * 3
    return game, dict(zip(("p1", "p2", "p3"), accesses, strict=True))


def view(game, access=None):
    return game.rt.project(access or game.ha)


def offered(game, access=None):
    choices = view(game, access)["interaction"]["decision"]["choices"]
    return sorted(c["payload"]["instance_id"] for c in choices if c["command"] == "move")


def move(game, access, target):
    return game.rt.execute_command(access, game.rev, "move", {"instance_id": target})


@pytest.mark.parametrize("mode", [HOT, MULTI])
def test_steps_follow_connections_and_change_only_the_movers_position(mode):
    game, players = game_of_three(mode)
    before = view(game)
    assert offered(game) == ["t2", "t3", "t4", "t5"]

    assert move(game, players["p1"], "t3").value.result == {"moved": "p1", "instance_id": "t3"}

    after = view(game)
    assert after["board"]["player_tiles"] == {"p1": "t3", "p2": "t1", "p3": "t1"}
    assert {**after["board"], "player_tiles": None} == {**before["board"], "player_tiles": None}
    for key in ("turn_owner", "control_owner", "turn_number", "round_number"):
        assert after["interaction"][key] == before["interaction"][key]
    assert offered(game) == ["t1", "t10", "t12", "t4"]


def test_a_player_may_join_others_and_nothing_else_happens():
    game, _players = game_of_three(HOT)
    move(game, game.ha, "t3")
    move(game, game.ha, "t1")  # back onto the tile the others stand on

    assert set(view(game)["board"]["player_tiles"].values()) == {"t1"}
    assert view(game)["interaction"]["control_owner"] == "p1"
    assert view(game)["game"]["test_markers"] == {"p1": 0, "p2": 0, "p3": 0}


@pytest.mark.parametrize(
    "target",
    ["t1", "t15", "t6", "t7", "t99"],
    ids=["current", "blocked", "blocked-one-sided", "not-a-neighbour", "no-such-tile"],
)
def test_an_unreachable_destination_is_refused_without_change(target):
    game, players = game_of_three()
    before, revision = view(game), game.rev

    with pytest.raises(Conflict) as err:
        move(game, players["p1"], target)

    assert err.value.code == "invalid_destination"
    assert game.rev == revision and view(game) == before


@pytest.mark.parametrize(
    "payload",
    [{}, {"instance_id": 2}, {"instance_id": "t2", "player_id": "p2"}, {"q": 1, "r": 0}],
    ids=["empty", "number", "names-a-player", "coordinates"],
)
def test_only_a_destination_tile_is_accepted(payload):
    game, players = game_of_three()
    with pytest.raises(ValidationFailed):
        game.rt.execute_command(players["p1"], game.rev, "move", payload)


def test_everyone_sees_the_destinations_and_only_the_controller_moves():
    game, players = game_of_three()
    assert offered(game, players["p2"]) == offered(game, players["p3"]) == ["t2", "t3", "t4", "t5"]
    for observer in ("p2", "p3"):
        with pytest.raises(AuthorizationDenied):
            move(game, players[observer], "t2")

    stale = game.rev
    move(game, players["p1"], "t3")
    with pytest.raises(RevisionConflict):
        game.rt.execute_command(players["p1"], stale, "move", {"instance_id": "t1"})


def test_no_move_while_a_response_is_pending():
    game, players = game_of_three()
    game.rt.execute_command(players["p1"], game.rev, "test_request", {"player_id": "p2"})

    assert offered(game) == []
    for who in ("p1", "p2"):
        with pytest.raises((AuthorizationDenied, Conflict)):
            move(game, players[who], "t2")
    assert view(game)["board"]["player_tiles"]["p1"] == "t1"


def test_the_next_player_moves_from_their_own_tile():
    game, players = game_of_three()
    move(game, players["p1"], "t3")
    game.rt.execute_command(players["p1"], game.rev, "pass_turn")

    assert offered(game) == ["t2", "t3", "t4", "t5"]
    move(game, players["p2"], "t2")
    assert view(game)["board"]["player_tiles"] == {"p1": "t3", "p2": "t2", "p3": "t1"}
