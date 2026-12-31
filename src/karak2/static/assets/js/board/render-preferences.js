// How one browser tab draws the board. Presentation only: nothing here is game state and
// nothing is sent anywhere. Pictures and geometry each remember their own choices.
// Pure; no DOM.

export const OPTIONS = Object.freeze(["outlines", "walls", "exits", "connections", "ids", "artworkIds", "rotations"]);

const chosen = (...on) => Object.freeze(Object.fromEntries(OPTIONS.map((name) => [name, on.includes(name)])));

export const GAME_DEFAULTS = Object.freeze({ artwork: chosen(), geometry: chosen("outlines", "walls", "connections") });
export const PREVIEW_DEFAULTS = Object.freeze({ artwork: chosen("walls", "connections"), geometry: chosen("outlines", "walls", "connections") });

/**
 * With ``followAvailability`` pictures are switched on once there are some, unless the user
 * has already said otherwise; without it they stay as the user leaves them.
 */
export function createRenderPreferences({ defaults, followAvailability = false }) {
  const modes = { artwork: { ...defaults.artwork }, geometry: { ...defaults.geometry } };
  let wanted = null; // the user's own choice of pictures or geometry
  let available = !followAvailability;

  const artwork = () => available && (wanted ?? followAvailability);

  return {
    artwork,
    available: () => available,
    setArtwork(on) {
      wanted = Boolean(on);
    },
    setAvailable(on) {
      available = !followAvailability || Boolean(on);
    },
    /** The choices for a tile drawn as a picture, or as geometry. */
    of: (picture) => modes[picture ? "artwork" : "geometry"],
    /** The choices of the rendering the user is looking at. */
    current: () => modes[artwork() ? "artwork" : "geometry"],
    set(name, on) {
      if (OPTIONS.includes(name)) {
        modes[artwork() ? "artwork" : "geometry"][name] = Boolean(on);
      }
    },
  };
}
