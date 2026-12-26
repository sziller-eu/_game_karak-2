import assert from "node:assert/strict";
import { test } from "node:test";

import { boardModel } from "../../src/karak2/static/assets/js/board/server-model.js";

const tile = (id, q, r, exits) => ({ instance_id: id, q, r, tile_id: "HEX_2C", rotation: 0, board_exits: exits });

test("the model draws what the server says and works out no connection itself", () => {
  const board = {
    display_positions: [[0, 0], [1, 0]],
    tiles: [tile("a", 0, 0, [0, 3]), tile("b", 1, 0, [0, 3]), tile("far", 9, -2, [])],
    connections: [],
  };
  const model = boardModel(board);
  assert.equal(model.connections.length, 0); // facing exits, but the server listed none
  assert.deepEqual(model.positions.map((p) => `${p.q},${p.r}`), ["0,0", "1,0", "9,-2"]); // beyond the display area too
  assert.deepEqual(model.tiles.get("1,0").exits, [0, 3]);
  assert.equal(boardModel({ ...board, connections: [["a", "b"]] }).connections[0].edge, 0);
  assert.equal(boardModel({ ...board, connections: [["b", "a"]] }).connections[0].edge, 3);
});

test("no board gives nothing to draw", () => {
  assert.deepEqual(boardModel(null).positions, []);
});
