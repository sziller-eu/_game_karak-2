// Hexagonal topology in axial coordinates (q, r). A tile's identity and its neighbors come
// from these integers alone: nothing here knows about pixels, orientation or drawing.

/** The six neighbor offsets, in rotational order. */
export const DIRECTIONS = Object.freeze(
  [[1, 0], [1, -1], [0, -1], [-1, 0], [-1, 1], [0, 1]].map(([q, r]) => Object.freeze({ q, r })),
);

export const ORIGIN = Object.freeze({ q: 0, r: 0 });

export function hex(q, r) {
  if (!Number.isInteger(q) || !Number.isInteger(r)) {
    throw new TypeError("axial coordinates must be integers");
  }
  // "+ 0" turns -0 into 0, so equal tiles compare equal.
  return Object.freeze({ q: q + 0, r: r + 0 });
}

export function hexKey({ q, r }) {
  return `${q},${r}`;
}

export function neighbors({ q, r }) {
  return DIRECTIONS.map((d) => hex(q + d.q, r + d.r));
}

export function distance(a, b) {
  const dq = a.q - b.q;
  const dr = a.r - b.r;
  return (Math.abs(dq) + Math.abs(dr) + Math.abs(dq + dr)) / 2;
}

/** All tiles within ``radius`` steps of ``center``: 1 + 3 * radius * (radius + 1) of them. */
export function disk(radius, center = ORIGIN) {
  if (!Number.isInteger(radius) || radius < 0) {
    throw new RangeError("radius must be a non-negative integer");
  }
  const tiles = [];
  for (let dq = -radius; dq <= radius; dq += 1) {
    for (let dr = Math.max(-radius, -dq - radius); dr <= Math.min(radius, -dq + radius); dr += 1) {
      tiles.push(hex(center.q + dq, center.r + dr));
    }
  }
  return tiles;
}

/** A board is just the set of tiles that exist; it may have any shape. */
export function createBoard(tiles) {
  const byKey = new Map(tiles.map((t) => [hexKey(t), hex(t.q, t.r)]));
  return Object.freeze({
    tiles: Object.freeze([...byKey.values()]),
    get: (key) => byKey.get(key) || null,
    has: (tile) => byKey.has(hexKey(tile)),
    /** The neighbors of ``tile`` that exist on this board (fewer than six at an edge). */
    neighborsOf: (tile) => neighbors(tile).filter((n) => byKey.has(hexKey(n))),
  });
}
