// Lifecycle-driven navigation. The view shown is a pure function of the snapshot:
// no URL routing, no redirects, nothing to race with polling.

export const VIEW = Object.freeze({
  BOOTSTRAP: "bootstrap",
  RESTORING: "restoring",
  LOBBY: "lobby",
  GAME: "game",
  RESULTS: "results",
  FAULTED: "faulted",
  UNSUPPORTED: "unsupported",
});

const BY_LIFECYCLE = {
  lobby: VIEW.LOBBY,
  in_game: VIEW.GAME,
  results: VIEW.RESULTS,
  faulted: VIEW.FAULTED,
  closed: VIEW.BOOTSTRAP,
};

export function viewFor(snapshot) {
  if (!snapshot.session) {
    return VIEW.BOOTSTRAP;
  }
  const state = snapshot.game.state;
  if (!state) {
    return VIEW.RESTORING;
  }
  return BY_LIFECYCLE[state.lifecycle] || VIEW.UNSUPPORTED;
}
