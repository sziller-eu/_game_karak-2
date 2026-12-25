// The Game Room layout: board, player sidebar, game information and turn controls.
// Shared by the in-game view and the preview page; only the model differs.

import { createBoard, disk } from "../board/hex.js";
import { createBoardView } from "./board.js";
import { h, replaceChildren } from "./dom.js";

export const TEST_BOARD_RADIUS = 4;

export function createGameRoom() {
  const boardView = createBoardView({ board: createBoard(disk(TEST_BOARD_RADIUS)) });
  const players = h("ul", { class: "players", id: "players" });
  const info = h("dl", { id: "game-info" });
  let rendered = null;

  const placeholder = (label) => h("button", { type: "button", disabled: true, class: "turn-control" }, label);
  const sidebar = h(
    "aside",
    { class: "sidebar" },
    h("section", { class: "panel" }, h("h2", {}, "Players"), players),
    h("section", { class: "panel" }, h("h2", {}, "Game"), info),
    h(
      "section",
      { class: "panel" },
      h("h2", {}, "Turn"),
      h("div", { class: "row" }, placeholder("Pass turn"), placeholder("Finish game")),
      h("p", { class: "hint" }, "Placeholders: these controls are not connected yet."),
    ),
  );

  return {
    element: h(
      "div",
      { class: "game-room" },
      h("div", { class: "game-main" }, h("p", { class: "hint" }, "Test board for geometry and navigation. It is not game content."), boardView.element),
      sidebar,
    ),

    setModel(model) {
      const key = JSON.stringify(model);
      if (key === rendered) {
        return;
      }
      rendered = key;
      replaceChildren(
        players,
        model.players.length
          ? model.players.map((p) =>
              h("li", { class: p.active ? "active" : undefined }, h("div", { class: "room-name" }, p.name), h("div", { class: "room-meta" }, p.detail, p.active ? " · active" : "")),
            )
          : h("li", { class: "room-meta" }, "No players."),
      );
      replaceChildren(info, model.info.flatMap(([label, value]) => [h("dt", {}, label), h("dd", {}, value)]));
    },

    focusBoard: () => boardView.focus(),
    destroy: () => boardView.destroy(),
  };
}
