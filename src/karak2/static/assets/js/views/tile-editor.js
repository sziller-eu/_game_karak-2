// The board construction demonstrator of the preview page: choose a synthetic tile, place,
// turn, replace and remove it, and see which seams connect. Everything here is local to
// this browser tab. It talks to no server and changes no game.

import { createBoard, disk, hexKey } from "../board/hex.js";
import { createLayout } from "../board/layout.js";
import { CATALOGUE, definition, exampleBoard, place, placedExits, remove, replace, rotate, surroundings, turn } from "../board/tiles.js";
import { h, replaceChildren, s } from "./dom.js";
import { connectionBar, drawTile, line, tileGeometry } from "./tile-drawing.js";

const NAMES = ["East", "North-east", "North-west", "West", "South-west", "South-east"];
const LINKS = { connected: "connected", blocked: "blocked seam", opening: "opening into empty space" };

export function createTileEditor({ layout = createLayout(), radius }) {
  const board = createBoard(disk(radius));
  const shape = tileGeometry(layout);
  const drawn = (placement) => drawTile(shape, { exits: placedExits(placement), rotation: placement.rotation });
  let view = null;
  let placements = new Map();
  let selected = null;
  let draft = { tile_id: "HEX_2C", rotation: 0 };
  const labels = { id: false, rotation: false };

  // -- controls ---------------------------------------------------------------------------

  const button = (id, text, onclick, label = text) => h("button", { type: "button", id, class: "secondary", "aria-label": label, title: label, onclick }, text);
  const choose = h(
    "select",
    { id: "tile-definition", "aria-label": "Tile definition" },
    CATALOGUE.map((d) => h("option", { value: d.tile_id }, `${d.tile_id} · ${d.pattern}`)),
  );
  choose.value = draft.tile_id;
  choose.addEventListener("change", () => {
    draft = { ...draft, tile_id: choose.value };
    showDraft();
  });
  const turnDraft = (steps) => {
    draft = { ...draft, rotation: turn(draft.rotation, steps) };
    showDraft();
  };
  const preview = s("svg", { class: "tile-preview", id: "tile-preview", viewBox: "-44 -44 88 88", role: "img" });
  const draftText = h("p", { class: "hint", id: "draft-text" });
  const placeButton = h("button", { type: "button", id: "place-tile", onclick: () => confirm() }, "Place");

  const selectedText = h("p", { class: "hint", id: "placed-text" });
  const act = (change) => {
    placements = change();
    refresh();
  };
  const turnCcw = button("turn-ccw", "⟲ Turn", () => act(() => rotate(board, placements, selected, 1)), "Turn the placed tile counterclockwise");
  const turnCw = button("turn-cw", "Turn ⟳", () => act(() => rotate(board, placements, selected, -1)), "Turn the placed tile clockwise");
  const removeButton = button("remove-tile", "Remove", () => act(() => remove(board, placements, selected)));
  const around = h("ul", { class: "seams", id: "seams" });

  const toggle = (id, text, key) => {
    const box = h("input", { type: "checkbox", id });
    box.addEventListener("change", () => {
      labels[key] = box.checked;
      refresh();
    });
    return h("label", { class: "check" }, box, ` ${text}`);
  };
  const legend = h(
    "ul",
    { class: "legend" },
    h("li", { class: "key-adjacent" }, "Adjacent position: blue fill"),
    h("li", { class: "key-occupied" }, "Occupied neighbour: dashed ring"),
    h("li", { class: "key-connected" }, "Connected tiles: green bar"),
    h("li", { class: "key-blocked" }, "Blocked seam: red cross"),
    h("li", { class: "key-wall" }, "Wall: dark side. Dot: the tile's own edge 0."),
  );

  const element = h(
    "div",
    { class: "tile-editor" },
    h(
      "section",
      { class: "panel" },
      h("h2", {}, "Tile to place"),
      h("p", { class: "hint" }, "Synthetic test tiles in this tab only. Not game rules."),
      choose,
      preview,
      draftText,
      h("div", { class: "row" }, button("draft-ccw", "⟲", () => turnDraft(1), "Turn the preview counterclockwise"), button("draft-cw", "⟳", () => turnDraft(-1), "Turn the preview clockwise"), placeButton),
    ),
    h("section", { class: "panel" }, h("h2", {}, "Selected position"), selectedText, h("div", { class: "row" }, turnCcw, turnCw, removeButton), around),
    h(
      "section",
      { class: "panel" },
      h("h2", {}, "Board"),
      toggle("show-ids", "Tile IDs", "id"),
      toggle("show-rotations", "Rotations", "rotation"),
      h("div", { class: "row" }, button("load-example", "Load two-tile example", () => act(() => exampleBoard(board))), button("clear-board", "Clear board", () => act(() => new Map()))),
      legend,
    ),
  );

  // -- drawing ----------------------------------------------------------------------------

  function confirm() {
    const change = placements.has(hexKey(selected)) ? replace : place;
    act(() => change(board, placements, selected, draft.tile_id, draft.rotation));
  }

  function showDraft() {
    replaceChildren(preview, drawn(draft));
    const exits = placedExits(draft);
    preview.setAttribute("aria-label", `Preview of ${draft.tile_id}`);
    draftText.textContent = `Rotation ${draft.rotation} · exits (${exits.join(", ")})`;
  }

  function showSelected() {
    const key = selected && hexKey(selected);
    const placement = key ? placements.get(key) : null;
    placeButton.disabled = !selected;
    placeButton.textContent = placement ? "Replace" : "Place";
    for (const control of [turnCcw, turnCw, removeButton]) {
      control.disabled = !placement;
    }
    if (!selected) {
      selectedText.textContent = "Select a position on the board.";
    } else if (!placement) {
      selectedText.textContent = `(${key}) is empty: no tile.`;
    } else {
      const d = definition(placement.tile_id);
      selectedText.textContent = `(${key}) ${d.tile_id} · rotation ${placement.rotation} · exits (${placedExits(placement).join(", ")})`;
    }
    replaceChildren(
      around,
      selected
        ? surroundings(board, placements, selected).map((side) => {
            const where = !side.onBoard ? "off the board" : side.occupied ? `tile at (${hexKey(side.tile)})` : `empty (${hexKey(side.tile)})`;
            return h("li", { "data-edge": side.edge, "data-link": side.link }, `${NAMES[side.edge]}: ${where}${LINKS[side.link] ? ` — ${LINKS[side.link]}` : ""}`);
          })
        : [],
    );
  }

  function refresh() {
    const seams = selected ? surroundings(board, placements, selected) : [];
    const ringed = new Set(seams.filter((side) => side.occupied).map((side) => hexKey(side.tile)));
    for (const tile of board.tiles) {
      const key = hexKey(tile);
      const element_ = view.tileElement(key);
      const placement = placements.get(key);
      element_.classList.toggle("occupied", Boolean(placement));
      element_.classList.toggle("occupied-neighbor", ringed.has(key));
      const layer = element_.querySelector(".tile-content");
      if (!placement) {
        layer.replaceChildren();
        continue;
      }
      const text = [labels.id && placement.tile_id, labels.rotation && `r${placement.rotation}`].filter(Boolean).join(" ");
      replaceChildren(layer, drawn(placement), text ? s("text", { class: "tile-label", "text-anchor": "middle", y: 14 }, text) : null);
    }

    // Connections across the whole board, each seam once (edges 0 to 2 of every tile).
    const marks = [];
    for (const key of placements.keys()) {
      const tile = board.get(key);
      const from = layout.center(tile);
      for (const side of surroundings(board, placements, tile)) {
        const mine = selected && (key === hexKey(selected) || hexKey(side.tile) === hexKey(selected));
        const offset = (fraction) => {
          const p = shape.toward(side.edge, fraction);
          return { x: from.x + p.x, y: from.y + p.y };
        };
        if (side.edge < 3 && side.link === "connected") {
          marks.push(connectionBar(shape, from, side.edge));
        } else if (side.edge < 3 && side.link === "blocked" && mine) {
          const mid = offset(1);
          marks.push(line({ x: mid.x - 5, y: mid.y - 5 }, { x: mid.x + 5, y: mid.y + 5 }, "blocked"), line({ x: mid.x - 5, y: mid.y + 5 }, { x: mid.x + 5, y: mid.y - 5 }, "blocked"));
        }
      }
    }
    replaceChildren(view.overlay, marks);
    showSelected();
  }

  return {
    element,
    onSelect(tile) {
      selected = tile;
      if (view) {
        refresh();
      }
    },
    /** Attach to the board view that draws the positions. */
    attach(boardView) {
      view = boardView;
      for (const tile of board.tiles) {
        const target = view.tileElement(hexKey(tile));
        target.insertBefore(s("g", { class: "tile-content" }), target.querySelector(".coord"));
      }
      showDraft();
      refresh();
    },
  };
}
