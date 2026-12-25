import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";

import { SESSION_LOST_TEXT, describeError } from "../../src/karak2/static/assets/js/messages.js";
import { VIEW, viewFor } from "../../src/karak2/static/assets/js/navigation.js";
import { createSessionStore } from "../../src/karak2/static/assets/js/session.js";
import { SESSION, brokenStorage, fakeStorage, projection } from "./helpers.mjs";

// -- session storage -------------------------------------------------------------------

test("a session survives a reload of the same tab", () => {
  const storage = fakeStorage();
  createSessionStore(storage).save(SESSION);

  assert.deepEqual(createSessionStore(storage).load(), SESSION);
});

test("two tabs (two storages) never see each other's credentials", () => {
  const tabA = createSessionStore(fakeStorage());
  const tabB = createSessionStore(fakeStorage());

  tabA.save(SESSION);

  assert.equal(tabB.load(), null);
  tabB.save({ ...SESSION, token: "OTHER", participantId: "p-2" });
  assert.equal(tabA.load().token, SESSION.token);
});

test("clearing forgets the session but keeps the typed name", () => {
  const sessions = createSessionStore(fakeStorage());
  sessions.save(SESSION);
  sessions.saveName("Hana");

  sessions.clear();

  assert.equal(sessions.load(), null);
  assert.equal(sessions.loadName(), "Hana");
});

test("a damaged or incomplete entry is discarded, not trusted", () => {
  for (const bad of ["{not json", "null", "[]", JSON.stringify({ gameId: "x" }), JSON.stringify({ ...SESSION, token: "" })]) {
    const storage = fakeStorage();
    storage.setItem("karak2.session", bad);

    assert.equal(createSessionStore(storage).load(), null, bad);
    assert.equal(storage.getItem("karak2.session"), null, "the damaged entry is removed");
  }
});

test("when storage is blocked the session still works for the life of the page", () => {
  const sessions = createSessionStore(brokenStorage());

  sessions.save(SESSION);
  assert.deepEqual(sessions.load(), SESSION);
  sessions.clear();
  assert.equal(sessions.load(), null);
});

test("the frontend never uses browser-wide storage, markup injection or code evaluation", () => {
  const root = new URL("../../src/karak2/static/assets/js/", import.meta.url).pathname;
  const files = [];
  (function walk(dir) {
    for (const entry of readdirSync(dir)) {
      const path = join(dir, entry);
      if (statSync(path).isDirectory()) walk(path);
      else if (path.endsWith(".js")) files.push(path);
    }
  })(root);

  assert.ok(files.length >= 10);
  for (const file of files) {
    const source = readFileSync(file, "utf8");
    for (const forbidden of ["localStorage", "innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"]) {
      assert.ok(!source.includes(forbidden), `${file} uses ${forbidden}`);
    }
  }
});

// -- messages ------------------------------------------------------------------------------

test("known codes get the interface's own human wording", () => {
  for (const code of ["room_not_found", "game_full", "duplicate_display_name", "creation_not_permitted", "network_unavailable", "invalid_display_name"]) {
    const text = describeError({ code, message: "SERVER TEXT" });
    assert.ok(text.length > 10 && !text.includes("SERVER TEXT") && !text.includes(code), code);
  }
});

test("an unknown code falls back to the server message, then to the code", () => {
  assert.equal(describeError({ code: "something_new", message: "Nice words." }), "Nice words.");
  assert.equal(describeError({ code: "something_new", message: "something_new" }), "Something went wrong (something_new).");
  assert.equal(describeError({}), "Something went wrong.");
  assert.equal(describeError(null), "Something went wrong.");
});

test("a code named like an object property cannot select a prototype member", () => {
  assert.equal(describeError({ code: "constructor", message: "" }), "Something went wrong (constructor).");
  assert.equal(describeError({ code: "__proto__", message: "" }), "Something went wrong (__proto__).");
});

test("the session-lost wording does not claim to know why", () => {
  assert.ok(SESSION_LOST_TEXT.includes("closed") && SESSION_LOST_TEXT.includes("not accepted"));
});

// -- navigation -------------------------------------------------------------------------------

function snap(session, state) {
  return { session, game: { state } };
}

test("with no session the view is bootstrap, whatever else is in the store", () => {
  assert.equal(viewFor(snap(null, null)), VIEW.BOOTSTRAP);
  assert.equal(viewFor(snap(null, projection(3))), VIEW.BOOTSTRAP);
});

test("with a session but no state yet, the tab is restoring (never guessing a phase)", () => {
  assert.equal(viewFor(snap(SESSION, null)), VIEW.RESTORING);
});

test("the lifecycle in the applied state alone decides the view", () => {
  const view = (lifecycle) => viewFor(snap(SESSION, projection(1, { lifecycle })));

  assert.equal(view("lobby"), VIEW.LOBBY);
  assert.equal(view("in_game"), VIEW.GAME);
  assert.equal(view("results"), VIEW.RESULTS);
  assert.equal(view("faulted"), VIEW.FAULTED);
  assert.equal(view("closed"), VIEW.BOOTSTRAP);
  assert.equal(view("from_the_future"), VIEW.UNSUPPORTED);
});
