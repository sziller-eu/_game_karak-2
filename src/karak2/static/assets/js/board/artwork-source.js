// The preview's only requests: read-only, to the server's local artwork routes. No game API.
// A server without configured artwork answers "not found", which means: none.

import { resolve } from "../basepath.js";

export const imageUrl = (artworkId) => resolve(`artwork/images/${encodeURIComponent(artworkId)}`);

export async function loadManifest() {
  try {
    const response = await fetch(resolve("artwork/manifest.json"), { method: "GET", credentials: "omit" });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}
