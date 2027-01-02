// What the Game Room sidebar shows, built either from a server state projection or from
// fixed sample data for the preview page. Pure functions; no DOM.

import { playerCards } from "../player-model.js";
import { skillGroups } from "../skill-model.js";
import { playerTokens } from "./tokens.js";

export const SAMPLE_ROOM = Object.freeze({
  sample: true,
  info: Object.freeze([
    Object.freeze(["Mode", "Sample data (not a game)"]),
    Object.freeze(["Turn", "3"]),
    Object.freeze(["Active player", "Sample player A"]),
  ]),
  players: Object.freeze([
    Object.freeze({ name: "Sample player A", detail: "seat p1", active: true }),
    Object.freeze({ name: "Sample player B", detail: "seat p2", active: false }),
    Object.freeze({ name: "Sample player C", detail: "seat p3", active: false }),
  ]),
});

export function roomModel(state) {
  const looks = playerTokens(state.seats);
  const owners = new Map(state.participants.map((p) => [p.participant_id, p.display_name]));
  const interaction = state.interaction || {};
  const players = state.seats.map((seat) => ({
    id: seat.player_id,
    name: seat.display_name || owners.get(seat.owner_participant_id) || seat.player_id,
    detail: `seat ${seat.player_id} · ${owners.get(seat.owner_participant_id) || "unowned"}`,
    onTurn: seat.player_id === interaction.turn_owner,
    token: state.board?.player_tiles?.[seat.player_id] ? looks.get(seat.player_id) : null,
    testMarkers: state.game?.test_markers?.[seat.player_id] || 0,
    active: seat.player_id === interaction.control_owner,
  }));
  const nameWhere = (flag) => players.find((p) => p[flag])?.name || "–";
  // Only the sizes of the two draw pools are ever published.
  const pools = state.game?.draw_pools;
  return {
    sample: false,
    boardNote: pools
      ? "Starting board from the tile registry. Movement and turns are a prototype."
      : "Synthetic test board from the server. It is not game content.",
    info: [
      ["Mode", state.participation_mode],
      ["Room", state.room ? state.room.name : "–"],
      ["You", `${state.self.display_name}${state.self.is_host ? " (host)" : ""}`],
      ["Turn of", nameWhere("onTurn")],
      ["Control", nameWhere("active")],
      ...(pools ? [["Draw pool 1", pools.pool_1], ["Draw pool 2", pools.pool_2]] : []),
    ],
    players,
    cards: playerCards(state.game?.player_values, players, state.game?.player_items),
    skills: skillGroups(state.game?.skills, players),
  };
}
