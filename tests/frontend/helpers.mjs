// Shared fakes for the frontend tests: a scripted fetch, a manual clock, a fake storage.

export const BASE = "http://karak.test/";

/** A fetch that answers from a queue of scripted replies and records every request. */
export function scriptedFetch() {
  const calls = [];
  const replies = [];
  const fetchImpl = async (url, init = {}) => {
    calls.push({ url, method: init.method || "GET", headers: init.headers || {}, body: init.body });
    if (replies.length === 0) {
      throw new TypeError("no scripted reply left");
    }
    const next = replies.shift();
    if (next instanceof Error) {
      throw next;
    }
    if (typeof next === "function") {
      return next(url, init);
    }
    return next;
  };
  fetchImpl.calls = calls;
  fetchImpl.reply = (...items) => replies.push(...items);
  return fetchImpl;
}

export function json(status, body) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

export function noContent() {
  return new Response(null, { status: 204 });
}

export function errorReply(status, code, message = "", details) {
  return json(status, { error: { code, message: message || code, ...(details ? { details } : {}) } });
}

/** A manual clock: timers run only when the test says so. */
export function manualTimers() {
  let nextId = 1;
  const pending = new Map();
  return {
    setTimeout(fn, ms) {
      const id = nextId++;
      pending.set(id, { fn, ms });
      return id;
    },
    clearTimeout(id) {
      pending.delete(id);
    },
    get pendingCount() {
      return pending.size;
    },
    get delays() {
      return [...pending.values()].map((t) => t.ms);
    },
    /** Run the earliest pending timer. Returns false if none. */
    fire() {
      const first = pending.keys().next();
      if (first.done) {
        return false;
      }
      const { fn } = pending.get(first.value);
      pending.delete(first.value);
      fn();
      return true;
    },
  };
}

/** Let promise continuations run. */
export async function settle(times = 8) {
  for (let i = 0; i < times; i += 1) {
    await new Promise((resolve) => setImmediate(resolve));
  }
}

export function fakeStorage() {
  const data = new Map();
  return {
    data,
    getItem: (key) => (data.has(key) ? data.get(key) : null),
    setItem: (key, value) => data.set(key, String(value)),
    removeItem: (key) => data.delete(key),
  };
}

export function brokenStorage() {
  const fail = () => {
    throw new Error("storage blocked");
  };
  return { getItem: fail, setItem: fail, removeItem: fail };
}

export const GAME_ID = "a".repeat(32);

export function projection(revision, overrides = {}) {
  return {
    game_id: GAME_ID,
    revision,
    lifecycle: "lobby",
    participation_mode: "multiplayer",
    engine_id: "placeholder",
    room: { name: "Hana's game", code: "ABCDEF" },
    self: { participant_id: "p-1", display_name: "Hana", is_host: true, owned_player_ids: [] },
    participants: [{ participant_id: "p-1", display_name: "Hana", is_host: true, owned_player_ids: [] }],
    seats: [],
    permissions: {},
    available_commands: [],
    start_readiness: { ready: false, blockers: [] },
    fault: null,
    game: null,
    results: null,
    ...overrides,
  };
}

export function admission(revision = 0, overrides = {}) {
  return {
    game_id: GAME_ID,
    participant_token: "TOKEN-SECRET-VALUE",
    participant: { participant_id: "p-1", display_name: "Hana", is_host: true },
    participation_mode: "multiplayer",
    room_code: "ABCDEF",
    room_name: "Hana's game",
    lifecycle: "lobby",
    revision,
    ...overrides,
  };
}

export const SESSION = Object.freeze({
  gameId: GAME_ID,
  token: "TOKEN-SECRET-VALUE",
  participantId: "p-1",
  displayName: "Hana",
  participationMode: "multiplayer",
});
