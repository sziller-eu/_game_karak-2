// The board viewport: draws a board as SVG and handles navigation and selection.
//
// Camera, selection and the label toggle are local to this view. They are not in the store
// and not part of any game state; the view is built once, so state updates leave them alone.

import { createCamera, centerOn, dragBy, fit, pan, zoomBy } from "../board/camera.js";
import { createGestures } from "../board/gestures.js";
import { ORIGIN, createBoard, hexKey } from "../board/hex.js";
import { createLayout } from "../board/layout.js";
import { h, s } from "./dom.js";

const ZOOM_STEP = 1.25;
const ARROWS = { ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right" };
const TILE_SCALE = 0.95; // leaves a narrow gap between tiles

export function createBoardView({ board: initial, layout = createLayout(), onSelect = null, describe = null }) {
  let board = initial;
  let camera = createCamera();
  let selected = null;
  let framed = false;
  const gestures = createGestures();

  // -- drawing ---------------------------------------------------------------------------

  const points = layout.corners(TILE_SCALE).map((p) => `${p.x.toFixed(2)},${p.y.toFixed(2)}`).join(" ");
  const tiles = new Map();
  const world = s("g", { class: "board-world" });
  function addTile(tile) {
    const key = hexKey(tile);
    const at = layout.center(tile);
    const element = s(
      "g",
      { class: key === hexKey(ORIGIN) ? "tile origin" : "tile", "data-key": key, transform: `translate(${at.x.toFixed(2)} ${at.y.toFixed(2)})` },
      s("polygon", { points }),
      s("text", { class: "coord", "text-anchor": "middle", "dominant-baseline": "central" }, key),
    );
    tiles.set(key, element);
    world.append(element);
  }
  board.tiles.forEach(addTile);
  // Drawn above the tiles; empty unless a caller fills it. It never catches the pointer.
  const overlay = s("g", { class: "board-overlay" });
  world.append(overlay);
  const svg = s("svg", { class: "board-svg", "aria-hidden": "true" }, world);
  const viewport = h(
    "div",
    { class: "board-viewport", id: "board-viewport", tabindex: "0", "aria-label": "Game board. Arrow keys move, plus and minus zoom." },
    svg,
  );

  const size = () => ({ width: viewport.clientWidth, height: viewport.clientHeight });

  function draw() {
    const { width, height } = size();
    world.setAttribute("transform", `translate(${width / 2} ${height / 2}) scale(${camera.zoom}) translate(${-camera.x} ${-camera.y})`);
    viewport.dataset.zoom = camera.zoom.toFixed(3);
    viewport.dataset.camera = `${camera.x.toFixed(1)},${camera.y.toFixed(1)}`;
  }

  function move(next) {
    camera = next;
    draw();
  }

  // -- selection -------------------------------------------------------------------------

  const selectedText = h("p", { class: "hint", id: "selected-tile", role: "status" });
  const centerSelected = h("button", { type: "button", id: "center-selected", class: "secondary", onclick: () => center() }, "Center selected");

  function select(key) {
    selected = key === null ? null : board.get(key);
    const around = new Set(selected ? board.neighborsOf(selected).map(hexKey) : []);
    for (const [tileKey, element] of tiles) {
      element.classList.toggle("selected", selected !== null && tileKey === hexKey(selected));
      element.classList.toggle("neighbor", around.has(tileKey));
    }
    selectedText.textContent = describe
      ? describe(selected)
      : selected
        ? `Selected (q ${selected.q}, r ${selected.r}) · ${around.size} neighbors on the board`
        : "No tile selected.";
    centerSelected.disabled = !selected;
    onSelect?.(selected);
  }

  function center() {
    if (selected) {
      move(centerOn(camera, layout.center(selected)));
    }
  }

  const fitBoard = () => move(fit(layout.bounds(board.tiles), size()));
  const zoom = (factor, anchor) => move(zoomBy(camera, size(), factor, anchor));

  // -- input -----------------------------------------------------------------------------

  const local = (event) => {
    const box = viewport.getBoundingClientRect();
    return { x: event.clientX - box.left, y: event.clientY - box.top };
  };

  viewport.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) {
      return;
    }
    // The tile is noted now: with pointer capture, later events target the viewport.
    const tile = event.target.closest("[data-key]");
    const at = local(event);
    gestures.down(event.pointerId, at.x, at.y, tile ? tile.getAttribute("data-key") : null);
    viewport.setPointerCapture(event.pointerId);
    viewport.focus({ preventScroll: true });
  });

  viewport.addEventListener("pointermove", (event) => {
    const at = local(event);
    const step = gestures.move(event.pointerId, at.x, at.y);
    if (!step) {
      return;
    }
    camera = dragBy(camera, step.dx, step.dy);
    if (step.type === "pinch") {
      camera = zoomBy(camera, size(), step.factor, step.center);
    }
    viewport.classList.add("dragging");
    draw();
  });

  viewport.addEventListener("pointerup", (event) => {
    const tap = gestures.up(event.pointerId);
    viewport.classList.remove("dragging");
    if (tap) {
      select(tap.data);
    }
  });

  for (const type of ["pointercancel", "lostpointercapture"]) {
    viewport.addEventListener(type, (event) => {
      gestures.cancel(event.pointerId);
      viewport.classList.remove("dragging");
    });
  }

  viewport.addEventListener(
    "wheel",
    (event) => {
      event.preventDefault();
      const pixels = event.deltaY * (event.deltaMode === 1 ? 16 : 1);
      zoom(Math.exp(-pixels * 0.0015), local(event));
    },
    { passive: false },
  );

  // On the whole board area, so the keys still work after a board button was used.
  const onKey = (event) => {
    if (event.ctrlKey || event.metaKey || event.altKey) {
      return; // leave the browser's own shortcuts alone
    }
    if (ARROWS[event.key]) {
      move(pan(camera, ARROWS[event.key]));
    } else if (event.key === "+" || event.key === "=") {
      zoom(ZOOM_STEP);
    } else if (event.key === "-") {
      zoom(1 / ZOOM_STEP);
    } else {
      return;
    }
    event.preventDefault();
  };

  // -- controls --------------------------------------------------------------------------

  const button = (id, label, text, onclick) => h("button", { type: "button", id, class: "secondary", "aria-label": label, title: label, onclick }, text);
  const labels = h("input", { type: "checkbox", id: "show-coordinates" });
  labels.addEventListener("change", () => viewport.classList.toggle("show-coordinates", labels.checked));

  const controls = h(
    "div",
    { class: "board-controls" },
    button("pan-left", "Move left", "←", () => move(pan(camera, "left"))),
    button("pan-up", "Move up", "↑", () => move(pan(camera, "up"))),
    button("pan-down", "Move down", "↓", () => move(pan(camera, "down"))),
    button("pan-right", "Move right", "→", () => move(pan(camera, "right"))),
    button("zoom-out", "Zoom out", "−", () => zoom(1 / ZOOM_STEP)),
    button("zoom-in", "Zoom in", "+", () => zoom(ZOOM_STEP)),
    button("fit-board", "Center the whole board", "Center board", fitBoard),
    centerSelected,
    h("label", { class: "check" }, labels, " Coordinates"),
  );

  // The first time the viewport has a size, frame the board. Later resizes keep the camera.
  const observer = new ResizeObserver(() => {
    const { width, height } = size();
    if (width === 0 || height === 0) {
      return;
    }
    if (!framed && board.tiles.length) {
      framed = true;
      fitBoard();
    } else {
      draw();
    }
  });
  observer.observe(viewport);
  select(null);

  /** Change which positions are drawn. The camera stays, except for the first framing. */
  function setPositions(positions) {
    board = createBoard(positions);
    for (const [key, element] of tiles) {
      if (!board.get(key)) {
        element.remove();
        tiles.delete(key);
      }
    }
    for (const tile of board.tiles) {
      if (!tiles.has(hexKey(tile))) {
        addTile(tile);
      }
    }
    world.append(overlay); // stays above tiles added later
    const { width, height } = size();
    if (!framed && board.tiles.length && width && height) {
      framed = true;
      fitBoard();
    }
  }

  return {
    element: h("section", { class: "board-area", onkeydown: onKey }, viewport, controls, selectedText),
    focus: () => viewport.focus({ preventScroll: true }),
    tileElement: (key) => tiles.get(key) || null,
    setPositions,
    refreshSelection: () => select(selected && board.get(hexKey(selected)) ? hexKey(selected) : null),
    overlay,
    destroy: () => observer.disconnect(),
  };
}
