// Composition root: builds the pieces once and connects them.
//
//   server --api--> poller --applyState--> store --subscribe--> render --> view
//   user  --view--> controller --api/store/poller

import { createApi } from "./api.js";
import { createController } from "./controller.js";
import { createLoop } from "./loop.js";
import { VIEW, viewFor } from "./navigation.js";
import { createPoller } from "./poller.js";
import { createSessionStore } from "./session.js";
import { createStore } from "./store.js";
import { createBootstrapView } from "./views/bootstrap.js";
import { h } from "./views/dom.js";
import { createGameView } from "./views/game.js";
import { createLobbyView } from "./views/lobby.js";
import { PLACEHOLDERS, createPlaceholderView } from "./views/placeholder.js";

const STATUS_TEXT = {
  connecting: "Connecting…",
  online: "Connected",
  offline: "Server unreachable — retrying",
};

function pickStorage() {
  try {
    const probe = "karak2.probe";
    globalThis.sessionStorage.setItem(probe, "1");
    globalThis.sessionStorage.removeItem(probe);
    return globalThis.sessionStorage;
  } catch (_) {
    const memory = new Map();
    return {
      getItem: (key) => (memory.has(key) ? memory.get(key) : null),
      setItem: (key, value) => memory.set(key, String(value)),
      removeItem: (key) => memory.delete(key),
    };
  }
}

const store = createStore();
const api = createApi({ onConnection: (ok) => store.setConnection(ok ? "online" : "offline") });
const sessions = createSessionStore(pickStorage());
let controller = null;
const poller = createPoller({ api, store, onSessionLost: (error) => controller.handleSessionLost(error) });
controller = createController({ api, store, sessions, poller });
const roomsLoop = createLoop({ task: () => controller.refresh(), intervalMs: 3000, retryMs: 5000 });

// -- shell: header, status, notice, and the current view --------------------------------

const root = document.getElementById("app");
const status = h("span", { class: "status", id: "connection-status", role: "status" });
const notice = h("div", { class: "notice", id: "notice", role: "alert", hidden: true });
const viewHost = h("main", { id: "view" });
root.replaceChildren(h("header", { class: "app-header" }, h("h1", {}, "Karak 2"), status), notice, viewHost);

function createView(key) {
  if (key === VIEW.BOOTSTRAP) {
    return createBootstrapView({ controller, store });
  }
  if (key === VIEW.LOBBY) {
    return createLobbyView({ controller });
  }
  if (key === VIEW.GAME) {
    return createGameView({ controller });
  }
  return createPlaceholderView({ ...(PLACEHOLDERS[key] || PLACEHOLDERS.unsupported), controller });
}

let current = { key: null, view: null };

function render(snapshot) {
  const key = viewFor(snapshot);
  if (key !== current.key) {
    if (current.view) {
      current.view.destroy();
    }
    viewHost.replaceChildren();
    current = { key, view: createView(key) };
    current.view.mount(viewHost);
    if (key === VIEW.BOOTSTRAP) {
      roomsLoop.start();
    } else {
      roomsLoop.stop();
    }
    document.title = key === VIEW.BOOTSTRAP ? "Karak 2" : `Karak 2 – ${key}`;
  }
  current.view.update(snapshot);

  status.textContent = STATUS_TEXT[snapshot.connection] || "";
  status.dataset.state = snapshot.connection;
  if (snapshot.notice) {
    notice.hidden = false;
    notice.dataset.kind = snapshot.notice.kind;
    notice.textContent = snapshot.notice.text;
  } else {
    notice.hidden = true;
    notice.textContent = "";
  }
}

// Coalesce bursts of store changes into one render.
let renderQueued = false;
store.subscribe(() => {
  if (!renderQueued) {
    renderQueued = true;
    queueMicrotask(() => {
      renderQueued = false;
      render(store.getState());
    });
  }
});

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") {
    poller.kick();
  }
});

// A sanitised read-only view for development and browser tests. It never contains the token.
globalThis.__karak2 = {
  snapshot() {
    const { session, ...rest } = store.getState();
    return JSON.parse(JSON.stringify({ ...rest, session: session ? { ...session, token: undefined } : null }));
  },
};

controller.restore();
render(store.getState());
