"""Game-neutral command dispatch and authorisation."""

from __future__ import annotations

import pytest
from runtime_helpers import HOT, MULTI, CounterEngine, HookedEngine, ready_game, started_game

from karak2.engine import AllowedActors
from karak2.runtime import (
    AuthorizationDenied,
    Lifecycle,
    LifecycleConflict,
    NotFound,
    ValidationFailed,
)
from karak2.runtime.commands import is_authorized


@pytest.mark.parametrize(
    "allowed, is_host, owned, expected",
    [
        (AllowedActors.nobody(), True, {"p1"}, False),
        (AllowedActors.nobody(), False, set(), False),
        (AllowedActors.any_participant(), False, set(), True),
        (AllowedActors.host(), True, set(), True),
        (AllowedActors.host(), False, {"p1"}, False),
        (AllowedActors.owners_of("p2"), False, {"p2"}, True),
        (AllowedActors.owners_of("p2"), False, {"p1", "p3"}, False),
        (AllowedActors.owners_of("p2"), True, {"p1"}, False),  # the host gains no authority over other seats
        (AllowedActors.owners_of("p1", "p2"), False, {"p2", "p9"}, True),
        (AllowedActors(seats=frozenset({"p1"}), host_only=True), True, set(), True),  # union of criteria
        (AllowedActors(seats=frozenset({"p1"}), host_only=True), False, {"p1"}, True),
        (AllowedActors(seats=frozenset({"p1"}), host_only=True), False, {"p2"}, False),
    ],
)
def test_authorisation_truth_table(allowed, is_host, owned, expected):
    assert is_authorized(allowed, is_host=is_host, owned_player_ids=owned) is expected


def test_pass_turn_is_allowed_only_for_the_owner_of_the_active_seat():
    game = started_game(guests=("Ben",))  # p1 = host, p2 = Ben; p1 is active
    ben = game.guests[0].access

    with pytest.raises(AuthorizationDenied) as err:
        game.rt.execute_command(ben, game.rev, "pass_turn")
    assert err.value.code == "command_not_allowed"
    assert game.rt.project(game.ha)["game"]["active_player_id"] == "p1"

    game.rt.execute_command(game.ha, game.rev, "pass_turn")
    assert game.rt.project(game.ha)["game"]["active_player_id"] == "p2"
    with pytest.raises(AuthorizationDenied):
        game.rt.execute_command(game.ha, game.rev, "pass_turn")  # the host does not own the active seat now
    game.rt.execute_command(ben, game.rev, "pass_turn")
    assert game.rt.project(game.ha)["game"]["active_player_id"] == "p1"


def test_the_host_has_no_authority_over_other_participants_seats():
    game = started_game(guests=("Ben",))
    game.rt.execute_command(game.ha, game.rev, "pass_turn")  # p2 (Ben) is active now
    revision = game.rev

    with pytest.raises(AuthorizationDenied):
        game.rt.execute_command(game.ha, revision, "pass_turn")

    assert game.rev == revision


def test_a_participant_owning_several_seats_acts_for_whichever_is_active():
    game = started_game(HOT)
    for _ in range(4):
        game.rt.execute_command(game.ha, game.rev, "pass_turn")  # host owns p1 and p2

    assert game.rt.project(game.ha)["game"]["turns_passed"] == 4


def test_finish_game_is_host_only():
    game = started_game(guests=("Ben",))
    revision = game.rev

    with pytest.raises(AuthorizationDenied):
        game.rt.execute_command(game.guests[0].access, revision, "finish_game")
    assert game.rt.lifecycle is Lifecycle.IN_GAME and game.rev == revision

    mutation = game.rt.execute_command(game.ha, revision, "finish_game")
    assert mutation.value.game_finished is True
    assert game.rt.lifecycle is Lifecycle.RESULTS


def test_finishing_is_one_locked_operation_with_one_revision_increment():
    game = started_game()
    revision = game.rev

    mutation = game.rt.execute_command(game.ha, revision, "finish_game")

    assert mutation.revision == revision + 1 == game.rev
    assert game.rt.lifecycle is Lifecycle.RESULTS


def test_no_command_is_accepted_after_the_game_finished():
    game = started_game()
    game.rt.execute_command(game.ha, game.rev, "finish_game")

    for command in ("pass_turn", "finish_game"):
        with pytest.raises(LifecycleConflict):
            game.rt.execute_command(game.ha, game.rev, command)


def test_unknown_commands_and_bad_payloads_are_rejected_without_effect():
    game = started_game(HOT)
    state, revision = game.rt.project(game.ha), game.rev

    with pytest.raises(NotFound) as unknown:
        game.rt.execute_command(game.ha, revision, "teleport")
    with pytest.raises(ValidationFailed) as bad:
        game.rt.execute_command(game.ha, revision, "pass_turn", {"surprise": 1})

    assert unknown.value.code == "unknown_command" and bad.value.code == "invalid_payload"
    assert game.rt.project(game.ha) == state and game.rev == revision


def test_session_operations_are_not_gameplay_commands():
    game = started_game(HOT)

    for name in ("start", "close", "abort", "join", "leave", "add_seat", "assign_seat"):
        with pytest.raises(NotFound):
            game.rt.execute_command(game.ha, game.rev, name)


def test_the_runtime_dispatches_commands_of_an_unrelated_engine_unchanged():
    game = started_game(HOT, engine=CounterEngine(target=10))
    state = game.rt.project(game.ha)
    assert state["engine_id"] == "counter" and state["game"] == {"total": 0, "viewer_owns": ["p1", "p2"]}

    assert game.rt.execute_command(game.ha, game.rev, "add", {"amount": 4}).value.result == {"total": 4}
    with pytest.raises(ValidationFailed):
        game.rt.execute_command(game.ha, game.rev, "add", {"amount": 0})
    with pytest.raises(ValidationFailed):
        game.rt.execute_command(game.ha, game.rev, "add", {})
    with pytest.raises(NotFound):
        game.rt.execute_command(game.ha, game.rev, "pass_turn")  # a placeholder command means nothing here
    assert game.rt.project(game.ha)["game"]["total"] == 4


def test_each_command_has_its_own_authorisation_rule():
    engine = CounterEngine(target=100)
    game = ready_game(MULTI, guests=("Ben",), seats=2, engine=engine)
    game.rt.start(game.ha, game.rev)
    ben = game.guests[0].access

    assert game.rt.execute_command(ben, game.rev, "add", {"amount": 1}).value.result == {"total": 1}  # anyone
    with pytest.raises(AuthorizationDenied):
        game.rt.execute_command(ben, game.rev, "reset")  # host only
    game.rt.execute_command(game.ha, game.rev, "reset")
    for who in (game.ha, ben):
        with pytest.raises(AuthorizationDenied):
            game.rt.execute_command(who, game.rev, "sealed")  # nobody, not even the host


def test_engine_finishing_during_any_command_leads_to_results_once():
    game = started_game(HOT, engine=CounterEngine(target=5))
    game.rt.execute_command(game.ha, game.rev, "add", {"amount": 3})
    revision = game.rev

    result = game.rt.execute_command(game.ha, revision, "add", {"amount": 2}).value

    assert result.game_finished and game.rt.lifecycle is Lifecycle.RESULTS and game.rev == revision + 1
    assert game.rt.project(game.ha)["results"] == {"reason": "completed", "engine": {"total": 5}}


def test_a_game_neutral_command_changes_only_the_engine_not_the_session():
    game = started_game(guests=("Ben",))
    before = game.rt.project(game.ha)

    game.rt.execute_command(game.ha, game.rev, "pass_turn")
    after = game.rt.project(game.ha)

    for key in ("seats", "participants", "participation_mode", "self"):
        assert before[key] == after[key]
    assert before["game"] != after["game"]


def test_abort_leaves_the_engine_untouched_and_disables_commands():
    engine = HookedEngine()
    game = started_game(guests=("Ben",), engine=engine)
    game.rt.execute_command(game.ha, game.rev, "pass_turn")

    game.rt.abort(game.ha, game.rev)

    assert engine.is_finished() is False  # the runtime ended the game, not the engine
    with pytest.raises(LifecycleConflict):
        game.rt.execute_command(game.guests[0].access, game.rev, "pass_turn")
