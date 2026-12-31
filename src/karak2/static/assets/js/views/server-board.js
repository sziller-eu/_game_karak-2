// The game's board in the Game Room, drawn from the server's projection. It decides
// nothing: positions, tiles, exits and connections all come from the server.

import { hexKey } from "../board/hex.js";
import { createLayout } from "../board/layout.js";
import { boardModel } from "../board/server-model.js";
import { TOKEN_RADIUS } from "../board/tokens.js";
import { replaceChildren, s } from "./dom.js";
import { connectionBar, drawPicture, drawTile, n, tileGeometry } from "./tile-drawing.js";

// The game's tiles keep the middle free for tokens: the dot and the bars sit further out.
const MARKER = { markerAt: 0.74, markerRadius: 3 };
const BAR = [0.95, 1.05];
const OUTLINE_SCALE = 0.93;

export function createServerBoard({ layout = createLayout(), artwork = null } = {}) {
  const shape = tileGeometry(layout);
  let view = null;
  let model = boardModel(null);
  let rendered = null;
  let unsubscribe = null;

  /** One position's tile: its picture where there is one, the geometry otherwise. */
  function drawContent(layer, tile) {
    const href = tile ? (artwork?.pictureFor(tile.artworkId, tile.geometry) ?? null) : null;
    // A layer is rebuilt only when its own tile changes, so that pictures stay in place
    // through moves, turns and polling.
    const signature = tile ? JSON.stringify([tile.instanceId, tile.rotation, tile.exits, href]) : "";
    if (layer.getAttribute("data-content") === signature) {
      return;
    }
    layer.setAttribute("data-content", signature);
    if (!tile) {
      replaceChildren(layer, null);
    } else if (href) {
      replaceChildren(
        layer,
        drawPicture(shape, tile.rotation, { href, artworkId: tile.artworkId, onBroken: () => artwork.broken(tile.artworkId) }),
        // Above the picture, which would otherwise hide the selection and neighbour marks.
        s("polygon", { class: "highlight", points: shape.outline(OUTLINE_SCALE) }),
      );
    } else {
      replaceChildren(layer, drawTile(shape, tile, MARKER));
    }
  }

  function drawToken(token) {
    const centre = layout.center(token.at);
    const at = { cx: n(centre.x + token.offset.x), cy: n(centre.y + token.offset.y) };
    return s(
      "g",
      { class: "token", "data-player": token.playerId, "data-on-turn": String(token.onTurn), "data-deciding": String(token.deciding) },
      s("circle", { class: `body tone-${token.tone}`, ...at, r: TOKEN_RADIUS }),
      token.deciding ? s("circle", { class: "ring deciding", ...at, r: TOKEN_RADIUS + 1.3 }) : null,
      token.onTurn ? s("circle", { class: "ring turn", ...at, r: TOKEN_RADIUS + 2.9 }) : null,
      s("text", { x: at.cx, y: at.cy, "text-anchor": "middle", "dominant-baseline": "central" }, token.number),
    );
  }

  function drawEligible(at) {
    const centre = layout.center(at);
    const points = layout.corners(OUTLINE_SCALE).map((p) => `${n(centre.x + p.x)},${n(centre.y + p.y)}`).join(" ");
    return s("polygon", { class: "eligible", "data-at": hexKey(at), points });
  }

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
      drawContent(layer, tile);
      element.classList.toggle("has-tokens", model.occupants.has(key)); // moves the coordinate label aside
    }
    replaceChildren(
      view.overlay,
      model.eligible.map(drawEligible),
      model.connections.map((c) => connectionBar(shape, layout.center(c.from), c.edge, BAR)),
      // Ringed tokens last, so that a ring is never hidden under a neighbour.
      [...model.tokens].sort((a, b) => a.onTurn + a.deciding - (b.onTurn + b.deciding)).map(drawToken),
    );
    view.refreshSelection();
  }

  return {
    /** The status line under the board. */
    describe(selected) {
      if (!selected) {
        return "No position selected.";
      }
      const tile = model.tiles.get(hexKey(selected));
      const here = (model.occupants.get(hexKey(selected)) || []).map((p) => `${p.name} (${p.number})`).join(", ");
      return `Selected (q ${selected.q}, r ${selected.r}) · ${tile ? tile.tileId : "empty"}${here ? ` · ${here}` : ""}`;
    },
    instanceAt(selected) {
      return model.tiles.get(hexKey(selected))?.instanceId ?? null;
    },
    attach(boardView) {
      view = boardView;
      rendered = null;
      unsubscribe?.();
      // A picture that arrives late is drawn onto the board as it is by then.
      unsubscribe = artwork?.subscribe(draw) ?? null;
    },
    detach() {
      unsubscribe?.();
      unsubscribe = null;
      view = null;
    },
    /** Redraws only when what is shown changed; camera and selection belong to the view and stay. */
    update({ board = null, seats = [], interaction = null }) {
      const offered = interaction?.decision?.choices.filter((c) => c.command === "move").map((c) => c.payload.instance_id);
      const signature = JSON.stringify([board, seats, interaction?.turn_owner, interaction?.control_owner, offered]);
      if (!view || signature === rendered) {
        return;
      }
      rendered = signature;
      model = boardModel(board, { seats, interaction });
      draw();
    },
  };
}
