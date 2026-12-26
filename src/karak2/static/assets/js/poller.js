// The one polling controller: it keeps the applied state of the followed game current.
//
// Rules
//   * Always asks for "newer than appliedRevision", never "newer than receivedRevision".
//   * One request in flight at a time. A request that finishes after stop()/start() is
//     ignored (generation counter), so a late reply can never touch a newer session.
//   * kick() asks for a refresh as soon as possible (a revision was received elsewhere).
//   * 401/403: the credentials are no longer valid: stop and report once.
//   * Network errors and 5xx: back off and keep trying.

import { ApiError } from "./api.js";

export function createPoller({
  api,
  store,
  onSessionLost,
  intervalMs = 1500,
  maxBackoffMs = 10000,
  timers = { setTimeout: (fn, ms) => globalThis.setTimeout(fn, ms), clearTimeout: (id) => globalThis.clearTimeout(id) },
} = {}) {
  let generation = 0;
  let running = false;
  let inFlight = false;
  let kickRequested = false;
  let timer = null;
  let failures = 0;

  function clearTimer() {
    if (timer !== null) {
      timers.clearTimeout(timer);
      timer = null;
    }
  }

  function schedule(delay) {
    clearTimer();
    if (!running) {
      return;
    }
    const mine = generation;
    timer = timers.setTimeout(() => {
      timer = null;
      if (mine === generation && running) {
        tick(mine);
      }
    }, delay);
  }

  async function tick(mine) {
    if (inFlight) {
      kickRequested = true;
      return;
    }
    const { session, game } = store.getState();
    if (!session) {
      running = false;
      return;
    }
    inFlight = true;
    let nextDelay = intervalMs;
    try {
      const projection = await api.state({
        gameId: session.gameId,
        token: session.token,
        sinceRevision: game.appliedRevision,
      });
      if (mine !== generation) {
        return;
      }
      failures = 0;
      if (projection !== null) {
        store.applyState(projection);
      }
    } catch (error) {
      if (mine !== generation) {
        return;
      }
      if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
        running = false;
        generation += 1;
        clearTimer();
        onSessionLost(error);
        return;
      }
      failures += 1;
      nextDelay = Math.min(maxBackoffMs, intervalMs * 2 ** Math.min(failures, 5));
    } finally {
      inFlight = false;
    }
    if (mine !== generation || !running) {
      return;
    }
    const again = kickRequested || (failures === 0 && store.needsRefresh());
    kickRequested = false;
    schedule(again ? 0 : nextDelay);
  }

  return {
    start() {
      generation += 1;
      running = true;
      failures = 0;
      kickRequested = false;
      clearTimer();
      schedule(0);
    },

    stop() {
      running = false;
      generation += 1;
      kickRequested = false;
      clearTimer();
    },

    /** A newer revision may exist: refresh now (after the request in flight, if any). */
    kick() {
      if (!running) {
        return;
      }
      if (inFlight) {
        kickRequested = true;
        return;
      }
      schedule(0);
    },

    get running() {
      return running;
    },
  };
}
