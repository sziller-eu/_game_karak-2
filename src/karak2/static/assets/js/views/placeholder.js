// Placeholder views for the phases that arrive in later stages. They show what the
// server says (a development panel), and the one way out: stop following this game
// in this tab. No phase-specific controls exist yet.

import { h, replaceChildren } from "./dom.js";

function fact(label, value) {
  return [h("dt", {}, label), h("dd", {}, value === null || value === undefined || value === "" ? "–" : String(value))];
}

export function createPlaceholderView({ title, blurb, controller }) {
  let body = null;

  return {
    mount(container) {
      body = h("div", { class: "panel", id: "phase-body" });
      container.append(h("h2", { id: "phase-title" }, title), h("p", { class: "hint" }, blurb), body);
    },

    update(snapshot) {
      if (!body) {
        return;
      }
      const { session, game } = snapshot;
      const state = game.state;
      const rows = [
        ...fact("Lifecycle", state ? state.lifecycle : "waiting for the first state"),
        ...fact("Mode", state ? state.participation_mode : session && session.participationMode),
        ...fact("Room", state && state.room ? `${state.room.name}${state.room.code ? ` (${state.room.code})` : ""}` : null),
        ...fact("You", state ? `${state.self.display_name}${state.self.is_host ? " (host)" : ""}` : session && session.displayName),
        ...fact("Participants", state ? state.participants.map((p) => p.display_name).join(", ") : null),
        ...fact("Applied revision", game.appliedRevision),
        ...fact("Received revision", game.receivedRevision),
      ];
      if (state && state.results) {
        rows.push(...fact("Outcome", state.results.reason));
      }
      replaceChildren(
        body,
        h("dl", {}, rows),
        h("div", { class: "row" }, h("button", { id: "forget-game", class: "secondary", type: "button", onclick: () => controller.forgetSession() }, "Stop following this game in this tab")),
        h("p", { class: "hint" }, "Development information (the access token is never shown):"),
        h("pre", { class: "dev", id: "dev-state" }, state ? JSON.stringify(state, null, 2) : "(no state yet)"),
      );
    },

    destroy() {
      body = null;
    },
  };
}

export const PLACEHOLDERS = {
  restoring: { title: "Reconnecting…", blurb: "Restoring this tab's game from the server." },
  lobby: { title: "Lobby", blurb: "Placeholder: the lobby (seats, readiness, start) is built in the next stage." },
  game: { title: "Game", blurb: "Placeholder: the game page (turns, controls, board viewport) is built in a later stage." },
  results: { title: "Results", blurb: "Placeholder: the results page is built in a later stage." },
  faulted: { title: "This game cannot continue", blurb: "The server reports that the game hit an internal error." },
  unsupported: { title: "Unknown game state", blurb: "This page does not know the state the server reported." },
};
