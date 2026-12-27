// The in-game view: the Game Room, fed from the server's state projection, board included.

import { roomModel } from "../board/room-model.js";
import { createTurnGuard } from "../turn-guard.js";
import { turnModel } from "../turn-model.js";
import { createGameRoom } from "./game-room.js";
import { createServerBoard } from "./server-board.js";
import { h } from "./dom.js";

export function createGameView({ controller }) {
  let room = null;
  let devState = null;
  let guard = null;
  let latest = null;
  let serverBoard = null;

  function showTurn() {
    const turn = latest && turnModel(latest);
    const held = turn ? guard.observe(turn.key) : false;
    room.setTurn(
      turn && {
        ...turn,
        canEndTurn: turn.canEndTurn && !held,
        choices: turn.choices.map((c) => ({ ...c, enabled: c.enabled && !held })),
        moves: turn.moves.map((c) => ({ ...c, enabled: c.enabled && !held })),
        steps: turn.steps.map((c) => ({ ...c, enabled: c.enabled && !held })),
      },
    );
  }

  return {
    mount(container) {
      serverBoard = createServerBoard();
      room = createGameRoom({
        onEndTurn: () => controller.endTurn(),
        onChoose: (choice) => controller.choose(choice),
        onMove: (choice) => controller.choose(choice),
        destinationOf: (selected) => serverBoard.instanceAt(selected),
        positions: [],
        describeSelection: (selected) => serverBoard.describe(selected),
        boardNote: "Synthetic test board from the server. It is not game content.",
      });
      serverBoard.attach(room.boardView);
      guard = createTurnGuard({ onRelease: () => room && showTurn() });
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
      latest = snapshot;
      room.setModel(roomModel(state));
      showTurn(); // first: the message takes its space before the board is framed
      serverBoard.update(state);
      devState.textContent = JSON.stringify(state, null, 2);
    },

    destroy() {
      if (room) {
        guard.destroy();
        room.destroy();
        document.body.classList.remove("wide");
      }
      room = null;
    },
  };
}
