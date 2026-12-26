// Where an axial tile is drawn. Orientation lives here, separate from topology (hex.js) and
// from styling (CSS). "World" units are independent of the camera. Screen y points down.

const ROOT3 = Math.sqrt(3);

export const ORIENTATIONS = Object.freeze({
  pointy: Object.freeze({ qx: ROOT3, rx: ROOT3 / 2, qy: 0, ry: 1.5, firstCornerDegrees: -90 }),
  flat: Object.freeze({ qx: 1.5, rx: 0, qy: ROOT3 / 2, ry: ROOT3, firstCornerDegrees: 0 }),
});

/** ``size`` is the distance from a tile's centre to any of its corners. */
export function createLayout({ orientation = ORIENTATIONS.pointy, size = 40 } = {}) {
  const center = ({ q, r }) => ({
    x: size * (orientation.qx * q + orientation.rx * r),
    y: size * (orientation.qy * q + orientation.ry * r),
  });

  /** The six corners around (0, 0), optionally shrunk to leave a gap between tiles. */
  const corners = (scale = 1) =>
    Array.from({ length: 6 }, (_, i) => {
      const angle = ((orientation.firstCornerDegrees + 60 * i) * Math.PI) / 180;
      return { x: size * scale * Math.cos(angle), y: size * scale * Math.sin(angle) };
    });

  function bounds(tiles) {
    const box = { minX: Infinity, minY: Infinity, maxX: -Infinity, maxY: -Infinity };
    const outline = corners();
    for (const tile of tiles) {
      const c = center(tile);
      for (const p of outline) {
        box.minX = Math.min(box.minX, c.x + p.x);
        box.minY = Math.min(box.minY, c.y + p.y);
        box.maxX = Math.max(box.maxX, c.x + p.x);
        box.maxY = Math.max(box.maxY, c.y + p.y);
      }
    }
    return tiles.length ? box : { minX: 0, minY: 0, maxX: 0, maxY: 0 };
  }

  return Object.freeze({ size, center, corners, bounds });
}
