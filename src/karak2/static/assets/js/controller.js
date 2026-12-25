// Application flows that are not about drawing: create, join, restore, leave, refresh.
// No DOM here, so Node can test it. The server decides everything that matters; the
// checks below only spare the user a pointless round trip.

import { ApiError } from "./api.js";
import { describeError, SESSION_LOST_TEXT } from "./messages.js";

export const NAME_MAX_LENGTH = 64;
export const ROOM_CODE_LENGTH = 6;

// Control characters are refused by the server too.
// eslint-disable-next-line no-control-regex
const CONTROL_CHARACTERS = /[\u0000-\u001f\u007f-\u009f]/;

export function validateName(raw) {
  const value = String(raw ?? "").trim();
  return { value, valid: value.length >= 1 && value.length <= NAME_MAX_LENGTH && !CONTROL_CHARACTERS.test(value) };
}

export function normalizeRoomCode(raw) {
  return String(raw ?? "").replace(/[\s-]+/g, "").toUpperCase();
}

export function createController({ api, store, sessions, poller }) {
  function fail(error) {
    store.setNotice({ kind: "error", text: describeError(error) });
  }

  function enterGame(admission, participationMode) {
    const session = {
      gameId: admission.game_id,
      token: admission.participant_token,
      participantId: admission.participant.participant_id,
      displayName: admission.participant.display_name,
      participationMode: admission.participation_mode || participationMode,
    };
    sessions.save(session);
    // The admission reply reports a revision. It is only *received*: the state is applied
    // once the first projection arrives, and that decides where the user lands.
    store.beginGame(session, admission.revision);
    poller.start();
  }

  async function submit(work) {
    if (store.getState().pending) {
      return false;
    }
    store.setPending(true);
    store.setNotice(null);
    try {
      await work();
      return true;
    } catch (error) {
      fail(error);
      if (error instanceof ApiError && error.code === "creation_not_permitted") {
        store.setCapabilities({ canCreateGames: false });
      }
      return false;
    } finally {
      store.setPending(false);
    }
  }

  return {
    /** Refresh what the server allows and the open rooms. False when the server was unreachable. */
    async refresh() {
      const [capabilities, rooms] = await Promise.allSettled([api.capabilities(), api.joinableRooms()]);
      if (capabilities.status === "fulfilled") {
        store.setCapabilities({ canCreateGames: capabilities.value.can_create_games === true });
      }
      if (rooms.status === "fulfilled") {
        store.setRooms(rooms.value);
      }
      const failed = [capabilities, rooms].filter((r) => r.status === "rejected");
      const blocking = failed.find((r) => r.reason instanceof ApiError && !r.reason.isTransient);
      if (blocking) {
        // e.g. application authentication required: tell the user once, in words.
        store.setNotice({ kind: "error", text: describeError(blocking.reason) });
      }
      return failed.length === 0;
    },

    createGame({ participationMode, displayName, roomName }) {
      const name = validateName(displayName);
      const capabilities = store.getState().capabilities;
      if (!name.valid) {
        store.setNotice({ kind: "error", text: describeError({ code: "invalid_display_name" }) });
        return Promise.resolve(false);
      }
      if (!capabilities || capabilities.canCreateGames !== true) {
        store.setNotice({ kind: "error", text: describeError({ code: "creation_not_permitted" }) });
        return Promise.resolve(false);
      }
      const label = participationMode === "multiplayer" ? String(roomName ?? "").trim() : "";
      return submit(async () => {
        const admission = await api.createGame({ participationMode, displayName: name.value, roomName: label });
        enterGame(admission, participationMode);
      });
    },

    joinRoom({ roomCode, displayName }) {
      const name = validateName(displayName);
      if (!name.valid) {
        store.setNotice({ kind: "error", text: describeError({ code: "invalid_display_name" }) });
        return Promise.resolve(false);
      }
      const code = normalizeRoomCode(roomCode);
      if (code.length !== ROOM_CODE_LENGTH) {
        store.setNotice({ kind: "error", text: describeError({ code: "invalid_room_code" }) });
        return Promise.resolve(false);
      }
      return submit(async () => {
        const admission = await api.joinGame({ roomCode: code, displayName: name.value });
        enterGame(admission, "multiplayer");
      });
    },

    /** After a page load: pick up this tab's game, if it has one. */
    restore() {
      const session = sessions.load();
      if (!session) {
        return false;
      }
      store.beginGame(session, null);
      poller.start();
      return true;
    },

    /** The server no longer accepts this tab's credentials. */
    handleSessionLost() {
      poller.stop();
      sessions.clear();
      store.endGame({ kind: "error", text: SESSION_LOST_TEXT });
    },

    /** Deliberately stop following the game in this tab. The game itself is not affected. */
    forgetSession() {
      poller.stop();
      sessions.clear();
      store.endGame({
        kind: "info",
        text: "This tab no longer follows that game. Its access token was discarded here; the game itself was not changed.",
      });
    },

    setName(name) {
      sessions.saveName(name);
    },

    savedName() {
      return sessions.loadName();
    },
  };
}
