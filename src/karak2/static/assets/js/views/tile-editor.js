// The board construction demonstrator of the preview page: choose a synthetic tile, place,
// turn, replace and remove it, and see which seams connect. Everything here is local to
// this browser tab. It talks to no server and changes no game.

import { artworkPlacement, artworkState, artworksFor, chooseArtwork, EMPTY_CATALOGUE, parseManifest } from "../board/artwork.js";
import { createBoard, DIRECTIONS, disk, hexKey } from "../board/hex.js";
import { createLayout } from "../board/layout.js";
import { CATALOGUE, definition, exampleBoard, place, placedExits, remove, replace, rotate, surroundings, turn } from "../board/tiles.js";
import { h, replaceChildren, s } from "./dom.js";
import { connectionBar, line, n, tileGeometry, TILE_SHAPE_SCALE } from "./tile-drawing.js";

const NAMES = ["East", "North-east", "North-west", "West", "South-west", "South-east"];
const LINKS = { connected: "connected", blocked: "blocked seam", opening: "opening into empty space" };
const PROBLEMS = {
  "no-catalogue": "no local artwork",
  "none-chosen": "no artwork chosen",
  unknown: "unknown artwork id",
  mismatch: "artwork belongs to another definition",
  failed: "image did not load",
  loading: "image loading",
};

/** ``imageUrl`` gives the address of an artwork id; without it there are no pictures. */
export function createTileEditor({ layout = createLayout(), radius, imageUrl = null }) {
  const board = createBoard(disk(radius));
  const shape = tileGeometry(layout);
  let view = null;
  let placements = new Map();
  let selected = null;
  let draft = { tile_id: "HEX_2C", rotation: 0 };
  let draftArtwork = "";
  // Pictures are the preview's own: kept beside the placements, never part of one.
  let catalogue = EMPTY_CATALOGUE;
  let appearance = new Map();
  const loaded = new Set();
  const failed = new Set();
  const show = { artwork: false, walls: true, exits: false, connections: true, id: false, artworkId: false, rotation: false };
  // Outlines around placed tiles are remembered per rendering: off over pictures, on over geometry.
  const outlines = { artwork: false, geometry: true };
  const rendering = () => (show.artwork ? "artwork" : "geometry");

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
    offerArtworks();
    showDraft();
  });
  const chooseArt = h("select", { id: "tile-artwork", "aria-label": "Artwork" });
  chooseArt.addEventListener("change", () => {
    draftArtwork = chooseArt.value;
    showDraft();
  });
  const artworkNote = h("p", { class: "hint", id: "artwork-note", role: "status" }, "No local artwork.");
  const turnDraft = (steps) => {
    draft = { ...draft, rotation: turn(draft.rotation, steps) };
    showDraft();
  };
  const preview = s("svg", { class: "tile-preview", id: "tile-preview", viewBox: "-44 -44 88 88", role: "img" });
  const draftText = h("p", { class: "hint", id: "draft-text" });
  const placeButton = h("button", { type: "button", id: "place-tile", onclick: () => confirm() }, "Place");

  const selectedText = h("p", { class: "hint", id: "placed-text" });
  const act = (change, pictures = () => appearance) => {
    placements = change();
    appearance = pictures();
    refresh();
  };
  const turnCcw = button("turn-ccw", "⟲ Turn", () => act(() => rotate(board, placements, selected, 1)), "Turn the placed tile counterclockwise");
  const turnCw = button("turn-cw", "Turn ⟳", () => act(() => rotate(board, placements, selected, -1)), "Turn the placed tile clockwise");
  const removeButton = button("remove-tile", "Remove", () =>
    act(() => remove(board, placements, selected), () => chooseArtwork(appearance, hexKey(selected), "")),
  );
  const around = h("ul", { class: "seams", id: "seams" });

  const toggle = (id, text, key) => {
    const box = h("input", { type: "checkbox", id });
    box.checked = show[key];
    box.addEventListener("change", () => {
      show[key] = box.checked;
      refresh();
      showDraft();
    });
    return h("label", { class: "check" }, box, ` ${text}`);
  };
  const artworkMode = toggle("show-artwork", "Artwork rendering", "artwork");
  const outlineBox = h("input", { type: "checkbox", id: "show-outlines" });
  outlineBox.checked = outlines[rendering()];
  outlineBox.addEventListener("change", () => {
    outlines[rendering()] = outlineBox.checked;
    refresh();
  });
  artworkMode.querySelector("input").addEventListener("change", () => {
    outlineBox.checked = outlines[rendering()];
    refresh();
  });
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
      chooseArt,
      artworkNote,
      preview,
      draftText,
      h("div", { class: "row" }, button("draft-ccw", "⟲", () => turnDraft(1), "Turn the preview counterclockwise"), button("draft-cw", "⟳", () => turnDraft(-1), "Turn the preview clockwise"), placeButton),
    ),
    h("section", { class: "panel" }, h("h2", {}, "Selected position"), selectedText, h("div", { class: "row" }, turnCcw, turnCw, removeButton), around),
    h(
      "section",
      { class: "panel" },
      h("h2", {}, "Board"),
      artworkMode,
      h("label", { class: "check" }, outlineBox, " Tile outlines"),
      toggle("show-walls", "Walls", "walls"),
      toggle("show-exits", "Exits", "exits"),
      toggle("show-connections", "Connections", "connections"),
      toggle("show-ids", "Definition IDs", "id"),
      toggle("show-artwork-ids", "Artwork IDs", "artworkId"),
      toggle("show-rotations", "Rotations", "rotation"),
      h("div", { class: "row" }, button("load-example", "Load two-tile example", () => act(() => exampleBoard(board), () => new Map())), button("clear-board", "Clear board", () => act(() => new Map(), () => new Map()))),
      legend,
    ),
  );

  // -- drawing ----------------------------------------------------------------------------

  /** One position's content: geometry, or the picture with the chosen diagnostics over it. */
  function drawn(placement, artworkId, highlight) {
    const exits = placedExits(placement);
    const state = show.artwork ? artworkState(catalogue, artworkId, placement.tile_id, { loaded, failed }) : "geometry";
    const picture = state === "ready";
    const parts = [];
    if (picture) {
      const at = artworkPlacement(shape.size, placement.rotation);
      parts.push(s("image", { class: "artwork", href: imageUrl(artworkId), x: n(at.x), y: n(at.y), width: n(at.width), height: n(at.height), transform: at.transform, "data-artwork": artworkId, onerror: () => broken(artworkId) }));
      // Above the picture, which would otherwise hide the selection and neighbour fills.
      if (highlight) {
        parts.push(s("polygon", { class: "highlight", points: shape.outline(0.93) }));
      }
    } else {
      parts.push(s("polygon", { class: "room", points: shape.corners }));
    }
    const scale = picture ? 0.93 : TILE_SHAPE_SCALE;
    for (const edge of DIRECTIONS.keys()) {
      if (show.walls && !exits.includes(edge)) {
        parts.push(line(...shape.side(edge, scale), "wall"));
      }
      if (show.exits && exits.includes(edge)) {
        const p = shape.toward(edge, 0.78);
        parts.push(s("circle", { class: "exit", "data-exit": edge, cx: n(p.x), cy: n(p.y), r: 3 }));
      }
    }
    if (!picture || show.rotation) {
      const p = shape.toward(placement.rotation, 0.62); // towards the tile's own edge 0
      parts.push(s("circle", { class: "marker", "data-marker": placement.rotation, cx: n(p.x), cy: n(p.y), r: 4 }));
    }
    if (show.artwork && !picture) {
      parts.push(s("text", { class: "art-missing", "data-art-state": state, "text-anchor": "middle", y: -12 }, state === "loading" ? "loading" : "no art"));
    }
    return parts;
  }

  function offerArtworks() {
    const options = artworksFor(catalogue, draft.tile_id);
    replaceChildren(
      chooseArt,
      options.map((a) => h("option", { value: a.artwork_id }, a.label ? `${a.artwork_id} · ${a.label}` : a.artwork_id)),
      h("option", { value: "" }, "No artwork"),
    );
    draftArtwork = options[0]?.artwork_id ?? "";
    chooseArt.value = draftArtwork;
  }

  /** A drawn picture that does not load, even one that preloaded, gives way to the geometry. */
  function broken(artworkId) {
    if (failed.has(artworkId)) {
      return;
    }
    failed.add(artworkId);
    refresh();
    showDraft();
  }

  function preload(entry) {
    const image = new Image();
    const settle = (into) => () => {
      into.add(entry.artwork_id);
      refresh();
      showDraft();
    };
    image.addEventListener("load", settle(loaded));
    image.addEventListener("error", settle(failed));
    image.src = imageUrl(entry.artwork_id);
  }

  function confirm() {
    const change = placements.has(hexKey(selected)) ? replace : place;
    const key = hexKey(selected);
    act(() => change(board, placements, selected, draft.tile_id, draft.rotation), () => chooseArtwork(appearance, key, draftArtwork));
  }

  function showDraft() {
    replaceChildren(preview, drawn(draft, draftArtwork, false));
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
      const artworkId = appearance.get(key);
      const state = artworkState(catalogue, artworkId, placement.tile_id, { loaded, failed });
      const art = state === "ready" ? `artwork ${artworkId}` : PROBLEMS[state];
      selectedText.textContent = `(${key}) ${d.tile_id} · rotation ${placement.rotation} · exits (${placedExits(placement).join(", ")}) · ${art}`;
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
      element_.classList.toggle("no-outline", Boolean(placement) && !outlines[rendering()]);
      const layer = element_.querySelector(".tile-content");
      if (!placement) {
        layer.replaceChildren();
        continue;
      }
      const artworkId = appearance.get(key);
      const text = [show.id && placement.tile_id, show.rotation && `r${placement.rotation}`].filter(Boolean).join(" ");
      const highlight = ringed.has(key) || element_.classList.contains("selected") || element_.classList.contains("neighbor");
      replaceChildren(
        layer,
        drawn(placement, artworkId, highlight),
        text ? s("text", { class: "tile-label", "text-anchor": "middle", y: 14 }, text) : null,
        show.artworkId && artworkId ? s("text", { class: "tile-label", "text-anchor": "middle", y: 25 }, artworkId) : null,
      );
    }

    // Connections across the whole board, each seam once (edges 0 to 2 of every tile).
    const marks = [];
    for (const key of show.connections ? placements.keys() : []) {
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
      offerArtworks();
      showDraft();
      refresh();
    },
    /** Take the server's manifest, or nothing. Unusable entries are left out and counted. */
    setArtwork(manifest) {
      catalogue = imageUrl ? parseManifest(manifest, CATALOGUE.map((d) => d.tile_id)) : EMPTY_CATALOGUE;
      const count = catalogue.artworks.length;
      artworkNote.textContent = count
        ? `${count} local artworks${catalogue.ignored ? `, ${catalogue.ignored} entries ignored` : ""}.`
        : "No local artwork: tiles are drawn as geometry.";
      catalogue.artworks.forEach(preload);
      offerArtworks();
      showDraft();
      refresh();
    },
  };
}
