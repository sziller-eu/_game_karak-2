// The game's board in the Game Room, drawn from the server's projection. It decides
// nothing: positions, tiles, exits and connections all come from the server.

import { artworkPlacement } from "../board/artwork.js";
import { hexKey } from "../board/hex.js";
import { createLayout } from "../board/layout.js";
import { createRenderPreferences, GAME_DEFAULTS } from "../board/render-preferences.js";
import { boardModel } from "../board/server-model.js";
import { TOKEN_RADIUS } from "../board/tokens.js";
import { replaceChildren, s } from "./dom.js";
import { connectionBar, drawDecorations, drawPicture, n, tileGeometry, TILE_SHAPE_SCALE } from "./tile-drawing.js";

// The game's tiles keep the middle free for tokens: the dot and the bars sit further out.
const MARKER = { markerAt: 0.74, markerRadius: 3 };
const BAR = [0.95, 1.05];
const OUTLINE_SCALE = 0.93;

export function createServerBoard({
  layout = createLayout(),
  artwork = null,
  preferences = createRenderPreferences({ defaults: GAME_DEFAULTS, followAvailability: true }),
} = {}) {
  const shape = tileGeometry(layout);
  let view = null;
  let model = boardModel(null);
  let rendered = null;
  let unsubscribe = null;

  /** Set children only when what they depend on changed. */
  function refill(element, signature, children) {
    if (element.getAttribute("data-content") !== signature) {
      element.setAttribute("data-content", signature);
      replaceChildren(element, ...children());
    }
  }

  /**
   * One position's tile. The surface, and a picture with it, is rebuilt only when the tile
   * itself changes; switching the rendering shows and hides it, so pictures stay in place
   * through moves, turns, polling and the display switches.
   */
  function drawContent(element, layer, tile) {
    if (!tile) {
      element.classList.toggle("no-outline", false);
      refill(layer, "", () => []);
      return;
    }
    const href = artwork?.pictureFor(tile.artworkId, tile.geometry) ?? null;
    refill(layer, JSON.stringify([tile.instanceId, href]), () => [
      s("polygon", { class: "room", points: shape.corners }),
      href ? drawPicture(shape, tile.rotation, { href, artworkId: tile.artworkId, onBroken: () => artwork.broken(tile.artworkId) }) : null,
      href ? s("polygon", { class: "tile-outline", points: shape.outline(0.97) }) : null,
      // Above the picture, which would otherwise hide the selection and neighbour marks.
      href ? s("polygon", { class: "highlight", points: shape.outline(OUTLINE_SCALE) }) : null,
      s("g", { class: "tile-decorations" }),
    ]);
    // Turning changes the picture's angle only; the picture itself stays.
    layer.querySelector(".artwork")?.setAttribute("transform", artworkPlacement(shape.size, tile.rotation).transform);
    const picture = Boolean(href) && preferences.artwork();
    const show = preferences.of(picture);
    layer.classList.toggle("pictured", picture);
    layer.classList.toggle("as-geometry", !picture);
    element.classList.toggle("no-outline", !show.outlines);
    refill(layer.querySelector(".tile-decorations"), JSON.stringify([picture, tile.rotation, tile.exits, show.walls, show.exits, show.rotations]), () =>
      drawDecorations(shape, tile, { ...MARKER, scale: picture ? OUTLINE_SCALE : TILE_SHAPE_SCALE, walls: show.walls, exitDots: show.exits, marker: !picture || show.rotations }),
    );
  }

  /** The identifiers asked for, above every tile so that no neighbour covers them. */
  function drawLabels(tile) {
    const show = preferences.of(Boolean(artwork?.pictureFor(tile.artworkId, tile.geometry)) && preferences.artwork());
    const centre = layout.center(tile.at);
    const label = (kind, text, y) => s("text", { class: "tile-label", "data-label": kind, "data-at": hexKey(tile.at), "text-anchor": "middle", x: n(centre.x), y: n(centre.y + y) }, text);
    const first = [show.ids && tile.tileId, show.rotations && `r${tile.rotation}`].filter(Boolean).join(" ");
    return [first ? label("tile", first, 14) : null, show.artworkIds && tile.artworkId ? label("artwork", tile.artworkId, 25) : null];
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

  /** The strength of every entity on a tile, along its upper side, clear of the player tokens. */
  function drawEntities([key, group]) {
    const centre = layout.center(model.tiles.get(key).at);
    return group.map((entity, i) => {
      const x = n(centre.x + (i - (group.length - 1) / 2) * 13);
      const y = n(centre.y - 23);
      return s(
        "g",
        { class: "entity", "data-at": key, "data-entity": entity.entityId },
        s("rect", { x: n(x - 5.5), y: n(y - 5.5), width: 11, height: 11, rx: 2 }),
        s("text", { x, y, "text-anchor": "middle", "dominant-baseline": "central" }, entity.strength === null ? entity.name.slice(0, 1) : String(entity.strength)),
      );
    });
  }

  function outlineAt(name, at, scale = OUTLINE_SCALE) {
    const centre = layout.center(at);
    const points = layout.corners(scale).map((p) => `${n(centre.x + p.x)},${n(centre.y + p.y)}`).join(" ");
    return s("polygon", { class: name, "data-at": hexKey(at), points });
  }

  function draw() {
    view.setPositions(model.positions);
    for (const position of model.positions) {
      const key = hexKey(position);
      const element = view.tileElement(key);
      const tile = model.tiles.get(key);
      const waiting = model.pending && hexKey(model.pending.at) === key ? model.pending : null;
      let layer = element.querySelector(".tile-content");
      if (!layer) {
        layer = s("g", { class: "tile-content" });
        element.insertBefore(layer, element.querySelector(".coord"));
      }
      element.classList.toggle("occupied", Boolean(tile));
      element.classList.toggle("pending", Boolean(waiting));
      drawContent(element, layer, tile || waiting);
      element.classList.toggle("has-tokens", model.occupants.has(key)); // moves the coordinate label aside
    }
    replaceChildren(
      view.overlay,
      model.eligible.map((at) => outlineAt("eligible", at)),
      model.discoverable.map((at) => outlineAt("discoverable", at)),
      model.pending ? outlineAt("pending-outline", model.pending.at, 0.98) : null,
      preferences.current().connections ? model.connections.map((c) => connectionBar(shape, layout.center(c.from), c.edge, BAR)) : [],
      [...model.tiles.values(), ...(model.pending ? [model.pending] : [])].flatMap(drawLabels),
      [...model.inhabitants].flatMap(drawEntities),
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
      const waiting = model.pending && hexKey(model.pending.at) === hexKey(selected) ? model.pending : null;
      const what = tile ? tile.tileId : waiting ? `${waiting.tileId}, awaiting placement` : "empty";
      const met = (model.inhabitants.get(hexKey(selected)) || []).map((e) => (e.strength === null ? `${e.name} (item)` : `${e.name} (strength ${e.strength}, loot ${e.lootId.replaceAll("_", " ")})`)).join(", ");
      return `Selected (q ${selected.q}, r ${selected.r}) · ${what}${met ? ` · ${met}` : ""}${here ? ` · ${here}` : ""}`;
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
    /** Draw again after the display switches changed. */
    redraw() {
      if (view) {
        draw();
      }
    },
    detach() {
      unsubscribe?.();
      unsubscribe = null;
      view = null;
    },
    /** Redraws only when what is shown changed; camera and selection belong to the view and stay. */
    update({ board = null, seats = [], interaction = null, game = null }) {
      const offered = interaction?.decision?.choices.filter((c) => c.command === "move" || c.command === "discover").map((c) => c.payload);
      const pending = game?.pending_placement ?? null;
      const entities = game?.entities ?? [];
      const signature = JSON.stringify([board, seats, interaction?.turn_owner, interaction?.control_owner, offered, pending, entities]);
      if (!view || signature === rendered) {
        return;
      }
      rendered = signature;
      model = boardModel(board, { seats, interaction, pending, entities });
      draw();
    },
  };
}
