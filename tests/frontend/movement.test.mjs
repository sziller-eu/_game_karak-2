import assert from "node:assert/strict";
import { test } from "node:test";

import { boardModel } from "../../src/karak2/static/assets/js/board/server-model.js";
import { turnModel } from "../../src/karak2/static/assets/js/turn-model.js";

const move = (id) => ({ command: "move", label: "Move", payload: { instance_id: id } });
const interaction = (choices) => ({
  turn_owner: "p1", control_owner: "p1", turn_number: 1, round_number: 1,
  decision: { kind: "turn", prompt: "", context: "", choices },
});
const snapshot = (mine) => ({
  pending: false,
  game: {
    appliedRevision: 3,
    receivedRevision: 3,
    state: {
      seats: [{ player_id: "p1", display_name: "Ada" }],
      permissions: { can_issue_commands: mine },
      available_commands: mine ? ["move", "pass_turn"] : [],
      interaction: interaction([move("t2"), { command: "test_mark", label: "Mark", payload: {} }]),
    },
  },
});

test("moves are kept apart from the other choices and enabled only for the controller", () => {
  const own = turnModel(snapshot(true));
  assert.deepEqual(own.moves.map((c) => [c.payload.instance_id, c.enabled]), [["t2", true]]);
  assert.deepEqual(own.choices.map((c) => c.command), ["test_mark"]);
  assert.deepEqual(turnModel(snapshot(false)).moves.map((c) => c.enabled), [false]);
});

test("eligible positions are the ones the server offers", () => {
  const tile = (id, q) => ({ instance_id: id, q, r: 0, tile_id: "HEX_6A", rotation: 0, board_exits: [] });
  const board = { display_positions: [], tiles: [tile("t1", 0), tile("t2", 1), tile("t7", 2)], connections: [], player_tiles: {} };
  assert.deepEqual(boardModel(board, { interaction: interaction([move("t2")]) }).eligible.map((h) => h.q), [1]);
  assert.deepEqual(boardModel(board, { interaction: interaction([]) }).eligible, []);
});
