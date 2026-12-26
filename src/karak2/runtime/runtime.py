"""One game runtime: session state plus a gameplay engine, behind one boundary.

Design rules (all verified by tests):

* Pure Python, thread-safe, no network or HTTP knowledge.
* Exactly one mutation boundary, :meth:`GameRuntime._mutate`. Every state
  change, including lifecycle transitions, passes through it, under the
  runtime's own non-reentrant lock. The order of checks is fixed:

  credential -> closed/faulted -> lifecycle -> revision -> authority -> operation

* A successful mutation increments the revision exactly once. A rejection
  (:class:`~karak2.runtime.errors.Karak2Error`) changes nothing and does not
  increment it. Any other exception is a defect: the runtime becomes FAULTED
  (one revision increment) and the exception propagates.
* Operations must validate completely before they change state; there is no
  rollback. The engine contract imposes the same rule on engines.
* Lifecycle changes are made only by :meth:`GameRuntime._transition`, which
  consults the table in :mod:`karak2.runtime.lifecycle`.
* The runtime is the single owner of seat ownership (:class:`SeatTable`).
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Collection, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Generic, TypeVar

from karak2.engine import (
    Blocker,
    BoardSnapshot,
    CommandRejected,
    GameEngine,
    Interaction,
    SeatSpec,
)
from karak2.runtime.commands import holds_control
from karak2.runtime.credentials import CredentialStore
from karak2.runtime.errors import (
    AuthorizationDenied,
    Conflict,
    InvalidCredential,
    Karak2Error,
    LifecycleConflict,
    MissingCredential,
    NotFound,
    ReentrantMutation,
    RevisionConflict,
    RevisionRequired,
    RuntimeClosed,
    RuntimeFaulted,
    ValidationFailed,
)
from karak2.runtime.identity import (
    clean_display_name,
    is_valid_player_id,
    new_game_id,
    new_participant_id,
    validate_expected_revision,
)
from karak2.runtime.lifecycle import Lifecycle, require_transition
from karak2.runtime.participants import Participant, ParticipantRoster
from karak2.runtime.projection import build_projection
from karak2.runtime.rooms import default_room_name, is_valid_room_code
from karak2.runtime.seats import Seat, SeatTable

_log = logging.getLogger("karak2.runtime")

#: The revision of a runtime that has just been created.
CREATION_REVISION = 0

T = TypeVar("T")


class ParticipationMode(str, Enum):
    """Hotseat and Multiplayer share one runtime; they differ only in seat assignment.

    Hotseat: the host is the only participant and owns every seat automatically.
    Multiplayer: other participants join and the host assigns seats.
    """

    HOTSEAT = "hotseat"
    MULTIPLAYER = "multiplayer"


class OutcomeReason(str, Enum):
    COMPLETED = "completed"
    ABORTED = "aborted"


class InvariantViolation(RuntimeError):
    """The runtime's own consistency rules no longer hold (an internal defect)."""


@dataclass(frozen=True)
class RuntimeAccess:
    """A verified participant identity within one game. Carries no secret."""

    game_id: str
    participant_id: str


@dataclass(frozen=True)
class Admission:
    """Result of creating or joining a game. The token is shown exactly once."""

    participant: Participant
    access: RuntimeAccess
    token: str = field(repr=False)


@dataclass(frozen=True)
class Mutation(Generic[T]):
    """A successful mutation: the new revision and the operation's value."""

    revision: int
    value: T


@dataclass(frozen=True)
class CommandResult:
    result: dict[str, Any]
    game_finished: bool


@dataclass(frozen=True)
class GameOutcome:
    reason: OutcomeReason
    engine_results: dict[str, Any] | None

    def to_dict(self) -> dict[str, Any]:
        return {"reason": self.reason.value, "engine": self.engine_results}


@dataclass(frozen=True)
class RoomStatus:
    """Public facts about a Multiplayer room, for discovery. Contains nothing private.

    ``accepting`` is true while the lobby is open and not full. A full lobby is
    not accepting but is still a lobby (its room code stays reserved).
    """

    accepting: bool
    room_name: str
    host_display_name: str
    participant_count: int
    capacity: int


@dataclass(frozen=True)
class FaultInfo:
    """Deliberately free of the exception's text, which could contain secrets."""

    code: str
    message: str
    at_revision: int
    error_type: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "at_revision": self.at_revision,
            "error_type": self.error_type,
        }


class GameRuntime:
    """Use :meth:`create`; the constructor is not part of the public interface."""

    def __init__(
        self,
        *,
        game_id: str,
        participation_mode: ParticipationMode,
        engine: GameEngine,
        room_name: str | None = None,
        room_code: str | None = None,
    ) -> None:
        self._game_id = game_id
        self._mode = participation_mode
        self._engine = engine
        self._room_name = room_name
        self._room_code = room_code
        self._lifecycle = Lifecycle.LOBBY
        self._revision = CREATION_REVISION
        self._roster = ParticipantRoster()
        self._seats = SeatTable()
        self._credentials = CredentialStore()
        self._outcome: GameOutcome | None = None
        self._fault_info: FaultInfo | None = None
        self._lock = threading.Lock()
        self._lock_owner: int | None = None

    # -- creation --------------------------------------------------------------

    @classmethod
    def create(
        cls,
        *,
        participation_mode: ParticipationMode,
        host_display_name: str,
        engine: GameEngine,
        game_id: str | None = None,
        room_name: str | None = None,
        room_code: str | None = None,
    ) -> tuple[GameRuntime, Admission]:
        """Create a runtime in LOBBY with its host. Revision starts at ``CREATION_REVISION``.

        Room labels exist for Multiplayer only. A Multiplayer room name defaults
        to ``<host>'s game``; names need not be unique. A room code is supplied
        by whoever allocates codes (the registry) and is only a label here.
        """

        mode = ParticipationMode(participation_mode)
        name = clean_display_name(host_display_name, what="host name")
        if mode is ParticipationMode.HOTSEAT:
            if room_name is not None or room_code is not None:
                raise ValidationFailed(
                    "Room names and codes apply to multiplayer games only.", code="room_not_applicable"
                )
        else:
            room_name = (
                clean_display_name(room_name, what="room name") if room_name is not None else default_room_name(name)
            )
            if room_code is not None and not is_valid_room_code(room_code):
                raise ValidationFailed("The room code is not well formed.", code="invalid_room_code")
        runtime = cls(
            game_id=game_id or new_game_id(),
            participation_mode=mode,
            engine=engine,
            room_name=room_name,
            room_code=room_code,
        )
        host = Participant(new_participant_id(), name, is_host=True)
        runtime._roster.add(host)
        token = runtime._credentials.issue(host.participant_id)
        access = RuntimeAccess(runtime._game_id, host.participant_id)
        return runtime, Admission(host, access, token)

    # -- plain properties (single attribute reads are atomic) -----------------

    @property
    def game_id(self) -> str:
        return self._game_id

    @property
    def participation_mode(self) -> ParticipationMode:
        return self._mode

    @property
    def lifecycle(self) -> Lifecycle:
        return self._lifecycle

    @property
    def revision(self) -> int:
        return self._revision

    @property
    def engine_id(self) -> str:
        return self._engine.engine_id

    @property
    def room_name(self) -> str | None:
        return self._room_name

    @property
    def room_code(self) -> str | None:
        """The code this room was created with. Only meaningful while the lifecycle is LOBBY."""

        return self._room_code

    def room_status(self) -> RoomStatus | None:
        """Public discovery facts, or ``None`` for a Hotseat game. Takes no credential."""

        if self._mode is not ParticipationMode.MULTIPLAYER:
            return None
        with self._held():
            host = self._roster.host()
            capacity = self._engine.seat_limits()[1]
            accepting = self._lifecycle is Lifecycle.LOBBY and len(self._roster) < capacity
            return RoomStatus(
                accepting=accepting,
                room_name=self._room_name or "",
                host_display_name=host.display_name if host else "",
                participant_count=len(self._roster),
                capacity=capacity,
            )

    def __repr__(self) -> str:
        return f"GameRuntime(game_id={self._game_id!r}, lifecycle={self._lifecycle.value!r}, revision={self._revision})"

    # -- locking ---------------------------------------------------------------

    @contextmanager
    def _held(self) -> Iterator[None]:
        me = threading.get_ident()
        if self._lock_owner == me:
            raise ReentrantMutation(
                "A runtime operation was started from inside another operation of the same runtime."
            )
        with self._lock:
            self._lock_owner = me
            try:
                yield
            finally:
                self._lock_owner = None

    # -- credentials -----------------------------------------------------------

    def authenticate(self, token: str | None) -> RuntimeAccess:
        """Resolve a raw participant token to a verified identity in this game."""

        if token is None or token == "":
            raise MissingCredential("No participant credential was presented.")
        with self._held():
            participant_id = self._credentials.resolve(token)
            if participant_id is None or participant_id not in self._roster:
                raise InvalidCredential("The participant credential is not valid for this game.")
            return RuntimeAccess(self._game_id, participant_id)

    # -- the mutation boundary -------------------------------------------------

    def _mutate(
        self,
        operation: Callable[[Participant | None], T],
        *,
        access: RuntimeAccess | None,
        lifecycles: Collection[Lifecycle],
        expected_revision: int | None,
        require_revision: bool = True,
        host_only: bool = False,
        allow_faulted: bool = False,
    ) -> Mutation[T]:
        with self._held():
            participant = self._verify_access(access) if access is not None else None
            self._require_operational(allow_faulted)
            if self._lifecycle not in lifecycles:
                raise LifecycleConflict(
                    f"This operation is not allowed while the game is {self._lifecycle.value}.",
                    details={
                        "lifecycle": self._lifecycle.value,
                        "allowed": sorted(state.value for state in lifecycles),
                    },
                )
            self._check_revision(expected_revision, require_revision)
            if host_only and (participant is None or not participant.is_host):
                raise AuthorizationDenied("Only the host may do this.", code="host_only")

            try:
                value = operation(participant)
                self._check_invariants()
            except Karak2Error:
                raise
            except Exception as exc:
                self._fault(exc)
                raise

            self._revision += 1
            return Mutation(self._revision, value)

    def _verify_access(self, access: RuntimeAccess) -> Participant:
        if access.game_id != self._game_id:
            raise InvalidCredential("The participant credential is not valid for this game.")
        participant = self._roster.get(access.participant_id)
        if participant is None or not self._credentials.has_credential(access.participant_id):
            raise InvalidCredential("The participant credential is not valid for this game.")
        return participant

    def _require_operational(self, allow_faulted: bool) -> None:
        if self._lifecycle is Lifecycle.CLOSED:
            raise RuntimeClosed("This game has been closed.")
        if self._lifecycle is Lifecycle.FAULTED and not allow_faulted:
            raise RuntimeFaulted("This game hit an internal fault and can only be closed.")

    def _check_revision(self, expected: int | None, required: bool) -> None:
        if expected is None:
            if required:
                raise RevisionRequired("The expected revision must be stated for this operation.")
            return
        expected = validate_expected_revision(expected)
        if expected != self._revision:
            raise RevisionConflict(expected, self._revision)

    def _transition(self, target: Lifecycle) -> None:
        require_transition(self._lifecycle, target)
        self._lifecycle = target

    def _fault(self, exc: Exception) -> None:
        _log.error("Runtime %s faulted (%s).", self._game_id, type(exc).__name__, exc_info=exc)
        if self._lifecycle not in (Lifecycle.CLOSED, Lifecycle.FAULTED):
            self._transition(Lifecycle.FAULTED)
        self._revision += 1
        self._fault_info = FaultInfo(
            code="internal_error",
            message="An internal error occurred; the game can no longer continue.",
            at_revision=self._revision,
            error_type=type(exc).__name__,
        )

    def _check_invariants(self) -> None:
        if self._lifecycle in (Lifecycle.FAULTED, Lifecycle.CLOSED):
            return  # a faulted or closed runtime must stay closable even if its state is damaged
        if self._roster.host_count() != 1:
            raise InvariantViolation("A game must have exactly one host.")
        member_ids = {p.participant_id for p in self._roster.all()}
        for seat in self._seats.seats():
            if not is_valid_player_id(seat.player_id):
                raise InvariantViolation(f"Invalid player identifier {seat.player_id!r}.")
        if not self._seats.owner_ids() <= member_ids:
            raise InvariantViolation("A seat is owned by someone who is not a participant.")
        with_credentials = {pid for pid in member_ids if self._credentials.has_credential(pid)}
        if with_credentials != member_ids:
            raise InvariantViolation("Credentials and participants are out of step.")
        if self._lifecycle in (Lifecycle.IN_GAME, Lifecycle.RESULTS) and not self._seats.locked:
            raise InvariantViolation("Seats must be locked once the game has started.")
        if self._lifecycle is Lifecycle.RESULTS and self._outcome is None:
            raise InvariantViolation("A game in RESULTS must have an outcome.")
        if self._lifecycle is Lifecycle.IN_GAME:
            self._check_interaction()
            self._check_board()

    def _check_interaction(self) -> None:
        """A running game names one seated, owned control owner and a seated turn owner."""

        current = self._engine.interaction()
        if current is None:
            raise InvariantViolation("A running game must have a control owner.")
        seated = {seat.player_id for seat in self._seats.seats()}
        if current.turn_owner not in seated or current.control_owner not in seated:
            raise InvariantViolation("Turn and control must belong to seated players.")
        if self._seats.owner_of(current.control_owner) is None:
            raise InvariantViolation("The control owner's seat has no participant.")

    def _check_board(self) -> None:
        """A board validates itself when built; here only its type is checked."""

        current = self._engine.board()
        if current is not None and not isinstance(current, BoardSnapshot):
            raise InvariantViolation("The engine's board is not a board snapshot.")

    # -- lobby: membership -----------------------------------------------------

    def join(self, display_name: str) -> Mutation[Admission]:
        """Admit a new participant (Multiplayer lobby only). No credential needed."""

        def operation(_: Participant | None) -> Admission:
            name = clean_display_name(display_name)
            if self._mode is ParticipationMode.HOTSEAT:
                raise Conflict("A hotseat game has no other participants.", code="hotseat_no_join")
            if len(self._roster) >= self._engine.seat_limits()[1]:
                raise Conflict("The game is full.", code="game_full")
            participant = Participant(new_participant_id(), name, is_host=False)
            self._roster.add(participant)
            token = self._credentials.issue(participant.participant_id)
            return Admission(participant, RuntimeAccess(self._game_id, participant.participant_id), token)

        return self._mutate(
            operation,
            access=None,
            lifecycles={Lifecycle.LOBBY},
            expected_revision=None,
            require_revision=False,
        )

    def leave(self, access: RuntimeAccess, expected_revision: int | None) -> Mutation[list[str]]:
        """A non-host participant leaves the lobby; their seats are released.

        Returns the released player identifiers.
        """

        def operation(participant: Participant | None) -> list[str]:
            assert participant is not None
            if participant.is_host:
                raise Conflict("The host cannot leave; the host closes the game.", code="host_cannot_leave")
            released = self._seats.release_participant(participant.participant_id)
            self._roster.remove(participant.participant_id)
            self._credentials.revoke(participant.participant_id)
            return released

        return self._mutate(
            operation,
            access=access,
            lifecycles={Lifecycle.LOBBY},
            expected_revision=expected_revision,
        )

    # -- lobby: seats ----------------------------------------------------------

    def add_seat(
        self, access: RuntimeAccess, expected_revision: int | None, display_name: str | None = None
    ) -> Mutation[Seat]:
        def operation(participant: Participant | None) -> Seat:
            assert participant is not None
            name = clean_display_name(display_name, what="seat name") if display_name is not None else None
            if len(self._seats) >= self._engine.seat_limits()[1]:
                raise Conflict("The maximum number of seats has been reached.", code="seat_limit_reached")
            owner = participant.participant_id if self._mode is ParticipationMode.HOTSEAT else None
            return self._seats.add(name, owner)

        return self._lobby_host_mutation(operation, access, expected_revision)

    def remove_seat(self, access: RuntimeAccess, expected_revision: int | None, player_id: str) -> Mutation[Seat]:
        return self._lobby_host_mutation(lambda _p: self._seats.remove(player_id), access, expected_revision)

    def assign_seat(
        self,
        access: RuntimeAccess,
        expected_revision: int | None,
        player_id: str,
        participant_id: str,
        *,
        reassign: bool = False,
    ) -> Mutation[str | None]:
        """Give a seat to a participant. Returns the previous owner, if any.

        Taking a seat from its current owner requires ``reassign=True``.
        """

        def operation(_: Participant | None) -> str | None:
            self._roster.require(participant_id)
            return self._seats.assign(player_id, participant_id, reassign=reassign)

        return self._lobby_host_mutation(operation, access, expected_revision)

    def unassign_seat(self, access: RuntimeAccess, expected_revision: int | None, player_id: str) -> Mutation[str]:
        return self._lobby_host_mutation(lambda _p: self._seats.unassign(player_id), access, expected_revision)

    def _lobby_host_mutation(
        self, operation: Callable[[Participant | None], T], access: RuntimeAccess, expected_revision: int | None
    ) -> Mutation[T]:
        return self._mutate(
            operation,
            access=access,
            lifecycles={Lifecycle.LOBBY},
            expected_revision=expected_revision,
            host_only=True,
        )

    # -- lifecycle transitions -------------------------------------------------

    def start(self, access: RuntimeAccess, expected_revision: int | None) -> Mutation[None]:
        """LOBBY -> IN_GAME. The engine is set up before any runtime state changes."""

        def operation(_: Participant | None) -> None:
            blockers = self._start_blockers()
            if blockers:
                raise Conflict(
                    "The game is not ready to start.",
                    code="not_ready",
                    details={"blockers": [{"code": b.code, "message": b.message} for b in blockers]},
                )
            try:
                self._engine.setup(self._seat_specs())
            except CommandRejected as exc:
                raise Conflict(exc.message, code=exc.code) from exc
            self._seats.lock()
            self._transition(Lifecycle.IN_GAME)

        return self._mutate(
            operation,
            access=access,
            lifecycles={Lifecycle.LOBBY},
            expected_revision=expected_revision,
            host_only=True,
        )

    def abort(self, access: RuntimeAccess, expected_revision: int | None) -> Mutation[None]:
        """IN_GAME -> RESULTS with an ``aborted`` outcome. Host only."""

        def operation(_: Participant | None) -> None:
            self._outcome = GameOutcome(OutcomeReason.ABORTED, None)
            self._transition(Lifecycle.RESULTS)

        return self._mutate(
            operation,
            access=access,
            lifecycles={Lifecycle.IN_GAME},
            expected_revision=expected_revision,
            host_only=True,
        )

    def close(self, access: RuntimeAccess, expected_revision: int | None) -> Mutation[None]:
        """LOBBY, RESULTS or FAULTED -> CLOSED. Host only; revokes every credential.

        An active game must be aborted first. Removal from a registry is the
        registry's job (:meth:`RuntimeRegistry.close_game`).
        """

        def operation(_: Participant | None) -> None:
            self._transition(Lifecycle.CLOSED)
            self._credentials.revoke_all()

        return self._mutate(
            operation,
            access=access,
            lifecycles={Lifecycle.LOBBY, Lifecycle.RESULTS, Lifecycle.FAULTED},
            expected_revision=expected_revision,
            host_only=True,
            allow_faulted=True,
        )

    # -- gameplay --------------------------------------------------------------

    def execute_command(
        self,
        access: RuntimeAccess,
        expected_revision: int | None,
        command: str,
        payload: Mapping[str, Any] | None = None,
    ) -> Mutation[CommandResult]:
        """Dispatch one gameplay command through the engine.

        If the engine reports the game finished, the move to RESULTS happens in
        the same locked operation and the same revision increment.
        """

        def operation(participant: Participant | None) -> CommandResult:
            assert participant is not None
            spec = self._engine.commands().get(command)
            if spec is None:
                raise NotFound("Unknown command.", code="unknown_command")
            try:
                validated = spec.validate(dict(payload or {}))
            except ValueError as exc:
                raise ValidationFailed(str(exc) or "Invalid payload.", code="invalid_payload") from exc
            # Authority is decided here; legality is decided by the engine in apply().
            current = self._engine.interaction()
            if not holds_control(current.control_owner, self._seats.owned_by(participant.participant_id)):
                raise AuthorizationDenied("You may not issue this command now.", code="command_not_allowed")
            if command not in current.decision.commands:
                raise Conflict("That does not answer the current decision.", code="command_not_offered")
            try:
                result = self._engine.apply(command, validated)
            except CommandRejected as exc:
                raise Conflict(exc.message, code=exc.code) from exc
            finished = bool(self._engine.is_finished())
            if finished:
                self._outcome = GameOutcome(OutcomeReason.COMPLETED, dict(self._engine.results()))
                self._transition(Lifecycle.RESULTS)
            return CommandResult(dict(result), finished)

        return self._mutate(
            operation,
            access=access,
            lifecycles={Lifecycle.IN_GAME},
            expected_revision=expected_revision,
        )

    # -- reads -----------------------------------------------------------------

    def project(self, access: RuntimeAccess, since_revision: int | None = None) -> dict[str, Any] | None:
        """The state as seen by one participant.

        Returns ``None`` when ``since_revision`` equals the current revision
        (nothing changed). A ``since_revision`` ahead of the server is answered
        with the full state. Never mutates and never changes the revision.
        """

        if since_revision is not None:
            since_revision = validate_expected_revision(since_revision)
        with self._held():
            viewer = self._verify_access(access)
            if since_revision is not None and since_revision == self._revision:
                return None
            in_lobby = self._lifecycle is Lifecycle.LOBBY
            return build_projection(
                game_id=self._game_id,
                revision=self._revision,
                lifecycle=self._lifecycle,
                participation_mode=self._mode.value,
                engine_id=self._engine.engine_id,
                room=self._room_view(),
                viewer=viewer,
                participants=self._roster.all(),
                seats=self._seats.seats(),
                owner_of=self._seats.owner_of,
                seat_limits=self._engine.seat_limits(),
                blockers=self._start_blockers() if in_lobby else [],
                available_commands=self._available_commands(viewer),
                fault=self._fault_info.to_dict() if self._fault_info else None,
                outcome=self._outcome.to_dict() if self._outcome else None,
                project_game=self._engine.project,
                interaction=self._interaction(),
                board=self._engine.board() if self._lifecycle is Lifecycle.IN_GAME else None,
            )

    def _interaction(self) -> Interaction | None:
        return self._engine.interaction() if self._lifecycle is Lifecycle.IN_GAME else None

    def _available_commands(self, viewer: Participant) -> list[str]:
        """Commands this viewer may issue right now, as a hint for clients.

        Empty unless the viewer owns the control owner's seat. The runtime re-checks
        authority and the engine legality on every command, so this list never grants
        anything.
        """

        current = self._interaction()
        if current is None or not holds_control(current.control_owner, self._seats.owned_by(viewer.participant_id)):
            return []
        return sorted(current.decision.commands)  # whether or not a command takes a payload

    def _room_view(self) -> dict[str, Any] | None:
        if self._mode is not ParticipationMode.MULTIPLAYER:
            return None
        in_lobby = self._lifecycle is Lifecycle.LOBBY
        return {"name": self._room_name, "code": self._room_code if in_lobby else None}

    # -- readiness -------------------------------------------------------------

    def _seat_specs(self) -> list[SeatSpec]:
        return [SeatSpec(seat.player_id, seat.display_name) for seat in self._seats.seats()]

    def _start_blockers(self) -> list[Blocker]:
        # Initial readiness POLICY, not a runtime invariant: nothing else in the runtime assumes that
        # every participant owns a seat, so non-playing hosts and spectators remain possible later
        # by changing only these rules (and adding a participant role).
        blockers: list[Blocker] = []
        minimum, _maximum = self._engine.seat_limits()
        if len(self._seats) < minimum:
            blockers.append(Blocker("too_few_seats", f"At least {minimum} seats are required."))
        for player_id in self._seats.unowned():
            blockers.append(Blocker("unassigned_seat", f"Seat {player_id} has no owner."))
        for participant in self._roster.all():
            if not self._seats.owned_by(participant.participant_id):
                code = "host_without_seat" if participant.is_host else "participant_without_seat"
                blockers.append(Blocker(code, f"{participant.display_name} owns no seat."))
        blockers.extend(self._engine.start_blockers(self._seat_specs()))
        return blockers
