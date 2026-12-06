"""Lobby behaviour: create, join, leave, seats, readiness and start; Hotseat versus Multiplayer."""

from __future__ import annotations

import pytest
from runtime_helpers import HOT, MULTI, HookedEngine, new_game, ready_game

from karak2.engine import Blocker
from karak2.runtime import (
    AuthorizationDenied,
    Conflict,
    GameRuntime,
    Lifecycle,
    NotFound,
    ValidationFailed,
)


def codes(state):
    return [b["code"] for b in state["start_readiness"]["blockers"]]


def test_a_new_runtime_is_a_lobby_at_revision_zero_with_exactly_one_host():
    game = new_game()
    state = game.rt.project(game.ha)

    assert (game.rt.lifecycle, game.rt.revision) == (Lifecycle.LOBBY, 0)
    assert [p["is_host"] for p in state["participants"]] == [True]
    assert state["self"]["display_name"] == "Hana"
    assert state["seats"] == []


def test_invalid_host_names_and_modes_are_refused_at_creation():
    from karak2.engines.placeholder import PlaceholderEngine

    for name in ("", "  ", "x" * 65):
        with pytest.raises(ValidationFailed):
            GameRuntime.create(participation_mode=MULTI, host_display_name=name, engine=PlaceholderEngine())
    with pytest.raises(ValueError):
        GameRuntime.create(participation_mode="solo", host_display_name="Ann", engine=PlaceholderEngine())


def test_hotseat_and_multiplayer_are_the_same_runtime_type():
    hotseat, multiplayer = new_game(HOT), new_game(MULTI)

    assert type(hotseat.rt) is type(multiplayer.rt) is GameRuntime
    assert set(hotseat.rt.project(hotseat.ha)) == set(multiplayer.rt.project(multiplayer.ha))


def test_join_admits_a_participant_without_any_credential_and_issues_one():
    game = new_game()
    revision = game.rev

    mutation = game.rt.join("  Ben ")
    admission = mutation.value

    assert mutation.revision == revision + 1 == game.rev
    assert admission.participant.display_name == "Ben" and not admission.participant.is_host
    assert game.rt.authenticate(admission.token) == admission.access


def test_hotseat_has_no_other_participants():
    game = new_game(HOT)

    with pytest.raises(Conflict) as err:
        game.rt.join("Ben")

    assert err.value.code == "hotseat_no_join" and game.rev == 0


@pytest.mark.parametrize("duplicate", ["Hana", "hana", "HANA", " hana "])
def test_display_names_are_unique_per_game_ignoring_case(duplicate):
    game = new_game()

    with pytest.raises(Conflict) as err:
        game.rt.join(duplicate)

    assert err.value.code == "duplicate_display_name"
    assert len(game.rt.project(game.ha)["participants"]) == 1


def test_the_same_name_may_be_used_in_different_games():
    assert new_game().rt.join("Ben") and new_game().rt.join("Ben")


def test_the_number_of_participants_is_capped_by_the_engines_seat_maximum():
    game = new_game()
    _, maximum = game.rt.project(game.ha)["seat_limits"].values()

    for i in range(maximum - 1):
        game.rt.join(f"Guest {i}")
    with pytest.raises(Conflict) as err:
        game.rt.join("One too many")

    assert err.value.code == "game_full"


def test_leaving_releases_seats_revokes_the_credential_and_frees_the_name():
    game = ready_game(guests=("Ben",))
    ben = game.guests[0]
    revision = game.rev

    mutation = game.rt.leave(ben.access, revision)

    assert mutation.value == ["p2"] and mutation.revision == revision + 1
    with pytest.raises(Exception) as err:
        game.rt.authenticate(ben.token)
    assert err.value.code == "invalid_credential"
    assert game.rt.project(game.ha)["seats"][1]["owner_participant_id"] is None
    assert game.rt.join("Ben").value.participant.display_name == "Ben"


def test_leaving_does_not_disturb_other_participants_seats():
    game = ready_game(guests=("Ben", "Cleo"))

    game.rt.leave(game.guests[0].access, game.rev)
    state = game.rt.project(game.guests[1].access)

    assert state["self"]["owned_player_ids"] == ["p3"]
    assert state["participants"][0]["owned_player_ids"] == ["p1"]


def test_the_host_cannot_leave():
    game = ready_game()

    with pytest.raises(Conflict) as err:
        game.rt.leave(game.ha, game.rev)

    assert err.value.code == "host_cannot_leave"
    assert game.rt.authenticate(game.host.token) == game.ha


def test_a_refused_host_leave_changes_nothing_at_all():
    game = ready_game(guests=("Ben",))
    state, revision = game.rt.project(game.ha), game.rev

    with pytest.raises(Conflict):
        game.rt.leave(game.ha, revision)

    assert game.rt.project(game.ha) == state  # the host's seats were not released on the way to the refusal
    assert game.rt.revision == revision


def test_a_participant_who_left_cannot_act_again_with_the_old_access():
    game = ready_game()
    ben = game.guests[0]
    game.rt.leave(ben.access, game.rev)

    for call in (
        lambda: game.rt.leave(ben.access, game.rev),
        lambda: game.rt.project(ben.access),
        lambda: game.rt.add_seat(ben.access, game.rev),
    ):
        with pytest.raises(Exception) as err:
            call()
        assert err.value.code == "invalid_credential"


def test_temporary_disconnection_changes_nothing():
    """No operation other than explicit leave, close or removal ends membership."""

    game = ready_game(guests=("Ben",))
    before = game.rt.project(game.ha)

    for _ in range(25):  # a client repeatedly appearing and disappearing
        game.rt.authenticate(game.guests[0].token)
        game.rt.project(game.guests[0].access)

    after = game.rt.project(game.ha)
    assert after == before
    assert game.rt.revision == before["revision"]
    assert game.rt.project(game.guests[0].access)["self"]["owned_player_ids"] == ["p2"]


def test_hotseat_seats_are_owned_by_the_host_and_cannot_belong_to_anyone_else():
    game = new_game(HOT)
    game.rt.add_seat(game.ha, game.rev, "North")
    game.rt.add_seat(game.ha, game.rev, "South")

    state = game.rt.project(game.ha)

    assert [s["display_name"] for s in state["seats"]] == ["North", "South"]
    assert state["start_readiness"] == {"ready": True, "blockers": []}
    with pytest.raises(NotFound):
        game.rt.assign_seat(game.ha, game.rev, "p1", "0" * 32, reassign=True)


def test_seat_limit_is_enforced():
    game = new_game(HOT)
    _, maximum = game.rt.project(game.ha)["seat_limits"].values()
    for _ in range(maximum):
        game.rt.add_seat(game.ha, game.rev)

    with pytest.raises(Conflict) as err:
        game.rt.add_seat(game.ha, game.rev)

    assert err.value.code == "seat_limit_reached"


def test_seat_names_are_validated_and_defaulted():
    game = new_game(HOT)

    assert game.rt.add_seat(game.ha, game.rev).value.display_name == "Player 1"
    assert game.rt.add_seat(game.ha, game.rev, "  Scout ").value.display_name == "Scout"
    with pytest.raises(ValidationFailed):
        game.rt.add_seat(game.ha, game.rev, "")


def test_assigning_to_an_unknown_participant_or_seat_is_not_found():
    game = ready_game()

    with pytest.raises(NotFound):
        game.rt.assign_seat(game.ha, game.rev, "p1", "0" * 32, reassign=True)
    with pytest.raises(NotFound):
        game.rt.assign_seat(game.ha, game.rev, "p99", game.host.participant.participant_id)
    with pytest.raises(NotFound):
        game.rt.remove_seat(game.ha, game.rev, "p99")


@pytest.mark.parametrize(
    "call",
    [
        lambda g, a: g.rt.add_seat(a, g.rev),
        lambda g, a: g.rt.remove_seat(a, g.rev, "p1"),
        lambda g, a: g.rt.assign_seat(a, g.rev, "p1", g.guests[0].participant.participant_id, reassign=True),
        lambda g, a: g.rt.unassign_seat(a, g.rev, "p1"),
        lambda g, a: g.rt.start(a, g.rev),
        lambda g, a: g.rt.close(a, g.rev),
    ],
)
def test_lobby_administration_is_host_only_and_a_denial_changes_nothing(call):
    game = ready_game()
    before = game.rt.project(game.ha)

    with pytest.raises(AuthorizationDenied) as err:
        call(game, game.guests[0].access)

    assert err.value.code == "host_only"
    assert game.rt.project(game.ha) == before


def test_readiness_lists_every_blocker_and_start_is_refused_with_them():
    game = new_game()
    game.guests.append(game.rt.join("Ben").value)
    game.rt.add_seat(game.ha, game.rev)
    state = game.rt.project(game.ha)

    assert set(codes(state)) == {"too_few_seats", "unassigned_seat", "host_without_seat", "participant_without_seat"}
    assert state["permissions"]["can_start"] is False
    with pytest.raises(Conflict) as err:
        game.rt.start(game.ha, game.rev)
    assert err.value.code == "not_ready"
    assert {b["code"] for b in err.value.details["blockers"]} == set(codes(state))
    assert game.rt.lifecycle is Lifecycle.LOBBY


def test_readiness_follows_changes_and_start_succeeds_when_ready():
    game = ready_game()
    assert game.rt.project(game.ha)["start_readiness"] == {"ready": True, "blockers": []}

    game.rt.unassign_seat(game.ha, game.rev, "p2")
    assert codes(game.rt.project(game.ha)) == ["unassigned_seat", "participant_without_seat"]
    game.rt.assign_seat(game.ha, game.rev, "p2", game.guests[0].participant.participant_id)
    mutation = game.rt.start(game.ha, game.rev)

    assert game.rt.lifecycle is Lifecycle.IN_GAME and mutation.revision == game.rev


def test_engine_specific_blockers_prevent_start():
    engine = HookedEngine()
    engine.extra_blockers = [Blocker("engine_says_no", "Engine is not satisfied.")]
    game = ready_game(engine=engine)

    with pytest.raises(Conflict) as err:
        game.rt.start(game.ha, game.rev)

    assert [b["code"] for b in err.value.details["blockers"]] == ["engine_says_no"]


def test_engine_rejection_during_setup_leaves_the_lobby_untouched():
    from karak2.engine import CommandRejected

    def reject():
        raise CommandRejected("Not this configuration.", code="bad_setup")

    engine = HookedEngine()
    engine.on_setup = reject
    game = ready_game(engine=engine)
    revision = game.rev

    with pytest.raises(Conflict) as err:
        game.rt.start(game.ha, revision)

    assert err.value.code == "bad_setup"
    assert (game.rt.lifecycle, game.rt.revision) == (Lifecycle.LOBBY, revision)
    game.rt.add_seat(game.ha, game.rev)  # seats still editable: nothing was locked
    assert game.rt.lifecycle is Lifecycle.LOBBY


def test_hotseat_start_gives_the_engine_all_seats_in_creation_order():
    game = new_game(HOT)
    for name in ("North", "East", "South"):
        game.rt.add_seat(game.ha, game.rev, name)
    game.rt.start(game.ha, game.rev)

    assert game.rt.project(game.ha)["game"]["player_ids"] == ["p1", "p2", "p3"]
