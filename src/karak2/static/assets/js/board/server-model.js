// Turns the state's ``board`` section into what the Game Room draws. Pure; no DOM.
// Connections are the server's; only the side of the seam to draw on is looked up.

import { DIRECTIONS, hex, hexKey } from "./hex.js";
import { playerTokens, tokenSpots } from "./tokens.js";

export function boardModel(board, { seats = [], interaction = null, pending = null, entities = [] } = {}) {
  const tiles = new Map();
  const byInstance = new Map();
  const entryOf = (tile, at) => ({ at, instanceId: tile.instance_id, tileId: tile.tile_id, geometry: tile.geometry, artworkId: tile.artwork_id, rotation: tile.rotation, exits: tile.board_exits });
  for (const tile of board?.tiles || []) {
    const at = hex(tile.q, tile.r);
    const entry = entryOf(tile, at);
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
  // Who stands where: each player's tile reference, looked up; grouping is derived here.
  const looks = playerTokens(seats);
  const occupants = new Map();
  for (const seat of seats) {
    const tile = byInstance.get(board?.player_tiles?.[seat.player_id]);
    if (!tile) {
      continue;
    }
    const key = hexKey(tile.at);
    occupants.set(key, [
      ...(occupants.get(key) || []),
      {
        playerId: seat.player_id,
        name: seat.display_name || seat.player_id,
        ...looks.get(seat.player_id),
        onTurn: interaction?.turn_owner === seat.player_id,
        deciding: interaction?.control_owner === seat.player_id,
      },
    ]);
  }
  const tokens = [...occupants].flatMap(([key, group]) => {
    const spots = tokenSpots(group.length);
    return group.map((player, i) => ({ ...player, at: tiles.get(key).at, offset: spots[i] }));
  });
  // What lies on a tile, in the server's order.
  const inhabitants = new Map();
  for (const entity of entities) {
    const tile = byInstance.get(entity.place_id);
    if (tile) {
      const key = hexKey(tile.at);
      inhabitants.set(key, [...(inhabitants.get(key) || []), { entityId: entity.entity_id, name: entity.name, strength: entity.strength ?? null, itemType: entity.item_type ?? null, lootId: entity.loot_id }]);
    }
  }
  // Drawn but not yet placed: shown at its position, and no part of the board.
  const waiting = pending ? entryOf(pending, hex(pending.q, pending.r)) : null;
  if (waiting) {
    positions.set(hexKey(waiting.at), waiting.at);
  }
  // Where the server offers a discovery; shown to everyone.
  const discoverable = (interaction?.decision?.choices || [])
    .filter((c) => c.command === "discover")
    .map((c) => hex(c.payload.q, c.payload.r));
  // Where the server offers a step; shown to everyone.
  const eligible = (interaction?.decision?.choices || [])
    .filter((c) => c.command === "move")
    .map((c) => byInstance.get(c.payload.instance_id)?.at)
    .filter(Boolean);
  return { positions: [...positions.values()], tiles, connections, occupants, tokens, eligible, pending: waiting, discoverable, inhabitants };
}
