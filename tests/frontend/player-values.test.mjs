import assert from "node:assert/strict";
import { test } from "node:test";

import { roomModel } from "../../src/karak2/static/assets/js/board/room-model.js";
import { adjustmentFor, playerCards } from "../../src/karak2/static/assets/js/player-model.js";

const values = { lives: 4, max_lives: 5, glory: 2, food: 1, wood: 0, stone: 3 };
const state = (game) => ({
  participation_mode: "hotseat",
  self: { display_name: "Host", is_host: true },
  participants: [],
  seats: [{ player_id: "p1", display_name: "Ada" }, { player_id: "p2", display_name: "Bo" }],
  interaction: { turn_owner: "p2", control_owner: "p2" },
  game,
});

test("each player's card writes out what the server gave", () => {
  const cards = roomModel(state({ player_values: { p1: values, p2: values } })).cards;

  assert.deepEqual(cards.map((c) => [c.name, c.onTurn]), [["Ada", false], ["Bo", true]]);
  assert.deepEqual(cards[0].stats.map((s) => `${s.label} ${s.text}`), ["Lives 4/5", "Glory 2", "Food 1", "Wood 0", "Stone 3"]);
});

test("there is no card without values", () => {
  assert.deepEqual(roomModel(state({})).cards, []);
  assert.deepEqual(playerCards({ p1: values }, [{ id: "p2", name: "Bo" }]), []);
});

test("a change is found only where the server offers it", () => {
  const offered = [{ payload: { value: "food", delta: 1 } }];

  assert.equal(adjustmentFor(offered, "food", 1), offered[0]);
  assert.equal(adjustmentFor(offered, "food", -1), null);
});

test("a card names what its player holds", () => {
  const held = { p2: [{ name: "Sword" }, { name: "Amulet of Glory" }] };
  const cards = roomModel(state({ player_values: { p1: values, p2: values }, player_items: held })).cards;

  assert.deepEqual(cards.map((c) => c.items), [[], ["Sword", "Amulet of Glory"]]);
});
