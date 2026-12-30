// The preview page: the Game Room with sample data, for trying the board without a game.
// It deliberately imports no API, store, session or polling code.

import { imageUrl, loadManifest } from "./board/artwork-source.js";
import { SAMPLE_ROOM } from "./board/room-model.js";
import { h } from "./views/dom.js";
import { TEST_BOARD_RADIUS, createGameRoom } from "./views/game-room.js";
import { createTileEditor } from "./views/tile-editor.js";

// The tile demonstrator lives on this page only.
const editor = createTileEditor({ radius: TEST_BOARD_RADIUS, imageUrl });
const room = createGameRoom({ onSelect: (tile) => editor.onSelect(tile) });
room.addPanels(editor.element);
room.element.classList.add("editing");
document.getElementById("app").replaceChildren(
  h("header", { class: "app-header" }, h("h1", {}, "Karak 2"), h("span", { class: "status", id: "preview-badge" }, "Preview · sample data")),
  h("main", {}, room.element),
);
room.setModel(SAMPLE_ROOM);
editor.attach(room.boardView);
room.focusBoard();
loadManifest().then((manifest) => editor.setArtwork(manifest));
