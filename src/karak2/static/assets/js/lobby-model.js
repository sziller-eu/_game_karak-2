// What the Lobby shows and which controls are usable, derived from the snapshot. Pure.
//
// Authority and readiness come from the server (permissions, start_readiness); nothing here
// decides them. The only local condition is "busy": a request is in flight, or a newer state
// is known than the one shown, so acting on the shown one would be refused.

export function lobbyModel(snapshot) {
  const state = snapshot.game.state;
  if (!state) {
    return null;
  }
  const { receivedRevision, appliedRevision } = snapshot.game;
  const busy = snapshot.pending || (receivedRevision !== null && receivedRevision > appliedRevision);
  const may = state.permissions;
  const names = new Map(state.participants.map((p) => [p.participant_id, p.display_name]));
  const multiplayer = state.participation_mode === "multiplayer";
  const isHost = state.self.is_host;

  return {
    busy,
    multiplayer,
    info: [
      ["Mode", multiplayer ? "Multiplayer" : "Hotseat"],
      ...(state.room ? [["Room", state.room.name]] : []),
      ...(state.room && state.room.code ? [["Room code", state.room.code]] : []),
      ["You", `${state.self.display_name}${isHost ? " (host)" : ""}`],
      ["Players", `${state.seats.length} (at least ${state.seat_limits.minimum}, at most ${state.seat_limits.maximum})`],
    ],
    players: state.seats.map((seat) => ({
      id: seat.player_id,
      name: seat.display_name,
      ownerId: seat.owner_participant_id,
      ownerName: seat.owner_participant_id === null ? null : names.get(seat.owner_participant_id) || null,
    })),
    participants: state.participants.map((p) => ({
      id: p.participant_id,
      name: p.display_name,
      isHost: p.is_host,
      isSelf: p.participant_id === state.self.participant_id,
      seatCount: p.owned_player_ids.length,
    })),
    showAdd: Boolean(may.can_add_seat || may.can_remove_seat),
    canAdd: Boolean(may.can_add_seat) && !busy,
    showRemove: Boolean(may.can_remove_seat),
    showAssign: multiplayer && Boolean(may.can_assign_seat),
    showStart: isHost,
    canStart: Boolean(may.can_start) && !busy,
    ready: Boolean(state.start_readiness && state.start_readiness.ready),
    blockers: state.start_readiness ? state.start_readiness.blockers.map((b) => b.message) : [],
  };
}
