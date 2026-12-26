// What the Game Room says and enables about the current turn, from the server's state
// projection. Pure; no DOM. The browser never decides whose turn it is.

export const END_TURN = "pass_turn";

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
  return {
    turnNumber: interaction.turn_number,
    roundNumber: interaction.round_number,
    mine,
    message: mine ? `${actor}, make your decision.` : `Waiting for ${actor}.`,
    prompt: interaction.decision.prompt,
    canEndTurn: mine && !busy && state.available_commands.includes(END_TURN),
  };
}
