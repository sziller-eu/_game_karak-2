// Tile definitions, placements and ordinary connections, as recorded in
// docs/20-architecture/board-and-tiles.adoc (B-02 to B-05). Pure; no DOM, no drawing.
// Used by the board preview only: no live game state depends on it.

import { hex, hexKey, neighbors } from "./hex.js";

/** Edges are numbered like DIRECTIONS in hex.js: 0 is east, counting counterclockwise. */
export const EDGES = Object.freeze([0, 1, 2, 3, 4, 5]);

const isEdge = (value) => Number.isInteger(value) && value >= 0 && value <= 5;
const mod6 = (value) => ((value % 6) + 6) % 6;

export const opposite = (edge) => mod6(edge + 3);

/** A reusable, immutable description. Exits are unique edges; an empty list is valid. */
export function defineTile(tileId, exits) {
  if (typeof tileId !== "string" || !tileId) {
    throw new TypeError("a tile needs an id");
  }
  if (!Array.isArray(exits) || !exits.every(isEdge) || new Set(exits).size !== exits.length) {
    throw new RangeError("exits must be unique integers from 0 to 5");
  }
  return Object.freeze({ tile_id: tileId, exits: Object.freeze([...exits].sort((a, b) => a - b)) });
}

/** The 14 patterns that remain when the 64 exit sets are grouped by rotation. Synthetic IDs. */
export const CATALOGUE = Object.freeze(
  [
    ["HEX_0A", [], "Enclosed"],
    ["HEX_1A", [0], "Dead end"],
    ["HEX_2A", [0, 1], "Adjacent pair"],
    ["HEX_2B", [0, 2], "One side between"],
    ["HEX_2C", [0, 3], "Straight passage"],
    ["HEX_3A", [0, 1, 2], "Three adjoining"],
    ["HEX_3B", [0, 1, 3], "Asymmetric A"],
    ["HEX_3C", [0, 1, 4], "Asymmetric B"],
    ["HEX_3D", [0, 2, 4], "Alternating"],
    ["HEX_4A", [0, 1, 2, 3], "Four adjoining"],
    ["HEX_4B", [0, 1, 2, 4], "Two walls separated by one edge"],
    ["HEX_4C", [0, 1, 3, 4], "Opposite walls"],
    ["HEX_5A", [0, 1, 2, 3, 4], "One wall"],
    ["HEX_6A", [0, 1, 2, 3, 4, 5], "Fully open"],
  ].map(([id, exits, pattern]) => Object.freeze({ ...defineTile(id, exits), pattern })),
);

const byId = new Map(CATALOGUE.map((d) => [d.tile_id, d]));

export function definition(tileId) {
  const found = byId.get(tileId);
  if (!found) {
    throw new RangeError(`unknown tile: ${tileId}`);
  }
  return found;
}

/** Turn by ``steps`` counterclockwise (negative: clockwise). The result wraps to 0..5. */
export function turn(rotation, steps) {
  return mod6(rotation + steps);
}

export function rotateExits(exits, rotation) {
  return exits.map((edge) => mod6(edge + rotation)).sort((a, b) => a - b);
}

/** The reference tuple of a pattern (B-04): the smallest sorted tuple under rotation. */
export function canonicalExits(exits) {
  const compare = (a, b) => {
    const at = a.findIndex((value, i) => value !== b[i]);
    return at < 0 ? 0 : a[at] - b[at];
  };
  return EDGES.map((rotation) => rotateExits(exits, rotation)).sort(compare)[0];
}

/** One occurrence of a known definition, with its own stored rotation. */
export function createPlacement(tileId, rotation = 0) {
  definition(tileId);
  if (!isEdge(rotation)) {
    throw new RangeError("a stored rotation is an integer from 0 to 5");
  }
  return Object.freeze({ tile_id: tileId, rotation });
}

/** The exits of a placed tile, in board directions. */
export function placedExits({ tile_id: tileId, rotation }) {
  return rotateExits(definition(tileId).exits, rotation);
}

export function blockedSides(placement) {
  const open = new Set(placedExits(placement));
  return EDGES.filter((edge) => !open.has(edge));
}

// -- the placements on a board: a Map from "q,r" to a placement; a missing key is empty space.
// Every change returns a new Map and leaves the old one as it was.

function position(board, at) {
  const tile = hex(at.q, at.r); // refuses anything but integers
  if (!board.has(tile)) {
    throw new RangeError(`not on the board: ${hexKey(tile)}`);
  }
  return hexKey(tile);
}

function changed(placements, key, value) {
  const next = new Map(placements);
  if (value === null) {
    next.delete(key);
  } else {
    next.set(key, value);
  }
  return next;
}

/** Never overwrites: use ``replace`` for an occupied position. */
export function place(board, placements, at, tileId, rotation = 0) {
  const key = position(board, at);
  if (placements.has(key)) {
    throw new RangeError(`position is occupied: ${key}`);
  }
  return changed(placements, key, createPlacement(tileId, rotation));
}

function occupied(board, placements, at) {
  const key = position(board, at);
  if (!placements.has(key)) {
    throw new RangeError(`position is empty: ${key}`);
  }
  return key;
}

export function replace(board, placements, at, tileId, rotation = 0) {
  return changed(placements, occupied(board, placements, at), createPlacement(tileId, rotation));
}

export function rotate(board, placements, at, steps) {
  const key = occupied(board, placements, at);
  const current = placements.get(key);
  return changed(placements, key, createPlacement(current.tile_id, turn(current.rotation, steps)));
}

export function remove(board, placements, at) {
  return changed(placements, occupied(board, placements, at), null);
}

// -- connectivity, derived on demand ------------------------------------------------------

/**
 * What lies across each of the six edges of ``at``. ``link`` is:
 * "connected"  both tiles exist and both face an exit (B-05);
 * "blocked"    both tiles exist and at least one side is a wall;
 * "opening"    this tile has an exit into an empty position or off the board;
 * "none"       nothing to compare: this position is empty, or this side is a wall beside none.
 */
export function surroundings(board, placements, at) {
  const own = placements.get(hexKey(at));
  const exits = own ? placedExits(own) : [];
  return neighbors(at).map((tile, edge) => {
    const onBoard = board.has(tile);
    const other = onBoard ? placements.get(hexKey(tile)) : undefined;
    let link = "none";
    if (own && other) {
      link = exits.includes(edge) && placedExits(other).includes(opposite(edge)) ? "connected" : "blocked";
    } else if (own && exits.includes(edge)) {
      link = "opening";
    }
    return { edge, tile, onBoard, occupied: Boolean(other), link };
  });
}

/** The documented two-tile exercise, at its starting point. */
export function exampleBoard(board) {
  return place(board, place(board, new Map(), { q: 0, r: 0 }, "HEX_2C"), { q: 1, r: 0 }, "HEX_2B");
}
