import assert from "node:assert/strict";
import { test } from "node:test";

import { createApi } from "../../src/karak2/static/assets/js/api.js";
import { createController } from "../../src/karak2/static/assets/js/controller.js";
import { lobbyModel } from "../../src/karak2/static/assets/js/lobby-model.js";
import { createSessionStore } from "../../src/karak2/static/assets/js/session.js";
import { createStore } from "../../src/karak2/static/assets/js/store.js";
import { BASE, GAME_ID, SESSION, errorReply, fakeStorage, json, projection, scriptedFetch } from "./helpers.mjs";

const SEAT = (id, owner = "p-1", name = "Ada") => ({ player_id: id, display_name: name, owner_participant_id: owner });

function lobby(overrides = {}) {
  return projection(5, {
    participation_mode: "hotseat",
    room: null,
    seats: [SEAT("p1")],
    seat_limits: { minimum: 2, maximum: 8 },
    permissions: { can_add_seat: true, can_remove_seat: true, can_assign_seat: true, can_start: false },
    start_readiness: { ready: false, blockers: [{ code: "too_few_seats", message: "At least 2 seats are required." }] },
    ...overrides,
  });
}

function rig(state = lobby()) {
  const fetchImpl = scriptedFetch();
  const store = createStore();
  const sessions = createSessionStore(fakeStorage());
  const api = createApi({ fetchImpl, base: BASE });
  const poller = { kicks: 0, stopped: 0, start() {}, stop() { this.stopped += 1; }, kick() { this.kicks += 1; } };
  const controller = createController({ api, store, sessions, poller });
  sessions.save(SESSION);
  store.beginGame(SESSION);
  store.applyState(state);
  return { fetchImpl, store, sessions, poller, controller };
}

const header = (call, name) => call.headers[name];

test("adding a player sends the applied revision, and the reply is only received", async () => {
  const { fetchImpl, store, poller, controller } = rig();
  fetchImpl.reply(json(201, { revision: 6, seat: { player_id: "p2", display_name: "Bea" } }));
  assert.equal(await controller.addPlayer("  Bea "), true);
  const [call] = fetchImpl.calls;
  assert.equal(call.method, "POST");
  assert.equal(call.url, `${BASE}api/games/${GAME_ID}/seats`);
  assert.equal(header(call, "X-Karak2-Expected-Revision"), "5");
  assert.equal(header(call, "X-Karak2-Participant-Token"), SESSION.token);
  assert.deepEqual(JSON.parse(call.body), { display_name: "Bea" });
  const { game, pending } = store.getState();
  assert.equal(game.appliedRevision, 5);
  assert.equal(game.receivedRevision, 6);
  assert.equal(game.state.seats.length, 1);
  assert.equal(pending, false);
  assert.equal(poller.kicks, 1);
});

test("an empty name is left to the server", async () => {
  const { fetchImpl, controller } = rig();
  fetchImpl.reply(json(201, { revision: 6, seat: {} }));
  await controller.addPlayer("   ");
  assert.deepEqual(JSON.parse(fetchImpl.calls[0].body), {});
});

test("nothing is sent while a newer state is known than the one shown", async () => {
  const { fetchImpl, store, controller } = rig();
  store.observeRevision(9);
  assert.equal(await controller.addPlayer("Bea"), false);
  assert.equal(await controller.startGame(), false);
  assert.equal(fetchImpl.calls.length, 0);
});

test("a second action is ignored while one is in flight", async () => {
  const { fetchImpl, controller } = rig();
  fetchImpl.reply(json(200, { revision: 6, seat: {} }));
  const first = controller.removePlayer("p1");
  assert.equal(await controller.removePlayer("p1"), false);
  assert.equal(await first, true);
  assert.equal(fetchImpl.calls.length, 1);
  assert.equal(fetchImpl.calls[0].method, "DELETE");
});

test("a revision conflict raises the received revision, asks for a refresh and says so", async () => {
  const { fetchImpl, store, poller, controller } = rig();
  fetchImpl.reply(errorReply(409, "revision_conflict", "stale", { expected_revision: 5, current_revision: 8 }));
  assert.equal(await controller.addPlayer("Bea"), false);
  const { game, notice, session } = store.getState();
  assert.equal(game.receivedRevision, 8);
  assert.equal(game.appliedRevision, 5);
  assert.match(notice.text, /changed/);
  assert.ok(session);
  assert.equal(poller.kicks, 1);
});

test("being refused authority keeps the session; a rejected credential ends it", async () => {
  const kept = rig();
  kept.fetchImpl.reply(errorReply(403, "host_only"));
  await kept.controller.startGame();
  assert.ok(kept.store.getState().session);

  const lost = rig();
  lost.fetchImpl.reply(errorReply(403, "invalid_credential"));
  await lost.controller.startGame();
  assert.equal(lost.store.getState().session, null);
  assert.equal(lost.sessions.load(), null);
  assert.equal(lost.poller.stopped, 1);
});

test("assigning states reassignment only for an owned seat; clearing unassigns", async () => {
  const owned = rig();
  owned.fetchImpl.reply(json(200, { revision: 6 }));
  await owned.controller.setSeatOwner("p1", "p-2");
  assert.equal(owned.fetchImpl.calls[0].method, "PUT");
  assert.deepEqual(JSON.parse(owned.fetchImpl.calls[0].body), { participant_id: "p-2", reassign: true });

  const free = rig(lobby({ seats: [SEAT("p1", null)] }));
  free.fetchImpl.reply(json(200, { revision: 6 }));
  await free.controller.setSeatOwner("p1", "p-2");
  assert.equal(JSON.parse(free.fetchImpl.calls[0].body).reassign, false);

  const cleared = rig();
  cleared.fetchImpl.reply(json(200, { revision: 6 }));
  await cleared.controller.setSeatOwner("p1", "");
  assert.equal(cleared.fetchImpl.calls[0].method, "DELETE");
  assert.ok(cleared.fetchImpl.calls[0].url.endsWith("/seats/p1/owner"));
});

test("the model offers only what the server permits", () => {
  const snapshot = (state, extra = {}) => ({ pending: false, game: { state, appliedRevision: 5, receivedRevision: 5 }, ...extra });

  const host = lobbyModel(snapshot(lobby()));
  assert.equal(host.canAdd, true);
  assert.equal(host.canStart, false);
  assert.equal(host.showAssign, false, "hotseat seats are the host's");
  assert.deepEqual(host.blockers, ["At least 2 seats are required."]);

  const ready = lobby({ permissions: { can_start: true }, start_readiness: { ready: true, blockers: [] } });
  assert.equal(lobbyModel(snapshot(ready)).canStart, true);
  assert.equal(lobbyModel(snapshot(ready, { pending: true })).canStart, false);
  assert.equal(lobbyModel({ pending: false, game: { state: ready, appliedRevision: 5, receivedRevision: 6 } }).canStart, false);

  const guest = lobbyModel(
    snapshot(lobby({ participation_mode: "multiplayer", permissions: {}, self: { participant_id: "p-2", display_name: "Gus", is_host: false, owned_player_ids: [] } })),
  );
  assert.deepEqual([guest.showAdd, guest.showRemove, guest.showAssign, guest.showStart, guest.canStart], [false, false, false, false, false]);
});
