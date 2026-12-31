// How a placed tile and a connection are drawn. Presentation only: the exits and the
// connections are given by the caller, which for the game is the server.

import { artworkPlacement } from "../board/artwork.js";
import { DIRECTIONS } from "../board/hex.js";
import { s } from "./dom.js";

export const TILE_SHAPE_SCALE = 0.86;

/** Points on the outline and towards the edges, derived from the layout, not from corner numbers. */
export function tileGeometry(layout) {
  const origin = layout.center({ q: 0, r: 0 });
  const angles = DIRECTIONS.map((d) => {
    const c = layout.center(d);
    return Math.atan2(c.y - origin.y, c.x - origin.x);
  });
  const at = (angle, radius) => ({ x: radius * Math.cos(angle), y: radius * Math.sin(angle) });
  const inner = (layout.size * Math.sqrt(3)) / 2; // centre to the middle of an edge
  const outline = (scale) => layout.corners(scale).map((p) => `${n(p.x)},${n(p.y)}`).join(" ");
  return {
    size: layout.size,
    outline,
    corners: outline(TILE_SHAPE_SCALE),
    side: (edge, scale) => [at(angles[edge] - Math.PI / 6, layout.size * scale), at(angles[edge] + Math.PI / 6, layout.size * scale)],
    toward: (edge, fraction) => at(angles[edge], inner * fraction),
  };
}

export const n = (value) => value.toFixed(2);

export const line = (a, b, cls) => s("line", { class: cls, x1: n(a.x), y1: n(a.y), x2: n(b.x), y2: n(b.y) });

/**
 * What may be drawn over a tile's surface: walls where exits are missing, dots on the exits,
 * and a dot towards the tile's own edge 0 so that every turn shows.
 */
export function drawDecorations(shape, { exits, rotation }, { scale = TILE_SHAPE_SCALE, walls = false, exitDots = false, marker = false, markerAt = 0.62, markerRadius = 4 } = {}) {
  const parts = [];
  for (const edge of DIRECTIONS.keys()) {
    if (walls && !exits.includes(edge)) {
      parts.push(line(...shape.side(edge, scale), "wall"));
    }
    if (exitDots && exits.includes(edge)) {
      const p = shape.toward(edge, 0.78);
      parts.push(s("circle", { class: "exit", "data-exit": edge, cx: n(p.x), cy: n(p.y), r: 3 }));
    }
  }
  if (marker) {
    const p = shape.toward(rotation, markerAt);
    parts.push(s("circle", { class: "marker", "data-marker": rotation, cx: n(p.x), cy: n(p.y), r: markerRadius }));
  }
  return parts;
}

/** The scanned picture of a tile, centred on its position and turned as the tile is. */
export function drawPicture(shape, rotation, { href, artworkId, onBroken }) {
  const at = artworkPlacement(shape.size, rotation);
  return s("image", { class: "artwork", href, x: n(at.x), y: n(at.y), width: n(at.width), height: n(at.height), transform: at.transform, "data-artwork": artworkId, onerror: onBroken });
}

/** A short bar across the seam from a tile centre towards ``edge``; the edge-0 dot stays visible. */
export function connectionBar(shape, from, edge, [start, end] = [0.86, 1.14]) {
  const offset = (fraction) => {
    const p = shape.toward(edge, fraction);
    return { x: from.x + p.x, y: from.y + p.y };
  };
  return line(offset(start), offset(end), "link");
}
