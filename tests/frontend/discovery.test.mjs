import assert from "node:assert/strict";
import { test } from "node:test";

import { boardModel } from "../../src/karak2/static/assets/js/board/server-model.js";
import { turnModel } from "../../src/karak2/static/assets/js/turn-model.js";

const choice = (command, payload = {}) => ({ command, label: command, payload });

test("a pending tile is shown at its position and is no part of the board", () => {
  const board = { display_positions: [[0, 0]], tiles: [], connections: [] };
  const pending = { instance_id: "t9", q: 40, r: -12, tile_id: "x", artwork_id: "x", rotation: 2, board_exits: [1] };
  const interaction = { decision: { choices: [choice("discover", { q: -30, r: 7 })] } };
  const model = boardModel(board, { pending, interaction });

  assert.equal(model.tiles.size, 0);
  assert.deepEqual([model.pending.at.q, model.pending.at.r, model.pending.rotation], [40, -12, 2]);
  assert.ok(model.positions.some((p) => p.q === 40 && p.r === -12)); // however far away
  assert.deepEqual(model.discoverable.map((p) => [p.q, p.r]), [[-30, 7]]);
  assert.equal(boardModel(board).pending, null);
});

test("discovery and placement choices sit next to the board, not among the other buttons", () => {
  const choices = [choice("discover", { q: 1, r: 0 }), choice("confirm_placement"), choice("test_extra")];
  const state = {
    seats: [],
    permissions: { can_issue_commands: true },
    available_commands: ["discover", "test_extra"],
    interaction: { control_owner: "p1", decision: { kind: "x", choices } },
    game: { draw_pools: { pool_1: 0, pool_2: 0 } },
  };
  const turn = turnModel({ game: { state, appliedRevision: 1, receivedRevision: 1 }, pending: false });

  assert.deepEqual(turn.discoveries.map((c) => [c.command, c.enabled]), [["discover", true]]);
  assert.deepEqual(turn.placement.map((c) => [c.command, c.enabled]), [["confirm_placement", false]]);
  assert.deepEqual(turn.choices.map((c) => c.command), ["test_extra"]);
  assert.equal(turn.discovery, false); // both pools empty, so there is no Discover button
  const some = { ...state, game: { draw_pools: { pool_1: 0, pool_2: 1 } }, interaction: { ...state.interaction, decision: { kind: "x", choices: [] } } };
  const waiting = turnModel({ game: { state: some, appliedRevision: 1, receivedRevision: 1 }, pending: false });
  assert.equal(waiting.discovery, true); // something is left, only no position is offered now
});

test("entities are grouped on the tile they lie on; one without a drawn tile is left out", () => {
  const board = { tiles: [{ instance_id: "a", tile_id: "t", q: 1, r: 0, rotation: 0, board_exits: [] }], display_positions: [] };
  const entities = [
    { entity_id: "1", place_id: "a", name: "Ghost", strength: 2, loot_id: "blessing" },
    { entity_id: "2", place_id: "a", name: "Fire Eater", strength: 1 },
    { entity_id: "3", place_id: "gone", name: "Ghost", strength: 2 },
  ];
  const model = boardModel(board, { entities });

  assert.deepEqual([...model.inhabitants].map(([key, group]) => [key, group.map((e) => e.strength)]), [["1,0", [2, 1]]]);
  assert.equal(model.inhabitants.get("1,0")[0].lootId, "blessing");
  assert.equal(boardModel(board).inhabitants.size, 0);
});
