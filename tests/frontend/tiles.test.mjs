import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { DIRECTIONS, createBoard, disk, hex } from "../../src/karak2/static/assets/js/board/hex.js";
import * as tiles from "../../src/karak2/static/assets/js/board/tiles.js";

const { CATALOGUE, EDGES, canonicalExits, rotateExits, turn } = tiles;
const board = createBoard(disk(4));
const A = hex(0, 0);
const B = hex(1, 0);
const links = (placements, at) => tiles.surroundings(board, placements, at);

test("P1: the 64 exit sets reduce by rotation to exactly the 14 catalogue rows", () => {
  const all = Array.from({ length: 64 }, (_, mask) => EDGES.filter((edge) => mask & (1 << edge)));
  const reduced = new Set(all.map((exits) => canonicalExits(exits).join()));
  assert.equal(reduced.size, 14);
  assert.deepEqual([...reduced].sort(), CATALOGUE.map((d) => d.exits.join()).sort());
  assert.ok(CATALOGUE.every((d) => canonicalExits(d.exits).join() === d.exits.join()));
  assert.notEqual(canonicalExits([0, 1, 3]).join(), canonicalExits([0, 1, 4]).join());
});

test("P2: every definition has six placements with a constant exit count and a turning marker", () => {
  let count = 0;
  for (const d of CATALOGUE) {
    const markers = new Set();
    for (const rotation of EDGES) {
      const placement = tiles.createPlacement(d.tile_id, rotation);
      assert.equal(tiles.placedExits(placement).length, d.exits.length);
      assert.equal(tiles.placedExits(placement).length + tiles.blockedSides(placement).length, 6);
      assert.equal(placement.rotation, rotation); // never canonicalised away
      markers.add(turn(0, placement.rotation));
      count += 1;
    }
    assert.equal(markers.size, 6);
  }
  assert.equal(count, 84);
});

test("P3: turning wraps, and six steps or one each way restore the start", () => {
  assert.equal(turn(0, -1), 5);
  assert.equal(turn(5, 1), 0);
  for (const d of CATALOGUE) {
    let rotation = 0;
    for (let i = 0; i < 6; i += 1) rotation = turn(rotation, 1);
    assert.equal(rotation, 0);
    assert.equal(turn(turn(0, 1), -1), 0);
    assert.deepEqual(rotateExits(d.exits, 6), [...d.exits]);
  }
});

test("P4: the two-tile exercise, seen from both ends", () => {
  const both = (placements) => [links(placements, A)[0].link, links(placements, B)[3].link];
  let placements = tiles.place(board, new Map(), A, "HEX_2C");
  assert.deepEqual([links(placements, A)[0].link, links(placements, A)[0].occupied], ["opening", false]);
  assert.ok(links(placements, B).every((side) => side.link === "none")); // empty is not enclosed

  placements = tiles.place(board, placements, B, "HEX_2B");
  assert.deepEqual(both(placements), ["blocked", "blocked"]);
  placements = tiles.rotate(board, placements, B, 1);
  assert.deepEqual(tiles.placedExits(placements.get("1,0")), [1, 3]);
  assert.deepEqual(both(placements), ["connected", "connected"]);
  placements = tiles.rotate(board, placements, A, 1);
  assert.deepEqual(tiles.placedExits(placements.get("0,0")), [1, 4]);
  assert.deepEqual(both(placements), ["blocked", "blocked"]);
  placements = tiles.remove(board, placements, B);
  assert.equal(links(placements, A)[0].occupied, false);
  assert.ok(links(placements, A).every((side) => side.link !== "connected"));

  const enclosed = tiles.place(board, placements, B, "HEX_0A");
  assert.ok(enclosed.has("1,0"));
});

test("P4: the example button starts the exercise", () => {
  const placements = tiles.exampleBoard(board);
  assert.deepEqual([...placements.keys()], ["0,0", "1,0"]);
  assert.equal(links(placements, A)[0].link, "blocked");
});

test("P5: changing one of two copies leaves the other and the definition alone", () => {
  let placements = tiles.place(board, new Map(), A, "HEX_3B");
  placements = tiles.place(board, placements, B, "HEX_3B");
  const other = placements.get("1,0");
  const before = placements;

  placements = tiles.rotate(board, placements, A, 2);
  placements = tiles.replace(board, placements, A, "HEX_6A");
  placements = tiles.remove(board, placements, A);

  assert.equal(placements.get("1,0"), other);
  assert.deepEqual([...tiles.definition("HEX_3B").exits], [0, 1, 3]);
  assert.ok(links(placements, B).every((side) => side.link !== "connected"));
  assert.equal(before.get("0,0").rotation, 0); // earlier snapshots are not mutated
});

test("P6: invalid records are refused and change nothing", () => {
  const placements = tiles.place(board, new Map(), A, "HEX_2C");
  const snapshot = JSON.stringify([...placements]);
  const refused = [
    () => tiles.defineTile("X", [1, 1]),
    () => tiles.defineTile("X", [6]),
    () => tiles.defineTile("X", [-1]),
    () => tiles.place(board, placements, { q: 0.5, r: 0 }, "HEX_2C"),
    () => tiles.place(board, placements, { q: 9, r: 0 }, "HEX_2C"),
    () => tiles.place(board, placements, B, "HEX_9Z"),
    () => tiles.place(board, placements, B, "HEX_2C", 6),
    () => tiles.replace(board, placements, A, "HEX_2C", -1),
    () => tiles.place(board, placements, A, "HEX_6A"), // never a silent overwrite
    () => tiles.rotate(board, placements, B, 1),
    () => tiles.remove(board, placements, B),
  ];
  for (const attempt of refused) assert.throws(attempt);
  assert.equal(JSON.stringify([...placements]), snapshot);
});

test("the browser follows the conventions shared with the server", () => {
  const shared = JSON.parse(readFileSync(new URL("../fixtures/board-conventions.json", import.meta.url), "utf8"));
  assert.deepEqual(DIRECTIONS.map((d) => [d.q, d.r]), shared.directions);
  assert.deepEqual(Object.fromEntries(CATALOGUE.map((d) => [d.tile_id, [...d.exits]])), shared.catalogue);
  for (const c of shared.rotations) assert.deepEqual(rotateExits(c.exits, c.rotation), c.result);
  let placements = new Map();
  for (const t of shared.starting_board.tiles) placements = tiles.place(board, placements, t, t.tile_id, t.rotation);
  const connected = [];
  for (const key of placements.keys()) {
    for (const side of links(placements, board.get(key))) {
      if (side.link === "connected" && side.edge < 3) connected.push([key, `${side.tile.q},${side.tile.r}`].sort());
    }
  }
  assert.deepEqual(connected.sort(), shared.starting_board.connected_positions.map((pair) => [...pair].sort()).sort());
});
