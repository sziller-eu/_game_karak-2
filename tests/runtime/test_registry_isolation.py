"""Registries, runtime closure, registry cleanup and isolation between simultaneous games."""

from __future__ import annotations

import json
import threading

import pytest
from engines_for_tests import FinishableEngine
from runtime_helpers import HOT, MULTI, HookedEngine, ready_game, started_game

from karak2.engines import create_engine
from karak2.runtime import (
    AuthorizationDenied,
    Conflict,
    InvalidCredential,
    Karak2Error,
    Lifecycle,
    LifecycleConflict,
    MissingCredential,
    NotFound,
    RevisionConflict,
    RuntimeRegistry,
)


def make(registry, mode=MULTI, host="Hana", guests=("Ben",), engine=None):
    runtime, host_admission = registry.create_game(
        participation_mode=mode, host_display_name=host, engine=engine or FinishableEngine()
    )
    joined = [runtime.join(name).value for name in guests] if mode is MULTI else []
    return runtime, host_admission, joined


def ready(registry):
    """Create a ready-to-start multiplayer lobby in a registry."""

    runtime, host, (ben,) = make(registry)
    for _ in range(2):
        runtime.add_seat(host.access, runtime.revision)
    runtime.assign_seat(host.access, runtime.revision, "p1", host.participant.participant_id)
    runtime.assign_seat(host.access, runtime.revision, "p2", ben.participant.participant_id)
    return runtime, host, ben


def test_registries_are_independent():
    first, second = RuntimeRegistry(), RuntimeRegistry()
    runtime, host, _ = make(first)

    assert len(first) == 1 and len(second) == 0
    with pytest.raises(NotFound):
        second.get(runtime.game_id)
    with pytest.raises(NotFound):
        second.resolve(runtime.game_id, host.token)


def test_resolve_finds_the_game_and_verifies_the_token_against_it():
    registry = RuntimeRegistry()
    runtime, host, (ben,) = make(registry)

    found, access = registry.resolve(runtime.game_id, ben.token)

    assert found is runtime and access == ben.access
    with pytest.raises(MissingCredential):
        registry.resolve(runtime.game_id, None)
    with pytest.raises(MissingCredential):
        registry.resolve(runtime.game_id, "")
    with pytest.raises(InvalidCredential):
        registry.resolve(runtime.game_id, "wrong")
    with pytest.raises(NotFound):
        registry.resolve("0" * 32, host.token)


def test_games_have_distinct_ids_engines_and_credentials():
    registry = RuntimeRegistry()
    games = [make(registry, guests=("Ben",)) for _ in range(30)]

    assert len({rt.game_id for rt, *_ in games}) == 30
    assert len({id(rt._engine) for rt, *_ in games}) == 30
    assert len({h.token for _, h, _ in games}) == 30
    assert sorted(registry.game_ids()) == sorted(rt.game_id for rt, *_ in games)


def test_a_token_from_one_game_never_works_in_another():
    registry = RuntimeRegistry()
    first, host_one, _ = make(registry)
    second, host_two, _ = make(registry)

    with pytest.raises(InvalidCredential):
        registry.resolve(second.game_id, host_one.token)
    with pytest.raises(InvalidCredential):
        registry.resolve(first.game_id, host_two.token)


def test_mutating_one_game_leaves_every_other_game_byte_identical():
    registry = RuntimeRegistry()
    target, host, ben = ready(registry)
    others = [make(registry, guests=("Ben", "Cleo")) for _ in range(5)]
    snapshot = lambda: [json.dumps(rt.project(h.access), sort_keys=True) for rt, h, _ in others]  # noqa: E731
    before = snapshot()

    target.start(host.access, target.revision)
    target.execute_command(host.access, target.revision, "pass_turn")
    target.execute_command(ben.access, target.revision, "finish_game")  # Ben holds control now
    registry.close_game(target.game_id, host.access, target.revision)

    assert snapshot() == before
    assert [rt.revision for rt, *_ in others] == [2, 2, 2, 2, 2]


def test_simultaneous_games_progress_independently_through_the_whole_lifecycle():
    registry = RuntimeRegistry()
    games = [ready(registry) for _ in range(6)]
    for index, (runtime, host, _ben) in enumerate(games):
        runtime.start(host.access, runtime.revision)
        for _ in range(index):
            runtime.execute_command(host.access, runtime.revision, "pass_turn")
            runtime.execute_command(_ben.access, runtime.revision, "pass_turn")

    turns = [rt.project(h.access)["game"]["turns_passed"] for rt, h, _ in games]

    assert turns == [0, 2, 4, 6, 8, 10]


def test_close_game_removes_it_from_the_registry_and_revokes_access():
    registry = RuntimeRegistry()
    runtime, host, ben = ready(registry)

    mutation = registry.close_game(runtime.game_id, host.access, runtime.revision)

    assert mutation.revision == runtime.revision and runtime.lifecycle is Lifecycle.CLOSED
    assert len(registry) == 0 and registry.game_ids() == []
    for token in (host.token, ben.token):
        with pytest.raises(NotFound):
            registry.resolve(runtime.game_id, token)
        with pytest.raises(InvalidCredential):
            runtime.authenticate(token)


def test_close_game_removes_the_runtime_immediately_not_lazily():
    registry = RuntimeRegistry()
    runtime, host, _ = ready(registry)

    registry.close_game(runtime.game_id, host.access, runtime.revision)

    assert runtime.game_id not in registry._games  # actually gone from storage, not merely hidden by lookups


def test_a_refused_close_leaves_the_game_registered_and_untouched():
    registry = RuntimeRegistry()
    runtime, host, ben = ready(registry)
    revision = runtime.revision

    with pytest.raises(AuthorizationDenied):
        registry.close_game(runtime.game_id, ben.access, revision)
    with pytest.raises(RevisionConflict):
        registry.close_game(runtime.game_id, host.access, revision + 3)

    assert registry.get(runtime.game_id) is runtime
    assert (runtime.lifecycle, runtime.revision) == (Lifecycle.LOBBY, revision)


def test_an_active_game_must_be_aborted_before_it_is_closed_and_removed():
    registry = RuntimeRegistry()
    runtime, host, _ = ready(registry)
    runtime.start(host.access, runtime.revision)

    with pytest.raises(LifecycleConflict):
        registry.close_game(runtime.game_id, host.access, runtime.revision)
    assert len(registry) == 1

    runtime.abort(host.access, runtime.revision)
    assert len(registry) == 1  # results stay available until the host closes
    registry.close_game(runtime.game_id, host.access, runtime.revision)
    assert len(registry) == 0


def test_completed_results_remain_available_until_closed():
    registry = RuntimeRegistry()
    runtime, host, ben = ready(registry)
    runtime.start(host.access, runtime.revision)
    runtime.execute_command(host.access, runtime.revision, "finish_game")

    for _ in range(3):
        found, access = registry.resolve(runtime.game_id, ben.token)
        assert found.project(access)["results"]["reason"] == "completed"
    registry.close_game(runtime.game_id, host.access, runtime.revision)
    with pytest.raises(NotFound):
        registry.resolve(runtime.game_id, ben.token)


def test_a_faulted_game_can_be_closed_and_removed():
    registry = RuntimeRegistry()
    engine = HookedEngine()
    runtime, host, _ = make(registry, mode=HOT, guests=(), engine=engine)
    for _ in range(2):
        runtime.add_seat(host.access, runtime.revision)
    runtime.start(host.access, runtime.revision)
    engine.on_apply = lambda command: (_ for _ in ()).throw(RuntimeError("boom"))
    with pytest.raises(RuntimeError):
        runtime.execute_command(host.access, runtime.revision, "pass_turn")

    assert len(registry) == 1  # a faulted game stays until its host closes it
    registry.close_game(runtime.game_id, host.access, runtime.revision)
    assert len(registry) == 0


def test_closing_one_game_does_not_affect_any_other():
    registry = RuntimeRegistry()
    closing, closing_host, _ = ready(registry)
    staying, staying_host, staying_ben = ready(registry)
    revision = staying.revision

    registry.close_game(closing.game_id, closing_host.access, closing.revision)

    assert registry.get(staying.game_id) is staying and staying.revision == revision
    staying.start(staying_host.access, staying.revision)
    assert staying.project(staying_ben.access)["lifecycle"] == "in_game"
    assert registry.game_ids() == [staying.game_id]


def test_a_game_closed_directly_is_never_served_and_is_pruned():
    registry = RuntimeRegistry()
    runtime, host, _ = ready(registry)

    runtime.close(host.access, runtime.revision)  # bypassing the registry

    with pytest.raises(NotFound):
        registry.get(runtime.game_id)
    assert len(registry) == 0


def test_remove_accepts_only_closed_games():
    registry = RuntimeRegistry()
    runtime, host, _ = ready(registry)

    with pytest.raises(Conflict) as err:
        registry.remove(runtime.game_id)
    assert err.value.code == "not_closed" and len(registry) == 1
    with pytest.raises(NotFound):
        registry.remove("0" * 32)
    runtime.close(host.access, runtime.revision)
    registry.remove(runtime.game_id)
    assert len(registry) == 0


def test_closing_the_same_game_from_many_threads_succeeds_exactly_once():
    registry = RuntimeRegistry()
    runtime, host, _ = ready(registry)
    revision = runtime.revision
    barrier = threading.Barrier(24)
    outcomes: list[str] = []

    def closer():
        barrier.wait()
        try:
            registry.close_game(runtime.game_id, host.access, revision)
            outcomes.append("closed")
        except Karak2Error as exc:
            outcomes.append(type(exc).__name__)

    threads = [threading.Thread(target=closer) for _ in range(24)]
    [t.start() for t in threads]
    [t.join(timeout=30) for t in threads]

    assert outcomes.count("closed") == 1
    assert set(outcomes) <= {"closed", "NotFound", "InvalidCredential", "RuntimeClosed"}
    assert len(outcomes) == 24 and len(registry) == 0
    assert runtime.revision == revision + 1  # exactly one increment from the one close


def test_concurrent_creation_and_closure_across_many_games_stays_consistent():
    registry = RuntimeRegistry()
    created: list[tuple] = []
    errors: list[BaseException] = []
    lock = threading.Lock()

    def lifecycle_worker(worker):
        try:
            for i in range(10):
                runtime, host = registry.create_game(
                    participation_mode=HOT, host_display_name=f"Host {worker}-{i}", engine=create_engine("placeholder")
                )
                runtime.add_seat(host.access, runtime.revision)
                runtime.add_seat(host.access, runtime.revision)
                runtime.start(host.access, runtime.revision)
                runtime.abort(host.access, runtime.revision)
                with lock:
                    created.append((runtime, host))
                if i % 2 == 0:  # close half of them while others are still being created
                    registry.close_game(runtime.game_id, host.access, runtime.revision)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=lifecycle_worker, args=(n,)) for n in range(12)]
    [t.start() for t in threads]
    [t.join(timeout=60) for t in threads]

    assert errors == []
    assert len(created) == 120 and len({rt.game_id for rt, _ in created}) == 120
    open_games = [rt for rt, _ in created if rt.lifecycle is not Lifecycle.CLOSED]
    assert len(open_games) == 60
    assert sorted(registry.game_ids()) == sorted(rt.game_id for rt in open_games)


def test_creating_many_games_concurrently_yields_unique_ids():
    registry = RuntimeRegistry()
    ids: list[str] = []
    lock = threading.Lock()

    def create():
        for _ in range(25):
            runtime, _ = registry.create_game(
                participation_mode=MULTI, host_display_name="Hana", engine=create_engine("placeholder")
            )
            with lock:
                ids.append(runtime.game_id)

    threads = [threading.Thread(target=create) for _ in range(8)]
    [t.start() for t in threads]
    [t.join(timeout=30) for t in threads]

    assert len(ids) == len(set(ids)) == 200 and len(registry) == 200
