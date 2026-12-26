// Turns pointer positions (mouse, touch, pen) into taps, drags and pinches. No DOM.

export const DRAG_THRESHOLD = 6; // screen pixels a pointer may wander and still count as a tap

export function createGestures({ threshold = DRAG_THRESHOLD } = {}) {
  const pointers = new Map();

  const spread = () => {
    const [a, b] = [...pointers.values()];
    return {
      center: { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 },
      length: Math.hypot(a.x - b.x, a.y - b.y),
    };
  };

  return {
    /** ``data`` is returned again if this pointer turns out to be a tap. */
    down(id, x, y, data = null) {
      pointers.set(id, { x, y, startX: x, startY: y, dragging: false, data });
      if (pointers.size > 1) {
        for (const pointer of pointers.values()) {
          pointer.dragging = true; // two fingers are never a tap
        }
      }
    },

    /** Returns null, {type: "drag", dx, dy} or {type: "pinch", dx, dy, factor, center}. */
    move(id, x, y) {
      const pointer = pointers.get(id);
      if (!pointer) {
        return null;
      }
      if (pointers.size === 2) {
        const before = spread();
        Object.assign(pointer, { x, y });
        const after = spread();
        return {
          type: "pinch",
          dx: after.center.x - before.center.x,
          dy: after.center.y - before.center.y,
          factor: before.length > 0 && after.length > 0 ? after.length / before.length : 1,
          center: after.center,
        };
      }
      if (pointers.size > 2) {
        Object.assign(pointer, { x, y });
        return null;
      }
      if (!pointer.dragging && Math.hypot(x - pointer.startX, y - pointer.startY) <= threshold) {
        return null;
      }
      // The first drag step includes the distance covered while still undecided.
      const step = { type: "drag", dx: x - pointer.x, dy: y - pointer.y };
      if (!pointer.dragging) {
        step.dx = x - pointer.startX;
        step.dy = y - pointer.startY;
        pointer.dragging = true;
      }
      Object.assign(pointer, { x, y });
      return step;
    },

    /** Returns {type: "tap", data} if the pointer never dragged, else null. */
    up(id) {
      const pointer = pointers.get(id);
      pointers.delete(id);
      return pointer && !pointer.dragging ? { type: "tap", data: pointer.data } : null;
    },

    cancel(id) {
      pointers.delete(id);
    },
  };
}
