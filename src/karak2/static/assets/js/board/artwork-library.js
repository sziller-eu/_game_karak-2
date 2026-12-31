// The pictures a game has asked for: the manifest is requested once and each picture loaded
// once. Until a picture has loaded, and whenever it cannot, the answer is "draw geometry".

import { EMPTY_CATALOGUE, artworkState, parseManifest } from "./artwork.js";

export function createArtworkLibrary({ loadManifest, imageUrl, createImage = () => new Image() }) {
  let catalogue = EMPTY_CATALOGUE;
  let requested = false;
  const loaded = new Set();
  const failed = new Set();
  const images = new Map(); // held, so that the browser keeps what it decoded
  const listeners = new Set();

  const changed = () => listeners.forEach((listener) => listener());

  function request() {
    requested = true;
    loadManifest().then((manifest) => {
      // Which geometries exist is the server's matter: each entry is matched against its tile.
      const stated = Array.isArray(manifest?.artworks) ? manifest.artworks.map((a) => a?.tile_id) : [];
      catalogue = parseManifest(manifest, stated);
      if (catalogue.artworks.length) {
        changed();
      }
    });
  }

  function load(artworkId) {
    const image = createImage();
    const settle = (into) => () => {
      into.add(artworkId);
      changed();
    };
    images.set(artworkId, image);
    image.addEventListener("load", settle(loaded));
    image.addEventListener("error", settle(failed));
    image.src = imageUrl(artworkId);
  }

  return {
    /** The address of the picture to draw now, or ``null`` for geometry. */
    pictureFor(artworkId, geometry) {
      if (!artworkId) {
        return null;
      }
      if (!requested) {
        request();
        return null;
      }
      const state = artworkState(catalogue, artworkId, geometry, { loaded, failed });
      if (state === "loading" && !images.has(artworkId)) {
        load(artworkId);
      }
      return state === "ready" ? imageUrl(artworkId) : null;
    },
    /** Whether the manifest, once asked for, offers any picture. */
    available: () => catalogue.artworks.length > 0,
    /** A drawn picture that does not load gives way to the geometry. */
    broken(artworkId) {
      if (!failed.has(artworkId)) {
        failed.add(artworkId);
        changed();
      }
    },
    /** Call ``listener`` when an answer may differ. Returns the way to stop. */
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}
