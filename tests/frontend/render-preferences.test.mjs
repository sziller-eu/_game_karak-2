import assert from "node:assert/strict";
import { test } from "node:test";

import { createRenderPreferences, GAME_DEFAULTS, OPTIONS, PREVIEW_DEFAULTS } from "../../src/karak2/static/assets/js/board/render-preferences.js";

const on = (choices) => OPTIONS.filter((name) => choices[name]);
const game = () => createRenderPreferences({ defaults: GAME_DEFAULTS, followAvailability: true });

test("the game starts as geometry and turns to pictures when there are some", () => {
  const preferences = game();
  assert.deepEqual([preferences.artwork(), preferences.available()], [false, false]);
  assert.deepEqual(on(preferences.current()), ["outlines", "walls", "connections"]);
  preferences.setAvailable(true);
  assert.equal(preferences.artwork(), true);
  assert.deepEqual(on(preferences.current()), []);
});

test("a choice of geometry is kept when pictures arrive or are offered again", () => {
  const preferences = game();
  preferences.setAvailable(true);
  preferences.setArtwork(false);
  preferences.setAvailable(true);
  assert.equal(preferences.artwork(), false);
});

test("each rendering remembers its own choices", () => {
  const preferences = game();
  preferences.setAvailable(true);
  preferences.set("ids", true);
  preferences.set("walls", true);
  preferences.setArtwork(false);
  assert.deepEqual(on(preferences.current()), ["outlines", "walls", "connections"]);
  preferences.set("walls", false);
  preferences.set("exits", true);
  preferences.setArtwork(true);
  assert.deepEqual(on(preferences.current()), ["walls", "ids"]);
  preferences.setArtwork(false);
  assert.deepEqual(on(preferences.current()), ["outlines", "exits", "connections"]);
  preferences.set("nothing", true);
  assert.equal("nothing" in preferences.current(), false);
});

test("the preview keeps its defaults, and two sets of preferences share nothing", () => {
  const preview = createRenderPreferences({ defaults: PREVIEW_DEFAULTS });
  assert.deepEqual([preview.artwork(), preview.available()], [false, true]);
  assert.deepEqual(on(preview.current()), ["outlines", "walls", "connections"]);
  preview.setArtwork(true);
  assert.deepEqual(on(preview.current()), ["walls", "connections"]);
  const [one, two] = [game(), game()];
  one.set("exits", true);
  assert.equal(two.current().exits, false);
  assert.equal(GAME_DEFAULTS.geometry.exits, false);
});
