import assert from "node:assert/strict";
import { test } from "node:test";

import { createApi } from "../../src/karak2/static/assets/js/api.js";
import { roomModel } from "../../src/karak2/static/assets/js/board/room-model.js";
import { createController } from "../../src/karak2/static/assets/js/controller.js";
import { createSessionStore } from "../../src/karak2/static/assets/js/session.js";
import { createStore } from "../../src/karak2/static/assets/js/store.js";
import { createTurnGuard, isDeliberate } from "../../src/karak2/static/assets/js/turn-guard.js";
import { turnModel } from "../../src/karak2/static/assets/js/turn-model.js";
import { BASE, GAME_ID, SESSION, errorReply, fakeStorage, json, projection, scriptedFetch } from "./helpers.mjs";

const SEATS = [
  { player_id: "p1", display_name: "Ada", owner_participant_id: "p-1" },
  { player_id: "p2", display_name: "Bea", owner_participant_id: "p-2" },
];

function running({ turnOwner = "p1", controlOwner = turnOwner, mine = true, revision = 7, turn = 1 } = {}) {
  return projection(revision, {
    lifecycle: "in_game",
    seats: SEATS,
    permissions: { can_issue_commands: mine },
    available_commands: mine ? ["pass_turn", "test_request"] : [],
    interaction: {
      turn_owner: turnOwner,
      control_owner: controlOwner,
      turn_number: turn,
      round_number: 1,
      decision: {
        kind: "end_turn",
        prompt: "End your turn.",
        context: "",
        choices: [
          { command: "pass_turn", label: "End Turn", payload: {} },
          { command: "test_request", label: "Test: ask Bea to respond", payload: { player_id: "p2" } },
        ],
      },
    },
  });
}

const snapshot = (state, extra = {}) => ({
  pending: false,
  game: { state, appliedRevision: state.revision, receivedRevision: state.revision },
  ...extra,
});

function rig(state = running()) {
  const fetchImpl = scriptedFetch();
  const store = createStore();
  const sessions = createSessionStore(fakeStorage());
  const poller = { kicks: 0, start() {}, stop() {}, kick() { this.kicks += 1; } };
  const controller = createController({ api: createApi({ fetchImpl, base: BASE }), store, sessions, poller });
  sessions.save(SESSION);
  store.beginGame(SESSION);
  store.applyState(state);
  return { fetchImpl, store, controller, poller };
}

test("the controller's owner is asked to decide, everyone else waits", () => {
  const mine = turnModel(snapshot(running()));
  assert.equal(mine.message, "Ada, make your decision.");
  assert.equal(mine.canEndTurn, true);
  const theirs = turnModel(snapshot(running({ mine: false })));
  assert.equal(theirs.message, "Waiting for Ada.");
  assert.equal(theirs.canEndTurn, false);
});

test("the message follows control, the list marks turn and control separately", () => {
  const state = running({ turnOwner: "p1", controlOwner: "p2" });
  assert.equal(turnModel(snapshot(state)).message, "Bea, make your decision.");
  const players = roomModel(state).players;
  assert.deepEqual(players.map((p) => [p.name, p.onTurn, p.active]), [["Ada", true, false], ["Bea", false, true]]);
});

test("End Turn is disabled while a change is in flight or a newer state is known", () => {
  const state = running();
  assert.equal(turnModel(snapshot(state, { pending: true })).canEndTurn, false);
  const stale = { pending: false, game: { state, appliedRevision: 7, receivedRevision: 8 } };
  assert.equal(turnModel(stale).canEndTurn, false);
});

test("ending a turn sends the command with the applied revision and changes nothing locally", async () => {
  const { fetchImpl, store, controller, poller } = rig();
  fetchImpl.reply(json(200, { revision: 8, result: {}, finished: false, lifecycle: "in_game" }));
  assert.equal(await controller.endTurn(), true);
  const [call] = fetchImpl.calls;
  assert.equal(call.url, `${BASE}api/games/${GAME_ID}/commands`);
  assert.equal(call.headers["X-Karak2-Expected-Revision"], "7");
  assert.deepEqual(JSON.parse(call.body), { command: "pass_turn" });
  const { game } = store.getState();
  assert.equal(game.state.interaction.turn_owner, "p1");
  assert.equal(game.appliedRevision, 7);
  assert.equal(game.receivedRevision, 8);
  assert.equal(poller.kicks, 1);
  // Until the new state is applied, a second attempt is not even sent.
  assert.equal(await controller.endTurn(), false);
  assert.equal(fetchImpl.calls.length, 1);
});

test("a refused turn end keeps the session and says so", async () => {
  const { fetchImpl, store, controller } = rig();
  fetchImpl.reply(errorReply(403, "command_not_allowed"));
  assert.equal(await controller.endTurn(), false);
  assert.match(store.getState().notice.text, /not your turn/);
  assert.notEqual(store.getState().session, null);
});

test("the button is held after the turn changes, not on the first state", () => {
  const timers = [];
  let released = 0;
  const guard = createTurnGuard({ onRelease: () => (released += 1), setTimer: (fn) => timers.push(fn), clearTimer: () => {} });
  assert.equal(guard.observe(1), false);
  assert.equal(guard.observe(1), false);
  assert.equal(guard.observe(2), true);
  assert.equal(guard.observe(2), true);
  timers[0]();
  assert.equal(released, 1);
  assert.equal(guard.observe(2), false);
});

test("double clicks and repeating keys are not deliberate", () => {
  assert.equal(isDeliberate({ detail: 1 }), true);
  assert.equal(isDeliberate({ detail: 0 }), true); // keyboard activation
  assert.equal(isDeliberate({ detail: 2 }), false);
  assert.equal(isDeliberate({ detail: 0, repeat: true }), false);
});

test("a choice with a payload is enabled for the controller and only shown to others", () => {
  const mine = turnModel(snapshot(running()));
  assert.deepEqual(mine.choices, [
    { command: "test_request", label: "Test: ask Bea to respond", payload: { player_id: "p2" }, enabled: true },
  ]);
  assert.deepEqual(turnModel(snapshot(running({ mine: false }))).choices.map((c) => c.enabled), [false]);
});

test("choosing sends the command with its payload", async () => {
  const { fetchImpl, controller } = rig();
  fetchImpl.reply(json(200, { revision: 8, result: {}, finished: false, lifecycle: "in_game" }));
  await controller.choose({ command: "test_request", payload: { player_id: "p2" } });
  assert.deepEqual(JSON.parse(fetchImpl.calls[0].body), { command: "test_request", payload: { player_id: "p2" } });
});

test("a change of controller within one turn is a new decision", () => {
  const before = turnModel(snapshot(running()));
  const after = turnModel(snapshot(running({ controlOwner: "p2" })));
  assert.equal(before.turnNumber, after.turnNumber);
  assert.notEqual(before.key, after.key);
});

test("the player list carries the server's test marker", () => {
  const marked = { ...running(), game: { test_markers: { p2: 2 } } };
  assert.deepEqual(roomModel(marked).players.map((p) => p.testMarkers), [0, 2]);
});

test("draw pool sizes are shown separately, only where the server publishes them", () => {
  const withPools = { ...running(), game: { draw_pools: { pool_1: 18, pool_2: 10 } } };
  const info = Object.fromEntries(roomModel(withPools).info);
  assert.deepEqual([info["Draw pool 1"], info["Draw pool 2"]], [18, 10]);
  assert.match(roomModel(withPools).boardNote, /tile registry/);
  const without = roomModel(running());
  assert.ok(!without.info.some(([label]) => label.startsWith("Draw pool")));
  assert.match(without.boardNote, /Synthetic test board/);
});
