// What the Game Room says and enables about the current turn, from the server's state
// projection. Pure; no DOM. The browser never decides whose turn it is.

export const END_TURN = "pass_turn";
export const MOVE = "move";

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
    choices: choices.filter((c) => c.command !== END_TURN && c.command !== MOVE),
  };
}
