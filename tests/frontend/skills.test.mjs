import assert from "node:assert/strict";
import { test } from "node:test";

import { roomModel } from "../../src/karak2/static/assets/js/board/room-model.js";
import { skillCard, skillGroups } from "../../src/karak2/static/assets/js/skill-model.js";

const skill = (extra = {}) => ({
  skill_id: "skill_syn_02",
  name: "Longer turn",
  description: "One more.",
  category: "hero",
  activation: "declared",
  condition: "turn_start_only",
  condition_met: true,
  suppressed: false,
  declared: false,
  executable: false,
  usable: false,
  ...extra,
});

test("a met condition does not make an non-executable skill look usable", () => {
  const card = skillCard(skill());

  assert.equal(card.verdict, "Not usable");
  assert.equal(card.kind, "Hero skill · Declared");
  assert.deepEqual(card.facts, [
    "At the start of your turn: met",
    "Not suppressed",
    "No implementation declared",
    "Not executable",
  ]);
});

test("suppression, condition, declaration and execution are said separately", () => {
  const card = skillCard(skill({ suppressed: true, condition_met: false, declared: true }));

  assert.equal(card.suppressed, true);
  assert.deepEqual(card.facts, [
    "At the start of your turn: not met",
    "Suppressed",
    "Implementation declared",
    "Not executable",
  ]);
});

test("usability is the server's answer, never worked out here", () => {
  assert.equal(skillCard(skill({ declared: true, executable: true })).verdict, "Not usable");
  assert.equal(skillCard(skill({ usable: true })).verdict, "Usable");
});

test("an unconditional or unknown condition is shown as it is", () => {
  assert.equal(skillCard(skill({ condition: "always" })).facts[0], "No condition");
  assert.equal(skillCard(skill({ condition: "new_kind" })).facts[0], "new_kind: met");
});

test("groups follow seat order and leave out players without skills", () => {
  const players = [{ id: "p2", name: "Bo" }, { id: "p1", name: "Ada" }, { id: "p3", name: "Cy" }];
  const groups = skillGroups({ p1: [skill()], p2: [skill()], p3: [] }, players);

  assert.deepEqual(groups.map((g) => g.name), ["Bo", "Ada"]);
  assert.deepEqual(skillGroups(undefined, players), []);
});

test("the room model carries each player's skills", () => {
  const model = roomModel({
    seats: [{ player_id: "p1", display_name: "Ada", owner_participant_id: "a" }],
    participants: [{ participant_id: "a", display_name: "Hana" }],
    self: { display_name: "Hana", is_host: true },
    participation_mode: "hotseat",
    game: { skills: { p1: [skill()] } },
  });

  assert.equal(model.skills[0].name, "Ada");
  assert.equal(model.skills[0].skills[0].id, "skill_syn_02");
});
