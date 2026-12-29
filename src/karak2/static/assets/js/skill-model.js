// What the read-only skill panel says, from the server's state projection. Pure; no DOM.
// Whether a skill is usable is the server's answer; nothing here works it out.

const CONDITIONS = {
  always: "No condition",
  turn_start_only: "At the start of your turn",
  sharing_a_position: "While sharing a position",
};
const CATEGORIES = { hero: "Hero skill", mount: "Mount skill" };
const ACTIVATIONS = { passive: "Passive", declared: "Declared" };

export function skillCard(skill) {
  const condition = CONDITIONS[skill.condition] || skill.condition;
  return {
    id: skill.skill_id,
    name: skill.name,
    description: skill.description,
    kind: `${CATEGORIES[skill.category] || skill.category} · ${ACTIVATIONS[skill.activation] || skill.activation}`,
    usable: skill.usable === true,
    suppressed: skill.suppressed === true,
    verdict: skill.usable ? "Usable" : "Not usable",
    facts: [
      skill.condition === "always" ? condition : `${condition}: ${skill.condition_met ? "met" : "not met"}`,
      skill.suppressed ? "Suppressed" : "Not suppressed",
      skill.declared ? "Implementation declared" : "No implementation declared",
      skill.executable ? "Executable" : "Not executable",
    ],
  };
}

/** One group per seated player, in seat order, with the skills that player owns. */
export function skillGroups(owned, players) {
  return players
    .filter((player) => owned?.[player.id]?.length)
    .map((player) => ({ id: player.id, name: player.name, token: player.token, skills: owned[player.id].map(skillCard) }));
}
