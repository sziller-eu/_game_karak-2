"""Temporary control transfer, with the placeholder engine's prototype request and response."""

from __future__ import annotations

import pytest
from runtime_helpers import HOT, MULTI, CounterEngine, ready_game, started_game

from karak2.engine import Choice, CommandRejected, PendingDecision, SeatSpec
from karak2.engines.placeholder import PlaceholderEngine
from karak2.runtime import (
    AuthorizationDenied,
    Conflict,
    LifecycleConflict,
    RevisionConflict,
    ValidationFailed,
)


def three():
    """Host Hana (p1), Ben (p2) and Cleo (p3)."""

    game = started_game(MULTI, guests=("Ben", "Cleo"), engine=PlaceholderEngine())
    return game, game.ha, game.guests[0].access, game.guests[1].access


def seen(game, access=None):
    return game.rt.project(access or game.ha)["interaction"]


def ask(game, access, target):
    game.rt.execute_command(access, game.rev, "test_request", {"player_id": target})


def test_control_goes_to_the_responder_and_back_while_the_turn_stays():
    game, hana, ben, _cleo = three()
    before = seen(game)

    ask(game, hana, "p2")
    during = seen(game)
    assert (during["turn_owner"], during["control_owner"]) == ("p1", "p2")
    assert during["decision"]["kind"] == "prototype_response" and "not a game rule" in during["decision"]["context"]

    game.rt.execute_command(ben, game.rev, "test_response")
    assert seen(game) == before


def test_everyone_sees_the_choices_but_only_the_responder_may_use_them():
    game, hana, ben, cleo = three()
    ask(game, hana, "p2")
    views = [game.rt.project(a) for a in (hana, ben, cleo)]

    assert views[0]["interaction"] == views[1]["interaction"] == views[2]["interaction"]
    assert views[2]["interaction"]["decision"]["choices"] == [
        {"command": "test_response", "label": "Test: respond", "payload": {}}
    ]
    assert [v["available_commands"] for v in views] == [[], ["test_response"], []]
    assert [v["permissions"]["can_issue_commands"] for v in views] == [False, True, False]

    for observer in (hana, cleo):  # the turn owner and host, and the third player
        for command in ("test_response", "pass_turn"):
            with pytest.raises(AuthorizationDenied):
                game.rt.execute_command(observer, game.rev, command)
    assert game.rt.project(hana) == views[0]


def test_the_responder_cannot_end_the_turn_or_nest_a_request():
    game, hana, ben, _cleo = three()
    ask(game, hana, "p2")
    revision, state = game.rev, game.rt.project(hana)

    for command, payload in (("pass_turn", {}), ("test_request", {"player_id": "p3"})):
        with pytest.raises(Conflict) as err:
            game.rt.execute_command(ben, revision, command, payload)
        assert err.value.code == "command_not_offered"

    assert game.rev == revision and game.rt.project(hana) == state


def test_in_hotseat_the_pending_response_still_blocks_end_turn():
    game = started_game(HOT, engine=PlaceholderEngine())
    ask(game, game.ha, "p2")

    with pytest.raises(Conflict):
        game.rt.execute_command(game.ha, game.rev, "pass_turn")

    assert seen(game)["control_owner"] == "p2"


def test_stale_requests_and_responses_change_nothing():
    game, hana, ben, _cleo = three()
    start = game.rev
    ask(game, hana, "p2")
    asked = game.rev
    with pytest.raises(RevisionConflict):
        game.rt.execute_command(ben, start, "test_response")
    game.rt.execute_command(ben, asked, "test_response")
    with pytest.raises(RevisionConflict):
        game.rt.execute_command(ben, asked, "test_response")
    assert seen(game)["control_owner"] == "p1"


@pytest.mark.parametrize("target", ["p1", "p9"])
def test_the_engine_refuses_an_illegal_target(target):
    game, hana, _ben, _cleo = three()
    with pytest.raises(Conflict) as err:
        ask(game, hana, target)
    assert err.value.code == "invalid_target" and seen(game)["control_owner"] == "p1"


@pytest.mark.parametrize("payload", [{}, {"player_id": 2}, {"player_id": "p2", "extra": 1}])
def test_a_malformed_payload_is_refused(payload):
    game, hana, _ben, _cleo = three()
    with pytest.raises(ValidationFailed):
        game.rt.execute_command(hana, game.rev, "test_request", payload)


def test_turn_and_round_counters_are_untouched_by_transfers():
    game, hana, ben, cleo = three()
    accesses = {"p1": hana, "p2": ben, "p3": cleo}
    for turn in range(1, 5):
        owner = seen(game)["turn_owner"]
        other = next(p for p in accesses if p != owner)
        ask(game, accesses[owner], other)
        assert (seen(game)["turn_number"], seen(game)["turn_owner"]) == (turn, owner)
        game.rt.execute_command(accesses[other], game.rev, "test_response")
        assert (seen(game)["turn_number"], seen(game)["control_owner"]) == (turn, owner)
        game.rt.execute_command(accesses[owner], game.rev, "pass_turn")
    assert seen(game)["round_number"] == 2


def test_a_silent_responder_keeps_control_and_cannot_leave_a_running_game():
    """Disconnection is not modelled and leaving is a lobby operation: nothing moves control."""

    game, hana, ben, _cleo = three()
    ask(game, hana, "p2")

    with pytest.raises(LifecycleConflict):
        game.rt.leave(ben, game.rev)

    assert seen(game)["control_owner"] == "p2"


def test_the_engine_judges_legality_without_the_runtime():
    engine = PlaceholderEngine()
    engine.setup([SeatSpec("p1", "Ada"), SeatSpec("p2", "Bea")])

    with pytest.raises(CommandRejected):
        engine.apply("test_response", {})
    engine.apply("test_request", {"player_id": "p2"})
    for command, payload in (("pass_turn", {}), ("test_request", {"player_id": "p2"})):
        with pytest.raises(CommandRejected) as err:
            engine.apply(command, payload)
        assert err.value.code == "response_pending"


def test_permitted_commands_do_not_depend_on_enumerated_choices():
    """A decision taking structured input offers no choice, and its command is still accepted."""

    engine = CounterEngine(target=100)
    game = ready_game(MULTI, guests=("Ben",), seats=2, engine=engine)
    game.rt.start(game.ha, game.rev)
    view = game.rt.project(game.ha)
    assert view["interaction"]["decision"]["commands"] == ["add", "reset"]
    assert [c["command"] for c in view["interaction"]["decision"]["choices"]] == ["reset"]  # none for ``add``
    assert view["available_commands"] == ["add", "reset"]

    with pytest.raises(AuthorizationDenied):
        game.rt.execute_command(game.guests[0].access, game.rev, "add", {"amount": 7})
    assert game.rt.execute_command(game.ha, game.rev, "add", {"amount": 7}).value.result == {"total": 7}


def test_a_choice_cannot_name_a_command_the_decision_does_not_permit():
    with pytest.raises(ValueError):
        PendingDecision("x", "X.", frozenset({"a"}), (Choice("b", "B"),))


def test_an_automatic_effect_changes_another_player_and_nothing_about_control():
    game, hana, ben, cleo = three()
    before = game.rt.project(hana)
    assert before["game"]["test_markers"] == {"p1": 0, "p2": 0, "p3": 0}

    game.rt.execute_command(hana, game.rev, "test_mark", {"player_id": "p2"})

    views = [game.rt.project(a) for a in (hana, ben, cleo)]
    assert views[0]["game"] == views[1]["game"] == views[2]["game"]
    assert views[0]["interaction"] == views[1]["interaction"] == views[2]["interaction"]
    assert views[0]["game"]["test_markers"] == {"p1": 0, "p2": 1, "p3": 0}
    assert views[0]["interaction"] == before["interaction"]  # turn, control, counters, decision
    assert [v["available_commands"] for v in views[1:]] == [[], []]  # nothing is asked of them

    game.rt.execute_command(hana, game.rev, "pass_turn")  # no response is waited for
    assert game.rt.project(hana)["game"]["test_markers"]["p2"] == 1


@pytest.mark.parametrize("target", ["p1", "p9"])
def test_a_marker_needs_another_seated_player(target):
    game, hana, _ben, _cleo = three()
    with pytest.raises(Conflict) as err:
        game.rt.execute_command(hana, game.rev, "test_mark", {"player_id": target})
    assert err.value.code == "invalid_target"
    assert set(game.rt.project(hana)["game"]["test_markers"].values()) == {0}


def test_only_the_controller_applies_a_marker_and_not_while_a_response_is_pending():
    game, hana, ben, _cleo = three()
    with pytest.raises(AuthorizationDenied):
        game.rt.execute_command(ben, game.rev, "test_mark", {"player_id": "p3"})
    ask(game, hana, "p2")
    with pytest.raises(Conflict) as err:
        game.rt.execute_command(ben, game.rev, "test_mark", {"player_id": "p3"})
    assert err.value.code == "command_not_offered"


def test_the_host_can_abort_while_another_player_holds_control():
    game, hana, _ben, _cleo = three()
    ask(game, hana, "p2")

    game.rt.abort(hana, game.rev)

    view = game.rt.project(hana)
    assert view["lifecycle"] == "results" and view["results"]["reason"] == "aborted"
    assert view["interaction"] is None
