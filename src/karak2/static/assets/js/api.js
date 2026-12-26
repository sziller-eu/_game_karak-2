// Centralised HTTP access. Every request to the server passes through request().
//
// * URLs come from basepath.resolve(); the participant token travels only in a header.
// * Every non-2xx answer becomes an ApiError built from the server's error envelope.
// * A failure to reach the server is an ApiError with status 0 ("network_unavailable").
// * The onConnection hook learns whether the server could be reached, nothing more.

import { baseUrl, resolve } from "./basepath.js";

export const PARTICIPANT_TOKEN_HEADER = "X-Karak2-Participant-Token";
export const EXPECTED_REVISION_HEADER = "X-Karak2-Expected-Revision";

export class ApiError extends Error {
  constructor({ status = 0, code = "unknown", message = "", details = null } = {}) {
    super(message || code);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }

  get currentRevision() {
    const revision = this.details && this.details.current_revision;
    return Number.isInteger(revision) ? revision : null;
  }

  /** The server could not be reached, or answered with something that is not Karak 2 speaking. */
  get isTransient() {
    return this.status === 0 || this.status >= 500 || this.code === "unexpected_response";
  }
}

export function createApi({
  fetchImpl = (...args) => globalThis.fetch(...args),
  base = baseUrl,
  timeoutMs = 15000,
  onConnection = () => {},
} = {}) {
  async function request(method, path, { token, revision, body, query } = {}) {
    const url = new URL(resolve(path, base));
    for (const [key, value] of Object.entries(query || {})) {
      if (value !== undefined && value !== null) {
        url.searchParams.set(key, String(value));
      }
    }
    const headers = { Accept: "application/json" };
    if (token) {
      headers[PARTICIPANT_TOKEN_HEADER] = token;
    }
    if (revision !== undefined && revision !== null) {
      headers[EXPECTED_REVISION_HEADER] = String(revision);
    }
    let payload;
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      payload = JSON.stringify(body);
    }

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    let response;
    try {
      response = await fetchImpl(url.href, { method, headers, body: payload, signal: controller.signal, cache: "no-store" });
    } catch (_) {
      onConnection(false);
      throw new ApiError({ status: 0, code: "network_unavailable" });
    } finally {
      clearTimeout(timer);
    }
    onConnection(true);

    if (response.status === 204) {
      return { status: 204, body: null };
    }
    let data = null;
    try {
      data = await response.json();
    } catch (_) {
      data = null;
    }
    if (!response.ok) {
      const envelope = data && typeof data === "object" ? data.error : null;
      throw new ApiError({
        status: response.status,
        code: envelope && typeof envelope.code === "string" ? envelope.code : "unexpected_response",
        message: envelope && typeof envelope.message === "string" ? envelope.message : "",
        details: envelope && typeof envelope.details === "object" ? envelope.details : null,
      });
    }
    if (data === null || typeof data !== "object") {
      throw new ApiError({ status: response.status, code: "unexpected_response" });
    }
    return { status: response.status, body: data };
  }

  const game = (gameId) => `api/games/${encodeURIComponent(gameId)}`;

  return {
    request,

    async capabilities() {
      return (await request("GET", "api/games/capabilities")).body;
    },

    async joinableRooms() {
      return (await request("GET", "api/games/joinable")).body.rooms;
    },

    async createGame({ participationMode, displayName, roomName }) {
      const body = { participation_mode: participationMode, display_name: displayName };
      if (roomName) {
        body.room_name = roomName;
      }
      return (await request("POST", "api/games", { body })).body;
    },

    async joinGame({ roomCode, displayName }) {
      return (await request("POST", "api/games/join", { body: { room_code: roomCode, display_name: displayName } })).body;
    },

    // Lobby mutations. Each carries the revision of the state the user was looking at.

    async addSeat({ gameId, token, revision, displayName }) {
      const body = displayName ? { display_name: displayName } : {};
      return (await request("POST", `${game(gameId)}/seats`, { token, revision, body })).body;
    },

    async removeSeat({ gameId, token, revision, playerId }) {
      return (await request("DELETE", `${game(gameId)}/seats/${encodeURIComponent(playerId)}`, { token, revision })).body;
    },

    async assignSeat({ gameId, token, revision, playerId, participantId, reassign }) {
      const path = `${game(gameId)}/seats/${encodeURIComponent(playerId)}/owner`;
      return (await request("PUT", path, { token, revision, body: { participant_id: participantId, reassign } })).body;
    },

    async unassignSeat({ gameId, token, revision, playerId }) {
      return (await request("DELETE", `${game(gameId)}/seats/${encodeURIComponent(playerId)}/owner`, { token, revision })).body;
    },

    async sendCommand({ gameId, token, revision, command, payload }) {
      const { body } = await request("POST", `${game(gameId)}/commands`, { token, revision, body: payload && Object.keys(payload).length ? { command, payload } : { command } });
      return body;
    },

    async startGame({ gameId, token, revision }) {
      return (await request("POST", `${game(gameId)}/start`, { token, revision })).body;
    },

    /** Resolves to the state projection, or null when nothing changed since ``sinceRevision`` (204). */
    async state({ gameId, token, sinceRevision }) {
      // A 204 has no body, so request() already yields null for "nothing changed".
      return (
        await request("GET", `${game(gameId)}/state`, {
          token,
          query: { since_revision: sinceRevision },
        })
      ).body;
    },
  };
}
