import assert from "node:assert/strict";
import { test } from "node:test";

import { roomModel } from "../../src/karak2/static/assets/js/board/room-model.js";
import { boardModel } from "../../src/karak2/static/assets/js/board/server-model.js";
import { TOKEN_RADIUS, playerTokens, tokenSpots } from "../../src/karak2/static/assets/js/board/tokens.js";

const seats = (count) => Array.from({ length: count }, (_, i) => ({ player_id: `p${i + 1}`, display_name: `P${i + 1}`, owner_participant_id: "x" }));
const tile = (id, q) => ({ instance_id: id, q, r: 0, tile_id: "HEX_6A", rotation: 0, board_exits: [] });

test("one to eight tokens on a tile never overlap and stay near its middle", () => {
  for (let count = 1; count <= 8; count += 1) {
    const spots = tokenSpots(count);
    assert.equal(spots.length, count);
    assert.ok(spots.every((p) => Math.hypot(p.x, p.y) + TOKEN_RADIUS <= 22));
    for (const [i, a] of spots.entries()) {
      for (const b of spots.slice(i + 1)) assert.ok(Math.hypot(a.x - b.x, a.y - b.y) >= 2 * TOKEN_RADIUS, `${count}`);
    }
  }
});

test("players are told apart by seat number, colour only helping", () => {
  const tokens = playerTokens([{ player_id: "p1" }, { player_id: "p3" }, { player_id: "p12" }]);
  assert.deepEqual([...tokens.values()].map((t) => t.number), ["1", "3", "12"]);
  assert.equal(new Set([...playerTokens(seats(8)).values()].map((t) => t.tone)).size, 8);
});

test("positions and occupancy come from the tile references", () => {
  const board = { display_positions: [], tiles: [tile("a", 0), tile("b", 1)], connections: [], player_tiles: { p1: "a", p2: "b", p3: "a" } };
  const model = boardModel(board, { seats: seats(3), interaction: { turn_owner: "p1", control_owner: "p2" } });
  assert.deepEqual(model.occupants.get("0,0").map((p) => p.playerId), ["p1", "p3"]);
  assert.deepEqual(model.tokens.map((t) => [t.playerId, t.at.q, t.onTurn, t.deciding]), [["p1", 0, true, false], ["p3", 0, false, false], ["p2", 1, false, true]]);
});

test("the player list shows the same number as the token", () => {
  const state = {
    seats: seats(2), participants: [], self: { display_name: "x", is_host: true }, room: null, participation_mode: "hotseat",
    interaction: { turn_owner: "p1", control_owner: "p1" }, board: { player_tiles: { p1: "a", p2: "a" } },
  };
  assert.deepEqual(roomModel(state).players.map((p) => p.token.number), ["1", "2"]);
});
