"""The single mutation boundary: check order, revisions, faults, invariants and locking."""

from __future__ import annotations

import threading
import time

import pytest
from runtime_helpers import HOT, HookedEngine, ready_game, started_game

from karak2.runtime import (
    AuthorizationDenied,
    Conflict,
    InvalidCredential,
    Lifecycle,
    LifecycleConflict,
    ReentrantMutation,
    RevisionConflict,
    RevisionRequired,
    RuntimeFaulted,
    ValidationFailed,
)
from karak2.runtime.runtime import InvariantViolation


def guest_pid(game):
    return game.guests[0].participant.participant_id


MUTATIONS = {
    "leave": lambda g, rev: g.rt.leave(g.guests[0].access, rev),
    "add_seat": lambda g, rev: g.rt.add_seat(g.ha, rev),
    "remove_seat": lambda g, rev: g.rt.remove_seat(g.ha, rev, "p1"),
    "assign_seat": lambda g, rev: g.rt.assign_seat(g.ha, rev, "p1", guest_pid(g), reassign=True),
    "unassign_seat": lambda g, rev: g.rt.unassign_seat(g.ha, rev, "p1"),
    "start": lambda g, rev: g.rt.start(g.ha, rev),
    "close": lambda g, rev: g.rt.close(g.ha, rev),
}


@pytest.mark.parametrize("name", sorted(MUTATIONS))
def test_every_mutation_requires_the_expected_revision(name):
    game = ready_game()
    before = game.rt.project(game.ha)

    with pytest.raises(RevisionRequired):
        MUTATIONS[name](game, None)

    assert game.rt.project(game.ha) == before


@pytest.mark.parametrize("name", sorted(MUTATIONS))
def test_a_stale_or_future_revision_is_a_conflict_that_reports_the_current_one(name):
    game = ready_game()
    current = game.rev

    for wrong in (current - 1, current + 1, 0 if current else 99):
        with pytest.raises(RevisionConflict) as err:
            MUTATIONS[name](game, wrong)
        assert err.value.details == {"expected_revision": wrong, "current_revision": current}

    assert game.rev == current


def test_command_and_abort_also_require_a_matching_revision():
    game = started_game()

    for call in (
        lambda rev: game.rt.execute_command(game.ha, rev, "pass_turn"),
        lambda rev: game.rt.abort(game.ha, rev),
    ):
        with pytest.raises(RevisionRequired):
            call(None)
        with pytest.raises(RevisionConflict):
            call(game.rev - 1)


@pytest.mark.parametrize("bad", [-1, "3", 1.5, True, [], {}])
def test_malformed_revisions_are_validation_errors(bad):
    game = ready_game()

    with pytest.raises(ValidationFailed) as err:
        game.rt.add_seat(game.ha, bad)
    assert err.value.code == "invalid_revision"
    with pytest.raises(ValidationFailed):
        game.rt.project(game.ha, since_revision=bad)


def test_join_is_the_only_mutation_that_needs_no_revision():
    game = ready_game()

    assert game.rt.join("Cleo").revision == game.rev


def test_each_success_increments_the_revision_exactly_once():
    game = ready_game()
    seen = [game.rev]
    steps = [
        lambda: game.rt.add_seat(game.ha, game.rev),
        lambda: game.rt.unassign_seat(game.ha, game.rev, "p1"),
        lambda: game.rt.assign_seat(game.ha, game.rev, "p1", game.host.participant.participant_id),
        lambda: game.rt.join("Cleo"),
        lambda: game.rt.remove_seat(game.ha, game.rev, "p3"),
    ]

    for step in steps:
        mutation = step()
        seen.append(mutation.revision)

    assert seen == list(range(seen[0], seen[0] + len(steps) + 1))
    assert game.rev == seen[-1]


def test_a_rejection_never_changes_state_or_revision():
    game = ready_game()
    state, revision = game.rt.project(game.ha), game.rev
    guest = game.guests[0].access
    bad_calls = [
        lambda: game.rt.add_seat(guest, revision),  # authority
        lambda: game.rt.add_seat(game.ha, revision, ""),  # validation
        lambda: game.rt.join("hana"),  # conflict
        lambda: game.rt.assign_seat(game.ha, revision, "p1", guest_pid(game)),  # conflict: seat owned
        lambda: game.rt.remove_seat(game.ha, revision, "p42"),  # not found
        lambda: game.rt.add_seat(game.ha, revision + 5),  # stale
        lambda: game.rt.execute_command(game.ha, revision, "pass_turn"),  # lifecycle
    ]

    for call in bad_calls:
        with pytest.raises(Exception) as err:
            call()
        assert not isinstance(err.value, (RuntimeFaulted, InvariantViolation))

    assert game.rt.revision == revision
    assert game.rt.project(game.ha) == state
    assert game.rt.lifecycle is Lifecycle.LOBBY


def test_documented_order_of_checks():
    game = ready_game()
    guest = game.guests[0].access
    stale = game.rev + 7

    # credential first, even when everything else is also wrong
    game.rt.leave(guest, game.rev)
    with pytest.raises(InvalidCredential):
        game.rt.add_seat(guest, stale)

    # lifecycle before revision
    started = started_game()
    with pytest.raises(LifecycleConflict):
        started.rt.add_seat(started.ha, started.rev + 7)

    # revision before authority
    lobby = ready_game()
    with pytest.raises(RevisionConflict):
        lobby.rt.add_seat(lobby.guests[0].access, lobby.rev + 7)
    with pytest.raises(AuthorizationDenied):
        lobby.rt.add_seat(lobby.guests[0].access, lobby.rev)


def test_projection_since_revision_reports_unchanged_state_as_none_and_never_mutates():
    game = ready_game()
    revision = game.rev

    assert game.rt.project(game.ha, since_revision=revision) is None
    assert game.rt.project(game.ha, since_revision=revision - 1)["revision"] == revision
    assert game.rt.project(game.ha, since_revision=revision + 10)["revision"] == revision  # client ahead: full state
    assert game.rt.project(game.ha, since_revision=0)["revision"] == revision
    assert game.rt.project(game.ha)["revision"] == revision
    assert game.rev == revision


def test_an_unexpected_engine_exception_faults_only_that_runtime_and_increments_once():
    engine = HookedEngine()
    engine.on_apply = lambda command: (_ for _ in ()).throw(RuntimeError("boom"))
    broken = started_game(HOT, engine=engine)
    healthy = started_game(HOT)
    revision, other_revision = broken.rev, healthy.rev

    with pytest.raises(RuntimeError, match="boom"):
        broken.rt.execute_command(broken.ha, revision, "pass_turn")

    assert broken.rt.lifecycle is Lifecycle.FAULTED and broken.rev == revision + 1
    healthy.rt.execute_command(healthy.ha, healthy.rev, "pass_turn")
    assert healthy.rt.lifecycle is Lifecycle.IN_GAME and healthy.rev == other_revision + 1


def test_fault_information_never_leaks_the_exception_text():
    engine = HookedEngine()
    engine.on_apply = lambda command: (_ for _ in ()).throw(RuntimeError("secret-token-abc123"))
    game = started_game(HOT, engine=engine)
    with pytest.raises(RuntimeError):
        game.rt.execute_command(game.ha, game.rev, "pass_turn")

    fault = game.rt.project(game.ha)["fault"]

    assert fault == {
        "code": "internal_error",
        "message": "An internal error occurred; the game can no longer continue.",
        "at_revision": game.rev,
        "error_type": "RuntimeError",
    }
    assert "secret-token-abc123" not in repr(game.rt.project(game.ha))


def test_an_engine_rule_rejection_is_not_a_fault_and_changes_nothing():
    from karak2.engine import CommandRejected

    def refuse(command):
        raise CommandRejected("That breaks a rule.", code="rule_broken")

    engine = HookedEngine()
    game = started_game(HOT, engine=engine)
    engine.on_apply = refuse
    state, revision = game.rt.project(game.ha), game.rev

    with pytest.raises(Conflict) as err:
        game.rt.execute_command(game.ha, revision, "pass_turn")

    assert err.value.code == "rule_broken"
    assert game.rt.lifecycle is Lifecycle.IN_GAME and game.rev == revision
    assert game.rt.project(game.ha) == state


def test_a_violated_invariant_faults_the_runtime():
    game = ready_game()
    game.rt._seats._owner["p1"] = "not-a-participant"  # deliberate corruption

    with pytest.raises(InvariantViolation):
        game.rt.add_seat(game.ha, game.rev)

    assert game.rt.lifecycle is Lifecycle.FAULTED
    game.rt.close(game.ha, game.rev)  # a damaged runtime can still be closed
    assert game.rt.lifecycle is Lifecycle.CLOSED


def test_calling_back_into_the_runtime_from_inside_an_operation_fails_instead_of_deadlocking():
    engine = HookedEngine()
    game = started_game(HOT, engine=engine)
    engine.on_apply = lambda command: game.rt.project(game.ha)  # engine defect: re-enters the runtime
    outcome: list[BaseException] = []

    def run():
        try:
            game.rt.execute_command(game.ha, game.rev, "pass_turn")
        except BaseException as exc:  # noqa: BLE001
            outcome.append(exc)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(timeout=5)

    assert not thread.is_alive(), "deadlocked"
    assert isinstance(outcome[0], ReentrantMutation)
    assert game.rt.lifecycle is Lifecycle.FAULTED


def test_mutations_never_overlap_even_across_many_threads():
    engine = HookedEngine()
    game = started_game(HOT, engine=engine)
    state = {"active": 0, "max": 0}
    guard = threading.Lock()

    def observe(command):
        with guard:
            state["active"] += 1
            state["max"] = max(state["max"], state["active"])
        time.sleep(0.002)
        with guard:
            state["active"] -= 1

    engine.on_apply = observe
    base = game.rev
    successes = []

    def worker():
        for _ in range(10):
            while True:
                revision = game.rt.revision
                try:
                    game.rt.execute_command(game.ha, revision, "pass_turn")
                    successes.append(1)
                    break
                except RevisionConflict:
                    continue

    threads = [threading.Thread(target=worker) for _ in range(8)]
    [t.start() for t in threads]
    [t.join(timeout=60) for t in threads]

    assert state["max"] == 1
    assert len(successes) == 80
    assert game.rev == base + 80  # exactly one increment per success, no lost updates
    assert game.rt.project(game.ha)["game"]["turns_passed"] == 80


def test_of_many_simultaneous_writers_with_the_same_expected_revision_exactly_one_wins():
    game = started_game(HOT)
    revision = game.rev
    barrier = threading.Barrier(16)
    results: list[str] = []

    def contender():
        barrier.wait()
        try:
            game.rt.execute_command(game.ha, revision, "pass_turn")
            results.append("won")
        except RevisionConflict:
            results.append("conflict")

    threads = [threading.Thread(target=contender) for _ in range(16)]
    [t.start() for t in threads]
    [t.join(timeout=30) for t in threads]

    assert sorted(results) == ["conflict"] * 15 + ["won"]
    assert game.rev == revision + 1


def test_readers_always_see_a_consistent_snapshot_while_writers_run():
    game = started_game(HOT)
    base = game.rev
    stop = threading.Event()
    problems: list[str] = []

    def writer():
        while not stop.is_set():
            try:
                game.rt.execute_command(game.ha, game.rt.revision, "pass_turn")
            except RevisionConflict:
                pass

    def reader():
        while not stop.is_set():
            state = game.rt.project(game.ha)
            if state["revision"] - base != state["game"]["turns_passed"]:
                problems.append(f"torn snapshot: {state['revision']} vs {state['game']['turns_passed']}")

    threads = [threading.Thread(target=writer) for _ in range(3)] + [threading.Thread(target=reader) for _ in range(3)]
    [t.start() for t in threads]
    time.sleep(0.5)
    stop.set()
    [t.join(timeout=30) for t in threads]

    assert problems == []
    assert game.rev > base
