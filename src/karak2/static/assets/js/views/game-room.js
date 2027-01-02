// The Game Room layout: board, player sidebar, game information and turn controls.
// Shared by the in-game view and the preview page; only the model differs.

import { createBoard, disk } from "../board/hex.js";
import { createBoardView } from "./board.js";
import { isDeliberate } from "../turn-guard.js";
import { STATS, adjustmentFor } from "../player-model.js";
import { progressText } from "../turn-model.js";
import { h, replaceChildren } from "./dom.js";

export const TEST_BOARD_RADIUS = 4;

/** What can be done next, going by what the server offers. */
function moveHintText({ actor, moves, progress, responding, discovery, discoveries, placement }) {
  if (placement?.length) {
    return `${actor}: turn the discovered landscape and confirm its placement.`;
  }
  if (responding) {
    return "Waiting for a response; the turn's progress is kept.";
  }
  switch (progress?.phase) {
    case "mandatory":
      return `${actor} must resolve this first; nothing else is possible.`;
    case "spent":
      return "No movement left this turn. End the turn when ready.";
    case "action":
      return moves.length
        ? `${actor}: take or skip the action. Moving${discovery ? " or discovering" : ""} now skips it and starts the next combination.`
        : `${actor}: take or skip the action of the last combination.`;
    default:
      return discoveries?.length
        ? `${actor}: select an outlined position, then Move or Discover, or skip movement.`
        : `${actor}: select an outlined position and Move, or skip movement.`;
  }
}

function skillGroup(group) {
  return h(
    "section",
    { class: "skill-owner", "data-player": group.id },
    h(
      "h3",
      {},
      group.token ? h("span", { class: `token-chip tone-${group.token.tone}` }, group.token.number) : null,
      group.token ? " " : null,
      group.name,
    ),
    h(
      "ul",
      {},
      group.skills.map((skill) =>
        h(
          "li",
          { class: skill.suppressed ? "skill suppressed" : "skill", "data-skill": skill.id, "data-usable": String(skill.usable) },
          h("div", { class: "skill-name" }, skill.name),
          h("div", { class: "skill-kind" }, skill.kind),
          h("p", { class: "skill-description" }, skill.description),
          h("div", { class: "skill-verdict" }, skill.verdict),
          h("ul", { class: "skill-facts" }, skill.facts.map((fact) => h("li", {}, fact))),
        ),
      ),
    ),
  );
}

/** Without ``onEndTurn`` (the preview page) the turn controls stay disabled. */
export function createGameRoom({
  onEndTurn = null,
  onChoose = null,
  onMove = null,
  onDiscover = null,
  destinationOf = null,
  onSelect = null,
  describeSelection = null,
  positions = disk(TEST_BOARD_RADIUS),
  boardNote = "Test board for geometry and navigation. It is not game content.",
  displayPanel = null,
} = {}) {
  let moves = [];
  let target = null; // the offered move matching the selected position, if any
  let discoveries = [];
  let unexplored = null; // the offered discovery matching the selected position, if any
  let refreshMove = () => {};
  const boardView = createBoardView({
    board: createBoard(positions),
    onSelect: (selected) => {
      refreshMove(selected);
      onSelect?.(selected);
    },
    describe: describeSelection,
  });
  let selection = null;
  const players = h("ul", { class: "players", id: "players" });
  const info = h("dl", { id: "game-info" });
  const skillList = h("div", { id: "skill-list" });
  // Read-only: it shows what each player owns and why it can or cannot be used.
  const skillPanel = h(
    "section",
    { class: "panel skills", id: "skills", hidden: true },
    h("h2", {}, "Skills"),
    h("p", { class: "hint" }, "Synthetic skills for testing. None of them has an effect yet."),
    skillList,
  );
  let rendered = null;

  const note = h("p", { class: "hint", id: "board-note" }, boardNote);
  const message = h("p", { class: "turn-message", id: "turn-message", role: "status", hidden: true });
  const counters = h("p", { class: "turn-counters", id: "turn-counters" });
  const decisionButton = (props, label, act) =>
    h(
      "button",
      {
        type: "button",
        class: "turn-control",
        disabled: true,
        ...props,
        onclick: (event) => {
          if (act && isDeliberate(event)) {
            act();
          }
        },
        onkeydown: (event) => {
          if (event.repeat) {
            event.preventDefault(); // a held Enter key must not click again
          }
        },
      },
      label,
    );
  const endTurn = decisionButton({ id: "end-turn" }, "End Turn", onEndTurn);
  const choiceRow = h("div", { class: "row", id: "choices" });
  const prototype = h(
    "section",
    { class: "panel prototype", id: "prototype", hidden: true },
    h("h2", {}, "Prototype interaction"),
    h("p", { class: "hint" }, "For testing control and effects. Not a game rule."),
    choiceRow,
  );
  // Rebuilds a row of decision buttons only when what it offers changes.
  const choiceButtons = (row) => {
    let rendered = "";
    return (choices) => {
      const signature = JSON.stringify(choices.map((c) => [c.command, c.label, c.payload]));
      if (signature !== rendered) {
        rendered = signature;
        replaceChildren(
          row,
          choices.map((c) => decisionButton({ "data-command": c.command }, c.label, onChoose && (() => onChoose(c)))),
        );
      }
      choices.forEach((c, index) => {
        row.children[index].disabled = !c.enabled;
      });
    };
  };
  const showChoices = choiceButtons(choiceRow);
  const finishGame = h("button", { type: "button", id: "finish-game", class: "turn-control", disabled: true }, "Finish game");
  // Basic facts of each player. The buttons are test controls on the card of whoever has the turn;
  // they stay in place between states, so that keyboard focus is not lost.
  let cards = [];
  let adjustments = [];
  let built = "";
  const cardViews = new Map();
  const cardList = h("div", { id: "player-cards" });
  const playerPanel = h(
    "section",
    { class: "panel", id: "player-info", hidden: true },
    h("h2", {}, "Player info"),
    h("p", { class: "hint" }, "The + and − buttons are for testing, not a game rule."),
    cardList,
  );
  const buildCard = (card) => {
    const stats = new Map();
    const rows = STATS.map(([key, label]) => {
      const value = h("dd", { "data-value": key });
      const buttons = [-1, 1].map((delta) => {
        const button = decisionButton(
          { "aria-label": `${label} ${delta > 0 ? "plus" : "minus"} one`, "data-adjust": `${key}:${delta}` },
          delta > 0 ? "+" : "−",
          onChoose &&
            (() => {
              const choice = adjustmentFor(adjustments, key, delta);
              if (choice) {
                onChoose(choice);
              }
            }),
        );
        return [delta, button];
      });
      stats.set(key, { value, buttons });
      return h("div", { class: "stat" }, h("dt", {}, label), value, buttons.map(([, button]) => button));
    });
    const held = h("p", { class: "held-items" });
    const element = h(
      "section",
      { class: "player-card", "data-player": card.id },
      h(
        "h3",
        {},
        card.token ? h("span", { class: `token-chip tone-${card.token.tone}` }, card.token.number) : null,
        card.token ? " " : null,
        card.name,
      ),
      h("dl", {}, rows),
      held,
    );
    return { element, stats, held };
  };
  const showCards = () => {
    playerPanel.hidden = !cards.length;
    const signature = JSON.stringify(cards.map((c) => [c.id, c.name, c.token]));
    if (signature !== built) {
      built = signature;
      cardViews.clear();
      for (const card of cards) {
        cardViews.set(card.id, buildCard(card));
      }
      replaceChildren(cardList, [...cardViews.values()].map((view) => view.element));
    }
    for (const card of cards) {
      const view = cardViews.get(card.id);
      view.element.classList.toggle("on-turn", card.onTurn);
      view.held.textContent = `Items: ${card.items.join(", ") || "none"}`;
      for (const stat of card.stats) {
        const { value, buttons } = view.stats.get(stat.key);
        value.textContent = stat.text;
        for (const [delta, button] of buttons) {
          button.hidden = !card.onTurn;
          button.disabled = !adjustmentFor(adjustments, stat.key, delta)?.enabled;
        }
      }
    }
  };

  const sidebar = h(
    "aside",
    { class: "sidebar" },
    h("section", { class: "panel" }, h("h2", {}, "Players"), players),
    playerPanel,
    h("section", { class: "panel" }, h("h2", {}, "Game"), info),
    h("section", { class: "panel" }, h("h2", {}, "Turn"), counters, h("div", { class: "row" }, endTurn, finishGame)),
    displayPanel,
    prototype,
    skillPanel,
  );

  // Selecting a position never moves anyone; only this button does.
  const moveButton = onMove && decisionButton({ id: "move" }, "Move", () => target && onMove(target));
  const discoverButton = onDiscover && decisionButton({ id: "discover", hidden: true }, "Discover", () => unexplored && onDiscover(unexplored));
  const placementRow = onMove && h("div", { class: "row", id: "placement" });
  const showPlacement = placementRow && choiceButtons(placementRow);
  const moveHint = onMove && h("p", { class: "hint", id: "move-hint" });
  const stepRow = onMove && h("div", { class: "row", id: "steps" });
  const showSteps = stepRow && choiceButtons(stepRow);
  const progress = onMove && h("p", { class: "turn-progress", id: "turn-progress", role: "status" });
  const moveBar = onMove && h("div", { class: "move-bar", hidden: true }, progress, moveButton, discoverButton, stepRow, placementRow, moveHint);
  refreshMove = (selected) => {
    selection = selected;
    if (!moveButton) {
      return;
    }
    const id = selected && destinationOf?.(selected);
    target = (id && moves.find((c) => c.payload.instance_id === id)) || null;
    moveButton.disabled = !target?.enabled;
    if (discoverButton) {
      unexplored = (selected && discoveries.find((c) => c.payload.q === selected.q && c.payload.r === selected.r)) || null;
      discoverButton.disabled = !unexplored?.enabled;
    }
  };

  return {
    element: h(
      "div",
      { class: "game-room" },
      h("div", { class: "game-main" }, message, note, boardView.element, moveBar),
      sidebar,
    ),

    setModel(model) {
      const key = JSON.stringify(model);
      if (key === rendered) {
        return;
      }
      rendered = key;
      note.textContent = model.boardNote || boardNote;
      replaceChildren(
        players,
        model.players.length
          ? model.players.map((p) =>
              h(
                "li",
                { class: [p.active && "active", p.onTurn && "on-turn"].filter(Boolean).join(" ") || undefined },
                h(
                  "div",
                  { class: "room-name" },
                  p.token ? h("span", { class: `token-chip tone-${p.token.tone}`, title: "Token on the board" }, p.token.number) : null,
                  p.token ? " " : null,
                  p.name,
                ),
                h("div", { class: "room-meta" }, p.detail),
                p.onTurn ? h("span", { class: "badge turn" }, "On turn") : null,
                p.active ? h("span", { class: "badge deciding" }, "Deciding") : null,
                p.testMarkers ? h("span", { class: "badge marker" }, `Test marker: ${p.testMarkers}`) : null,
              ),
            )
          : h("li", { class: "room-meta" }, "No players."),
      );
      cards = model.cards || [];
      showCards();
      const groups = model.skills || [];
      skillPanel.hidden = !groups.length;
      replaceChildren(skillList, groups.map(skillGroup));
      replaceChildren(info, model.info.flatMap(([label, value]) => [h("dt", {}, label), h("dd", {}, value)]));
    },

    /** The turn panel and the persistent message; ``null`` when there is no turn to show. */
    setTurn(turn) {
      message.hidden = !turn;
      const text = turn ? [turn.message, turn.context, turn.mine ? turn.prompt : ""].filter(Boolean).join(" ") : "";
      if (message.textContent !== text) {
        message.textContent = text; // unchanged text is left alone, so it is not announced again
      }
      message.dataset.mine = String(Boolean(turn?.mine));
      counters.textContent = turn ? `Turn ${turn.turnNumber} · Round ${turn.roundNumber}` : "";
      endTurn.disabled = !turn?.canEndTurn;
      const choices = turn?.choices || [];
      showChoices(choices);
      adjustments = turn?.adjustments || [];
      showCards();
      prototype.hidden = !choices.length;
      if (moveBar) {
        moves = turn?.moves || [];
        moveBar.hidden = !turn;
        const hint = turn ? moveHintText(turn) : "";
        const text = progressText(turn?.progress);
        if (progress.textContent !== text) {
          progress.textContent = text;
        }
        showSteps(turn?.steps || []);
        discoveries = turn?.discoveries || [];
        const placing = Boolean(turn?.placement?.length);
        showPlacement(turn?.placement || []);
        moveButton.hidden = placing; // nothing but the placement is possible then
        if (discoverButton) {
          discoverButton.hidden = placing || !turn?.discovery;
        }
        if (moveHint.textContent !== hint) {
          moveHint.textContent = hint;
        }
        refreshMove(selection);
      }
    },

    focusBoard: () => boardView.focus(),
    boardView,
    /** Put a page's own panels first in the sidebar. */
    addPanels(panels) {
      sidebar.prepend(panels);
    },
    destroy: () => boardView.destroy(),
  };
}
