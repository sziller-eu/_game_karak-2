// How player tokens are told apart and where they sit on a shared tile. Pure; no DOM.

export const TOKEN_RADIUS = 5.5; // world units, on tiles of size 40

// Distance from the tile centre for one to eight tokens, spread evenly on a ring.
const SPREAD = [0, 8, 9, 11, 12, 13, 14.5, 16];

export function tokenSpots(count) {
  const radius = SPREAD[Math.min(count, SPREAD.length) - 1] ?? 0;
  return Array.from({ length: count }, (_, i) => {
    const angle = -Math.PI / 2 + (i * 2 * Math.PI) / count;
    return { x: radius * Math.cos(angle), y: radius * Math.sin(angle) };
  });
}

/** The seat number is always shown; the colour only helps. */
export function playerTokens(seats) {
  return new Map(
    seats.map((seat, index) => [seat.player_id, { number: seat.player_id.replace(/^\D+/, ""), tone: index % 8 }]),
  );
}
