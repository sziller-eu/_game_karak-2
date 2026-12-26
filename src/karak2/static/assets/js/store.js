// The one client-side state store.
//
// Two revisions are tracked per game and must never be confused:
//
//   receivedRevision  the highest revision ANY server response has mentioned
//                     (a state projection, a create/join reply, a conflict error, ...)
//   appliedRevision   the revision of the state projection actually stored here and shown
//
// Only an accepted state projection moves appliedRevision. A reply to some other request
// can raise receivedRevision, which tells the poller a refresh is owed, but it can never
// make the client believe it has seen a state it has not. Polling always asks
// "anything newer than appliedRevision?".

const EMPTY_GAME = Object.freeze({ receivedRevision: null, appliedRevision: null, state: null });

export function createStore() {
  let snapshot = {
    connection: "connecting", // connecting | online | offline
    capabilities: null, // null until known, then { canCreateGames }
    rooms: [],
    roomsLoaded: false,
    notice: null, // { kind: "error" | "info", text }
    pending: false, // a create, join or lobby request is in flight
    session: null,
    game: EMPTY_GAME,
  };
  const listeners = new Set();

  function update(changes) {
    snapshot = { ...snapshot, ...changes };
    for (const listener of [...listeners]) {
      listener(snapshot);
    }
  }

  return {
    getState: () => snapshot,

    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },

    setConnection(connection) {
      if (snapshot.connection !== connection) {
        update({ connection });
      }
    },

    setCapabilities(capabilities) {
      update({ capabilities });
    },

    setRooms(rooms) {
      update({ rooms, roomsLoaded: true });
    },

    setNotice(notice) {
      update({ notice });
    },

    setPending(pending) {
      if (snapshot.pending !== pending) {
        update({ pending });
      }
    },

    /** Start following a game. ``admissionRevision`` is what the create/join reply reported. */
    beginGame(session, admissionRevision = null) {
      const received = Number.isInteger(admissionRevision) ? admissionRevision : null;
      update({ session, notice: null, game: { receivedRevision: received, appliedRevision: null, state: null } });
    },

    /** Stop following the game and forget everything about it. */
    endGame(notice = null) {
      update({ session: null, notice, game: EMPTY_GAME });
    },

    /** Record a revision seen in a response that is NOT an accepted state projection. */
    observeRevision(revision) {
      if (!snapshot.session || !Number.isInteger(revision) || revision < 0) {
        return;
      }
      const received = snapshot.game.receivedRevision;
      if (received === null || revision > received) {
        update({ game: { ...snapshot.game, receivedRevision: revision } });
      }
    },

    /**
     * Offer a state projection. Returns true only if it was applied.
     * Rejected: no game followed, a different game, or not newer than what is applied
     * (a late, out-of-order or repeated response).
     */
    applyState(projection) {
      const { session, game } = snapshot;
      if (!session || !projection || projection.game_id !== session.gameId || !Number.isInteger(projection.revision)) {
        return false;
      }
      const received = game.receivedRevision === null ? projection.revision : Math.max(game.receivedRevision, projection.revision);
      if (game.appliedRevision !== null && projection.revision <= game.appliedRevision) {
        if (received !== game.receivedRevision) {
          update({ game: { ...game, receivedRevision: received } });
        }
        return false;
      }
      update({ game: { receivedRevision: received, appliedRevision: projection.revision, state: projection } });
      return true;
    },

    /** A newer revision is known than the one shown, so a refresh is owed. */
    needsRefresh() {
      const { receivedRevision, appliedRevision } = snapshot.game;
      return receivedRevision !== null && (appliedRevision === null || receivedRevision > appliedRevision);
    },
  };
}
