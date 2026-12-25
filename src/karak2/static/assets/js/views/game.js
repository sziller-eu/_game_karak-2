// The in-game view: the Game Room, fed from the server's state projection. The board shown
// is still a local test board; the server has no board yet.

import { roomModel } from "../board/room-model.js";
import { createGameRoom } from "./game-room.js";
import { h } from "./dom.js";

export function createGameView({ controller }) {
  let room = null;
  let devState = null;

  return {
    mount(container) {
      room = createGameRoom();
      devState = h("pre", { class: "dev", id: "dev-state" });
      document.body.classList.add("wide");
      container.append(
        h("h2", { id: "phase-title" }, "Game"),
        room.element,
        h("div", { class: "row" }, h("button", { id: "forget-game", class: "secondary", type: "button", onclick: () => controller.forgetSession() }, "Stop following this game in this tab")),
        h("details", {}, h("summary", { class: "hint" }, "Development information (the access token is never shown)"), devState),
      );
    },

    update(snapshot) {
      const state = snapshot.game.state;
      if (!room || !state) {
        return;
      }
      room.setModel(roomModel(state));
      devState.textContent = JSON.stringify(state, null, 2);
    },

    destroy() {
      if (room) {
        room.destroy();
        document.body.classList.remove("wide");
      }
      room = null;
    },
  };
}
