// What the player info panel says, from the server's state projection. Pure; no DOM.
// Limits and what may be changed are the server's answer; nothing here works them out.

export const STATS = Object.freeze([
  Object.freeze(["lives", "Lives"]),
  Object.freeze(["glory", "Glory"]),
  Object.freeze(["food", "Food"]),
  Object.freeze(["wood", "Wood"]),
  Object.freeze(["stone", "Stone"]),
]);

/** One card per seated player the server gave values for, in seat order. */
export function playerCards(values, players, items) {
  return players
    .filter((player) => values?.[player.id])
    .map((player) => {
      const own = values[player.id];
      return {
        items: (items?.[player.id] || []).map((item) => item.name),
        id: player.id,
        name: player.name,
        token: player.token,
        onTurn: Boolean(player.onTurn),
        stats: STATS.map(([key, label]) => ({
          key,
          label,
          text: key === "lives" ? `${own.lives}/${own.max_lives}` : String(own[key]),
        })),
      };
    });
}

/** The offered change of one value by ``delta``, or ``null``. */
export function adjustmentFor(adjustments, key, delta) {
  return adjustments.find((c) => c.payload.value === key && c.payload.delta === delta) || null;
}
