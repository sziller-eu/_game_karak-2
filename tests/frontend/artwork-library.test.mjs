import assert from "node:assert/strict";
import { test } from "node:test";

import { createArtworkLibrary } from "../../src/karak2/static/assets/js/board/artwork-library.js";

const MANIFEST = { version: 1, artworks: [{ artwork_id: "wood", tile_id: "HEX_6A" }, { artwork_id: "gone", tile_id: "HEX_6A" }] };

function rig(manifest = MANIFEST) {
  const images = [];
  let requests = 0;
  let notified = 0;
  const library = createArtworkLibrary({
    loadManifest: async () => (requests++, manifest),
    imageUrl: (id) => `artwork/images/${id}`,
    createImage: () => {
      const image = { handlers: {}, addEventListener: (name, f) => (image.handlers[name] = f) };
      images.push(image);
      return image;
    },
  });
  library.subscribe(() => notified++);
  const settle = () => new Promise((resolve) => setImmediate(resolve));
  return { library, images, settle, requests: () => requests, notified: () => notified };
}

test("the manifest is requested once and each picture loaded once, however often it is asked for", async () => {
  const { library, images, settle, requests } = rig();
  for (let i = 0; i < 5; i++) assert.equal(library.pictureFor("wood", "HEX_6A"), null);
  await settle();
  for (let i = 0; i < 5; i++) assert.equal(library.pictureFor("wood", "HEX_6A"), null); // still loading
  assert.equal(images.length, 1);
  images[0].handlers.load();
  for (let i = 0; i < 5; i++) assert.equal(library.pictureFor("wood", "HEX_6A"), "artwork/images/wood");
  assert.deepEqual([requests(), images.length], [1, 1]);
});

test("no artwork asks for nothing, and an unusable one leaves geometry", async () => {
  const none = rig();
  assert.equal(none.library.pictureFor(undefined, "HEX_6A"), null);
  assert.equal(none.requests(), 0); // a board without artwork ids, such as the synthetic one

  for (const manifest of [null, { version: 1, artworks: [] }, { version: 1 }]) {
    const { library, images, settle, notified } = rig(manifest);
    library.pictureFor("wood", "HEX_6A");
    await settle();
    assert.equal(library.pictureFor("wood", "HEX_6A"), null);
    assert.deepEqual([images.length, notified()], [0, 0]);
  }

  const { library, images, settle } = rig();
  library.pictureFor("wood", "HEX_6A");
  await settle();
  assert.equal(library.pictureFor("unlisted", "HEX_6A"), null);
  assert.equal(library.pictureFor("wood", "HEX_2C"), null); // made for another geometry
  assert.equal(images.length, 0);
  library.pictureFor("gone", "HEX_6A");
  images[0].handlers.error();
  assert.equal(library.pictureFor("gone", "HEX_6A"), null);
  assert.equal(images.length, 1); // not tried again
});

test("a picture that breaks after loading gives way once, and listeners can stop", async () => {
  const { library, images, settle, notified } = rig();
  let extra = 0;
  const stop = library.subscribe(() => extra++);
  library.pictureFor("wood", "HEX_6A");
  await settle();
  library.pictureFor("wood", "HEX_6A");
  images[0].handlers.load();
  stop();
  library.broken("wood");
  library.broken("wood");
  assert.equal(library.pictureFor("wood", "HEX_6A"), null);
  assert.deepEqual([notified(), extra], [3, 2]); // manifest, load, broken
});
