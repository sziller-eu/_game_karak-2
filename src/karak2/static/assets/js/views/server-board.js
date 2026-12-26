// The game's board in the Game Room, drawn from the server's projection. It decides
// nothing: positions, tiles, exits and connections all come from the server.

import { hexKey } from "../board/hex.js";
import { createLayout } from "../board/layout.js";
import { boardModel } from "../board/server-model.js";
import { replaceChildren, s } from "./dom.js";
import { connectionBar, drawTile, tileGeometry } from "./tile-drawing.js";

export function createServerBoard({ layout = createLayout() } = {}) {
  const shape = tileGeometry(layout);
  let view = null;
  let model = boardModel(null);
  let rendered = null;

  function draw() {
    view.setPositions(model.positions);
    for (const position of model.positions) {
      const key = hexKey(position);
      const element = view.tileElement(key);
      const tile = model.tiles.get(key);
      let layer = element.querySelector(".tile-content");
      if (!layer) {
        layer = s("g", { class: "tile-content" });
        element.insertBefore(layer, element.querySelector(".coord"));
      }
      element.classList.toggle("occupied", Boolean(tile));
      replaceChildren(layer, tile ? drawTile(shape, tile) : null);
    }
    replaceChildren(view.overlay, model.connections.map((c) => connectionBar(shape, layout.center(c.from), c.edge)));
    view.refreshSelection();
  }

  return {
    /** The status line under the board. */
    describe(selected) {
      if (!selected) {
        return "No position selected.";
      }
      const tile = model.tiles.get(hexKey(selected));
      return `Selected (q ${selected.q}, r ${selected.r}) · ${tile ? tile.tileId : "empty"}`;
    },
    attach(boardView) {
      view = boardView;
      rendered = null;
    },
    /** Redraws only when the board changed; camera and selection belong to the view and stay. */
    update(board) {
      const signature = JSON.stringify(board ?? null);
      if (!view || signature === rendered) {
        return;
      }
      rendered = signature;
      model = boardModel(board);
      draw();
    },
  };
}
