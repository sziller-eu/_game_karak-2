"""The player values of a game: identity, ownership, suppression and immutability."""

from __future__ import annotations

from dataclasses import FrozenInstanceError, fields

import pytest

from karak2.engine import CommandRejected, SeatSpec
from karak2.engine.player import Player, PlayerError, Players
from karak2.engine.skills import CharacterTemplate, SkillRegistry
from karak2.engines.character_catalog import SKILLS, SYNTHETIC_TEMPLATES, build_registry
from karak2.engines.placeholder import PlaceholderEngine

TEMPLATES = ("synthetic_first", "synthetic_second")
FIRST = ("skill_syn_01", "skill_syn_02")


def create(*ids: str, templates=TEMPLATES) -> Players:
    return Players.create(ids, build_registry(), templates)


def test_templates_are_taken_in_turn_in_seat_order():
    players = create("p1", "p2", "p3")

    assert players.ids == ("p1", "p2", "p3")
    assert [p.template_id for p in players] == ["synthetic_first", "synthetic_second", "synthetic_first"]
    assert players["p1"].skill_ids == players["p3"].skill_ids == FIRST


def test_without_templates_a_player_owns_nothing():
    assert create("p1", templates=())["p1"] == Player("p1")


def test_the_model_holds_only_identity_provenance_ownership_suppression_and_counted_values():
    own = ["player_id", "template_id", "skill_ids", "suppressed"]
    assert [f.name for f in fields(Player)] == [*own, "lives", "glory", "food", "wood", "stone"]


@pytest.mark.parametrize(
    "build",
    [
        lambda: Player(""),
        lambda: Player("p1", skill_ids=("a", "a")),
        lambda: Player("p1", skill_ids=("a",), suppressed={"b"}),
        lambda: Players((Player("p1"), Player("p1"))),
        lambda: Players(("p1",)),
        lambda: create("p1", "p1"),
        lambda: create("p1", templates=("nobody",)),
        lambda: Players((Player("p1", skill_ids=("skill_syn_99",)),)).require_known(build_registry()),
        lambda: Players((Player("p1", "nobody"),)).require_known(build_registry()),
        lambda: create("p1")["p9"],
        lambda: create("p1").updated(Player("p9"), build_registry()),
        lambda: create("p1")["p1"].with_suppression_toggled("skill_syn_03"),
    ],
)
def test_values_that_do_not_fit_are_refused(build):
    with pytest.raises(PlayerError):
        build()


def test_neither_a_player_nor_the_collection_can_be_changed():
    owned, blocked, members = list(FIRST), {"skill_syn_01"}, []
    player = Player("p1", None, owned, blocked)
    members.append(player)
    players = Players(members)

    owned.append("skill_syn_03")
    blocked.clear()
    members.clear()

    assert player.skill_ids == FIRST and player.suppressed == {"skill_syn_01"}
    assert players.members == (player,)
    for target, name in ((player, "skill_ids"), (player, "suppressed"), (players, "members")):
        with pytest.raises(FrozenInstanceError):
            setattr(target, name, ())
    with pytest.raises(TypeError):
        players.members[0] = Player("p2")
    hash(players)  # every part is itself immutable


def test_suppressing_makes_a_new_value_for_one_player_and_leaves_ownership():
    before = create("p1", "p2", "p3")

    after = before.updated(before["p1"].with_suppression_toggled("skill_syn_01"), build_registry())

    assert not before["p1"].suppressed
    assert after["p1"].suppressed == {"skill_syn_01"} and after["p1"].skill_ids == FIRST
    assert not after["p3"].suppressed, "players sharing a template are independent"
    assert after.ids == before.ids
    assert after.updated(after["p1"].with_suppression_toggled("skill_syn_01"), build_registry()) == before


def test_a_template_changed_after_setup_changes_no_player():
    engine = PlaceholderEngine()
    engine.setup([SeatSpec("p1", "Ann"), SeatSpec("p2", "Bo")])
    before = engine._players

    engine._registry = SkillRegistry(
        SKILLS, [CharacterTemplate(t.template_id, t.name, ()) for t in SYNTHETIC_TEMPLATES]
    )

    assert engine._players is before
    assert before["p1"].skill_ids == FIRST


def test_the_engine_keeps_one_copy_and_agrees_with_the_board():
    engine = PlaceholderEngine()
    engine.setup([SeatSpec("p1", "Ann"), SeatSpec("p2", "Bo")])

    assert not {"_owned", "_suppressed", "_player_ids"} & set(vars(engine))
    assert set(engine.board().player_tiles) == set(engine._players.ids)

    before = engine._players
    with pytest.raises(CommandRejected):
        engine.apply("test_suppress", {"skill_id": "skill_syn_03"})
    assert engine._players is before


@pytest.mark.parametrize(
    "changed",
    [Player("p1", "synthetic_first", ("skill_syn_99",)), Player("p1", "nobody", FIRST)],
    ids=["unknown skill", "unknown template"],
)
def test_an_update_cannot_bring_in_an_unknown_reference(changed):
    before = create("p1", "p2")

    with pytest.raises(PlayerError):
        before.updated(changed, build_registry())

    assert before == create("p1", "p2")


class Text(str):
    """A text that can carry changeable state."""


class Changeable(Player):
    pass


@pytest.mark.parametrize(
    "build",
    [
        lambda: Player(1),
        lambda: Player(Text("p1")),
        lambda: Player("p1", 1),
        lambda: Player("p1", ""),
        lambda: Player("p1", Text("synthetic_first")),
        lambda: Player("p1", skill_ids="ab"),
        lambda: Player("p1", skill_ids=(1,)),
        lambda: Player("p1", skill_ids=(["a"],)),
        lambda: Player("p1", skill_ids=(Text("a"),)),
        lambda: Player("p1", skill_ids=("a",), suppressed=(Text("a"),)),
        lambda: Player("p1", skill_ids=("a",), suppressed=(["a"],)),
        lambda: Players((Changeable("p1"),)),
    ],
)
def test_only_plain_text_ids_and_plain_players_are_accepted(build):
    with pytest.raises(PlayerError):
        build()
