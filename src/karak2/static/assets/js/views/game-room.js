// The Game Room layout: board, player sidebar, game information and turn controls.
// Shared by the in-game view and the preview page; only the model differs.

import { createBoard, disk } from "../board/hex.js";
import { createBoardView } from "./board.js";
import { isDeliberate } from "../turn-guard.js";
import { h, replaceChildren } from "./dom.js";

export const TEST_BOARD_RADIUS = 4;

/** Without ``onEndTurn`` (the preview page) the turn controls stay disabled. */
export function createGameRoom({ onEndTurn = null } = {}) {
  const boardView = createBoardView({ board: createBoard(disk(TEST_BOARD_RADIUS)) });
  const players = h("ul", { class: "players", id: "players" });
  const info = h("dl", { id: "game-info" });
  let rendered = null;

  const message = h("p", { class: "turn-message", id: "turn-message", role: "status", hidden: true });
  const counters = h("p", { class: "turn-counters", id: "turn-counters" });
  const endTurn = h(
    "button",
    {
      type: "button",
      id: "end-turn",
      class: "turn-control",
      disabled: true,
      onclick: (event) => {
        if (onEndTurn && isDeliberate(event)) {
          onEndTurn();
        }
      },
      onkeydown: (event) => {
        if (event.repeat) {
          event.preventDefault(); // a held Enter key must not click again
        }
      },
    },
    "End Turn",
  );
  const finishGame = h("button", { type: "button", id: "finish-game", class: "turn-control", disabled: true }, "Finish game");
  const sidebar = h(
    "aside",
    { class: "sidebar" },
    h("section", { class: "panel" }, h("h2", {}, "Players"), players),
    h("section", { class: "panel" }, h("h2", {}, "Game"), info),
    h("section", { class: "panel" }, h("h2", {}, "Turn"), counters, h("div", { class: "row" }, endTurn, finishGame)),
  );

  return {
    element: h(
      "div",
      { class: "game-room" },
      h("div", { class: "game-main" }, message, h("p", { class: "hint" }, "Test board for geometry and navigation. It is not game content."), boardView.element),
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
              h(
                "li",
                { class: p.active ? "active" : undefined },
                h("div", { class: "room-name" }, p.name),
                h("div", { class: "room-meta" }, p.detail, p.onTurn ? " · on turn" : "", p.active ? " · deciding" : ""),
              ),
            )
          : h("li", { class: "room-meta" }, "No players."),
      );
      replaceChildren(info, model.info.flatMap(([label, value]) => [h("dt", {}, label), h("dd", {}, value)]));
    },

    /** The turn panel and the persistent message; ``null`` when there is no turn to show. */
    setTurn(turn) {
      message.hidden = !turn;
      const text = turn ? `${turn.message} ${turn.mine ? turn.prompt : ""}`.trim() : "";
      if (message.textContent !== text) {
        message.textContent = text; // unchanged text is left alone, so it is not announced again
      }
      message.dataset.mine = String(Boolean(turn?.mine));
      counters.textContent = turn ? `Turn ${turn.turnNumber} · Round ${turn.roundNumber}` : "";
      endTurn.disabled = !turn?.canEndTurn;
    },

    focusBoard: () => boardView.focus(),
    destroy: () => boardView.destroy(),
  };
}
