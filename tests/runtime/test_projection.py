"""State projection: one stable envelope for every lifecycle, and no secrets."""

from __future__ import annotations

import hashlib
import json

import pytest
from runtime_helpers import HOT, MULTI, HookedEngine, new_game, ready_game, started_game

from karak2.runtime import InvalidCredential, ValidationFailed

ENVELOPE_KEYS = {
    "game_id", "revision", "lifecycle", "participation_mode", "engine_id", "room", "self", "participants",
    "seats", "seat_limits", "permissions", "available_commands", "interaction", "board", "start_readiness", "fault", "game", "results",
}
PERMISSION_KEYS = {
    "can_add_seat", "can_remove_seat", "can_assign_seat", "can_unassign_seat", "can_start",
    "can_leave", "can_abort", "can_close", "can_issue_commands",
}


def in_every_lifecycle():
    """Yield (name, game, viewer-access list) for each lifecycle state."""

    lobby = ready_game()
    yield "lobby", lobby
    in_game = started_game()
    yield "in_game", in_game
    completed = started_game()
    completed.rt.execute_command(completed.ha, completed.rev, "finish_game")
    yield "results_completed", completed
    aborted = started_game()
    aborted.rt.abort(aborted.ha, aborted.rev)
    yield "results_aborted", aborted
    engine = HookedEngine()
    broken = started_game(HOT, engine=engine)
    engine.on_apply = lambda c: (_ for _ in ()).throw(RuntimeError("x"))
    with pytest.raises(RuntimeError):
        broken.rt.execute_command(broken.ha, broken.rev, "pass_turn")
    yield "faulted", broken


def test_every_lifecycle_uses_the_same_envelope():
    for name, game in in_every_lifecycle():
        state = game.rt.project(game.ha)
        assert set(state) == ENVELOPE_KEYS, name
        assert set(state["permissions"]) == PERMISSION_KEYS, name


def test_each_section_appears_only_in_its_lifecycle():
    expected = {
        "lobby": {"start_readiness"},
        "in_game": {"game"},
        "results_completed": {"results"},
        "results_aborted": {"results"},
        "faulted": {"fault"},
    }

    for name, game in in_every_lifecycle():
        state = game.rt.project(game.ha)
        present = {key for key in ("start_readiness", "game", "results", "fault") if state[key] is not None}
        assert present == expected[name], name


def test_the_envelope_is_json_serialisable_in_every_lifecycle():
    for name, game in in_every_lifecycle():
        json.dumps(game.rt.project(game.ha))


def test_hotseat_and_multiplayer_share_one_envelope():
    hotseat, multiplayer = new_game(HOT), new_game(MULTI)

    assert set(hotseat.rt.project(hotseat.ha)) == set(multiplayer.rt.project(multiplayer.ha)) == ENVELOPE_KEYS
    assert hotseat.rt.project(hotseat.ha)["participation_mode"] == "hotseat"


def test_permissions_by_role_and_lifecycle():
    lobby = ready_game()
    host, guest = (lobby.rt.project(a)["permissions"] for a in (lobby.ha, lobby.guests[0].access))
    assert host == {**{k: False for k in PERMISSION_KEYS}, "can_add_seat": True, "can_remove_seat": True,
                    "can_assign_seat": True, "can_unassign_seat": True, "can_start": True, "can_close": True}
    assert guest == {**{k: False for k in PERMISSION_KEYS}, "can_leave": True}

    running = started_game()
    host, guest = (running.rt.project(a)["permissions"] for a in (running.ha, running.guests[0].access))
    assert host["can_abort"] and host["can_issue_commands"] and not host["can_close"] and not host["can_start"]
    assert not guest["can_issue_commands"] and not guest["can_abort"] and not guest["can_leave"]

    running.rt.abort(running.ha, running.rev)
    host, guest = (running.rt.project(a)["permissions"] for a in (running.ha, running.guests[0].access))
    assert host["can_close"] and not host["can_abort"] and not host["can_issue_commands"]
    assert not any(guest.values())


def test_can_start_reflects_readiness_not_just_authority():
    game = new_game()
    game.rt.add_seat(game.ha, game.rev)

    assert game.rt.project(game.ha)["permissions"]["can_start"] is False


def test_the_viewers_own_seats_drive_self_and_the_engine_view():
    game = started_game(guests=("Ben",))

    mine = game.rt.project(game.guests[0].access)

    assert mine["self"]["owned_player_ids"] == ["p2"]
    assert mine["self"]["display_name"] == "Ben" and mine["self"]["is_host"] is False
    assert [p["display_name"] for p in mine["participants"]] == ["Hana", "Ben"]


def test_the_engine_receives_the_viewers_identity_for_hidden_information():
    from runtime_helpers import CounterEngine

    game = started_game(guests=("Ben",), engine=CounterEngine())

    assert game.rt.project(game.ha)["game"]["viewer_owns"] == ["p1"]
    assert game.rt.project(game.guests[0].access)["game"]["viewer_owns"] == ["p2"]


def test_projection_never_contains_credentials_or_their_digests_in_any_lifecycle():
    for name, game in in_every_lifecycle():
        secrets_ = []
        for token in game.tokens:
            secrets_ += [token, hashlib.sha256(token.encode()).hexdigest()]
        for admission in (game.host, *game.guests):
            text = json.dumps(game.rt.project(admission.access))
            assert not any(secret in text for secret in secrets_), name
            assert '"token' not in text and "digest" not in text, name


def test_projection_is_read_only():
    game = started_game()
    revision, before = game.rev, game.rt.project(game.ha)

    for _ in range(20):
        game.rt.project(game.ha)
        game.rt.project(game.guests[0].access, since_revision=0)

    assert game.rev == revision and game.rt.project(game.ha) == before


def test_projection_returns_independent_copies():
    game = ready_game()
    state = game.rt.project(game.ha)
    state["seats"].clear()
    state["participants"].append("tampered")
    state["permissions"]["can_start"] = "tampered"

    again = game.rt.project(game.ha)

    assert len(again["seats"]) == 2 and "tampered" not in again["participants"]
    assert again["permissions"]["can_start"] is True


def test_only_members_can_project():
    from karak2.runtime import RuntimeAccess

    game = ready_game()

    with pytest.raises(InvalidCredential):
        game.rt.project(RuntimeAccess(game.rt.game_id, "0" * 32))
    with pytest.raises(ValidationFailed):
        game.rt.project(game.ha, since_revision="x")  # type: ignore[arg-type]


def test_available_commands_are_offered_only_while_a_game_runs_even_if_the_engine_would_allow_them():
    """``CounterEngine`` lists ``reset`` in its decision; the runtime must still offer nothing outside IN_GAME.

    ``add`` takes a payload and is listed all the same. Only the control owner (p1, the host) is offered them.
    """

    from runtime_helpers import CounterEngine, ready_game

    lobby = ready_game(engine=CounterEngine())
    assert lobby.rt.project(lobby.ha)["available_commands"] == []

    lobby.rt.start(lobby.ha, lobby.rev)
    assert lobby.rt.project(lobby.ha)["available_commands"] == ["add", "reset"]  # add needs a payload
    assert lobby.rt.project(lobby.guests[0].access)["available_commands"] == []

    lobby.rt.abort(lobby.ha, lobby.rt.revision)
    assert lobby.rt.project(lobby.ha)["available_commands"] == []
