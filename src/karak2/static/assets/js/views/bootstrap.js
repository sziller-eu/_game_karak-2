// Phase 1: who am I, create a game, find and join one.
//
// The view is built once and updated in place, so typing is never interrupted by a
// poll. Creation controls follow what the server says this client may do; the page
// never assumes a creation policy.

import { NAME_MAX_LENGTH, normalizeRoomCode, validateName } from "../controller.js";
import { h, replaceChildren } from "./dom.js";

export function createBootstrapView({ controller, store }) {
  let nodes = null;
  let renderedRooms = null;

  function name() {
    return validateName(nodes.name.value);
  }

  function create(participationMode) {
    controller.createGame({ participationMode, displayName: nodes.name.value, roomName: nodes.roomName.value });
  }

  function join(roomCode) {
    controller.joinRoom({ roomCode, displayName: nodes.name.value });
  }

  function roomItem(room) {
    return h(
      "li",
      {},
      h(
        "div",
        {},
        h("div", { class: "room-name" }, room.room_name),
        h("div", { class: "room-meta" }, `Host ${room.host_display_name} · ${room.participant_count} of ${room.capacity} players · code `, h("span", { class: "room-code" }, room.room_code)),
      ),
      h("button", { type: "button", class: "join-room", "data-room-code": room.room_code, onclick: () => join(room.room_code) }, "Join"),
    );
  }

  return {
    mount(container) {
      nodes = {
        name: h("input", { id: "display-name", type: "text", maxlength: NAME_MAX_LENGTH, autocomplete: "off", placeholder: "Your name" }),
        nameHint: h("p", { class: "hint", id: "name-hint" }),
        roomName: h("input", { id: "room-name", type: "text", maxlength: NAME_MAX_LENGTH, autocomplete: "off", placeholder: "e.g. Friday night" }),
        hotseat: h("button", { id: "create-hotseat", type: "button", onclick: () => create("hotseat") }, "Create Hotseat Game"),
        multiplayer: h("button", { id: "create-multiplayer", type: "button", onclick: () => create("multiplayer") }, "Create Multiplayer Game"),
        createHint: h("p", { class: "hint", id: "create-hint" }),
        rooms: h("ul", { class: "rooms", id: "rooms" }),
        roomsHint: h("p", { class: "hint", id: "rooms-hint" }),
        code: h("input", { id: "room-code", type: "text", maxlength: 16, autocomplete: "off", placeholder: "Room code" }),
        joinCode: h("button", { id: "join-code", type: "button", onclick: () => join(nodes.code.value) }, "Join"),
      };
      nodes.name.value = controller.savedName();
      nodes.name.addEventListener("input", () => {
        controller.setName(nodes.name.value);
        this.update(store.getState());
      });
      nodes.code.addEventListener("input", () => this.update(store.getState()));
      for (const input of [nodes.name, nodes.roomName, nodes.code]) {
        input.addEventListener("keydown", (event) => {
          if (event.key === "Enter" && input === nodes.code && !nodes.joinCode.disabled) {
            join(nodes.code.value);
          }
        });
      }

      container.append(
        h("section", { class: "panel" }, h("h2", {}, "Who are you?"), h("label", { for: "display-name" }, "Your name"), nodes.name, nodes.nameHint),
        h(
          "section",
          { class: "panel" },
          h("h2", {}, "Start a game"),
          h("label", { for: "room-name" }, "Room name (optional, multiplayer only)"),
          nodes.roomName,
          h("div", { class: "row" }, nodes.hotseat, nodes.multiplayer),
          h("p", { class: "hint" }, "Hotseat: everyone plays on this device. Multiplayer: others join with the room code."),
          nodes.createHint,
        ),
        h(
          "section",
          { class: "panel" },
          h("h2", {}, "Join a game"),
          nodes.rooms,
          nodes.roomsHint,
          h("label", { for: "room-code" }, "Or enter a room code"),
          h("div", { class: "row" }, nodes.code, nodes.joinCode),
        ),
      );
      renderedRooms = null;
    },

    update(snapshot) {
      if (!nodes) {
        return;
      }
      const nameOk = name().valid;
      const caps = snapshot.capabilities;
      const mayCreate = Boolean(caps && caps.canCreateGames === true);
      const busy = snapshot.pending;

      nodes.nameHint.textContent = nameOk ? "" : "Enter your name (1 to 64 characters) to create or join a game.";
      nodes.hotseat.disabled = busy || !nameOk || !mayCreate;
      nodes.multiplayer.disabled = busy || !nameOk || !mayCreate;
      if (caps === null) {
        nodes.createHint.textContent = snapshot.connection === "offline" ? "Waiting for the server…" : "Checking what this server allows…";
      } else if (!mayCreate) {
        nodes.createHint.textContent = "This server does not let this device create games. You can still join an open game below.";
      } else {
        nodes.createHint.textContent = "";
      }

      const key = JSON.stringify(snapshot.rooms);
      if (key !== renderedRooms) {
        renderedRooms = key;
        replaceChildren(nodes.rooms, snapshot.rooms.map(roomItem));
      }
      for (const button of nodes.rooms.querySelectorAll("button.join-room")) {
        button.disabled = busy || !nameOk;
      }
      if (!snapshot.roomsLoaded) {
        nodes.roomsHint.textContent = "Looking for open games…";
      } else if (snapshot.rooms.length === 0) {
        nodes.roomsHint.textContent = "No open multiplayer games right now. This list refreshes by itself.";
      } else {
        nodes.roomsHint.textContent = nameOk ? "" : "Enter your name above to join.";
      }
      nodes.joinCode.disabled = busy || !nameOk || normalizeRoomCode(nodes.code.value).length === 0;
    },

    destroy() {
      nodes = null;
    },
  };
}
