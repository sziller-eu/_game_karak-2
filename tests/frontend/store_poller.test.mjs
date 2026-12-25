import assert from "node:assert/strict";
import test from "node:test";

import { ApiError, createApi } from "../../src/karak2/static/assets/js/api.js";
import { createPoller } from "../../src/karak2/static/assets/js/poller.js";
import { createStore } from "../../src/karak2/static/assets/js/store.js";
import { BASE, GAME_ID, SESSION, errorReply, json, manualTimers, noContent, projection, scriptedFetch, settle } from "./helpers.mjs";

function followed(admissionRevision = 0) {
  const store = createStore();
  store.beginGame(SESSION, admissionRevision);
  return store;
}

// -- received and applied revisions ------------------------------------------------------------

test("a create or join reply is a received revision, never an applied one", () => {
  const store = followed(7);

  assert.deepEqual(
    { received: store.getState().game.receivedRevision, applied: store.getState().game.appliedRevision, state: store.getState().game.state },
    { received: 7, applied: null, state: null },
  );
  assert.equal(store.needsRefresh(), true);
});

test("only an accepted state projection moves the applied revision", () => {
  const store = followed(0);

  store.observeRevision(9); // e.g. from a reply to some other request
  assert.equal(store.getState().game.appliedRevision, null);
  assert.equal(store.getState().game.receivedRevision, 9);

  assert.equal(store.applyState(projection(5)), true);
  assert.equal(store.getState().game.appliedRevision, 5);
  assert.equal(store.getState().game.receivedRevision, 9, "received stays ahead of applied until the state catches up");
  assert.equal(store.needsRefresh(), true);

  assert.equal(store.applyState(projection(9)), true);
  assert.equal(store.needsRefresh(), false);
});

test("received never goes backwards", () => {
  const store = followed(5);

  store.observeRevision(3);
  store.observeRevision(-1);
  store.observeRevision(1.5);
  store.observeRevision("9");

  assert.equal(store.getState().game.receivedRevision, 5);
});

test("a late or repeated state projection is not applied", () => {
  const store = followed(0);
  store.applyState(projection(6, { lifecycle: "in_game" }));

  assert.equal(store.applyState(projection(4, { lifecycle: "lobby" })), false, "older");
  assert.equal(store.applyState(projection(6, { lifecycle: "lobby" })), false, "same revision");
  assert.equal(store.getState().game.state.lifecycle, "in_game");
  assert.equal(store.getState().game.appliedRevision, 6);
});

test("a state for another game is never applied", () => {
  const store = followed(0);

  assert.equal(store.applyState(projection(3, { game_id: "b".repeat(32) })), false);
  assert.equal(store.getState().game.state, null);
});

test("nothing is applied when no game is followed", () => {
  const store = createStore();

  assert.equal(store.applyState(projection(1)), false);
  store.observeRevision(4);
  assert.equal(store.getState().game.receivedRevision, null);
});

test("ending a game forgets its revisions and state", () => {
  const store = followed(3);
  store.applyState(projection(3));

  store.endGame({ kind: "info", text: "bye" });
  store.beginGame({ ...SESSION, gameId: "c".repeat(32) }, 0);

  assert.deepEqual(store.getState().game, { receivedRevision: 0, appliedRevision: null, state: null });
});

test("right after a game ends nothing of it remains, so a stale state cannot be shown", () => {
  const store = followed(3);
  store.applyState(projection(3, { lifecycle: "in_game" }));

  store.endGame({ kind: "error", text: "gone" });

  const { session, game, notice } = store.getState();
  assert.equal(session, null);
  assert.deepEqual(game, { receivedRevision: null, appliedRevision: null, state: null });
  assert.equal(store.needsRefresh(), false);
  assert.equal(notice.text, "gone");
});

test("subscribers hear every change and can unsubscribe", () => {
  const store = createStore();
  const seen = [];
  const off = store.subscribe((s) => seen.push(s.connection));

  store.setConnection("online");
  store.setConnection("online"); // unchanged: no notification
  off();
  store.setConnection("offline");

  assert.deepEqual(seen, ["online"]);
});

// -- the polling controller -------------------------------------------------------------------------

function rig({ admissionRevision = 0 } = {}) {
  const fetchImpl = scriptedFetch();
  const timers = manualTimers();
  const store = followed(admissionRevision);
  const lost = [];
  const api = createApi({ fetchImpl, base: BASE });
  const poller = createPoller({ api, store, timers, intervalMs: 1000, maxBackoffMs: 8000, onSessionLost: (e) => lost.push(e) });
  return { fetchImpl, timers, store, poller, lost };
}

async function turn(r) {
  r.timers.fire();
  await settle();
}

const sinceOf = (call) => new URL(call.url).searchParams.get("since_revision");

test("the first request asks for the full state, then only for what is newer than applied", async () => {
  const r = rig();
  r.fetchImpl.reply(json(200, projection(2)), noContent(), json(200, projection(3)));
  r.poller.start();

  await turn(r);
  await turn(r);
  await turn(r);

  assert.deepEqual(r.fetchImpl.calls.map(sinceOf), [null, "2", "2"]);
  assert.equal(r.store.getState().game.appliedRevision, 3);
  r.poller.stop();
});

test("a revision learned elsewhere triggers an immediate refresh that still asks since APPLIED", async () => {
  const r = rig();
  r.fetchImpl.reply(json(200, projection(2)), json(200, projection(8)));
  r.poller.start();
  await turn(r);
  assert.deepEqual(r.timers.delays, [1000]);

  r.store.observeRevision(8); // a mutation reply said 8
  r.poller.kick();
  assert.deepEqual(r.timers.delays, [0], "the refresh is not delayed");
  await turn(r);

  assert.equal(sinceOf(r.fetchImpl.calls[1]), "2", "must ask since 2 (applied), not 8 (received)");
  assert.equal(r.store.getState().game.appliedRevision, 8);
  r.poller.stop();
});

test("if the refresh for a received revision fails, the view is not marked as caught up", async () => {
  const r = rig();
  r.fetchImpl.reply(json(200, projection(2)), new TypeError("offline"), json(200, projection(8)));
  r.poller.start();
  await turn(r);

  r.store.observeRevision(8);
  r.poller.kick();
  await turn(r); // fails

  assert.equal(r.store.getState().game.appliedRevision, 2);
  assert.equal(r.store.needsRefresh(), true);
  await turn(r); // retries, and since is still 2
  assert.equal(sinceOf(r.fetchImpl.calls[2]), "2");
  assert.equal(r.store.getState().game.appliedRevision, 8);
  r.poller.stop();
});

test("the next poll after a join still fetches the first state (the join revision is not applied)", async () => {
  const r = rig({ admissionRevision: 1 });
  r.fetchImpl.reply(json(200, projection(1)));
  r.poller.start();

  await turn(r);

  assert.equal(sinceOf(r.fetchImpl.calls[0]), null);
  assert.equal(r.store.getState().game.state.revision, 1);
  r.poller.stop();
});

test("a reply that arrives after stop() is ignored, so a late response cannot touch a newer session", async () => {
  const r = rig();
  let release;
  r.fetchImpl.reply(() => new Promise((resolve) => (release = () => resolve(json(200, projection(5))))));
  r.poller.start();
  r.timers.fire();
  await settle();

  r.poller.stop();
  r.store.endGame(null);
  r.store.beginGame({ ...SESSION, gameId: "d".repeat(32), token: "NEW" }, 0);
  release();
  await settle();

  assert.equal(r.store.getState().game.state, null);
  assert.equal(r.timers.pendingCount, 0, "a stopped poller schedules nothing");
});

test("a second poller start discards the first generation's in-flight reply", async () => {
  const r = rig();
  let release;
  r.fetchImpl.reply(() => new Promise((resolve) => (release = () => resolve(json(200, projection(5))))), json(200, projection(2)));
  r.poller.start();
  r.timers.fire();
  await settle();

  r.poller.start(); // restart while the first request is still out
  release();
  await settle();
  await turn(r);

  assert.equal(r.store.getState().game.appliedRevision, 2, "the stale revision 5 reply was dropped");
  r.poller.stop();
});

test("invalid credentials (403) stop polling and report once", async () => {
  const r = rig();
  r.fetchImpl.reply(errorReply(403, "invalid_credential"));
  r.poller.start();

  await turn(r);

  assert.equal(r.lost.length, 1);
  assert.equal(r.lost[0].code, "invalid_credential");
  assert.equal(r.poller.running, false);
  assert.equal(r.timers.pendingCount, 0);
});

test("a missing credential (401) is treated the same way", async () => {
  const r = rig();
  r.fetchImpl.reply(errorReply(401, "missing_credential"));
  r.poller.start();

  await turn(r);

  assert.equal(r.lost.length, 1);
  assert.equal(r.poller.running, false);
});

test("an unreachable server backs off, keeps the last state, and recovers by itself", async () => {
  const r = rig();
  r.fetchImpl.reply(json(200, projection(2)), new TypeError("down"), new TypeError("down"), json(200, projection(3)));
  r.poller.start();
  await turn(r);

  await turn(r);
  const first = r.timers.delays[0];
  await turn(r);
  const second = r.timers.delays[0];
  await turn(r);

  assert.ok(first > 1000 && second > first && second <= 8000, `${first} then ${second}`);
  assert.equal(r.lost.length, 0, "an outage is not an invalid session");
  assert.equal(r.store.getState().game.appliedRevision, 3);
  assert.deepEqual(r.timers.delays, [1000], "the normal pace resumes");
  r.poller.stop();
});

test("a server fault (503) is transient, not a lost session", async () => {
  const r = rig();
  r.fetchImpl.reply(errorReply(503, "authentication_unavailable"), json(200, projection(1)));
  r.poller.start();

  await turn(r);
  assert.equal(r.lost.length, 0);
  await turn(r);

  assert.equal(r.store.getState().game.appliedRevision, 1);
  r.poller.stop();
});

test("a kick while a request is in flight schedules exactly one follow-up", async () => {
  const r = rig();
  let release;
  r.fetchImpl.reply(() => new Promise((resolve) => (release = () => resolve(json(200, projection(1))))), json(200, projection(2)));
  r.poller.start();
  r.timers.fire();
  await settle();

  r.poller.kick();
  r.poller.kick();
  release();
  await settle();

  assert.deepEqual(r.timers.delays, [0]);
  r.poller.stop();
});

test("kick on a stopped poller does nothing", () => {
  const r = rig();

  r.poller.kick();

  assert.equal(r.timers.pendingCount, 0);
});

test("the poller never exposes the token outside the request header", async () => {
  const r = rig();
  r.fetchImpl.reply(json(200, projection(1)));
  r.poller.start();
  await turn(r);

  assert.ok(r.fetchImpl.calls.every((c) => !c.url.includes(SESSION.token) && !String(c.body ?? "").includes(SESSION.token)));
  assert.equal(r.fetchImpl.calls[0].headers["X-Karak2-Participant-Token"], SESSION.token);
  assert.ok(GAME_ID);
  r.poller.stop();
});
