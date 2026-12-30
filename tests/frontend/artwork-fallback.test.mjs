// The demonstrator itself, on a minimal stand-in for the DOM: what happens when a picture
// that preloaded successfully then fails where it is actually drawn.

import assert from "node:assert/strict";
import test from "node:test";

class Element {
  constructor(tag) {
    Object.assign(this, { tag, attributes: {}, children: [], listeners: {}, text: "" });
    this.classList = {
      names: new Set(),
      toggle: (name, on) => (on ? this.classList.names.add(name) : this.classList.names.delete(name)),
      contains: (name) => this.classList.names.has(name),
    };
  }
  setAttribute(name, value) { this.attributes[name] = value; }
  getAttribute(name) { return this.attributes[name] ?? null; }
  addEventListener(type, listener) { (this.listeners[type] ??= []).push(listener); }
  emit(type) { (this.listeners[type] ?? []).forEach((listener) => listener({ type })); }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = [...nodes]; }
  insertBefore(node) { this.children.push(node); }
  all() { return [this, ...this.children.flatMap((child) => child.all?.() ?? [])]; }
  querySelector(selector) {
    const fits = (e) => (selector.startsWith(".") ? String(e.attributes.class).split(" ").includes(selector.slice(1)) : e.tag === selector);
    return this.all().slice(1).find(fits) ?? null;
  }
  set textContent(value) { this.text = value; this.children = []; }
  get textContent() { return this.text; }
}

const preloads = [];
globalThis.document = {
  createElement: (tag) => new Element(tag),
  createElementNS: (_, tag) => new Element(tag),
  createTextNode: (text) => ({ text }),
};
globalThis.Image = class extends Element {
  constructor() { super("img"); preloads.push(this); }
};

const { createTileEditor } = await import("../../src/karak2/static/assets/js/views/tile-editor.js");

test("a drawn picture that fails after preloading falls back to the geometry", () => {
  const editor = createTileEditor({ radius: 1, imageUrl: (id) => `pictures/${id}` });
  const tiles = new Map();
  const tileElement = (key) => tiles.get(key) ?? tiles.set(key, new Element("g")).get(key);
  editor.attach({ tileElement, overlay: new Element("g") });
  editor.setArtwork({ version: 1, artworks: [{ artwork_id: "a", tile_id: "HEX_2C" }] });
  preloads[0].emit("load");

  const find = (id) => editor.element.all().find((e) => e.attributes.id === id);
  const mode = find("show-artwork");
  mode.checked = true;
  mode.emit("change");
  editor.onSelect({ q: 0, r: 0 });
  find("place-tile").emit("click");

  const drawn = () => tileElement("0,0").all();
  const image = drawn().find((e) => e.tag === "image");
  assert.ok(image, "the preloaded picture is drawn");

  image.emit("error");

  assert.ok(!drawn().some((e) => e.tag === "image"), "the broken picture is gone");
  assert.ok(drawn().some((e) => e.attributes.class === "room"), "the geometry is drawn");
  assert.ok(drawn().some((e) => e.attributes["data-art-state"] === "failed"), "and says why");
  assert.match(find("placed-text").textContent, /image did not load/);
  assert.ok(!editor.element.all().some((e) => e.tag === "image"), "the side preview too");

  preloads[0].emit("load"); // a late success does not bring the broken picture back
  assert.ok(!drawn().some((e) => e.tag === "image"));
});
