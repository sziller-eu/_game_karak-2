import assert from "node:assert/strict";
import { test } from "node:test";

import * as camera from "../../src/karak2/static/assets/js/board/camera.js";
import { createGestures } from "../../src/karak2/static/assets/js/board/gestures.js";
import { DIRECTIONS, createBoard, disk, distance, hex, hexKey, neighbors } from "../../src/karak2/static/assets/js/board/hex.js";
import { ORIENTATIONS, createLayout } from "../../src/karak2/static/assets/js/board/layout.js";
import { SAMPLE_ROOM, roomModel } from "../../src/karak2/static/assets/js/board/room-model.js";
import { projection } from "./helpers.mjs";

const close = (actual, expected, message) => assert.ok(Math.abs(actual - expected) < 1e-9, message || `${actual} != ${expected}`);
const VIEWPORT = { width: 800, height: 600 };

// -- topology ---------------------------------------------------------------------------

test("four rings around the origin are 61 distinct tiles", () => {
  const tiles = disk(4);
  assert.equal(tiles.length, 61);
  assert.equal(new Set(tiles.map(hexKey)).size, 61);
  assert.ok(tiles.every((t) => distance(t, hex(0, 0)) <= 4));
  for (let ring = 1; ring <= 4; ring += 1) {
    assert.equal(tiles.filter((t) => distance(t, hex(0, 0)) === ring).length, 6 * ring);
  }
});

test("a disk can be centred anywhere and bad radii are refused", () => {
  assert.equal(disk(0, hex(2, -1)).map(hexKey).join(), "2,-1");
  assert.ok(disk(2, hex(5, -3)).every((t) => distance(t, hex(5, -3)) <= 2));
  assert.throws(() => disk(-1), RangeError);
  assert.throws(() => hex(0.5, 0), TypeError);
});

test("every tile has six distinct neighbors at distance one, and the relation is mutual", () => {
  const origin = hex(2, -3);
  const around = neighbors(origin);
  assert.equal(new Set(around.map(hexKey)).size, 6);
  for (const n of around) {
    assert.equal(distance(origin, n), 1);
    assert.ok(neighbors(n).map(hexKey).includes(hexKey(origin)));
  }
  assert.equal(DIRECTIONS.length, 6);
});

test("a board only reports neighbors that exist on it", () => {
  const board = createBoard(disk(4));
  assert.equal(board.neighborsOf(hex(0, 0)).length, 6);
  assert.equal(board.neighborsOf(hex(4, 0)).length, 3); // a corner
  assert.equal(board.neighborsOf(hex(4, -2)).length, 4); // an edge
  assert.equal(board.get("9,9"), null);
  assert.ok(!board.has(hex(5, 0)));
});

// -- layout -----------------------------------------------------------------------------

for (const [name, orientation] of Object.entries(ORIENTATIONS)) {
  test(`${name}-top layout puts all six neighbors the same distance away`, () => {
    const layout = createLayout({ orientation, size: 40 });
    const center = layout.center(hex(1, 1));
    for (const n of neighbors(hex(1, 1))) {
      const p = layout.center(n);
      close(Math.hypot(p.x - center.x, p.y - center.y), 40 * Math.sqrt(3));
    }
  });
}

test("pointy-top: a corner points straight up, q runs east and the origin is at zero", () => {
  const layout = createLayout({ size: 10 });
  assert.deepEqual(layout.center(hex(0, 0)), { x: 0, y: 0 });
  close(layout.center(hex(1, 0)).y, 0);
  assert.ok(layout.center(hex(1, 0)).x > 0 && layout.center(hex(0, 1)).y > 0);
  close(layout.corners()[0].x, 0);
  close(layout.corners()[0].y, -10);
  const box = layout.bounds(disk(1));
  close(box.minX, -box.maxX);
  close(box.minY, -box.maxY);
});

// -- camera -----------------------------------------------------------------------------

test("world and screen coordinates are inverse, with the camera point in the middle", () => {
  const view = camera.createCamera({ x: 30, y: -20, zoom: 1.5 });
  assert.deepEqual(camera.worldToScreen(view, VIEWPORT, { x: 30, y: -20 }), { x: 400, y: 300 });
  const point = camera.screenToWorld(view, VIEWPORT, { x: 123, y: 45 });
  const back = camera.worldToScreen(view, VIEWPORT, point);
  close(back.x, 123);
  close(back.y, 45);
});

test("dragging moves the board with the pointer at any zoom", () => {
  const before = camera.createCamera({ zoom: 2 });
  const after = camera.dragBy(before, 50, -30);
  const moved = camera.worldToScreen(after, VIEWPORT, { x: 0, y: 0 });
  close(moved.x, 450);
  close(moved.y, 270);
});

test("the pan buttons move the view towards the named direction", () => {
  const start = camera.createCamera({ zoom: 2 });
  assert.equal(camera.pan(start, "up").y, -camera.PAN_STEP / 2);
  assert.equal(camera.pan(start, "down").y, camera.PAN_STEP / 2);
  assert.equal(camera.pan(start, "left").x, -camera.PAN_STEP / 2);
  assert.equal(camera.pan(start, "right").x, camera.PAN_STEP / 2);
});

test("zooming keeps the world point under the anchor in place", () => {
  const start = camera.createCamera({ x: 10, y: 20, zoom: 1 });
  const anchor = { x: 100, y: 500 };
  const fixed = camera.screenToWorld(start, VIEWPORT, anchor);
  const zoomed = camera.zoomBy(start, VIEWPORT, 2, anchor);
  assert.equal(zoomed.zoom, 2);
  const now = camera.worldToScreen(zoomed, VIEWPORT, fixed);
  close(now.x, anchor.x);
  close(now.y, anchor.y);
});

test("zoom is limited, and at a limit the view does not drift", () => {
  const max = camera.createCamera({ x: 5, y: 6, zoom: 100 });
  assert.equal(max.zoom, camera.MAX_ZOOM);
  const again = camera.zoomBy(max, VIEWPORT, 4, { x: 10, y: 10 });
  close(again.x, 5);
  close(again.y, 6);
  assert.equal(camera.zoomBy(max, VIEWPORT, 1e-9).zoom, camera.MIN_ZOOM);
});

test("centering keeps the zoom; fitting shows the whole board", () => {
  const layout = createLayout();
  const moved = camera.centerOn(camera.createCamera({ zoom: 1.7 }), layout.center(hex(2, 1)));
  assert.equal(moved.zoom, 1.7);
  const bounds = layout.bounds(disk(4));
  const fitted = camera.fit(bounds, VIEWPORT);
  for (const corner of [{ x: bounds.minX, y: bounds.minY }, { x: bounds.maxX, y: bounds.maxY }]) {
    const p = camera.worldToScreen(fitted, VIEWPORT, corner);
    assert.ok(p.x >= 0 && p.x <= 800 && p.y >= 0 && p.y <= 600);
  }
});

// -- gestures ---------------------------------------------------------------------------

test("a pointer that barely moves is a tap and returns what it pressed on", () => {
  const g = createGestures();
  g.down(1, 10, 10, "0,0");
  assert.equal(g.move(1, 13, 12), null);
  assert.deepEqual(g.up(1), { type: "tap", data: "0,0" });
});

test("a drag loses no distance and never ends as a tap, even if it returns", () => {
  const g = createGestures();
  g.down(1, 0, 0, "0,0");
  assert.equal(g.move(1, 3, 0), null);
  assert.deepEqual(g.move(1, 10, 0), { type: "drag", dx: 10, dy: 0 });
  assert.deepEqual(g.move(1, 0, 0), { type: "drag", dx: -10, dy: 0 });
  assert.equal(g.up(1), null);
});

test("two fingers pinch, never tap, and the remaining finger can go on dragging", () => {
  const g = createGestures();
  g.down(1, 100, 100, "0,0");
  g.down(2, 200, 100, "1,0");
  const step = g.move(2, 300, 100);
  assert.equal(step.type, "pinch");
  assert.equal(step.factor, 2);
  assert.deepEqual(step.center, { x: 200, y: 100 });
  assert.equal(step.dx, 50);
  assert.equal(g.up(2), null);
  assert.deepEqual(g.move(1, 101, 100), { type: "drag", dx: 1, dy: 0 });
  assert.equal(g.up(1), null);
});

test("cancelled and unknown pointers do nothing", () => {
  const g = createGestures();
  g.down(1, 0, 0, "x");
  g.cancel(1);
  assert.equal(g.up(1), null);
  assert.equal(g.move(7, 1, 1), null);
});

// -- sidebar model ----------------------------------------------------------------------

test("the sidebar model names players and the active one from the projection", () => {
  const model = roomModel(
    projection(4, {
      lifecycle: "in_game",
      seats: [
        { player_id: "p1", display_name: "Ada", owner_participant_id: "p-1" },
        { player_id: "p2", display_name: null, owner_participant_id: "p-1" },
      ],
      game: { active_player_id: "p2", turns_passed: 1 },
    }),
  );
  assert.deepEqual(model.players.map((p) => [p.name, p.active]), [["Ada", false], ["Hana", true]]);
  assert.deepEqual(Object.fromEntries(model.info)["Active player"], "Hana");
  assert.equal(model.sample, false);
});

test("the sample model is marked as sample data", () => {
  assert.equal(SAMPLE_ROOM.sample, true);
  assert.ok(SAMPLE_ROOM.players.every((p) => p.name.startsWith("Sample")));
});
