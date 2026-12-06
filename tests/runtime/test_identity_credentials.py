"""Identifiers, display names, participant credentials and credential isolation."""

from __future__ import annotations

import hashlib
import json

import pytest
from runtime_helpers import MULTI, new_game, ready_game, started_game

from karak2.runtime import InvalidCredential, MissingCredential, ValidationFailed
from karak2.runtime.credentials import CredentialStore
from karak2.runtime.identity import (
    clean_display_name,
    is_valid_player_id,
    name_key,
    new_game_id,
    new_participant_id,
    player_id_for_index,
)


@pytest.mark.parametrize("value", ["p1", "p2", "p10", "p999"])
def test_valid_player_ids(value):
    assert is_valid_player_id(value)


@pytest.mark.parametrize("value", ["p0", "p01", "P1", "p", "1", "p-1", "p1 ", " p1", "pp1", "p1.0", None, 1, b"p1"])
def test_invalid_player_ids(value):
    assert not is_valid_player_id(value)


def test_player_id_generation_rejects_non_positive_indices():
    assert player_id_for_index(7) == "p7"
    for bad in (0, -1, True, 1.0, "1"):
        with pytest.raises(ValueError):
            player_id_for_index(bad)


def test_game_and_participant_ids_are_distinct_unpredictable_kinds():
    ids = {new_game_id() for _ in range(500)} | {new_participant_id() for _ in range(500)}

    assert len(ids) == 1000
    assert all(len(i) == 32 and int(i, 16) >= 0 for i in ids)


def test_three_identities_are_distinct_in_one_game():
    game = ready_game()

    state = game.rt.project(game.ha)
    ids = {game.rt.game_id, game.host.participant.participant_id, *(s["player_id"] for s in state["seats"])}

    assert len(ids) == 2 + len(state["seats"])  # game, host participant and every seat all differ


@pytest.mark.parametrize("raw, expected", [("  Ann  ", "Ann"), ("Ünal", "Ünal"), ("x" * 64, "x" * 64)])
def test_display_names_are_trimmed_and_accepted(raw, expected):
    assert clean_display_name(raw) == expected


@pytest.mark.parametrize("raw", ["", "   ", "x" * 65, "a\x00b", "line\nbreak", "tab\there", None, 5])
def test_invalid_display_names_are_rejected(raw):
    with pytest.raises(ValidationFailed):
        clean_display_name(raw)


def test_name_keys_ignore_case_and_unicode_compatibility_forms():
    assert name_key("ANN") == name_key("ann")
    assert name_key("ﬁsh") == name_key("FISH")  # ligature compatibility form


def test_tokens_are_random_unique_and_stored_only_as_digests():
    store = CredentialStore()
    tokens = [store.issue(f"participant-{i}") for i in range(50)]

    assert len(set(tokens)) == 50
    assert all(len(t) >= 43 for t in tokens)  # 32 random bytes, urlsafe encoded
    stored = set(store._participant_by_digest)
    assert stored == {hashlib.sha256(t.encode()).hexdigest() for t in tokens}
    assert not stored & set(tokens)


def test_credential_resolution_revocation_and_replacement():
    store = CredentialStore()
    first = store.issue("a")
    assert store.resolve(first) == "a"

    second = store.issue("a")  # replaces
    assert store.resolve(first) is None
    assert store.resolve(second) == "a"
    assert len(store) == 1

    assert store.revoke("a") is True and store.revoke("a") is False
    assert store.resolve(second) is None

    store.issue("a"), store.issue("b")
    store.revoke_all()
    assert len(store) == 0


@pytest.mark.parametrize("token", [None, "", 5, b"x", "no-such-token"])
def test_unknown_or_malformed_tokens_never_resolve(token):
    assert CredentialStore().resolve(token) is None


def test_credential_store_repr_exposes_nothing():
    store = CredentialStore()
    token = store.issue("a")

    assert token not in repr(store) and hashlib.sha256(token.encode()).hexdigest() not in repr(store)


def test_admission_repr_hides_the_token():
    game = new_game()

    assert game.host.token not in repr(game.host)


def test_authentication_succeeds_for_every_member_and_identifies_them():
    game = ready_game(guests=("Ben", "Cleo"))

    for admission in (game.host, *game.guests):
        access = game.rt.authenticate(admission.token)
        assert access == admission.access
        assert access.game_id == game.rt.game_id


def test_missing_and_unknown_tokens_are_distinguished():
    game = new_game()

    for missing in (None, ""):
        with pytest.raises(MissingCredential):
            game.rt.authenticate(missing)
    with pytest.raises(InvalidCredential):
        game.rt.authenticate("not-a-token")


def test_credentials_are_isolated_between_games():
    first, second = new_game(), new_game()
    first.guests.append(first.rt.join("Ben").value)
    second.guests.append(second.rt.join("Ben").value)

    for token in first.tokens:
        with pytest.raises(InvalidCredential):
            second.rt.authenticate(token)
    for token in second.tokens:
        with pytest.raises(InvalidCredential):
            first.rt.authenticate(token)
    assert set(first.tokens).isdisjoint(second.tokens)


def test_an_access_object_from_another_game_is_refused_for_every_operation():
    first, second = ready_game(), ready_game()

    with pytest.raises(InvalidCredential):
        second.rt.add_seat(first.ha, second.rev)
    with pytest.raises(InvalidCredential):
        second.rt.project(first.ha)
    with pytest.raises(InvalidCredential):
        second.rt.start(first.ha, second.rev)


def test_an_access_with_a_real_participant_id_but_another_games_id_is_refused():
    from karak2.runtime import RuntimeAccess

    game, other = ready_game(), ready_game()
    # Same participant (valid in ``game``), but claiming to belong to ``other``, and vice versa.
    claims = [
        (game.rt, RuntimeAccess(other.rt.game_id, game.host.participant.participant_id)),
        (other.rt, RuntimeAccess(game.rt.game_id, other.host.participant.participant_id)),
    ]

    for runtime, access in claims:
        with pytest.raises(InvalidCredential):
            runtime.project(access)
        with pytest.raises(InvalidCredential):
            runtime.add_seat(access, runtime.revision)


def test_a_forged_access_for_a_real_participant_id_without_credential_is_refused():
    from karak2.runtime import RuntimeAccess

    game = ready_game()
    forged = RuntimeAccess(game.rt.game_id, "0" * 32)

    with pytest.raises(InvalidCredential):
        game.rt.project(forged)


def test_no_state_projection_ever_contains_a_token_or_digest():
    game = started_game(guests=("Ben", "Cleo"))
    secrets_ = [*game.tokens, *(hashlib.sha256(t.encode()).hexdigest() for t in game.tokens)]

    for admission in (game.host, *game.guests):
        text = json.dumps(game.rt.project(admission.access))
        assert not any(secret in text for secret in secrets_)
    assert not any(secret in repr(game.rt) for secret in secrets_)


def test_every_participant_has_an_independent_credential():
    game = ready_game(guests=("Ben", "Cleo"))

    assert len({a.token for a in (game.host, *game.guests)}) == 3
    assert len({a.participant.participant_id for a in (game.host, *game.guests)}) == 3
    assert game.rt.authenticate(game.guests[0].token) != game.rt.authenticate(game.guests[1].token)
