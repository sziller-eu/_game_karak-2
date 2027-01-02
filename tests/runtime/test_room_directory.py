"""Room codes and discovery at the registry level, including concurrency."""

from __future__ import annotations

import itertools
import threading

import pytest
from runtime_helpers import HookedEngine

from karak2.engines import create_engine
from karak2.runtime import (
    Conflict,
    GameRuntime,
    Lifecycle,
    NotFound,
    ParticipationMode,
    RuntimeRegistry,
    ValidationFailed,
    normalize_room_code,
)
from karak2.runtime.rooms import (
    ROOM_CODE_ALPHABET,
    ROOM_CODE_LENGTH,
    default_room_name,
    generate_room_code,
    is_valid_room_code,
)

MULTI = ParticipationMode.MULTIPLAYER
HOT = ParticipationMode.HOTSEAT


def new_room(registry, name="Hana", room_name=None, engine=None):
    return registry.create_game(
        participation_mode=MULTI, host_display_name=name, engine=engine or create_engine("placeholder"), room_name=room_name
    )


def start(runtime, host):
    """Seat the host twice and start: the runtime leaves LOBBY."""

    for _ in range(2):
        runtime.add_seat(host.access, runtime.revision)
    for player in ("p1", "p2"):
        runtime.assign_seat(host.access, runtime.revision, player, host.participant.participant_id)
    runtime.start(host.access, runtime.revision)


def codes_of(registry):
    return [room.room_code for room in registry.joinable_rooms()]


def assert_consistent(registry):
    """White-box: the code table agrees with the game table once stale entries are pruned."""

    registry.joinable_rooms()  # prunes
    registry.game_ids()
    games, codes = registry._games, registry._codes
    assert len(set(codes)) == len(codes)
    for code, runtime in codes.items():
        assert runtime.lifecycle is Lifecycle.LOBBY and runtime.room_code == code
        assert games.get(runtime.game_id) is runtime
    lobby_codes = {r.room_code for r in games.values() if r.lifecycle is Lifecycle.LOBBY and r.room_code}
    assert lobby_codes == set(codes)
    assert all(r.lifecycle is not Lifecycle.CLOSED for r in games.values())


# -- the code itself ----------------------------------------------------------------------


def test_the_alphabet_is_32_unambiguous_symbols():
    assert len(ROOM_CODE_ALPHABET) == len(set(ROOM_CODE_ALPHABET)) == 32
    assert not set("IO01") & set(ROOM_CODE_ALPHABET) and ROOM_CODE_ALPHABET == ROOM_CODE_ALPHABET.upper()


def test_generated_codes_are_six_symbols_from_the_alphabet_and_varied():
    codes = {generate_room_code() for _ in range(300)}

    assert all(len(c) == ROOM_CODE_LENGTH == 6 and is_valid_room_code(c) for c in codes)
    assert len(codes) > 290


@pytest.mark.parametrize(
    "raw, expected",
    [("abcdef", "ABCDEF"), (" abc-def ", "ABCDEF"), ("AB CD EF", "ABCDEF"), ("a-b-c-d-e-f", "ABCDEF"), ("\tk7m2xq\n", "K7M2XQ")],
)
def test_codes_are_normalised(raw, expected):
    assert normalize_room_code(raw) == expected


@pytest.mark.parametrize("raw", ["", "abcde", "abcdefg", "ABCDE0", "ABCDEI", "ABCDEO", "ABCDE1", "ab/cde", "ÄBCDEF", None, 123456, b"ABCDEF"])
def test_malformed_codes_are_refused_without_repeating_them(raw):
    with pytest.raises(ValidationFailed) as err:
        normalize_room_code(raw)

    assert err.value.code == "invalid_room_code"
    assert not str(raw) or str(raw) not in err.value.message  # an empty input is trivially contained


def test_default_room_names_and_their_length_limit():
    assert default_room_name("Hana") == "Hana's game"
    long_name = default_room_name("x" * 64)
    assert len(long_name) <= 64 and long_name.endswith("'s game")


def test_room_labels_exist_only_for_multiplayer_runtimes():
    engine = create_engine("placeholder")
    for label in ({"room_name": "x"}, {"room_code": "ABCDEF"}):
        with pytest.raises(ValidationFailed) as err:
            GameRuntime.create(participation_mode=HOT, host_display_name="Hana", engine=engine, **label)
        assert err.value.code == "room_not_applicable"
    runtime, _ = GameRuntime.create(participation_mode=MULTI, host_display_name="Hana", engine=engine, room_code="ABCDEF")
    assert (runtime.room_name, runtime.room_code) == ("Hana's game", "ABCDEF")
    with pytest.raises(ValidationFailed):
        GameRuntime.create(participation_mode=MULTI, host_display_name="Hana", engine=engine, room_code="bad")


# -- allocation and uniqueness --------------------------------------------------------------


def test_every_multiplayer_game_gets_a_distinct_code_and_hotseat_none():
    registry = RuntimeRegistry()

    rooms = [new_room(registry)[0] for _ in range(50)]
    hot, _ = registry.create_game(participation_mode=HOT, host_display_name="Solo", engine=create_engine("placeholder"))

    assert len({r.room_code for r in rooms}) == 50
    assert hot.room_code is None and hot.room_name is None
    assert sorted(codes_of(registry)) == sorted(r.room_code for r in rooms)


def test_a_colliding_code_is_never_handed_out_twice_while_held():
    supply = itertools.cycle(["AAAAAA", "AAAAAA", "BBBBBB", "AAAAAA", "CCCCCC"])
    registry = RuntimeRegistry(code_source=lambda: next(supply))

    codes = [new_room(registry)[0].room_code for _ in range(3)]

    assert codes == ["AAAAAA", "BBBBBB", "CCCCCC"]


def test_allocation_fails_cleanly_when_no_code_is_free():
    registry = RuntimeRegistry(code_source=lambda: "AAAAAA")
    new_room(registry)

    with pytest.raises(Conflict) as err:
        new_room(registry)

    assert err.value.code == "room_codes_exhausted" and len(registry) == 1


def test_a_code_becomes_reusable_once_its_runtime_leaves_the_lobby():
    registry = RuntimeRegistry(code_source=lambda: "AAAAAA")
    first, host = new_room(registry)
    start(first, host)  # leaves LOBBY: the code is released

    second, _ = new_room(registry)

    assert second.room_code == "AAAAAA" and registry.joinable_rooms()[0].room_code == "AAAAAA"
    joined, _ = registry.join_room("AAAAAA", "Ben")  # the code now belongs to the new lobby only
    assert joined is second
    assert first.lifecycle is Lifecycle.IN_GAME and len(first.project(host.access)["participants"]) == 1


# -- lifetime of the code through the lobby ----------------------------------------------------


def fill(registry, runtime):
    capacity = runtime.room_status().capacity
    admissions = []
    while runtime.room_status().participant_count < capacity:
        admissions.append(registry.join_room(runtime.room_code, f"Guest {len(admissions)}")[1].value)
    return admissions


def test_a_full_lobby_disappears_from_discovery_but_keeps_its_code():
    registry = RuntimeRegistry()
    runtime, host = new_room(registry)
    code = runtime.room_code

    fill(registry, runtime)

    assert codes_of(registry) == []  # not joinable
    assert registry._codes[code] is runtime  # but still reserved
    assert runtime.project(host.access)["room"]["code"] == code
    with pytest.raises(Conflict) as err:
        registry.join_room(code, "One too many")
    assert err.value.code == "game_full"  # distinct from "no such room"
    assert_consistent(registry)


def test_a_lobby_that_has_room_again_is_listed_again_under_its_original_code():
    registry = RuntimeRegistry()
    runtime, host = new_room(registry)
    code = runtime.room_code
    guests = fill(registry, runtime)
    assert codes_of(registry) == []

    runtime.leave(guests[2].access, runtime.revision)

    listing = registry.joinable_rooms()
    assert [r.room_code for r in listing] == [code]
    assert listing[0].participant_count == listing[0].capacity - 1
    assert registry.join_room(code, "Replacement")[0] is runtime
    assert codes_of(registry) == []  # full again, still the same code
    assert runtime.room_code == code


def test_a_cycle_of_filling_and_emptying_never_changes_the_code():
    registry = RuntimeRegistry()
    runtime, host = new_room(registry)
    code = runtime.room_code

    for _ in range(3):
        guests = fill(registry, runtime)
        for guest in guests:
            runtime.leave(guest.access, runtime.revision)
        assert codes_of(registry) == [code]

    assert runtime.room_code == code and len(registry) == 1


def test_the_code_is_released_when_the_game_starts():
    registry = RuntimeRegistry()
    runtime, host = new_room(registry)
    code = runtime.room_code
    start(runtime, host)

    assert registry.joinable_rooms() == []
    with pytest.raises(NotFound) as err:
        registry.join_room(code, "Late")
    assert err.value.code == "room_not_found"
    assert code not in registry._codes
    assert runtime.project(host.access)["room"] == {"name": "Hana's game", "code": None}
    assert_consistent(registry)


def test_the_code_is_released_when_the_game_is_closed_through_the_registry():
    registry = RuntimeRegistry()
    runtime, host = new_room(registry)
    code = runtime.room_code

    registry.close_game(runtime.game_id, host.access, runtime.revision)

    assert code not in registry._codes and runtime.game_id not in registry._games
    with pytest.raises(NotFound):
        registry.join_room(code, "Late")


def test_the_code_is_released_when_a_lobby_faults():
    registry = RuntimeRegistry()
    engine = HookedEngine()
    engine.on_setup = lambda: (_ for _ in ()).throw(RuntimeError("defect"))
    runtime, host = new_room(registry, engine=engine)
    code = runtime.room_code
    for _ in range(2):
        runtime.add_seat(host.access, runtime.revision)
    for player in ("p1", "p2"):
        runtime.assign_seat(host.access, runtime.revision, player, host.participant.participant_id)
    with pytest.raises(RuntimeError):
        runtime.start(host.access, runtime.revision)

    assert runtime.lifecycle is Lifecycle.FAULTED
    assert registry.joinable_rooms() == []
    with pytest.raises(NotFound):
        registry.join_room(code, "Late")
    assert code not in registry._codes and len(registry) == 1  # the faulted game itself stays until closed


def test_a_game_closed_directly_loses_its_code_on_the_next_lookup():
    registry = RuntimeRegistry()
    runtime, host = new_room(registry)

    runtime.close(host.access, runtime.revision)  # bypassing the registry

    assert registry.joinable_rooms() == []
    assert_consistent(registry)


def test_joining_a_released_room_never_admits_anyone():
    registry = RuntimeRegistry()
    runtime, host = new_room(registry)
    code = runtime.room_code
    start(runtime, host)
    before = runtime.project(host.access)

    with pytest.raises(NotFound):
        registry.join_room(code, "Ben")

    assert runtime.project(host.access) == before


# -- names are labels ----------------------------------------------------------------------------


def test_identical_room_names_are_allowed_and_the_games_stay_isolated():
    registry = RuntimeRegistry()
    first, first_host = new_room(registry, "Hana", room_name="Friday")
    second, second_host = new_room(registry, "Ivo", room_name="Friday")

    ben = registry.join_room(first.room_code, "Ben")
    cleo = registry.join_room(second.room_code, "Cleo")

    assert ben[0] is first and cleo[0] is second
    assert {p["display_name"] for p in first.project(first_host.access)["participants"]} == {"Hana", "Ben"}
    assert {p["display_name"] for p in second.project(second_host.access)["participants"]} == {"Ivo", "Cleo"}
    assert [r.room_name for r in registry.joinable_rooms()] == ["Friday", "Friday"]
    assert len({r.room_code for r in registry.joinable_rooms()}) == 2
    registry.close_game(first.game_id, first_host.access, first.revision)
    assert second.lifecycle is Lifecycle.LOBBY and codes_of(registry) == [second.room_code]
    assert ben[1].value.access.game_id != cleo[1].value.access.game_id


def test_a_token_from_one_same_named_room_does_not_open_the_other():
    registry = RuntimeRegistry()
    first, first_host = new_room(registry, "Hana", room_name="Same")
    second, second_host = new_room(registry, "Hana", room_name="Same")

    with pytest.raises(Exception) as err:
        registry.resolve(second.game_id, first_host.token)

    assert err.value.code == "invalid_credential"


# -- concurrency -----------------------------------------------------------------------------------


def run_threads(count, target):
    barrier = threading.Barrier(count)
    outcomes = [None] * count

    def wrapped(index):
        barrier.wait()
        try:
            outcomes[index] = ("ok", target(index))
        except Exception as exc:  # noqa: BLE001
            outcomes[index] = ("err", exc)

    threads = [threading.Thread(target=wrapped, args=(i,)) for i in range(count)]
    [t.start() for t in threads]
    [t.join(timeout=60) for t in threads]
    assert all(o is not None for o in outcomes), "a worker did not finish"
    return outcomes


def test_concurrent_joins_never_exceed_capacity_and_the_code_survives():
    registry = RuntimeRegistry()
    runtime, host = new_room(registry)
    code, capacity = runtime.room_code, runtime.room_status().capacity

    outcomes = run_threads(40, lambda i: registry.join_room(code, f"Guest {i}"))

    wins = [o for o in outcomes if o[0] == "ok"]
    losses = [o[1] for o in outcomes if o[0] == "err"]
    assert len(wins) == capacity - 1
    assert {type(e) for e in losses} == {Conflict} and {e.code for e in losses} == {"game_full"}
    assert len({w[1][1].value.participant.display_name for w in wins}) == capacity - 1
    assert runtime.revision == capacity - 1
    assert registry._codes[code] is runtime and codes_of(registry) == []
    assert_consistent(registry)


def test_concurrent_joins_are_all_recorded_and_the_registry_stays_consistent():
    registry = RuntimeRegistry()
    runtime, host = new_room(registry)
    code = runtime.room_code

    outcomes = run_threads(4, lambda i: registry.join_room(code, f"Guest {i}"))

    joined = sum(1 for o in outcomes if o[0] == "ok")
    assert joined == 4 and len(runtime.project(host.access)["participants"]) == joined + 1
    assert_consistent(registry)


def test_a_join_racing_the_game_start_is_either_admitted_or_told_the_room_is_gone():
    for _ in range(25):
        registry = RuntimeRegistry()
        runtime, host = new_room(registry)
        code = runtime.room_code
        for _ in range(2):
            runtime.add_seat(host.access, runtime.revision)
        runtime.assign_seat(host.access, runtime.revision, "p1", host.participant.participant_id)
        runtime.assign_seat(host.access, runtime.revision, "p2", host.participant.participant_id)

        def work(i):
            if i == 0:
                return runtime.start(host.access, runtime.revision)
            return registry.join_room(code, f"Guest {i}")

        outcomes = run_threads(5, work)  # the host and 4 racers fill the capacity of 5

        starter = outcomes[0]
        joiners = outcomes[1:]
        admitted = [o for o in joiners if o[0] == "ok"]
        refused = [o[1] for o in joiners if o[0] == "err"]
        assert all(isinstance(e, (NotFound,)) and e.code == "room_not_found" for e in refused)
        if starter[0] == "ok":  # started: nobody who joined owns a seat, so start only succeeds with no joiners yet
            assert runtime.lifecycle is Lifecycle.IN_GAME
            assert len(runtime.project(host.access)["participants"]) == len(admitted) + 1
        else:  # a joiner got in first and had no seat, so start was refused as not ready
            assert starter[1].code in ("not_ready", "revision_conflict")
        assert_consistent(registry)


def test_concurrent_joins_and_close_end_with_a_removed_game_and_a_released_code():
    for _ in range(25):
        registry = RuntimeRegistry()
        runtime, host = new_room(registry)
        code = runtime.room_code
        registry.join_room(code, "Guest 0")
        revision = runtime.revision  # a join racing the close may move the revision: the close may lose that race

        def work(i):
            if i == 0:
                return registry.close_game(runtime.game_id, host.access, revision)
            return registry.join_room(code, f"Late {i}")

        outcomes = run_threads(4, work)  # host + first guest + 3 racers fit in the capacity of 5

        closer = outcomes[0]
        if closer[0] == "ok":
            assert runtime.lifecycle is Lifecycle.CLOSED and code not in registry._codes
            assert runtime.game_id not in registry._games
        else:  # a join got in first: the stale revision was refused and nothing was closed
            assert closer[1].code == "revision_conflict" and runtime.lifecycle is Lifecycle.LOBBY
        for status, value in outcomes[1:]:
            if status == "err":
                assert value.code == "room_not_found"  # lost the race against closure
        assert_consistent(registry)


def test_many_rooms_created_joined_started_and_closed_concurrently_stay_consistent():
    registry = RuntimeRegistry()
    errors = []
    survivors = []
    lock = threading.Lock()

    def worker(n):
        try:
            for i in range(9):
                runtime, host = new_room(registry, f"Host {n}-{i}")
                _, guest = registry.join_room(runtime.room_code, "Guest")
                registry.joinable_rooms()  # discovery during churn
                if i % 3 == 0:  # closed
                    registry.close_game(runtime.game_id, host.access, runtime.revision)
                elif i % 3 == 1:  # started: the code is released
                    for _ in range(2):
                        runtime.add_seat(host.access, runtime.revision)
                    runtime.assign_seat(host.access, runtime.revision, "p1", host.participant.participant_id)
                    runtime.assign_seat(host.access, runtime.revision, "p2", guest.value.participant.participant_id)
                    runtime.start(host.access, runtime.revision)
                else:  # left open
                    with lock:
                        survivors.append(runtime)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(10)]
    [t.start() for t in threads]
    [t.join(timeout=120) for t in threads]

    assert errors == []
    assert_consistent(registry)
    assert sorted(codes_of(registry)) == sorted(r.room_code for r in survivors)
    assert len(survivors) == 30 and len({r.room_code for r in survivors}) == 30


def test_concurrent_allocation_with_a_tiny_code_space_never_duplicates_a_held_code():
    pool = [f"{c}AAAAA" for c in "ABCDEFGHJKLMNPQRSTUV"]  # 20 possible codes
    lock = threading.Lock()
    state = {"i": 0}

    def source():
        with lock:
            state["i"] += 1
            return pool[state["i"] % len(pool)]

    registry = RuntimeRegistry(code_source=source)

    outcomes = run_threads(16, lambda i: new_room(registry)[0].room_code)

    codes = [v for s, v in outcomes if s == "ok"]
    assert len(codes) == len(set(codes)) == 16
    assert_consistent(registry)


def test_discovery_is_safe_while_rooms_churn():
    registry = RuntimeRegistry()
    stop = threading.Event()
    problems = []

    def churn():
        while not stop.is_set():
            runtime, host = new_room(registry)
            registry.join_room(runtime.room_code, "Guest")
            registry.close_game(runtime.game_id, host.access, runtime.revision)

    def observe():
        while not stop.is_set():
            try:
                for room in registry.joinable_rooms():
                    assert is_valid_room_code(room.room_code) and room.participant_count <= room.capacity
            except Exception as exc:  # noqa: BLE001
                problems.append(exc)

    threads = [threading.Thread(target=churn) for _ in range(3)] + [threading.Thread(target=observe) for _ in range(3)]
    [t.start() for t in threads]
    stop.wait(0.6)
    stop.set()
    [t.join(timeout=60) for t in threads]

    assert problems == []
    assert_consistent(registry)


# -- further guarantees found by mutation testing ---------------------------------------------------


def test_the_code_of_a_full_lobby_is_never_handed_to_a_new_game():
    supply = iter(["AAAAAA", "AAAAAA", "BBBBBB"])  # the second game is first offered the full lobby's code
    registry = RuntimeRegistry(code_source=lambda: next(supply))
    first, _ = new_room(registry)  # AAAAAA
    fill(registry, first)
    assert codes_of(registry) == []  # full: not listed, still reserved

    second, _ = new_room(registry)

    assert first.room_code == "AAAAAA" and second.room_code == "BBBBBB"
    assert registry._codes["AAAAAA"] is first


def test_a_join_that_loses_the_race_against_game_start_is_reported_as_room_not_found():
    registry = RuntimeRegistry()
    runtime, host = new_room(registry)
    code = runtime.room_code
    original_join = runtime.join

    def start_then_join(display_name):
        start(runtime, host)  # the game starts between the registry lookup and the join
        return original_join(display_name)

    runtime.join = start_then_join

    with pytest.raises(NotFound) as err:
        registry.join_room(code, "Ben")

    assert err.value.code == "room_not_found"
    assert len(runtime.project(host.access)["participants"]) == 1


def test_a_join_attempt_on_a_released_code_forgets_the_stale_code():
    registry = RuntimeRegistry()
    runtime, host = new_room(registry)
    code = runtime.room_code
    start(runtime, host)
    assert registry._codes.get(code) is runtime  # nothing has pruned it yet

    with pytest.raises(NotFound):
        registry.join_room(code, "Ben")

    assert code not in registry._codes
