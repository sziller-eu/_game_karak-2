"""Player positions: one reference per player, everything else derived."""

from __future__ import annotations

import pytest
from runtime_helpers import HOT, MULTI, ready_game

from karak2.engine import BoardError, BoardSnapshot, CommandSpec, Interaction, PendingDecision, TileInstance
from karak2.engines.placeholder import PlaceholderEngine
from karak2.engines.synthetic_board import starting_board

PLAYERS = ("p1", "p2", "p3")


class RearrangingEngine(PlaceholderEngine):
    """Test only: changes the board and positions, to exercise the invariants."""

    def __init__(self) -> None:
        super().__init__()
        self._commands["edit"] = CommandSpec("edit", "Test only.", dict)

    def interaction(self) -> Interaction | None:
        current = super().interaction()
        if current is None:
            return None
        base = current.decision
        decision = PendingDecision(base.kind, base.prompt, base.commands | {"edit"}, base.choices, base.context)
        return Interaction(current.turn_owner, current.control_owner, current.turn_number, current.round_number, decision)

    def apply(self, command, payload):
        if command != "edit":
            return super().apply(command, payload)
        board, standing = self._board.board, dict(self._board.player_tiles)
        what = payload["what"]
        if what == "turn":
            board = board.turned((0, 0), 1)
        elif what == "spread":
            standing["p2"] = "t2"
        elif what == "remove":
            board = board.removed((0, 0))
        elif what == "replace":
            board = board.removed((0, 0)).placed((0, 0), TileInstance("t9", "HEX_6A"))
        elif what == "nowhere":
            standing["p1"] = "t99"
        elif what == "forget":
            del standing["p1"]
        else:
            standing["p8"] = "t1"
        self._board = BoardSnapshot(board, self._board.display_positions, standing).require_players(self._player_ids)
        return {}


def game_of_three(engine=None, mode=MULTI):
    game = ready_game(mode, guests=("Ben", "Cleo") if mode is MULTI else (), seats=3, engine=engine or PlaceholderEngine())
    game.rt.start(game.ha, game.rev)
    return game


def standing(game, access=None):
    return game.rt.project(access or game.ha)["board"]["player_tiles"]


def edit(game, what):
    game.rt.execute_command(game.ha, game.rev, "edit", {"what": what})


@pytest.mark.parametrize("mode", [HOT, MULTI])
def test_everyone_starts_on_the_tile_at_the_origin_and_sees_the_same(mode):
    game = game_of_three(mode=mode)
    board = game.rt.project(game.ha)["board"]
    origin = next(t["instance_id"] for t in board["tiles"] if (t["q"], t["r"]) == (0, 0))

    assert board["player_tiles"] == dict.fromkeys(PLAYERS, origin)
    assert all(standing(game, guest.access) == board["player_tiles"] for guest in game.guests)


def test_coordinates_and_occupancy_are_derived():
    snapshot = starting_board(PLAYERS)

    assert snapshot.position_of("p2") == (0, 0) and snapshot.occupants("t1") == PLAYERS
    assert snapshot.occupants("t2") == ()
    with pytest.raises(TypeError):
        snapshot.player_tiles["p1"] = "t2"


def test_rotation_keeps_occupants_and_positions_can_differ():
    game = game_of_three(RearrangingEngine())
    edit(game, "spread")
    edit(game, "turn")

    assert standing(game) == {"p1": "t1", "p2": "t2", "p3": "t1"}


@pytest.mark.parametrize("what", ["remove", "replace", "nowhere", "forget", "stranger"])
def test_an_inconsistent_change_is_refused_and_faults_only_that_game(what):
    one, two = game_of_three(RearrangingEngine()), game_of_three(RearrangingEngine())

    with pytest.raises(BoardError):
        edit(one, what)

    assert one.rt.project(one.ha)["lifecycle"] == "faulted"
    assert two.rt.project(two.ha)["lifecycle"] == "in_game" and set(standing(two)) == set(PLAYERS)


def test_turn_and_control_changes_leave_positions_alone():
    game = game_of_three(mode=HOT)
    before = standing(game)
    game.rt.execute_command(game.ha, game.rev, "test_request", {"player_id": "p2"})
    game.rt.execute_command(game.ha, game.rev, "test_response")
    game.rt.execute_command(game.ha, game.rev, "pass_turn")

    assert standing(game) == before
