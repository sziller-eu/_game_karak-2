import assert from "node:assert/strict";
import test from "node:test";

import { ApiError, createApi } from "../../src/karak2/static/assets/js/api.js";
import { baseUrlFrom, resolve } from "../../src/karak2/static/assets/js/basepath.js";
import { BASE, GAME_ID, admission, errorReply, json, noContent, projection, scriptedFetch } from "./helpers.mjs";

// -- base path ------------------------------------------------------------------------

test("the base path is derived from the module location, at the root and under a prefix", () => {
  assert.equal(baseUrlFrom("http://host:8002/assets/js/basepath.js"), "http://host:8002/");
  assert.equal(baseUrlFrom("https://example.test/karak2/assets/js/basepath.js"), "https://example.test/karak2/");
});

test("resolve keeps requests under the base path whatever the path looks like", () => {
  assert.equal(resolve("api/games", "https://example.test/karak2/"), "https://example.test/karak2/api/games");
  assert.equal(resolve("/api/games", "https://example.test/karak2/"), "https://example.test/karak2/api/games");
  assert.equal(resolve("///api/games", "http://host:8002/"), "http://host:8002/api/games");
});

test("the api client requests under a mounted prefix", async () => {
  const fetchImpl = scriptedFetch();
  fetchImpl.reply(json(200, { can_create_games: true }));

  await createApi({ fetchImpl, base: "https://example.test/karak2/" }).capabilities();

  assert.equal(fetchImpl.calls[0].url, "https://example.test/karak2/api/games/capabilities");
});

// -- requests ---------------------------------------------------------------------------

function client(options = {}) {
  const fetchImpl = scriptedFetch();
  const connection = [];
  const api = createApi({ fetchImpl, base: BASE, onConnection: (ok) => connection.push(ok), ...options });
  return { api, fetchImpl, connection };
}

test("create and join send the documented bodies and need no credentials", async () => {
  const { api, fetchImpl } = client();
  fetchImpl.reply(json(201, admission(0)), json(201, admission(3)));

  await api.createGame({ participationMode: "multiplayer", displayName: "Hana", roomName: "Friday" });
  await api.joinGame({ roomCode: "ABCDEF", displayName: "Ben" });

  const [create, join] = fetchImpl.calls;
  assert.equal(create.url, `${BASE}api/games`);
  assert.deepEqual(JSON.parse(create.body), { participation_mode: "multiplayer", display_name: "Hana", room_name: "Friday" });
  assert.deepEqual(JSON.parse(join.body), { room_code: "ABCDEF", display_name: "Ben" });
  for (const call of [create, join]) {
    assert.equal(call.method, "POST");
    assert.equal(call.headers["X-Karak2-Participant-Token"], undefined);
    assert.equal(call.headers["Content-Type"], "application/json");
  }
});

test("an empty room name is not sent at all", async () => {
  const { api, fetchImpl } = client();
  fetchImpl.reply(json(201, admission(0)));

  await api.createGame({ participationMode: "hotseat", displayName: "Hana", roomName: "" });

  assert.deepEqual(JSON.parse(fetchImpl.calls[0].body), { participation_mode: "hotseat", display_name: "Hana" });
});

test("the participant token travels only in a header, never in the URL", async () => {
  const { api, fetchImpl } = client();
  fetchImpl.reply(json(200, projection(2)));

  await api.state({ gameId: GAME_ID, token: "TOKEN-SECRET-VALUE", sinceRevision: 1 });

  const call = fetchImpl.calls[0];
  assert.equal(call.url, `${BASE}api/games/${GAME_ID}/state?since_revision=1`);
  assert.equal(call.headers["X-Karak2-Participant-Token"], "TOKEN-SECRET-VALUE");
  assert.ok(!call.url.includes("TOKEN-SECRET-VALUE"));
});

test("state asks for everything when nothing is applied yet and returns null on 204", async () => {
  const { api, fetchImpl } = client();
  fetchImpl.reply(json(200, projection(0)), noContent());

  const first = await api.state({ gameId: GAME_ID, token: "t", sinceRevision: null });
  const second = await api.state({ gameId: GAME_ID, token: "t", sinceRevision: 0 });

  assert.equal(first.revision, 0);
  assert.equal(second, null);
  assert.ok(!fetchImpl.calls[0].url.includes("since_revision"));
  assert.ok(fetchImpl.calls[1].url.endsWith("?since_revision=0"));
});

test("the game id is encoded into the path", async () => {
  const { api, fetchImpl } = client();
  fetchImpl.reply(json(200, projection(0)));

  await api.state({ gameId: "../x?y", token: "t", sinceRevision: null });

  assert.ok(fetchImpl.calls[0].url.startsWith(`${BASE}api/games/..%2Fx%3Fy/state`));
});

// -- errors --------------------------------------------------------------------------------

test("a server error becomes an ApiError from the envelope, with details", async () => {
  const { api, fetchImpl } = client();
  fetchImpl.reply(errorReply(409, "revision_conflict", "stale", { expected_revision: 1, current_revision: 4 }));

  await assert.rejects(
    api.request("POST", "api/games/x/close"),
    (error) => error instanceof ApiError && error.status === 409 && error.code === "revision_conflict" && error.currentRevision === 4,
  );
});

test("a failure to reach the server is status 0, transient, and tells the connection hook", async () => {
  const { api, fetchImpl, connection } = client();
  fetchImpl.reply(new TypeError("Failed to fetch"));

  await assert.rejects(api.capabilities(), (error) => error.status === 0 && error.code === "network_unavailable" && error.isTransient);
  assert.deepEqual(connection, [false]);
});

test("any answer from the server, even an error, counts as connected", async () => {
  const { api, fetchImpl, connection } = client();
  fetchImpl.reply(errorReply(403, "creation_not_permitted"), json(200, { can_create_games: true }));

  await assert.rejects(api.createGame({ participationMode: "hotseat", displayName: "H" }));
  await api.capabilities();

  assert.deepEqual(connection, [true, true]);
});

test("an HTML error page from a proxy is an unexpected, transient response", async () => {
  const { api, fetchImpl } = client();
  fetchImpl.reply(new Response("<html>Bad Gateway</html>", { status: 502, headers: { "content-type": "text/html" } }));

  await assert.rejects(api.capabilities(), (error) => error.code === "unexpected_response" && error.isTransient && error.status === 502);
});

test("a 200 that is not JSON is an unexpected response, not data", async () => {
  const { api, fetchImpl } = client();
  fetchImpl.reply(new Response("hello", { status: 200 }));

  await assert.rejects(api.capabilities(), (error) => error.code === "unexpected_response");
});

test("401 and 403 are not transient; 5xx is", () => {
  assert.equal(new ApiError({ status: 403, code: "invalid_credential" }).isTransient, false);
  assert.equal(new ApiError({ status: 401, code: "missing_credential" }).isTransient, false);
  assert.equal(new ApiError({ status: 503, code: "authentication_unavailable" }).isTransient, true);
});

test("a request that takes too long is abandoned as a network failure", async () => {
  const { api } = client({
    timeoutMs: 20,
    fetchImpl: (url, init) => new Promise((_, reject) => init.signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")))),
  });

  await assert.rejects(api.capabilities(), (error) => error.status === 0);
});
