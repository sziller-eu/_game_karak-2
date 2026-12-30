import assert from "node:assert/strict";
import test from "node:test";

import { artworkPlacement, artworkState, artworksFor, chooseArtwork, EMPTY_CATALOGUE, parseManifest } from "../../src/karak2/static/assets/js/board/artwork.js";
import { hex } from "../../src/karak2/static/assets/js/board/hex.js";
import { createLayout } from "../../src/karak2/static/assets/js/board/layout.js";
import { CATALOGUE, createPlacement, EDGES, exampleBoard, placedExits, rotate, surroundings, turn } from "../../src/karak2/static/assets/js/board/tiles.js";

const IDS = CATALOGUE.map((d) => d.tile_id);
const manifest = (...artworks) => ({ version: 1, artworks });
const art = (artwork_id, tile_id = "HEX_2C") => ({ artwork_id, tile_id });

test("usable entries are kept; unknown definitions, bad and repeated ids are counted out", () => {
  const found = parseManifest(manifest(art("a"), art("b"), art("a"), art("Bad Id"), art("c", "HEX_9Z"), null), IDS);

  assert.deepEqual(artworksFor(found, "HEX_2C").map((a) => a.artwork_id), ["a", "b"]);
  assert.equal(found.ignored, 4);
  for (const nothing of [null, {}, { version: 2, artworks: [] }, "text"]) {
    assert.equal(parseManifest(nothing, IDS), EMPTY_CATALOGUE);
  }
});

test("every fallback has its own reason", () => {
  const found = parseManifest(manifest(art("a")), IDS);
  const loaded = new Set(["a"]);

  assert.equal(artworkState(EMPTY_CATALOGUE, "a", "HEX_2C"), "no-catalogue");
  assert.equal(artworkState(found, "", "HEX_2C"), "none-chosen");
  assert.equal(artworkState(found, "zz", "HEX_2C"), "unknown");
  assert.equal(artworkState(found, "a", "HEX_6A"), "mismatch");
  assert.equal(artworkState(found, "a", "HEX_2C"), "loading");
  assert.equal(artworkState(found, "a", "HEX_2C", { loaded, failed: new Set(["a"]) }), "failed");
  assert.equal(artworkState(found, "a", "HEX_2C", { loaded }), "ready");
});

test("a picture turns with its exits in all six orientations", () => {
  const layout = createLayout();
  for (const definition of CATALOGUE) {
    for (const rotation of EDGES) {
      const degrees = Number(artworkPlacement(layout.size, rotation).transform.slice(7, -1)) || 0;
      for (const edge of definition.exits) {
        // Where the drawn point of the reference edge ends up, against where the model says the exit is.
        const at = ((-60 * edge + degrees) * Math.PI) / 180;
        const board = (edge + rotation) % 6;
        assert.ok(placedExits(createPlacement(definition.tile_id, rotation)).includes(board));
        const expected = layout.center(hex(...[[1, 0], [1, -1], [0, -1], [-1, 0], [-1, 1], [0, 1]][board]));
        const length = Math.hypot(expected.x, expected.y);
        assert.ok(Math.abs(Math.cos(at) - expected.x / length) < 1e-9 && Math.abs(Math.sin(at) - expected.y / length) < 1e-9);
      }
    }
  }
  assert.equal([0, 1, 2, 3, 4, 5].reduce((r) => turn(r, 1), 0), 0);
});

test("neighbouring pictures meet: their canvases are exactly one tile wide", () => {
  for (const size of [1, 40, 160]) {
    const layout = createLayout({ size });
    const { x, y, width, height } = artworkPlacement(size, 0);
    const origin = layout.center(hex(0, 0));
    for (const [q, r] of [[1, 0], [1, -1], [0, -1], [-1, 0], [-1, 1], [0, 1]]) {
      const c = layout.center(hex(q, r));
      assert.ok(Math.abs(Math.hypot(c.x - origin.x, c.y - origin.y) - width) < 1e-9);
    }
    // The canvas is the tile's own bounding box: the outline touches all four sides.
    const corners = layout.corners(1);
    assert.ok(Math.abs(Math.min(...corners.map((p) => p.x)) - x) < 1e-9);
    assert.ok(Math.abs(Math.min(...corners.map((p) => p.y)) - y) < 1e-9);
    assert.ok(Math.abs(height - 2 * size) < 1e-9);
  }
});

test("a choice of picture changes no placement, exit or connection", () => {
  const board = { has: () => true };
  const placements = exampleBoard(board);
  const before = JSON.stringify([...placements]);
  const chosen = chooseArtwork(chooseArtwork(new Map(), "0,0", "a"), "1,0", "b");

  assert.equal(JSON.stringify([...placements]), before);
  assert.deepEqual([...chooseArtwork(chosen, "0,0", "b").values()], ["b", "b"]);
  assert.deepEqual([...chooseArtwork(chosen, "0,0", "")], [["1,0", "b"]]);
  assert.equal(chosen.size, 2);

  const turned = rotate(board, placements, { q: 1, r: 0 }, 1);
  assert.equal(turned.get("0,0"), placements.get("0,0"));
  assert.equal(surroundings(board, turned, hex(0, 0))[0].link, "connected");
});
