"""Seat ownership: stable identifiers, a single authoritative table, reassignment."""

from __future__ import annotations

import dataclasses

import pytest
from runtime_helpers import HOT, MULTI, new_game, ready_game, started_game

from karak2.runtime import AuthorizationDenied, Conflict, LifecycleConflict, NotFound
from karak2.runtime.seats import SeatTable


def test_identifiers_follow_the_p_n_convention_in_creation_order():
    table = SeatTable()

    assert [table.add().player_id for _ in range(4)] == ["p1", "p2", "p3", "p4"]


def test_identifiers_are_never_reused_after_removal():
    table = SeatTable()
    for _ in range(3):
        table.add()
    table.remove("p2")
    table.remove("p3")

    assert table.add().player_id == "p4"
    table.remove("p4")
    assert table.add().player_id == "p5"
    assert [s.player_id for s in table.seats()] == ["p1", "p5"]


def test_a_seat_is_immutable_and_its_identity_survives_ownership_changes():
    table = SeatTable()
    seat = table.add("Scout")

    with pytest.raises(dataclasses.FrozenInstanceError):
        seat.player_id = "p9"  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        seat.display_name = "Other"  # type: ignore[misc]
    table.assign("p1", "alice")
    table.assign("p1", "bob", reassign=True)
    table.unassign("p1")
    assert table.get("p1") is seat


def test_identifiers_imply_nothing_about_names_owners_or_order():
    table = SeatTable()
    first = table.add("Zed", owner="bob")
    second = table.add("Aaron", owner="alice")

    assert (first.player_id, second.player_id) == ("p1", "p2")
    table.assign("p1", "carol", reassign=True)
    assert table.get("p1").display_name == "Zed"  # owner change leaves identity and name alone
    assert table.add().display_name == "Player 3"  # default name derives from the counter only


def test_each_table_numbers_independently():
    first, second = SeatTable(), SeatTable()
    first.add(), first.add()

    assert second.add().player_id == "p1"


def test_assignment_needs_an_explicit_reassign_to_take_an_owned_seat():
    table = SeatTable()
    table.add()

    assert table.assign("p1", "alice") is None
    with pytest.raises(Conflict) as err:
        table.assign("p1", "bob")
    assert err.value.code == "seat_already_owned"
    assert table.owner_of("p1") == "alice"
    assert table.assign("p1", "bob", reassign=True) == "alice"
    assert table.owner_of("p1") == "bob"


def test_assigning_a_seat_to_its_current_owner_is_rejected():
    table = SeatTable()
    table.add(owner="alice")

    for reassign in (False, True):
        with pytest.raises(Conflict) as err:
            table.assign("p1", "alice", reassign=reassign)
        assert err.value.code == "seat_already_assigned"


def test_unassign_and_queries():
    table = SeatTable()
    table.add(owner="alice"), table.add(owner="alice"), table.add()

    assert table.owned_by("alice") == frozenset({"p1", "p2"})
    assert table.unowned() == ["p3"]
    assert table.unassign("p1") == "alice"
    assert table.owned_by("alice") == frozenset({"p2"})
    with pytest.raises(Conflict):
        table.unassign("p3")
    assert table.release_participant("alice") == ["p2"]
    assert table.owner_ids() == set()


def test_unknown_seats_are_reported():
    table = SeatTable()
    for call in (table.remove, table.unassign, table.owner_of, table.require, lambda p: table.assign(p, "x")):
        with pytest.raises(NotFound):
            call("p1")


def test_a_locked_table_refuses_every_change():
    table = SeatTable()
    table.add(owner="alice")
    table.lock()

    for call in (
        lambda: table.add(),
        lambda: table.remove("p1"),
        lambda: table.assign("p1", "bob", reassign=True),
        lambda: table.unassign("p1"),
        lambda: table.release_participant("alice"),
    ):
        with pytest.raises(LifecycleConflict) as err:
            call()
        assert err.value.code == "seats_locked"
    assert table.owner_of("p1") == "alice"


def test_runtime_seat_ids_are_stable_through_edits_and_start():
    game = ready_game(guests=("Ben",), seats=3)
    game.rt.remove_seat(game.ha, game.rev, "p2")
    added = game.rt.add_seat(game.ha, game.rev).value

    assert added.player_id == "p4"  # p2 is gone for good
    game.rt.assign_seat(game.ha, game.rev, "p4", game.guests[0].participant.participant_id)
    before = [s["player_id"] for s in game.rt.project(game.ha)["seats"]]
    game.rt.start(game.ha, game.rev)

    assert before == ["p1", "p3", "p4"]
    assert [s["player_id"] for s in game.rt.project(game.ha)["seats"]] == before
    assert game.rt.project(game.ha)["game"]["player_ids"] == before  # the engine sees the same identifiers


def test_reassignment_through_the_runtime_is_explicit_and_host_only():
    game = ready_game(guests=("Ben", "Cleo"))
    ben, cleo = (g.participant.participant_id for g in game.guests)

    with pytest.raises(Conflict) as err:
        game.rt.assign_seat(game.ha, game.rev, "p2", cleo)
    assert err.value.code == "seat_already_owned"
    previous = game.rt.assign_seat(game.ha, game.rev, "p2", cleo, reassign=True).value
    assert previous == ben
    with pytest.raises(AuthorizationDenied):
        game.rt.assign_seat(game.guests[0].access, game.rev, "p2", ben, reassign=True)

    state = game.rt.project(game.ha)
    owners = {s["player_id"]: s["owner_participant_id"] for s in state["seats"]}
    assert owners["p2"] == cleo
    by_participant = {p["participant_id"]: p["owned_player_ids"] for p in state["participants"]}
    assert "p2" in by_participant[cleo] and "p2" not in by_participant[ben]  # one table, two consistent views


def test_the_seat_table_is_the_only_owner_after_leaving():
    game = ready_game(guests=("Ben",))
    ben = game.guests[0]

    released = game.rt.leave(ben.access, game.rev).value
    state = game.rt.project(game.ha)

    assert released == ["p2"]
    assert [s["owner_participant_id"] for s in state["seats"]] == [game.host.participant.participant_id, None]
    assert [p["participant_id"] for p in state["participants"]] == [game.host.participant.participant_id]


def test_hotseat_host_owns_every_seat_automatically():
    game = new_game(HOT)
    for _ in range(3):
        game.rt.add_seat(game.ha, game.rev)

    state = game.rt.project(game.ha)

    assert {s["owner_participant_id"] for s in state["seats"]} == {game.host.participant.participant_id}
    assert state["self"]["owned_player_ids"] == ["p1", "p2", "p3"]


def test_multiplayer_seats_start_unowned():
    game = new_game(MULTI)
    game.rt.add_seat(game.ha, game.rev)

    assert game.rt.project(game.ha)["seats"][0]["owner_participant_id"] is None


def test_no_seat_change_is_possible_after_start():
    game = started_game()
    ben = game.guests[0].participant.participant_id

    for call in (
        lambda: game.rt.add_seat(game.ha, game.rev),
        lambda: game.rt.remove_seat(game.ha, game.rev, "p1"),
        lambda: game.rt.assign_seat(game.ha, game.rev, "p1", ben, reassign=True),
        lambda: game.rt.unassign_seat(game.ha, game.rev, "p1"),
    ):
        with pytest.raises(LifecycleConflict):
            call()
