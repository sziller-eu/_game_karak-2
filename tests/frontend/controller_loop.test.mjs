import assert from "node:assert/strict";
import test from "node:test";

import { createApi } from "../../src/karak2/static/assets/js/api.js";
import { createController, normalizeRoomCode, validateName } from "../../src/karak2/static/assets/js/controller.js";
import { createLoop } from "../../src/karak2/static/assets/js/loop.js";
import { createSessionStore } from "../../src/karak2/static/assets/js/session.js";
import { createStore } from "../../src/karak2/static/assets/js/store.js";
import { BASE, SESSION, admission, errorReply, fakeStorage, json, manualTimers, scriptedFetch, settle } from "./helpers.mjs";

function rig({ canCreate = true } = {}) {
  const fetchImpl = scriptedFetch();
  const store = createStore();
  const storage = fakeStorage();
  const sessions = createSessionStore(storage);
  const api = createApi({ fetchImpl, base: BASE, onConnection: (ok) => store.setConnection(ok ? "online" : "offline") });
  const poller = { started: 0, stopped: 0, start() { this.started += 1; }, stop() { this.stopped += 1; }, kick() {} };
  const controller = createController({ api, store, sessions, poller });
  if (canCreate !== null) store.setCapabilities({ canCreateGames: canCreate });
  return { fetchImpl, store, storage, sessions, poller, controller };
}

// -- input helpers -------------------------------------------------------------------------------

test("names are trimmed and bounded, control characters refused", () => {
  assert.deepEqual(validateName("  Hana  "), { value: "Hana", valid: true });
  assert.equal(validateName("").valid, false);
  assert.equal(validateName("   ").valid, false);
  assert.equal(validateName("x".repeat(65)).valid, false);
  assert.equal(validateName("x".repeat(64)).valid, true);
  assert.equal(validateName("bad\u0000name").valid, false);
  assert.equal(validateName(null).valid, false);
});

test("room codes are normalised like the server does", () => {
  assert.equal(normalizeRoomCode(" k7m-2xq "), "K7M2XQ");
  assert.equal(normalizeRoomCode("k7 m2 xq"), "K7M2XQ");
  assert.equal(normalizeRoomCode(undefined), "");
});

// -- bootstrap data -------------------------------------------------------------------------------

test("refresh stores the server's creation capability and the open rooms", async () => {
  const r = rig({ canCreate: null });
  const rooms = [{ room_code: "ABCDEF", room_name: "R", host_display_name: "H", participant_count: 1, capacity: 8 }];
  r.fetchImpl.reply(json(200, { can_create_games: false }), json(200, { rooms }));

  assert.equal(await r.controller.refresh(), true);

  assert.deepEqual(r.store.getState().capabilities, { canCreateGames: false });
  assert.deepEqual(r.store.getState().rooms, rooms);
  assert.equal(r.store.getState().roomsLoaded, true);
  assert.equal(r.store.getState().connection, "online");
});

test("an unreachable server marks the connection offline, keeps old data and raises no alert", async () => {
  const r = rig();
  r.store.setRooms([{ room_code: "ABCDEF" }]);
  r.fetchImpl.reply(new TypeError("down"), new TypeError("down"));

  assert.equal(await r.controller.refresh(), false);

  assert.equal(r.store.getState().connection, "offline");
  assert.equal(r.store.getState().rooms.length, 1);
  assert.equal(r.store.getState().notice, null);
});

test("a server that requires application sign-in is explained once, in words", async () => {
  const r = rig({ canCreate: null });
  r.fetchImpl.reply(errorReply(401, "application_authentication_required"), errorReply(401, "application_authentication_required"));

  await r.controller.refresh();

  assert.match(r.store.getState().notice.text, /sign in/i);
});

// -- creating ---------------------------------------------------------------------------------------

test("creating a game establishes the tab's session and starts following it", async () => {
  const r = rig();
  r.fetchImpl.reply(json(201, admission(0)));

  const ok = await r.controller.createGame({ participationMode: "multiplayer", displayName: "  Hana ", roomName: " Friday " });

  assert.equal(ok, true);
  assert.deepEqual(JSON.parse(r.fetchImpl.calls[0].body), { participation_mode: "multiplayer", display_name: "Hana", room_name: "Friday" });
  assert.deepEqual(r.sessions.load(), SESSION);
  assert.equal(r.store.getState().session.gameId, SESSION.gameId);
  assert.equal(r.store.getState().game.receivedRevision, 0);
  assert.equal(r.store.getState().game.appliedRevision, null, "navigation waits for the authoritative state");
  assert.equal(r.store.getState().game.state, null);
  assert.equal(r.poller.started, 1);
  assert.equal(r.store.getState().pending, false);
});

test("a hotseat game sends no room name even if one was typed", async () => {
  const r = rig();
  r.fetchImpl.reply(json(201, admission(0, { participation_mode: "hotseat", room_code: null, room_name: null })));

  await r.controller.createGame({ participationMode: "hotseat", displayName: "Hana", roomName: "ignored" });

  assert.deepEqual(JSON.parse(r.fetchImpl.calls[0].body), { participation_mode: "hotseat", display_name: "Hana" });
  assert.equal(r.sessions.load().participationMode, "hotseat");
});

test("creation is not even attempted when the server does not allow it", async () => {
  for (const canCreate of [false, null]) {
    const r = rig({ canCreate });

    const ok = await r.controller.createGame({ participationMode: "hotseat", displayName: "Hana" });

    assert.equal(ok, false);
    assert.equal(r.fetchImpl.calls.length, 0);
    assert.match(r.store.getState().notice.text, /does not let this device create games/);
  }
});

test("a server refusal is shown in words, remembered, and leaves no session behind", async () => {
  const r = rig();
  r.fetchImpl.reply(errorReply(403, "creation_not_permitted", "SERVER WORDS"));

  const ok = await r.controller.createGame({ participationMode: "hotseat", displayName: "Hana" });

  assert.equal(ok, false);
  assert.equal(r.store.getState().session, null);
  assert.equal(r.sessions.load(), null);
  assert.equal(r.poller.started, 0);
  assert.deepEqual(r.store.getState().capabilities, { canCreateGames: false });
  assert.ok(!r.store.getState().notice.text.includes("SERVER WORDS"));
});

test("an invalid name never reaches the server", async () => {
  const r = rig();

  assert.equal(await r.controller.createGame({ participationMode: "hotseat", displayName: "   " }), false);

  assert.equal(r.fetchImpl.calls.length, 0);
  assert.match(r.store.getState().notice.text, /name/i);
});

test("a second click while a request is out is ignored", async () => {
  const r = rig();
  let release;
  r.fetchImpl.reply(() => new Promise((resolve) => (release = () => resolve(json(201, admission(0))))));

  const first = r.controller.createGame({ participationMode: "hotseat", displayName: "Hana" });
  await settle();
  const second = await r.controller.createGame({ participationMode: "hotseat", displayName: "Hana" });
  release();
  await first;

  assert.equal(second, false);
  assert.equal(r.fetchImpl.calls.length, 1);
  assert.equal(r.poller.started, 1);
});

// -- joining ------------------------------------------------------------------------------------------

test("joining by a typed code sends the normalised code and follows the game", async () => {
  const r = rig();
  r.fetchImpl.reply(json(201, admission(3, { participant: { participant_id: "p-2", display_name: "Ben", is_host: false } })));

  await r.controller.joinRoom({ roomCode: " abc-def ", displayName: "Ben" });

  assert.deepEqual(JSON.parse(r.fetchImpl.calls[0].body), { room_code: "ABCDEF", display_name: "Ben" });
  assert.equal(r.store.getState().session.participantId, "p-2");
  assert.equal(r.store.getState().game.receivedRevision, 3);
  assert.equal(r.store.getState().game.appliedRevision, null);
});

test("joining needs no creation capability", async () => {
  const r = rig({ canCreate: false });
  r.fetchImpl.reply(json(201, admission(1)));

  assert.equal(await r.controller.joinRoom({ roomCode: "ABCDEF", displayName: "Ben" }), true);
});

test("join failures are explained in words and leave nothing behind", async () => {
  const cases = [
    ["room_not_found", 404, /no open game/i],
    ["game_full", 409, /full/i],
    ["duplicate_display_name", 409, /already used/i],
  ];
  for (const [code, status, text] of cases) {
    const r = rig();
    r.fetchImpl.reply(errorReply(status, code));

    assert.equal(await r.controller.joinRoom({ roomCode: "ABCDEF", displayName: "Ben" }), false);

    assert.match(r.store.getState().notice.text, text);
    assert.equal(r.sessions.load(), null);
    assert.equal(r.store.getState().session, null);
  }
});

test("a malformed room code is refused locally with an explanation", async () => {
  const r = rig();

  assert.equal(await r.controller.joinRoom({ roomCode: "abc", displayName: "Ben" }), false);

  assert.equal(r.fetchImpl.calls.length, 0);
  assert.match(r.store.getState().notice.text, /6 letters and digits/);
});

// -- restoring, losing and leaving -------------------------------------------------------------------------

test("a reload restores this tab's game and starts following it without trusting any phase", () => {
  const r = rig();
  r.sessions.save(SESSION);

  assert.equal(r.controller.restore(), true);

  assert.equal(r.store.getState().session.token, SESSION.token);
  assert.equal(r.store.getState().game.state, null);
  assert.equal(r.poller.started, 1);
});

test("a tab with no game restores nothing", () => {
  const r = rig();

  assert.equal(r.controller.restore(), false);
  assert.equal(r.poller.started, 0);
});

test("a lost session clears the credential, stops polling and says why", () => {
  const r = rig();
  r.sessions.save(SESSION);
  r.controller.restore();

  r.controller.handleSessionLost();

  assert.equal(r.sessions.load(), null);
  assert.equal(r.store.getState().session, null);
  assert.equal(r.poller.stopped, 1);
  assert.match(r.store.getState().notice.text, /no longer available/);
});

test("a game that was closed while the tab was away is handled like any lost session", () => {
  const r = rig();
  r.sessions.save(SESSION);
  r.controller.restore();

  r.controller.handleSessionLost({ code: "invalid_credential" });

  assert.equal(r.storage.data.has("karak2.session"), false);
});

test("forgetting the game discards the credential in this tab only", () => {
  const r = rig();
  r.sessions.save(SESSION);
  r.controller.restore();

  r.controller.forgetSession();

  assert.equal(r.sessions.load(), null);
  assert.equal(r.store.getState().notice.kind, "info");
  assert.equal(r.fetchImpl.calls.length, 0, "no request: the game on the server is untouched");
});

test("the typed name is remembered for the tab", () => {
  const r = rig();

  r.controller.setName("Hana");

  assert.equal(r.controller.savedName(), "Hana");
});

test("the credential is never part of any notice", async () => {
  const r = rig();
  r.fetchImpl.reply(json(201, admission(0)));
  await r.controller.createGame({ participationMode: "multiplayer", displayName: "Hana" });
  r.controller.handleSessionLost();

  assert.ok(!JSON.stringify(r.store.getState().notice).includes("TOKEN-SECRET-VALUE"));
});

// -- the repeating loop --------------------------------------------------------------------------------------------

test("the loop runs its task, repeats at its interval, and retries sooner or later on failure", async () => {
  const timers = manualTimers();
  const outcomes = [true, false, true];
  let runs = 0;
  const loop = createLoop({ task: async () => outcomes[runs++], intervalMs: 3000, retryMs: 5000, timers });

  loop.start();
  assert.deepEqual(timers.delays, [0]);
  timers.fire(); await settle();
  assert.deepEqual(timers.delays, [3000]);
  timers.fire(); await settle();
  assert.deepEqual(timers.delays, [5000]);
  timers.fire(); await settle();

  assert.equal(runs, 3);
  loop.stop();
  assert.equal(timers.pendingCount, 0);
});

test("a run that finishes after stop() schedules nothing, and start() twice does not double up", async () => {
  const timers = manualTimers();
  let release;
  const loop = createLoop({ task: () => new Promise((resolve) => (release = resolve)), intervalMs: 10, timers });

  loop.start();
  loop.start();
  assert.equal(timers.pendingCount, 1);
  timers.fire(); await settle();
  loop.stop();
  release(true); await settle();

  assert.equal(timers.pendingCount, 0);
  assert.equal(loop.running, false);
});

test("a task that throws is retried, not fatal", async () => {
  const timers = manualTimers();
  const loop = createLoop({ task: async () => { throw new Error("boom"); }, intervalMs: 10, retryMs: 77, timers });

  loop.start();
  timers.fire(); await settle();

  assert.deepEqual(timers.delays, [77]);
  loop.stop();
});
