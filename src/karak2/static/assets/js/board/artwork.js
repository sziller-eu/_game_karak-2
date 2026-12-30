// Which pictures exist for which tile definition, and how one is laid on a position.
// Pure: no DOM and no requests. A picture is never examined, and nothing about the game is
// read from it or from its name; the manifest's tile_id is the only link to geometry.

const ARTWORK_ID = /^[a-z0-9]+(_[a-z0-9]+)*$/;
const ROOT3 = Math.sqrt(3);

export const EMPTY_CATALOGUE = Object.freeze({ artworks: Object.freeze([]), ignored: 0 });

/** The usable entries of a manifest. Entries naming an unknown definition are counted, not used. */
export function parseManifest(data, tileIds) {
  if (!data || data.version !== 1 || !Array.isArray(data.artworks)) {
    return EMPTY_CATALOGUE;
  }
  const known = new Set(tileIds);
  const seen = new Set();
  const artworks = [];
  let ignored = 0;
  for (const entry of data.artworks) {
    const id = entry?.artwork_id;
    if (typeof id !== "string" || !ARTWORK_ID.test(id) || seen.has(id) || !known.has(entry.tile_id)) {
      ignored += 1;
      continue;
    }
    seen.add(id);
    const label = typeof entry.label === "string" ? entry.label : "";
    artworks.push(Object.freeze({ artwork_id: id, tile_id: entry.tile_id, label }));
  }
  return Object.freeze({ artworks: Object.freeze(artworks), ignored });
}

export const artworksFor = (catalogue, tileId) => catalogue.artworks.filter((a) => a.tile_id === tileId);

/** Why a placement can or cannot be drawn with a picture. ``failed`` holds ids that did not load. */
export function artworkState(catalogue, artworkId, tileId, { loaded = new Set(), failed = new Set() } = {}) {
  if (!catalogue.artworks.length) {
    return "no-catalogue";
  }
  if (!artworkId) {
    return "none-chosen";
  }
  const entry = catalogue.artworks.find((a) => a.artwork_id === artworkId);
  if (!entry) {
    return "unknown";
  }
  if (entry.tile_id !== tileId) {
    return "mismatch";
  }
  if (failed.has(artworkId)) {
    return "failed";
  }
  return loaded.has(artworkId) ? "ready" : "loading";
}

/**
 * The picture's canvas is the bounding box of a pointy-top tile in its reference orientation,
 * so it is placed by that canvas: √3·size wide, 2·size high, centred. Rotation counts
 * counterclockwise; a positive SVG angle turns clockwise, hence the sign.
 */
export function artworkPlacement(size, rotation) {
  const width = ROOT3 * size;
  const height = 2 * size;
  return { x: -width / 2, y: -height / 2, width, height, transform: `rotate(${rotation ? -60 * rotation : 0})` };
}

/** A new map with the choice for one position set, or removed when ``artworkId`` is empty. */
export function chooseArtwork(appearance, key, artworkId) {
  const next = new Map(appearance);
  if (artworkId) {
    next.set(key, artworkId);
  } else {
    next.delete(key);
  }
  return next;
}
