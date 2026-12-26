// Phase 2: who plays. The view is built once and updated in place, so typing is never
// interrupted by a poll. What may be done is decided by the server (see lobby-model.js).

import { NAME_MAX_LENGTH } from "../controller.js";
import { lobbyModel } from "../lobby-model.js";
import { h, replaceChildren } from "./dom.js";

export function createLobbyView({ controller }) {
  let nodes = null;
  let rendered = {};
  let latest = null;

  /** Rebuild a list only when its content changed, so an open choice is not disturbed. */
  function renderIfChanged(name, content, build) {
    const key = JSON.stringify(content);
    if (rendered[name] !== key) {
      rendered[name] = key;
      build();
    }
  }

  async function add() {
    if (!latest || !latest.canAdd) {
      return;
    }
    const name = nodes.name.value;
    if (await controller.addPlayer(name)) {
      // Keep anything typed while the request was under way.
      if (nodes && nodes.name.value === name) {
        nodes.name.value = "";
      }
    }
    nodes?.name.focus();
  }

  function ownerChoice(player, model) {
    const select = h(
      "select",
      { class: "seat-owner", "aria-label": `Who controls ${player.name}` },
      h("option", { value: "" }, "Unassigned"),
      model.participants.map((p) => h("option", { value: p.id }, p.name)),
    );
    select.value = player.ownerId || "";
    select.addEventListener("change", async () => {
      if (!(await controller.setSeatOwner(player.id, select.value))) {
        select.value = player.ownerId || "";
      }
    });
    return select;
  }

  function playerItem(player, model) {
    return h(
      "li",
      { "data-player-id": player.id },
      h(
        "div",
        {},
        h("div", { class: "room-name" }, player.name),
        h("div", { class: "room-meta" }, `seat ${player.id}`, model.multiplayer ? ` · ${player.ownerName || "unassigned"}` : ""),
      ),
      h(
        "div",
        { class: "seat-controls" },
        model.showAssign ? ownerChoice(player, model) : null,
        model.showRemove
          ? h("button", { type: "button", class: "secondary remove-player", "aria-label": `Remove ${player.name}`, onclick: () => controller.removePlayer(player.id) }, "Remove")
          : null,
      ),
    );
  }

  return {
    mount(container) {
      nodes = {
        info: h("dl", { class: "facts", id: "lobby-info" }),
        players: h("ul", { class: "rooms", id: "lobby-players" }),
        noPlayers: h("p", { class: "hint", id: "no-players" }, "No players yet."),
        name: h("input", { id: "player-name", type: "text", maxlength: NAME_MAX_LENGTH, autocomplete: "off", placeholder: "Player name" }),
        add: h("button", { id: "add-player", type: "button", onclick: () => add() }, "Add Player"),
        participantsPanel: h("section", { class: "panel", id: "participants-panel" }),
        participants: h("ul", { class: "rooms", id: "participants" }),
        start: h("button", { id: "start-game", type: "button", onclick: () => controller.startGame() }, "Start Game"),
        readiness: h("p", { class: "hint", id: "readiness", role: "status" }),
        blockers: h("ul", { class: "blockers", id: "blockers" }),
      };
      nodes.name.addEventListener("keydown", (event) => {
        if (event.key === "Enter") {
          add();
        }
      });
      nodes.addForm = h("div", { id: "add-form" }, h("label", { for: "player-name" }, "New player"), h("div", { class: "row" }, nodes.name, nodes.add));
      nodes.participantsPanel.append(h("h2", {}, "Connected participants"), nodes.participants);
      rendered = {};

      container.append(
        h("h2", { id: "phase-title" }, "Lobby"),
        h("section", { class: "panel" }, nodes.info),
        nodes.participantsPanel,
        h("section", { class: "panel" }, h("h2", {}, "Players"), nodes.players, nodes.noPlayers, nodes.addForm),
        h("section", { class: "panel" }, nodes.start, nodes.readiness, nodes.blockers),
        h("div", { class: "row" }, h("button", { id: "forget-game", class: "secondary", type: "button", onclick: () => controller.forgetSession() }, "Stop following this game in this tab")),
      );
    },

    update(snapshot) {
      const model = nodes && lobbyModel(snapshot);
      if (!model) {
        return;
      }
      latest = model;
      renderIfChanged("info", model.info, () => {
        replaceChildren(nodes.info, model.info.flatMap(([label, value]) => [h("dt", {}, label), h("dd", {}, value)]));
      });
      renderIfChanged("players", [model.players, model.participants, model.showAssign, model.showRemove], () => {
        replaceChildren(nodes.players, model.players.map((player) => playerItem(player, model)));
      });
      renderIfChanged("participants", model.participants, () => {
        replaceChildren(
          nodes.participants,
          model.participants.map((p) =>
            h(
              "li",
              {},
              h("div", {}, h("div", { class: "room-name" }, p.name), h("div", { class: "room-meta" }, [p.isHost ? "host" : "guest", p.isSelf ? "you" : null, `${p.seatCount} seat(s)`].filter(Boolean).join(" · "))),
            ),
          ),
        );
      });
      renderIfChanged("blockers", model.blockers, () => {
        replaceChildren(nodes.blockers, model.blockers.map((message) => h("li", {}, message)));
      });

      nodes.participantsPanel.hidden = !model.multiplayer;
      nodes.noPlayers.hidden = model.players.length > 0;
      nodes.addForm.hidden = !model.showAdd;
      nodes.add.disabled = !model.canAdd;
      for (const control of nodes.players.querySelectorAll("button, select")) {
        control.disabled = model.busy;
      }
      nodes.start.hidden = !model.showStart;
      nodes.start.disabled = !model.canStart;
      nodes.readiness.textContent = model.ready
        ? model.showStart
          ? "Ready to start."
          : "Ready. Waiting for the host to start."
        : "Not ready to start yet:";
    },

    destroy() {
      nodes = null;
      latest = null;
    },
  };
}
