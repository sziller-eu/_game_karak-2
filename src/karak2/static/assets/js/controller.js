// Application flows that are not about drawing: create, join, restore, leave, refresh.
// No DOM here, so Node can test it. The server decides everything that matters; the
// checks below only spare the user a pointless round trip.

import { ApiError } from "./api.js";
import { describeError, SESSION_LOST_TEXT } from "./messages.js";
import { END_TURN } from "./turn-model.js";

export const NAME_MAX_LENGTH = 64;
export const ROOM_CODE_LENGTH = 6;

// Other 403 answers (for example host_only) say nothing about the credential itself.
const LOST_CREDENTIAL = new Set(["missing_credential", "invalid_credential"]);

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

  /**
   * One change to the followed game, made against the applied revision. The reply's revision is
   * only *received*: what is shown changes when the poller applies the next projection.
   */
  async function mutate(send) {
    const { session, game, pending } = store.getState();
    // Not while a change is in flight, or while a newer state is known than the one shown.
    if (!session || pending || game.appliedRevision === null || store.needsRefresh()) {
      return false;
    }
    const current = () => store.getState().session?.gameId === session.gameId;
    store.setPending(true);
    store.setNotice(null);
    try {
      const reply = await send({ gameId: session.gameId, token: session.token, revision: game.appliedRevision });
      if (!current()) {
        return false;
      }
      store.observeRevision(reply.revision);
      return true;
    } catch (error) {
      if (!current()) {
        return false;
      }
      if (error instanceof ApiError && LOST_CREDENTIAL.has(error.code)) {
        controller.handleSessionLost();
        return false;
      }
      if (error instanceof ApiError && error.currentRevision !== null) {
        store.observeRevision(error.currentRevision);
      }
      fail(error);
      return false;
    } finally {
      store.setPending(false);
      // Success or not, ask the server what is true now.
      poller.kick();
    }
  }

  const controller = {
    /** An empty name leaves the naming to the server. */
    addPlayer(rawName) {
      const displayName = String(rawName ?? "").trim();
      return mutate((target) => api.addSeat({ ...target, displayName }));
    },

    removePlayer(playerId) {
      return mutate((target) => api.removeSeat({ ...target, playerId }));
    },

    /** Give a seat to ``participantId``, or free it when that is empty. */
    setSeatOwner(playerId, participantId) {
      const seat = store.getState().game.state?.seats.find((s) => s.player_id === playerId);
      if (!seat) {
        return Promise.resolve(false);
      }
      if (!participantId) {
        return mutate((target) => api.unassignSeat({ ...target, playerId }));
      }
      // Choosing another owner for an owned seat is the explicit reassignment the server asks for.
      const reassign = seat.owner_participant_id !== null;
      return mutate((target) => api.assignSeat({ ...target, playerId, participantId, reassign }));
    },

    /** Answer the pending decision. Only the server's next state shows what it changed. */
    choose({ command, payload }) {
      return mutate((target) => api.sendCommand({ ...target, command, payload }));
    },

    endTurn() {
      return controller.choose({ command: END_TURN });
    },

    startGame() {
      return mutate((target) => api.startGame(target));
    },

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
  return controller;
}
