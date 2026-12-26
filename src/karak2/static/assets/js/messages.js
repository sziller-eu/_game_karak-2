// Human-readable wording for server error codes.
//
// The interface owns its wording; it never shows raw server text except as the last
// resort for a code it does not know. Nothing here ever includes a credential.

const BY_CODE = {
  network_unavailable: "Cannot reach the Karak 2 server. Check that it is running and that you are connected; trying again automatically.",
  unexpected_response: "The server sent a response this page does not understand. If Karak 2 runs behind a proxy, check its configuration.",
  invalid_display_name: "Please enter a name of 1 to 64 characters, without control characters.",
  duplicate_display_name: "That name is already used in this game. Please choose another.",
  invalid_room_code: "A room code has 6 letters and digits, for example K7M2XQ.",
  room_not_found: "No open game has that room code. It may have started or closed, or the code may be mistyped.",
  game_full: "That game is full.",
  creation_not_permitted: "This server does not let this device create games. You can still join an open game.",
  room_not_applicable: "A room name only applies to multiplayer games.",
  room_codes_exhausted: "The server could not allocate a room code. Please try again later.",
  application_authentication_required: "This server requires you to sign in to the application first.",
  application_access_denied: "This server did not accept your application sign-in.",
  authentication_unavailable: "The server's sign-in service is not available right now. Please try again later.",
  missing_credential: "Your access to this game is no longer valid.",
  invalid_credential: "Your access to this game is no longer valid. It may have been closed.",
  revision_conflict: "The game changed while you were doing that. The latest state is shown; please try again.",
  lifecycle_conflict: "The game is no longer in a phase where that is possible.",
  not_ready: "The game is not ready to start yet.",
  host_only: "Only the host can do that.",
  command_not_offered: "That is not possible while this decision is pending. The latest state is shown.",
  command_not_allowed: "It is not your turn to act. The latest state is shown.",
  validation_failed: "The server did not accept that request. Please check what you entered.",
  internal_error: "The server hit an internal problem. Please try again.",
};

export function describeError(error) {
  const code = error && typeof error.code === "string" ? error.code : "";
  if (Object.prototype.hasOwnProperty.call(BY_CODE, code)) {
    return BY_CODE[code];
  }
  if (error && typeof error.message === "string" && error.message && error.message !== code) {
    return error.message;
  }
  return code ? `Something went wrong (${code}).` : "Something went wrong.";
}

export const SESSION_LOST_TEXT =
  "This game is no longer available to you: it was closed, or this tab's access to it was not accepted.";
