"""Lifecycle: the transition table and every operation's lifecycle gating."""

from __future__ import annotations

import itertools

import pytest
from runtime_helpers import HOT, MULTI, HookedEngine, new_game, ready_game, started_game

from karak2.runtime import (
    TRANSITIONS,
    AuthorizationDenied,
    InvalidCredential,
    Lifecycle,
    LifecycleConflict,
    OutcomeReason,
    RuntimeClosed,
    RuntimeFaulted,
)
from karak2.runtime.lifecycle import can_transition, require_transition

ALLOWED = {
    (Lifecycle.LOBBY, Lifecycle.IN_GAME),
    (Lifecycle.LOBBY, Lifecycle.CLOSED),
    (Lifecycle.LOBBY, Lifecycle.FAULTED),
    (Lifecycle.IN_GAME, Lifecycle.RESULTS),
    (Lifecycle.IN_GAME, Lifecycle.FAULTED),
    (Lifecycle.RESULTS, Lifecycle.CLOSED),
    (Lifecycle.RESULTS, Lifecycle.FAULTED),
    (Lifecycle.FAULTED, Lifecycle.CLOSED),
}


def test_the_lifecycle_has_exactly_the_approved_states_and_no_bootstrap():
    assert {s.value for s in Lifecycle} == {"lobby", "in_game", "results", "closed", "faulted"}


@pytest.mark.parametrize("current, target", list(itertools.product(Lifecycle, Lifecycle)))
def test_transition_table_matches_the_specification_for_every_pair(current, target):
    expected = (current, target) in ALLOWED

    assert can_transition(current, target) is expected
    if expected:
        require_transition(current, target)
    else:
        with pytest.raises(LifecycleConflict) as err:
            require_transition(current, target)
        assert err.value.code == "invalid_transition"


def test_closed_is_terminal_and_every_other_state_can_fault():
    assert TRANSITIONS[Lifecycle.CLOSED] == frozenset()
    for state in Lifecycle:
        if state not in (Lifecycle.CLOSED, Lifecycle.FAULTED):
            assert can_transition(state, Lifecycle.FAULTED)


def test_an_active_game_cannot_be_closed_directly():
    assert not can_transition(Lifecycle.IN_GAME, Lifecycle.CLOSED)


def test_full_happy_path_each_transition_increments_the_revision_once():
    game = ready_game()
    revision = game.rev
    assert game.rt.lifecycle is Lifecycle.LOBBY

    game.rt.start(game.ha, revision)
    assert (game.rt.lifecycle, game.rev) == (Lifecycle.IN_GAME, revision + 1)
    game.rt.execute_command(game.ha, game.rev, "finish_game")
    assert (game.rt.lifecycle, game.rev) == (Lifecycle.RESULTS, revision + 2)
    game.rt.close(game.ha, game.rev)
    assert (game.rt.lifecycle, game.rev) == (Lifecycle.CLOSED, revision + 3)


def test_game_completion_establishes_results_without_any_client_involvement():
    game = started_game()

    result = game.rt.execute_command(game.ha, game.rev, "finish_game").value

    # No projection, redirect or poll happened: the server alone moved the state.
    assert result.game_finished is True
    assert game.rt.lifecycle is Lifecycle.RESULTS


def test_an_engine_that_finishes_by_its_own_rules_also_reaches_results():
    engine = HookedEngine()
    engine.finish_after_passes = 2
    game = started_game(HOT, engine=engine)

    game.rt.execute_command(game.ha, game.rev, "pass_turn")
    assert game.rt.lifecycle is Lifecycle.IN_GAME
    game.rt.execute_command(game.ha, game.rev, "pass_turn")

    assert game.rt.lifecycle is Lifecycle.RESULTS
    assert game.rt.project(game.ha)["results"] == {"reason": "completed", "engine": {"engine": "placeholder", "turns_passed": 2}}


def test_results_stay_available_until_the_host_closes():
    game = started_game()
    game.rt.execute_command(game.ha, game.rev, "finish_game")

    first = game.rt.project(game.guests[0].access)
    for _ in range(5):
        assert game.rt.project(game.ha)["results"] == first["results"]
        assert game.rt.project(game.guests[0].access)["lifecycle"] == "results"

    game.rt.close(game.ha, game.rev)
    with pytest.raises(InvalidCredential):
        game.rt.project(game.guests[0].access)


def test_abort_moves_an_active_game_to_results_with_an_aborted_outcome():
    game = started_game()
    revision = game.rev

    game.rt.abort(game.ha, revision)

    assert game.rt.lifecycle is Lifecycle.RESULTS and game.rev == revision + 1
    assert game.rt.project(game.guests[0].access)["results"] == {"reason": OutcomeReason.ABORTED.value, "engine": None}


def test_abort_is_host_only_and_only_for_an_active_game():
    game = started_game()
    with pytest.raises(AuthorizationDenied):
        game.rt.abort(game.guests[0].access, game.rev)
    assert game.rt.lifecycle is Lifecycle.IN_GAME

    lobby = ready_game()
    with pytest.raises(LifecycleConflict):
        lobby.rt.abort(lobby.ha, lobby.rev)


def test_close_from_lobby_results_and_faulted_but_not_from_an_active_game():
    in_game = started_game()
    with pytest.raises(LifecycleConflict) as err:
        in_game.rt.close(in_game.ha, in_game.rev)
    assert err.value.details["allowed"] == ["faulted", "lobby", "results"]
    assert in_game.rt.lifecycle is Lifecycle.IN_GAME

    lobby = ready_game()
    lobby.rt.close(lobby.ha, lobby.rev)
    assert lobby.rt.lifecycle is Lifecycle.CLOSED

    aborted = started_game()
    aborted.rt.abort(aborted.ha, aborted.rev)
    aborted.rt.close(aborted.ha, aborted.rev)
    assert aborted.rt.lifecycle is Lifecycle.CLOSED


def test_only_the_host_can_close():
    game = ready_game()

    with pytest.raises(AuthorizationDenied):
        game.rt.close(game.guests[0].access, game.rev)
    assert game.rt.lifecycle is Lifecycle.LOBBY


def test_closing_revokes_every_credential_and_terminates_the_runtime():
    game = ready_game()
    tokens = game.tokens
    game.rt.close(game.ha, game.rev)

    for token in tokens:
        with pytest.raises(InvalidCredential):
            game.rt.authenticate(token)
    with pytest.raises(RuntimeClosed):
        game.rt.join("Late")
    for admission in (game.host, *game.guests):
        with pytest.raises(InvalidCredential):
            game.rt.project(admission.access)
        with pytest.raises(InvalidCredential):
            game.rt.close(admission.access, game.rev)


LOBBY_ONLY = {
    "join": lambda g: g.rt.join("Newcomer"),
    "leave": lambda g: g.rt.leave(g.guests[0].access, g.rev),
    "add_seat": lambda g: g.rt.add_seat(g.ha, g.rev),
    "remove_seat": lambda g: g.rt.remove_seat(g.ha, g.rev, "p1"),
    "assign_seat": lambda g: g.rt.assign_seat(g.ha, g.rev, "p1", g.host.participant.participant_id, reassign=True),
    "unassign_seat": lambda g: g.rt.unassign_seat(g.ha, g.rev, "p1"),
    "start": lambda g: g.rt.start(g.ha, g.rev),
}


@pytest.mark.parametrize("name", sorted(LOBBY_ONLY))
@pytest.mark.parametrize("phase", ["in_game", "results"])
def test_lobby_operations_are_refused_after_the_lobby(name, phase):
    game = started_game()
    if phase == "results":
        game.rt.execute_command(game.ha, game.rev, "finish_game")
    revision = game.rev

    with pytest.raises(LifecycleConflict):
        LOBBY_ONLY[name](game)

    assert game.rev == revision


def test_gameplay_and_abort_are_refused_outside_an_active_game():
    lobby = ready_game()
    with pytest.raises(LifecycleConflict):
        lobby.rt.execute_command(lobby.ha, lobby.rev, "pass_turn")

    done = started_game()
    done.rt.execute_command(done.ha, done.rev, "finish_game")
    for call in (
        lambda: done.rt.execute_command(done.ha, done.rev, "pass_turn"),
        lambda: done.rt.abort(done.ha, done.rev),
    ):
        with pytest.raises(LifecycleConflict):
            call()


def test_faulted_runtime_accepts_only_close():
    engine = HookedEngine()
    engine.on_apply = lambda command: (_ for _ in ()).throw(RuntimeError("engine defect"))
    game = started_game(HOT, engine=engine)
    with pytest.raises(RuntimeError):
        game.rt.execute_command(game.ha, game.rev, "pass_turn")
    assert game.rt.lifecycle is Lifecycle.FAULTED

    for call in (
        lambda: game.rt.execute_command(game.ha, game.rev, "pass_turn"),
        lambda: game.rt.abort(game.ha, game.rev),
        lambda: game.rt.add_seat(game.ha, game.rev),
    ):
        with pytest.raises(RuntimeFaulted):
            call()
    assert game.rt.project(game.ha)["lifecycle"] == "faulted"
    game.rt.close(game.ha, game.rev)
    assert game.rt.lifecycle is Lifecycle.CLOSED


def test_lobby_runtime_can_fault_and_then_be_closed():
    engine = HookedEngine()
    engine.on_setup = lambda: (_ for _ in ()).throw(RuntimeError("setup defect"))
    game = ready_game(engine=engine)

    with pytest.raises(RuntimeError):
        game.rt.start(game.ha, game.rev)

    assert game.rt.lifecycle is Lifecycle.FAULTED
    game.rt.close(game.ha, game.rev)
    assert game.rt.lifecycle is Lifecycle.CLOSED


def test_the_same_lifecycle_machinery_serves_both_participation_modes():
    for mode in (HOT, MULTI):
        game = ready_game(mode) if mode is MULTI else started_game(HOT)
        if mode is MULTI:
            game.rt.start(game.ha, game.rev)
        game.rt.execute_command(game.ha, game.rev, "finish_game")
        game.rt.close(game.ha, game.rev)
        assert game.rt.lifecycle is Lifecycle.CLOSED
