"""Placeholder engine: test scaffolding for the session infrastructure.

It exists to exercise the runtime (lifecycle, turn order, authority, revisions)
and contains NO Karak 2 game rules. Its commands are scaffolding and must never
become part of a production ruleset:

``pass_turn``
    Ends the current turn; turn and control move to the next seat.
``test_request``
    Prototype: the turn owner asks another player to respond. Control moves to that
    player; turn ownership and the counters do not change.
``test_response``
    Prototype: the asked player answers; control returns to the turn owner.

``test_mark``
    Prototype automatic effect: the turn owner adds a test marker to another player.
    Nothing is asked of that player: control, turn and counters stay as they were.

A running game also has a board from its board source (``board_source``), with every player
standing on it. Only positions change. The default source is the fixed synthetic board; the
``registry_board`` engine is this same engine with the source of that name.

Where the source gives draw pools (``registry_board``), new places can also be discovered:
``discover``
    Offered wherever ``move`` is. It draws the next one for an empty neighbouring position and, from
    an optional action phase, first skips that action.
``rotate_placement`` / ``confirm_placement``
    The only commands while the drawn one waits to be placed. Confirming places it, puts its
    discoverer there and leads to the action phase.
The rules are ``karak2.engine.discovery``; this module decides who may ask, and when.

A turn is made of movement-action combinations (as many as the ruleset allows): a movement phase,
then an action phase. The controlling player's ordinary commands depend on the phase:

``move``
    One step to a place connected to their own; the action phase follows. From an
    optional action phase it first skips that action, if another combination remains.
``skip_movement``
    Goes to the action phase without moving.
``test_action`` / ``skip_action``
    Perform or skip the synthetic optional action; the combination is complete.
``test_resolve``
    The only command while the synthetic mandatory interaction is pending, which
    arriving at one marked place of the synthetic board raises. Resolving it completes the combination.
``test_extra``
    Synthetic modifier: one more combination, for this turn only.

Where the source gives a population (``registry_board``), confirming a placement also puts
entities from the entity pool on the new place, and what everyone may see of them is published; arriving at such a
place does nothing yet. Otherwise the game holds synthetic entities, all in the supply, and
nothing about them is published.

Each player owns synthetic skills, copied at setup from the ruleset's templates in turn by
seat order. They are shown with their state and none of them does anything.

``test_suppress``
    Prototype: the turn owner blocks, or restores, one of their own skills.

Each player has lives, glory and resources, starting and limited as the ruleset says. No rule
changes them yet.

``test_adjust``
    Prototype: the turn owner raises or lowers one of their own values by one.

A combination left unfinished is discarded when the turn ends. An exhausted
allowance ends nothing: only ``pass_turn`` ends a turn.

While a response is pending nothing else is legal. Requests do not nest.

Turns follow the seat order at start. A round is complete when every seat has had
a turn. The placeholder has no way to finish a game through a command; a running
game ends only by the host's administrative abort.

A test fails if any other registered engine declares these command names.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from karak2.engine import (
    Blocker,
    BoardSnapshot,
    Choice,
    CommandRejected,
    CommandSpec,
    Interaction,
    PendingDecision,
    SeatSpec,
    ViewerContext,
)
from karak2.engine.discovery import (
    DiscoveryError,
    DrawPools,
    PendingDiscovery,
    confirm,
    describe_pending,
    discover,
    eligible_targets,
    rotate,
    widened,
)
from karak2.engine.entities import Entities, InSupply, OnPlace
from karak2.engine.holdings import HoldingError, Holdings
from karak2.engine.player import VALUE_NAMES, Players
from karak2.engine.population import describe_entities, populate
from karak2.engine.rules import Ruleset
from karak2.engine.skills import SkillRegistry, Situation
from karak2.engines.board_source import BoardSource, PreparedBoard, SyntheticBoard
from karak2.engines.character_catalog import build_registry
from karak2.engines.entity_catalog import ENTITY_CATALOGUE
from karak2.engines.gameplay_config import PROTOTYPE

SCAFFOLD_COMMANDS: frozenset[str] = frozenset(
    {"pass_turn", "test_request", "test_response", "test_mark", "move", "skip_movement"}
    | {"test_action", "skip_action", "test_resolve", "test_extra", "test_suppress", "test_adjust"}
)

DISCOVERY_COMMANDS: frozenset[str] = frozenset({"discover", "rotate_placement", "confirm_placement"})
# Stand-ins for beating an army and for what an action costs, on boards that are populated.
ITEM_COMMANDS: frozenset[str] = frozenset({"test_defeat", "test_pick_up", "test_drop"})

_PROMPTS = {
    "movement": "Move or skip movement, or end your turn.",
    "action": "Take or skip the action, or end your turn.",
    "spent": "No combination is left. End your turn when ready.",
}
_PHASE_COMMANDS = {
    "movement": ("move", "skip_movement"),
    "action": ("test_action", "skip_action"),
    "spent": (),
}
_LABELS = {
    "skip_movement": "Skip movement",
    "test_action": "Test: perform action",
    "skip_action": "Skip action",
    "test_resolve": "Test: resolve interaction",
    "test_extra": "Test: +1 combination",
}


def _no_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    if payload:
        raise ValueError("this command takes no payload.")
    return {}


def _destination(payload: Mapping[str, Any]) -> dict[str, Any]:
    instance_id = payload.get("instance_id")
    if set(payload) != {"instance_id"} or not isinstance(instance_id, str):
        raise ValueError("this command takes exactly one instance_id.")
    return {"instance_id": instance_id}


def _target_player(payload: Mapping[str, Any]) -> dict[str, Any]:
    player_id = payload.get("player_id")
    if set(payload) != {"player_id"} or not isinstance(player_id, str):
        raise ValueError("this command takes exactly one player_id.")
    return {"player_id": player_id}


def _position(payload: Mapping[str, Any]) -> dict[str, Any]:
    q, r = payload.get("q"), payload.get("r")
    if set(payload) != {"q", "r"} or type(q) is not int or type(r) is not int:
        raise ValueError("this command takes exactly the whole numbers q and r.")
    return {"q": q, "r": r}


def _turn(payload: Mapping[str, Any]) -> dict[str, Any]:
    if set(payload) != {"turn"} or payload.get("turn") not in ("left", "right"):
        raise ValueError("this command takes exactly turn: 'left' or 'right'.")
    return {"turn": payload["turn"]}


def _own_skill(payload: Mapping[str, Any]) -> dict[str, Any]:
    skill_id = payload.get("skill_id")
    if set(payload) != {"skill_id"} or not isinstance(skill_id, str):
        raise ValueError("this command takes exactly one skill_id.")
    return {"skill_id": skill_id}


def _adjustment(payload: Mapping[str, Any]) -> dict[str, Any]:
    name, delta = payload.get("value"), payload.get("delta")
    if set(payload) != {"value", "delta"} or name not in VALUE_NAMES or type(delta) is not int or delta not in (1, -1):
        raise ValueError("this command takes exactly a value name and delta 1 or -1.")
    return {"value": name, "delta": delta}


def _one_entity(payload: Mapping[str, Any]) -> dict[str, Any]:
    if set(payload) != {"entity_id"} or type(payload["entity_id"]) is not str:
        raise ValueError("this command takes exactly an entity_id.")
    return {"entity_id": payload["entity_id"]}


def _pick_up(payload: Mapping[str, Any]) -> dict[str, Any]:
    if not {"entity_id"} <= set(payload) <= {"entity_id", "drop_id"} or not all(type(v) is str for v in payload.values()):
        raise ValueError("this command takes an entity_id and, with no room, a drop_id.")
    return dict(payload)


class PlaceholderEngine:
    engine_id = "placeholder"

    def __init__(
        self,
        skills: SkillRegistry | None = None,
        ruleset: Ruleset = PROTOTYPE,
        board_source: BoardSource | None = None,
    ) -> None:
        self._source = board_source or SyntheticBoard()
        self.engine_id = self._source.engine_id
        self._source.check(ruleset)
        self._prepared: PreparedBoard | None = None
        self._rules = ruleset
        self._registry = ruleset.apply(skills or build_registry())
        self._players = Players()  # ownership and suppression
        ENTITY_CATALOGUE.require_known(self._rules.entity_counts)
        self._entities = Entities()  # the pool is never published, only what lies on a place
        self._names: dict[str, str] = {}
        self._responder: str | None = None
        self._markers: dict[str, int] = {}
        self._board: BoardSnapshot | None = None
        # The only record of what is left to draw, and of what waits to be placed and whose it is.
        self._pools: DrawPools | None = None
        self._pending: tuple[str, PendingDiscovery] | None = None
        self._active_index = 0
        self._turns_passed = 0
        self._new_turn()
        self._started = False
        self._finished = False
        self._commands: dict[str, CommandSpec] = {
            "pass_turn": CommandSpec(
                "pass_turn", "Scaffold: end the current turn.", _no_payload
            ),
            "test_request": CommandSpec(
                "test_request", "Prototype: ask another player to respond.", _target_player
            ),
            "move": CommandSpec(
                "move", "Prototype: step to a connected neighbour.", _destination
            ),
            "test_mark": CommandSpec(
                "test_mark", "Prototype: add a test marker to another player.", _target_player
            ),
            "test_suppress": CommandSpec(
                "test_suppress", "Prototype: block or restore one of your own skills.", _own_skill
            ),
            "test_adjust": CommandSpec(
                "test_adjust", "Prototype: change one of your own values by one.", _adjustment
            ),
            "test_response": CommandSpec(
                "test_response", "Prototype: answer a request.", _no_payload
            ),
            **{name: CommandSpec(name, f"Prototype: {label}.", _no_payload) for name, label in _LABELS.items()},
        }
        if self._source.discovers:
            self._commands.update(
                {
                    "discover": CommandSpec("discover", "Prototype: discover a neighbouring position.", _position),
                    "rotate_placement": CommandSpec("rotate_placement", "Prototype: turn what was drawn.", _turn),
                    "confirm_placement": CommandSpec("confirm_placement", "Prototype: place what was drawn.", _no_payload),
                }
            )

            self._commands.update(
                {
                    "test_defeat": CommandSpec("test_defeat", "Prototype: beat an army where you stand.", _one_entity),
                    "test_pick_up": CommandSpec("test_pick_up", "Prototype: take up an item where you stand.", _pick_up),
                    "test_drop": CommandSpec("test_drop", "Prototype: put down one of your items.", _one_entity),
                }
            )

    @property
    def _player_ids(self) -> tuple[str, ...]:
        return self._players.ids

    # -- combinations ----------------------------------------------------------

    def _new_turn(self) -> None:
        self._allowance = self._rules.combination_allowance
        self._completed = 0
        self._phase = "movement"

    @property
    def _current_phase(self) -> str:
        # Not stored: a larger allowance reopens movement by itself.
        return "spent" if self._completed >= self._allowance else self._phase

    def _complete_combination(self) -> None:
        self._completed += 1
        self._phase = "movement"

    # -- setup -----------------------------------------------------------------

    def seat_limits(self) -> tuple[int, int]:
        return (self._rules.min_seats, self._rules.max_seats)

    def start_blockers(self, seats: Sequence[SeatSpec]) -> list[Blocker]:
        return []

    def setup(self, seats: Sequence[SeatSpec]) -> None:
        if self._started:
            raise CommandRejected("The game has already been set up.", code="already_started")
        if not seats:
            raise CommandRejected("At least one seat is required.", code="no_seats")
        self._players = Players.create(
            (seat.player_id for seat in seats),
            self._registry,
            self._rules.template_ids,
            self._rules.starting_values(),
        ).require_known(self._registry)
        self._names = {seat.player_id: seat.display_name for seat in seats}
        self._responder = None
        self._markers = dict.fromkeys(self._player_ids, 0)
        self._prepared = self._source.create(self._player_ids, self._rules)
        self._board = self._prepared.snapshot.require_players(self._player_ids)
        self._pools = self._prepared.pools
        self._pending = None
        population = self._prepared.population
        catalogue = population.catalogue if population else ENTITY_CATALOGUE
        self._entities = (
            population.entities
            if population
            else Entities.create(ENTITY_CATALOGUE, self._rules.entity_counts)
        ).require_known(
            catalogue,
            self._player_ids,
            {placed.instance_id for placed in self._board.board.tiles.values()},
        )
        self._active_index = 0
        self._turns_passed = 0
        self._new_turn()
        self._started = True

    # -- commands --------------------------------------------------------------

    def commands(self) -> Mapping[str, CommandSpec]:
        return self._commands

    def _move_choices(self, player_id: str) -> tuple[Choice, ...]:
        return tuple(
            Choice("move", f"Move to ({q},{r})", {"instance_id": instance_id})
            for instance_id, (q, r) in self._board.destinations(player_id).items()
        )

    # -- player values ---------------------------------------------------------

    def _within_limits(self, value_name: str, value: int) -> bool:
        highest = self._rules.highest(value_name)
        return value >= 0 and (highest is None or value <= highest)

    def _adjust_choices(self, player_id: str) -> tuple[Choice, ...]:
        player = self._players[player_id]
        return tuple(
            Choice("test_adjust", f"Test: {name} {delta:+d}", {"value": name, "delta": delta})
            for name in VALUE_NAMES
            for delta in (1, -1)
            if self._within_limits(name, getattr(player, name) + delta)
        )

    def _player_values(self) -> dict[str, dict[str, int]]:
        # Listed one by one, so that a new field on a player is not published by default.
        return {
            p.player_id: {
                "lives": p.lives,
                "max_lives": self._rules.max_lives,
                "glory": p.glory,
                "food": p.food,
                "wood": p.wood,
                "stone": p.stone,
            }
            for p in self._players
        }

    # -- skills ----------------------------------------------------------------

    def _suppress_choices(self, player_id: str) -> tuple[Choice, ...]:
        player = self._players[player_id]
        return tuple(
            Choice(
                "test_suppress",
                f"Test: {'restore' if skill_id in player.suppressed else 'suppress'} "
                f"{self._registry.skills[skill_id].name}",
                {"skill_id": skill_id},
            )
            for skill_id in player.skill_ids
        )

    def _skill_states(self) -> dict[str, list[dict[str, Any]]]:
        states = {}
        for player in self._players:
            player_id = player.player_id
            situation = Situation(
                starting_own_turn=player_id == self._player_ids[self._active_index]
                and self._pending is None
                and self._completed == 0
                and self._phase == "movement",
                sharing_a_position=self._board.shares_position(player_id),
            )
            states[player_id] = [
                self._registry.status(
                    skill_id, situation, suppressed=skill_id in player.suppressed
                ).public()
                for skill_id in player.skill_ids
            ]
        return states

    def interaction(self) -> Interaction | None:
        if not self._started or self._finished:
            return None
        active = self._player_ids[self._active_index]
        if self._responder is None:
            control = active
            decision = self._ordinary_decision(active)
        else:
            control = self._responder
            decision = PendingDecision(
                "prototype_response",
                "Respond to hand control back.",
                frozenset({"test_response"}),
                (Choice("test_response", "Test: respond"),),
                context=f"Prototype request from {self._names[active]}; not a game rule.",
            )
        return Interaction(
            turn_owner=active,
            control_owner=control,
            turn_number=self._turns_passed + 1,
            round_number=self._turns_passed // len(self._player_ids) + 1,
            decision=decision,
        )

    def _placement_decision(self) -> PendingDecision:
        # Nothing else is offered, so nothing can bypass it.
        return PendingDecision(
            "placement",
            "Turn what you discovered and confirm its placement.",
            frozenset({"rotate_placement", "confirm_placement"}),
            (
                Choice("rotate_placement", "Rotate left", {"turn": "left"}),
                Choice("confirm_placement", "Confirm placement"),
                Choice("rotate_placement", "Rotate right", {"turn": "right"}),
            ),
        )

    def _discover_choices(self, player_id: str) -> tuple[Choice, ...]:
        if self._pools is None:
            return ()
        return tuple(
            Choice("discover", f"Discover ({q},{r})", {"q": q, "r": r})
            for q, r in eligible_targets(self._board.board, self._pools, self._board.position_of(player_id))
        )

    # -- items -----------------------------------------------------------------

    def _holdings(self) -> Holdings | None:
        population = self._prepared.population if self._prepared else None
        if population is None:
            return None
        return Holdings(
            population.catalogue,
            self._prepared.items,
            self._rules.item_limits,
            self._player_ids,
            {placed.instance_id for placed in self._board.board.tiles.values()},
            self._rules.shared_slots,
        )

    def _place_of(self, player_id: str) -> str:
        return self._board.board.tiles[self._board.position_of(player_id)].instance_id

    def _item_choices(self, player_id: str) -> tuple[Choice, ...]:
        holdings = self._holdings()
        if holdings is None:
            return ()
        here = self._entities.at(OnPlace(self._place_of(player_id)))
        held = self._entities.held_by(player_id)
        choices = [
            Choice("test_defeat", f"Test: defeat {holdings.catalogue[e.definition_id].name}", {"entity_id": e.entity_id})
            for e in here
            if not e.item_up
        ]
        for entity in (e for e in here if e.item_up):
            item = holdings.item_of(entity)
            if not holdings.can_hold(item):
                continue
            if holdings.room_for(self._entities, player_id, item):
                choices.append(Choice("test_pick_up", f"Test: pick up {item.name}", {"entity_id": entity.entity_id}))
                continue
            choices += [
                Choice(
                    "test_pick_up",
                    f"Test: pick up {item.name}, leave {holdings.item_of(mine).name}",
                    {"entity_id": entity.entity_id, "drop_id": mine.entity_id},
                )
                for mine in held
                if holdings.slot_of(holdings.item_of(mine)) == holdings.slot_of(item)
            ]
        choices += [
            Choice("test_drop", f"Test: drop {holdings.item_of(e).name}", {"entity_id": e.entity_id}) for e in held
        ]
        # Tokens that read alike are offered once.
        return tuple({choice.label: choice for choice in choices}.values())

    def _apply_item(self, command: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        player_id = self._player_ids[self._active_index]
        holdings, place = self._holdings(), self._place_of(player_id)
        try:
            if command == "test_defeat":
                entities = holdings.defeat(self._entities, place, payload["entity_id"])
            elif command == "test_pick_up":
                entities = holdings.pick_up(
                    self._entities, player_id, place, payload["entity_id"], payload.get("drop_id")
                )
            else:
                entities = holdings.drop(self._entities, player_id, place, payload["entity_id"])
        except HoldingError as exc:
            raise CommandRejected(exc.message, code=exc.code) from exc
        self._entities = entities
        return {"player_id": player_id, **payload}

    def _ordinary_decision(self, active: str) -> PendingDecision:
        if self._pending is not None:
            return self._placement_decision()
        phase = self._current_phase
        if phase == "mandatory":
            # Nothing else is offered, so nothing can bypass it.
            return PendingDecision(
                "test_mandatory",
                "Resolve the test interaction first.",
                frozenset({"test_resolve"}),
                (Choice("test_resolve", _LABELS["test_resolve"]),),
                context="Synthetic mandatory interaction; not a game rule.",
            )
        steps = [name for name in _PHASE_COMMANDS[phase] if name != "move"]
        # From an action phase a move starts the next combination, so one must remain.
        may_move = phase == "movement" or (phase == "action" and self._completed + 1 < self._allowance)
        others = [other for other in self._player_ids if other != active]
        discoveries = self._discover_choices(active) if may_move else ()
        prompt = "Move, discover or skip movement, or end your turn." if discoveries and phase == "movement" else _PROMPTS[phase]
        commands = {"pass_turn", "test_request", "test_mark", "test_extra", "test_suppress", "test_adjust", *steps}
        if self._holdings() is not None:
            commands |= ITEM_COMMANDS
        if may_move:
            commands.add("move")
            # Not offered once nothing is left to draw. With something left but no target
            # here, it stays a command, and there is simply no choice.
            if self._pools is not None and not self._pools.is_empty():
                commands.add("discover")
        return PendingDecision(
            "end_turn",
            prompt,
            frozenset(commands),
            (
                Choice("pass_turn", "End Turn"),
                *(Choice(name, _LABELS[name]) for name in steps),
                Choice("test_extra", _LABELS["test_extra"]),
                *(
                    Choice("test_request", f"Test: ask {self._names[other]} to respond", {"player_id": other})
                    for other in others
                ),
                *(
                    Choice("test_mark", f"Test: add marker to {self._names[other]}", {"player_id": other})
                    for other in others
                ),
                *(self._move_choices(active) if may_move else ()),
                *discoveries,
                *self._suppress_choices(active),
                *self._adjust_choices(active),
                *self._item_choices(active),
            ),
        )

    def _other_player(self, player_id: str) -> str:
        if player_id not in self._player_ids or player_id == self._player_ids[self._active_index]:
            raise CommandRejected("Choose another player.", code="invalid_target")
        return player_id

    def board(self) -> BoardSnapshot | None:
        return self._board

    def apply(self, command: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        if not self._started or self._finished:
            raise CommandRejected("The game is not running.", code="not_running")
        if command == "test_response":
            if self._responder is None:
                raise CommandRejected("No response is pending.", code="no_response_pending")
            responder, self._responder = self._responder, None
            return {"responded_by": responder}
        if self._responder is not None:
            raise CommandRejected("A response is pending.", code="response_pending")
        if command not in self._ordinary_decision(self._player_ids[self._active_index]).commands:
            raise CommandRejected("That is not possible now.", code="not_in_this_phase")
        if command in DISCOVERY_COMMANDS:
            try:
                return self._apply_discovery(command, payload)
            except DiscoveryError as exc:
                raise CommandRejected(exc.message, code=exc.code) from exc
        if command == "skip_movement":
            self._phase = "action"
            return {"phase": self._current_phase}
        if command in ("test_action", "skip_action", "test_resolve"):
            self._complete_combination()
            return {"completed": self._completed}
        if command == "test_extra":
            self._allowance += 1
            return {"allowance": self._allowance}
        if command == "test_suppress":
            owner = self._players[self._player_ids[self._active_index]]
            skill_id = payload["skill_id"]
            if skill_id not in owner.skill_ids:
                raise CommandRejected("That is not one of your skills.", code="not_owned")
            owner = owner.with_suppression_toggled(skill_id)
            self._players = self._players.updated(owner, self._registry)
            return {
                "player_id": owner.player_id,
                "skill_id": skill_id,
                "suppressed": skill_id in owner.suppressed,
            }
        if command == "test_adjust":
            owner = self._players[self._player_ids[self._active_index]]
            name = payload["value"]
            value = getattr(owner, name) + payload["delta"]
            if not self._within_limits(name, value):
                raise CommandRejected("That value cannot go further.", code="out_of_range")
            self._players = self._players.updated(owner.with_value(name, value), self._registry)
            return {"player_id": owner.player_id, "value": name, "now": value}
        if command in ITEM_COMMANDS:
            return self._apply_item(command, payload)
        if command == "move":
            # The mover is whoever holds control, never a player named by the client.
            mover = self.interaction().control_owner
            target = payload["instance_id"]
            if target not in self._board.destinations(mover):
                raise CommandRejected("That place cannot be reached from here.", code="invalid_destination")
            self._board = self._board.moved(mover, target).require_players(self._player_ids)
            if self._phase == "action":
                self._complete_combination()  # the optional action is skipped
            self._phase = "mandatory" if target == self._prepared.interaction_at else "action"
            return {"moved": mover, "instance_id": target}
        if command == "test_mark":
            target = self._other_player(payload["player_id"])
            self._markers[target] += 1
            return {"marked": target, "markers": self._markers[target]}
        if command == "test_request":
            target = self._other_player(payload["player_id"])
            self._responder = target
            return {"requested": target}
        if command == "pass_turn":
            previous = self._player_ids[self._active_index]
            self._active_index = (self._active_index + 1) % len(self._player_ids)
            self._turns_passed += 1
            self._new_turn()
            return {"passed_by": previous, "active_player_id": self._player_ids[self._active_index]}
        raise CommandRejected("Unknown command.", code="unknown_command")

    def _apply_discovery(self, command: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Every new value is made before any is kept, so a refusal changes nothing."""

        if command == "discover":
            # The discoverer is whoever holds control, never a player named by the client.
            discoverer = self.interaction().control_owner
            pending, pools = discover(
                self._board.board,
                self._pools,
                self._board.position_of(discoverer),
                (payload["q"], payload["r"]),
                self._pending,
            )
            if self._phase == "action":
                self._complete_combination()  # the optional action is skipped
            self._pools, self._pending = pools, (discoverer, pending)
            return {"discovered_by": discoverer, "instance_id": pending.instance.instance_id}
        discoverer, pending = self._pending
        if command == "rotate_placement":
            pending = rotate(self._board.board.definitions, pending, payload["turn"])
            self._pending = (discoverer, pending)
            return {"rotation": pending.instance.rotation}
        board = widened(confirm(self._board, discoverer, pending)).require_players(self._player_ids)
        entities = self._entities
        population = self._prepared.population
        if population is not None:
            entities = populate(
                entities,
                population.catalogue,
                pending.instance.instance_id,
                population.wanted(pending.instance.tile_id, pending.source_pool),
                self._player_ids,
                {placed.instance_id for placed in board.board.tiles.values()},
            )
        self._board, self._entities, self._pending, self._phase = board, entities, None, "action"
        return {"moved": discoverer, "instance_id": pending.instance.instance_id}

    def _discovery_state(self) -> dict[str, Any]:
        if self._pools is None:
            return {}
        first, second = self._pools.remaining()
        pending = None
        if self._pending is not None:
            owner, waiting = self._pending
            pending = {"player_id": owner, **describe_pending(self._board.board.definitions, waiting)}
        return {"draw_pools": {"pool_1": first, "pool_2": second}, "pending_placement": pending}

    def _entity_state(self) -> dict[str, Any]:
        population = self._prepared.population if self._prepared else None
        if population is None:
            return {}
        return {
            "entity_pool": len(self._entities.at(InSupply())),
            "entities": describe_entities(self._entities, population.catalogue, self._prepared.items),
            "player_items": self._player_items(),
            "item_limits": dict(self._rules.item_limits),
        }

    def _player_items(self) -> dict[str, list[dict[str, str]]]:
        holdings = self._holdings()
        return {
            player_id: [
                {"entity_id": e.entity_id, "item_id": item.item_id, "name": item.name, "item_type": item.item_type}
                for e in self._entities.held_by(player_id)
                for item in (holdings.item_of(e),)
            ]
            for player_id in self._player_ids
        }

    # -- state -----------------------------------------------------------------

    def is_finished(self) -> bool:
        return self._finished

    def project(self, viewer: ViewerContext) -> dict[str, Any]:
        return {
            "engine": self.engine_id,
            "player_ids": list(self._player_ids),
            "active_player_id": self._player_ids[self._active_index] if self._started else None,
            "turns_passed": self._turns_passed,
            "test_markers": dict(self._markers),
            "skills": self._skill_states(),
            "player_values": self._player_values(),
            "turn_progress": {
                "phase": self._current_phase,
                "completed": self._completed,
                "allowance": self._allowance,
            },
            "finished": self._finished,
            "commands": sorted(self._commands),
            **self._discovery_state(),
            **self._entity_state(),
        }

    def results(self) -> dict[str, Any]:
        return {"engine": self.engine_id, "turns_passed": self._turns_passed}
