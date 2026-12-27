"""The server-owned board: model, conventions, projection, isolation and faults."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from runtime_helpers import HOT, MULTI, ready_game, started_game

from karak2.engine import Board, BoardError, BoardSnapshot, CommandSpec, Interaction, PendingDecision, TileDefinition, TileInstance
from karak2.engine.board import DIRECTIONS, canonical_exits, rotate_exits
from karak2.engines.placeholder import PlaceholderEngine
from karak2.engines.synthetic_board import CATALOGUE, starting_board
from karak2.runtime.runtime import InvariantViolation

SHARED = json.loads((Path(__file__).parents[1] / "fixtures" / "board-conventions.json").read_text())
DEFINITIONS = {d.tile_id: d for d in CATALOGUE}


class BoardEditingEngine(PlaceholderEngine):
    """Test only: a command that changes the board, to exercise transitions."""

    def __init__(self) -> None:
        super().__init__()
        self._commands["edit"] = CommandSpec("edit", "Test only.", dict)

    def interaction(self) -> Interaction | None:
        current = super().interaction()
        if current is None:
            return None
        base = current.decision
        decision = PendingDecision(base.kind, base.prompt, base.commands | {"edit"}, base.choices, base.context)
        return Interaction(current.turn_owner, current.control_owner, current.turn_number, current.round_number, decision)

    def apply(self, command, payload):
        if command != "edit":
            return super().apply(command, payload)
        board = self._board.board
        if payload["what"] == "turn":
            board = board.turned((1, 0), 1)
        elif payload["what"] == "swap":
            board = board.removed((1, 0)).placed((1, 0), TileInstance("t20", "HEX_2C"))
        else:  # an illegal transition: a second tile with the same identity
            board = board.placed((3, 0), TileInstance("t1", "HEX_2C"))
        moved = self._board.player_tiles
        self._board = BoardSnapshot(board, self._board.display_positions, moved).require_players(self._player_ids)
        return {}


def view(game, access=None):
    return game.rt.project(access or game.ha)["board"]


def test_the_server_follows_the_conventions_shared_with_the_browser():
    assert [list(d) for d in DIRECTIONS] == SHARED["directions"]
    assert {d.tile_id: list(d.exits) for d in CATALOGUE} == SHARED["catalogue"]
    for case in SHARED["rotations"]:
        assert list(rotate_exits(case["exits"], case["rotation"])) == case["result"]

    board = starting_board(()).board
    laid = sorted(((t.tile_id, t.rotation, p) for p, t in board.tiles.items()), key=str)
    wanted = sorted(((t["tile_id"], t["rotation"], (t["q"], t["r"])) for t in SHARED["starting_board"]["tiles"]), key=str)
    assert laid == wanted
    where = {t.instance_id: f"{p[0]},{p[1]}" for p, t in board.tiles.items()}
    connected = sorted(sorted((where[a], where[b])) for a, b in board.connections())
    assert connected == sorted(sorted(pair) for pair in SHARED["starting_board"]["connected_positions"])


def test_the_catalogue_is_every_pattern_under_rotation_exactly_once():
    every = {canonical_exits(e for e in range(6) if mask >> e & 1) for mask in range(64)}
    assert every == {d.exits for d in CATALOGUE} and len(CATALOGUE) == 14


@pytest.mark.parametrize(
    "build",
    [
        lambda: TileDefinition("X", (1, 1)),
        lambda: TileDefinition("X", (6,)),
        lambda: TileDefinition("X", (1, 3)),  # not the reference orientation
        lambda: TileInstance("a", "HEX_2C", 6),
        lambda: TileInstance("a", "HEX_2C", True),
        lambda: TileInstance("", "HEX_2C"),
        lambda: Board(DEFINITIONS, {(0.5, 0): TileInstance("a", "HEX_2C")}),
        lambda: Board(DEFINITIONS, {(0, 0): TileInstance("a", "NOPE")}),
        lambda: Board(DEFINITIONS, {(0, 0): TileInstance("a", "HEX_2C"), (1, 0): TileInstance("a", "HEX_2C")}),
        lambda: BoardSnapshot(Board(DEFINITIONS, {}), ((0, 0), (0, 0)), {}),
    ],
)
def test_an_invalid_board_cannot_be_built(build):
    with pytest.raises(BoardError):
        build()


def test_the_board_is_sparse_and_unbounded_and_ids_are_never_reused():
    far = Board(DEFINITIONS, {}).placed((1000, -500), TileInstance("a", "HEX_6A")).placed((1001, -500), TileInstance("b", "HEX_6A"))
    assert far.connections() == (("a", "b"),)
    emptied = far.removed((1000, -500))
    assert far.tiles.keys() != emptied.tiles.keys() and emptied.connections() == ()
    with pytest.raises(BoardError):
        emptied.placed((0, 0), TileInstance("a", "HEX_6A"))
    with pytest.raises(BoardError):
        emptied.placed((1001, -500), TileInstance("c", "HEX_6A"))
    with pytest.raises(TypeError):
        emptied.tiles[(0, 0)] = TileInstance("c", "HEX_6A")


def test_every_participant_receives_the_same_board_and_the_lobby_has_none():
    lobby = ready_game(MULTI, guests=("Ben", "Cleo"), seats=3, engine=PlaceholderEngine())
    assert view(lobby) is None

    game = started_game(MULTI, guests=("Ben", "Cleo"), engine=PlaceholderEngine())
    views = [view(game, a) for a in (game.ha, game.guests[0].access, game.guests[1].access)]
    assert views[0] == views[1] == views[2]
    assert sorted(t["instance_id"] for t in views[0]["tiles"]) == sorted(f"t{n}" for n in range(1, 20))
    assert len(views[0]["display_positions"]) == 61 and len(views[0]["connections"]) == 31
    hotseat = view(started_game(HOT, engine=PlaceholderEngine()))
    assert {**hotseat, "player_tiles": None} == {**views[0], "player_tiles": None}  # two seats there, three here


def test_reads_do_not_mutate_and_gameplay_commands_leave_the_board_alone():
    engine = PlaceholderEngine()
    game = started_game(HOT, engine=engine)
    snapshot, revision, first = engine.board(), game.rev, view(game)

    assert view(game) == first and engine.board() is snapshot and game.rev == revision
    game.rt.execute_command(game.ha, game.rev, "test_request", {"player_id": "p2"})
    game.rt.execute_command(game.ha, game.rev, "test_response")
    game.rt.execute_command(game.ha, game.rev, "pass_turn")
    assert view(game) == first


def test_a_change_stays_in_its_own_game_and_its_own_tile():
    one = started_game(HOT, engine=BoardEditingEngine())
    two = started_game(HOT, engine=BoardEditingEngine())
    before = view(two)

    one.rt.execute_command(one.ha, one.rev, "edit", {"what": "turn"})

    changed = {t["instance_id"]: t for t in view(one)["tiles"]}
    original = {t["instance_id"]: t for t in before["tiles"]}
    assert changed["t2"]["rotation"] == (original["t2"]["rotation"] + 1) % 6
    assert changed["t2"]["board_exits"] == sorted((edge + 1) % 6 for edge in original["t2"]["board_exits"])
    assert {k: v for k, v in changed.items() if k != "t2"} == {k: v for k, v in original.items() if k != "t2"}
    assert view(one)["connections"] != before["connections"]
    assert view(two) == before

    one.rt.execute_command(one.ha, one.rev, "edit", {"what": "swap"})
    assert "t20" in {t["instance_id"] for t in view(one)["tiles"]}


def test_an_illegal_transition_faults_only_its_own_game():
    one = started_game(HOT, engine=BoardEditingEngine())
    two = started_game(HOT, engine=BoardEditingEngine())

    with pytest.raises(BoardError):
        one.rt.execute_command(one.ha, one.rev, "edit", {"what": "duplicate"})

    assert one.rt.project(one.ha)["lifecycle"] == "faulted" and view(one) is None
    assert two.rt.project(two.ha)["lifecycle"] == "in_game"


def test_an_engine_publishing_something_else_as_a_board_faults_at_start():
    class Wrong(PlaceholderEngine):
        def board(self):
            return {"tiles": []}

    game = ready_game(HOT, seats=2, engine=Wrong())
    with pytest.raises(InvariantViolation):
        game.rt.start(game.ha, game.rev)
