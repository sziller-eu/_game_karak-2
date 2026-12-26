// Turns the state's ``board`` section into what the Game Room draws. Pure; no DOM.
// Connections are the server's; only the side of the seam to draw on is looked up.

import { DIRECTIONS, hex, hexKey } from "./hex.js";

export function boardModel(board) {
  const tiles = new Map();
  const byInstance = new Map();
  for (const tile of board?.tiles || []) {
    const at = hex(tile.q, tile.r);
    const entry = { at, instanceId: tile.instance_id, tileId: tile.tile_id, rotation: tile.rotation, exits: tile.board_exits };
    tiles.set(hexKey(at), entry);
    byInstance.set(tile.instance_id, entry);
  }
  // Drawn positions are the server's display area plus anything occupied outside it.
  const positions = new Map((board?.display_positions || []).map(([q, r]) => [hexKey({ q, r }), hex(q, r)]));
  for (const [key, tile] of tiles) {
    positions.set(key, tile.at);
  }
  const connections = (board?.connections || []).map(([first, second]) => {
    const from = byInstance.get(first).at;
    const to = byInstance.get(second).at;
    return { from, to, edge: DIRECTIONS.findIndex((d) => from.q + d.q === to.q && from.r + d.r === to.r) };
  });
  return { positions: [...positions.values()], tiles, connections };
}
