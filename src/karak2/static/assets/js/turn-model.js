// What the Game Room says and enables about the current turn, from the server's state
// projection. Pure; no DOM. The browser never decides whose turn it is.

export const END_TURN = "pass_turn";
export const MOVE = "move";
export const DISCOVER = "discover";
export const ADJUST = "test_adjust";
// What may be done with a discovery that waits to be placed; next to the board.
export const PLACEMENT = ["rotate_placement", "confirm_placement"];
// Commands that advance the phase of a turn; they sit next to the board.
export const STEPS = ["skip_movement", "test_action", "skip_action", "test_resolve"];

const PHASES = { movement: "Movement", action: "Action (optional)", mandatory: "Action (mandatory)", spent: "Spent" };

/** The server's phase, completed combinations and allowance, in words. */
export function progressText(progress) {
  return progress
    ? `Phase: ${PHASES[progress.phase] || progress.phase} · Completed: ${progress.completed} · Allowance: ${progress.allowance}`
    : "";
}

export function turnModel(snapshot) {
  const { game, pending } = snapshot;
  const state = game.state;
  const interaction = state?.interaction;
  if (!interaction) {
    return null;
  }
  const nameOf = (playerId) => {
    const seat = state.seats.find((s) => s.player_id === playerId);
    return seat?.display_name || playerId;
  };
  const actor = nameOf(interaction.control_owner);
  const mine = state.permissions.can_issue_commands === true;
  // A change is in flight, or a newer state is known than the one shown.
  const busy = pending || (game.appliedRevision !== null && game.receivedRevision > game.appliedRevision);
  const { decision } = interaction;
  // Choices are shown to everyone; seeing one gives no authority to use it.
  const choices = decision.choices.map((choice) => ({
    command: choice.command,
    label: choice.label,
    payload: choice.payload,
    enabled: mine && !busy && state.available_commands.includes(choice.command),
  }));
  return {
    turnNumber: interaction.turn_number,
    roundNumber: interaction.round_number,
    // Changes whenever a different decision is being asked for.
    key: [interaction.turn_number, interaction.control_owner, decision.kind].join("|"),
    mine,
    message: mine ? `${actor}, make your decision.` : `Waiting for ${actor}.`,
    context: decision.context,
    prompt: decision.prompt,
    canEndTurn: choices.some((c) => c.command === END_TURN && c.enabled),
    actor,
    moves: choices.filter((c) => c.command === MOVE), // offered through the board, not as buttons
    steps: choices.filter((c) => STEPS.includes(c.command)),
    discoveries: choices.filter((c) => c.command === DISCOVER), // through the board, like moves
    placement: choices.filter((c) => PLACEMENT.includes(c.command)),
    adjustments: choices.filter((c) => c.command === ADJUST), // their own row, apart from the rest
    choices: choices.filter((c) => ![END_TURN, MOVE, DISCOVER, ADJUST, ...STEPS, ...PLACEMENT].includes(c.command)),
    // Whether anything is left to discover. False for a game without draw pools, and once both are
    // empty; true while something is left, even where no position is offered just now.
    discovery: Object.values(state.game?.draw_pools ?? {}).some((left) => left > 0),
    progress: state.game?.turn_progress ?? null,
    responding: decision.kind === "prototype_response",
  };
}
