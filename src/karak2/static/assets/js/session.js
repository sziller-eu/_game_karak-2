// Tab-scoped participant credentials.
//
// The game id and participant token live in sessionStorage: one entry per browser tab,
// never shared with other tabs (browser-wide storage would let two participants in one browser
// overwrite each other). Closing the tab forgets the credential; recovery of a lost
// credential is not supported yet.
//
// KNOWN LIMIT: browsers copy sessionStorage when a tab is duplicated or opened from
// another with a link. A duplicated tab therefore holds the SAME membership. Independent
// participants must each create or join their own membership in their own tab.

const SESSION_KEY = "karak2.session";
const NAME_KEY = "karak2.display_name";

function isText(value) {
  return typeof value === "string" && value.length > 0;
}

export function createSessionStore(storage) {
  // If storage is unavailable (blocked, private mode) the session still works for this
  // page's lifetime; it just cannot survive a reload.
  const memory = new Map();

  function read(key) {
    try {
      const value = storage.getItem(key);
      return value === null ? (memory.get(key) ?? null) : value;
    } catch (_) {
      return memory.get(key) ?? null;
    }
  }

  function write(key, value) {
    memory.set(key, value);
    try {
      storage.setItem(key, value);
    } catch (_) {
      // keep the in-memory copy only
    }
  }

  function remove(key) {
    memory.delete(key);
    try {
      storage.removeItem(key);
    } catch (_) {
      // nothing to do
    }
  }

  return {
    load() {
      const raw = read(SESSION_KEY);
      if (raw === null) {
        return null;
      }
      try {
        const value = JSON.parse(raw);
        if (value && isText(value.gameId) && isText(value.token) && isText(value.participantId)) {
          return {
            gameId: value.gameId,
            token: value.token,
            participantId: value.participantId,
            displayName: typeof value.displayName === "string" ? value.displayName : "",
            participationMode: value.participationMode === "hotseat" ? "hotseat" : "multiplayer",
          };
        }
      } catch (_) {
        // fall through: a damaged entry is discarded
      }
      remove(SESSION_KEY);
      return null;
    },

    save(session) {
      write(SESSION_KEY, JSON.stringify(session));
    },

    clear() {
      remove(SESSION_KEY);
    },

    loadName() {
      return read(NAME_KEY) || "";
    },

    saveName(name) {
      write(NAME_KEY, name);
    },
  };
}
