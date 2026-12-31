// The rendering switches of a board, the same on the preview and in the Game Room. They
// change the tab's preferences and tell the board to draw again; nothing else.

import { OPTIONS } from "../board/render-preferences.js";
import { h } from "./dom.js";

const CONTROLS = {
  outlines: ["show-outlines", "Tile outlines"],
  walls: ["show-walls", "Walls"],
  exits: ["show-exits", "Exits"],
  connections: ["show-connections", "Connections"],
  ids: ["show-ids", "Definition IDs"],
  artworkIds: ["show-artwork-ids", "Artwork IDs"],
  rotations: ["show-rotations", "Rotations"],
};

export function createRenderControls({ preferences, onChange }) {
  const box = (id, apply) => {
    const input = h("input", { type: "checkbox", id });
    input.addEventListener("change", () => {
      apply(input.checked);
      sync();
      onChange();
    });
    return input;
  };
  const artwork = box("show-artwork", (on) => preferences.setArtwork(on));
  const boxes = OPTIONS.map((name) => [name, box(CONTROLS[name][0], (on) => preferences.set(name, on))]);

  /** Show the choices of the rendering in use. */
  function sync() {
    artwork.checked = preferences.artwork();
    artwork.disabled = !preferences.available();
    const current = preferences.current();
    for (const [name, input] of boxes) {
      input.checked = current[name];
    }
  }
  sync();

  return {
    element: h(
      "div",
      { class: "render-controls" },
      h("label", { class: "check" }, artwork, " Artwork rendering"),
      boxes.map(([name, input]) => h("label", { class: "check" }, input, ` ${CONTROLS[name][1]}`)),
    ),
    sync,
  };
}
