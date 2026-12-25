// The camera: which world point is in the middle of the viewport, and how large it is drawn.
// It is view state only and never part of the game state. All functions return a new camera.

export const MIN_ZOOM = 0.3;
export const MAX_ZOOM = 3;
export const PAN_STEP = 80; // screen pixels per button press or arrow key

const clampZoom = (zoom) => Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, zoom));

export function createCamera({ x = 0, y = 0, zoom = 1 } = {}) {
  return Object.freeze({ x, y, zoom: clampZoom(zoom) });
}

export function worldToScreen(camera, viewport, point) {
  return {
    x: (point.x - camera.x) * camera.zoom + viewport.width / 2,
    y: (point.y - camera.y) * camera.zoom + viewport.height / 2,
  };
}

export function screenToWorld(camera, viewport, point) {
  return {
    x: (point.x - viewport.width / 2) / camera.zoom + camera.x,
    y: (point.y - viewport.height / 2) / camera.zoom + camera.y,
  };
}

/** Dragging: the board follows the pointer by (dx, dy) screen pixels. */
export function dragBy(camera, dx, dy) {
  return createCamera({ x: camera.x - dx / camera.zoom, y: camera.y - dy / camera.zoom, zoom: camera.zoom });
}

const LOOK = { up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] };

/** Buttons and arrow keys: the view moves towards ``direction``. */
export function pan(camera, direction, step = PAN_STEP) {
  const [dx, dy] = LOOK[direction];
  return dragBy(camera, -dx * step, -dy * step);
}

/** Zoom while the world point under ``anchor`` (screen; default: the middle) stays put. */
export function zoomBy(camera, viewport, factor, anchor = { x: viewport.width / 2, y: viewport.height / 2 }) {
  const fixed = screenToWorld(camera, viewport, anchor);
  const zoom = clampZoom(camera.zoom * factor);
  return createCamera({
    x: fixed.x - (anchor.x - viewport.width / 2) / zoom,
    y: fixed.y - (anchor.y - viewport.height / 2) / zoom,
    zoom,
  });
}

export function centerOn(camera, point) {
  return createCamera({ x: point.x, y: point.y, zoom: camera.zoom });
}

/** Centre ``bounds`` and choose the zoom at which all of it is visible. */
export function fit(bounds, viewport, margin = 16) {
  const width = bounds.maxX - bounds.minX;
  const height = bounds.maxY - bounds.minY;
  const usable = (length) => Math.max(1, length - 2 * margin);
  const zoom = width > 0 && height > 0 ? Math.min(usable(viewport.width) / width, usable(viewport.height) / height) : 1;
  return createCamera({ x: (bounds.minX + bounds.maxX) / 2, y: (bounds.minY + bounds.maxY) / 2, zoom });
}
