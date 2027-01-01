"""Turn order, turn and control ownership, counters and the control invariant."""

from __future__ import annotations

import pytest
from runtime_helpers import HOT, MULTI, HookedEngine, ready_game, started_game

from karak2.engine import Interaction, PendingDecision
from karak2.engines.placeholder import PlaceholderEngine
from karak2.runtime import AuthorizationDenied, Lifecycle, NotFound, RevisionConflict
from karak2.runtime.runtime import InvariantViolation


def seen(game, access=None):
    return game.rt.project(access or game.ha)["interaction"]


@pytest.mark.parametrize("players", [2, 3])
def test_turns_follow_seat_order_and_a_round_ends_after_the_last_seat(players):
    game = ready_game(HOT, seats=players, engine=PlaceholderEngine())
    game.rt.start(game.ha, game.rev)
    order = [f"p{n}" for n in range(1, players + 1)]

    for turn in range(2 * players + 1):
        now = seen(game)
        assert (now["turn_owner"], now["control_owner"]) == (order[turn % players],) * 2
        assert (now["turn_number"], now["round_number"]) == (turn + 1, turn // players + 1)
        assert now["decision"]["kind"] == "end_turn"
        assert now["decision"]["choices"][0] == {"command": "pass_turn", "label": "End Turn", "payload": {}}
        game.rt.execute_command(game.ha, game.rev, "pass_turn")


def test_removed_seats_leave_the_order_of_the_remaining_ones():
    game = ready_game(HOT, seats=3, engine=PlaceholderEngine())
    game.rt.remove_seat(game.ha, game.rev, "p2")
    game.rt.start(game.ha, game.rev)
    assert seen(game)["turn_owner"] == "p1"
    game.rt.execute_command(game.ha, game.rev, "pass_turn")
    assert seen(game)["turn_owner"] == "p3"


def test_every_participant_sees_the_same_state_and_only_the_controller_may_act():
    game = started_game(MULTI, guests=("Ben", "Cleo"), engine=PlaceholderEngine())
    everyone = [game.ha, *(g.access for g in game.guests)]
    views = [game.rt.project(a) for a in everyone]

    assert [v["interaction"] for v in views] == [views[0]["interaction"]] * 3
    assert [v["game"] for v in views] == [views[0]["game"]] * 3
    assert [v["permissions"]["can_issue_commands"] for v in views] == [True, False, False]
    assert [v["available_commands"] for v in views] == [["move", "pass_turn", "skip_movement", "test_adjust", "test_extra", "test_mark", "test_request", "test_suppress"], [], []]
    before = views[0]
    for other in everyone[1:]:
        with pytest.raises(AuthorizationDenied):
            game.rt.execute_command(other, game.rev, "pass_turn")
    assert game.rt.project(game.ha) == before


def test_a_repeated_request_with_the_old_revision_ends_only_one_turn():
    game = started_game(HOT, engine=PlaceholderEngine())
    revision = game.rev
    game.rt.execute_command(game.ha, revision, "pass_turn")

    with pytest.raises(RevisionConflict):
        game.rt.execute_command(game.ha, revision, "pass_turn")

    assert seen(game)["turn_number"] == 2


def test_the_placeholder_cannot_finish_a_game_and_abort_still_can():
    game = started_game(MULTI, engine=PlaceholderEngine())
    with pytest.raises(NotFound):
        game.rt.execute_command(game.ha, game.rev, "finish_game")
    game.rt.execute_command(game.ha, game.rev, "pass_turn")  # the host no longer holds control

    game.rt.abort(game.ha, game.rev)

    view = game.rt.project(game.ha)
    assert view["lifecycle"] == "results" and view["results"] == {"reason": "aborted", "engine": None}
    assert view["interaction"] is None and view["permissions"]["can_issue_commands"] is False


def test_there_is_no_interaction_outside_a_running_game():
    assert seen(ready_game(engine=PlaceholderEngine())) is None


def test_turn_owner_and_control_owner_are_independent():
    class Responding(PlaceholderEngine):
        def interaction(self):
            current = super().interaction()
            return Interaction(current.turn_owner, "p2", 1, 1, PendingDecision("respond", "Respond.", frozenset({"pass_turn"})))

    game = started_game(MULTI, engine=Responding())

    assert (seen(game)["turn_owner"], seen(game)["control_owner"]) == ("p1", "p2")
    with pytest.raises(AuthorizationDenied):
        game.rt.execute_command(game.ha, game.rev, "pass_turn")  # turn owner without control
    game.rt.execute_command(game.guests[0].access, game.rev, "pass_turn")


@pytest.mark.parametrize("broken", [None, "p9"], ids=["nobody", "unseated"])
def test_a_running_game_without_a_valid_control_owner_faults(broken):
    engine = HookedEngine()
    game = started_game(HOT, engine=engine)
    good = engine.interaction
    engine.on_apply = lambda command: setattr(
        engine, "interaction", lambda: None if broken is None else Interaction("p1", broken, 1, 1, good().decision)
    )

    with pytest.raises(InvariantViolation):
        game.rt.execute_command(game.ha, game.rev, "pass_turn")

    assert game.rt.lifecycle is Lifecycle.FAULTED
    assert game.rt.project(game.ha)["interaction"] is None
