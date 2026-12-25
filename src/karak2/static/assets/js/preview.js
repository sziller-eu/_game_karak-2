// The preview page: the Game Room with sample data, for trying the board without a game.
// It deliberately imports no API, store, session or polling code.

import { SAMPLE_ROOM } from "./board/room-model.js";
import { h } from "./views/dom.js";
import { createGameRoom } from "./views/game-room.js";

const room = createGameRoom();
document.getElementById("app").replaceChildren(
  h("header", { class: "app-header" }, h("h1", {}, "Karak 2"), h("span", { class: "status", id: "preview-badge" }, "Preview · sample data")),
  h("main", {}, room.element),
);
room.setModel(SAMPLE_ROOM);
room.focusBoard();
