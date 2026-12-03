"""R03-MC03 synthetic-only cumulative reservation prototype.

Research fixture only. No production launch, historical reads, acquisition,
numerical operating approval, or shared L1 integration.
"""

from __future__ import annotations

import fcntl
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

SCHEMA = 1
MAX_INTEGER = (1 << 63) - 1


class ReservationBlocked(RuntimeError):
    """Admission failed closed; no worker launch is authorized."""


def _integer(value: object, name: str) -> int:
    if type(value) is not int or not 0 <= value <= MAX_INTEGER:
        raise ReservationBlocked(f"invalid {name}")
    return value


def _unique_json_object(pairs):
    """Reject ambiguous JSON objects at every nesting level."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ReservationBlocked("duplicate JSON key")
        result[key] = value
    return result


def _sync_directory(directory: Path) -> None:
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_atomic(path: Path, payload: bytes) -> None:
    fd, temporary = tempfile.mkstemp(prefix=".mc03-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        _sync_directory(path.parent)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


@contextmanager
def _exclusive_lock(path: Path, *, initialize: bool = False):
    flags = os.O_RDWR | os.O_NOFOLLOW

    if initialize:
        flags |= os.O_CREAT | os.O_EXCL

    try:
        fd = os.open(path, flags, 0o600)

        with os.fdopen(fd, "r+b") as stream:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
            try:
                if initialize:
                    _sync_directory(path.parent)
                yield
            finally:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
    except OSError as exc:
        raise ReservationBlocked("coordination failure") from exc





# Replacement controller — Phase A: session ownership.
# Synthetic-only foundation. Not an admission interface.
# Recovery, journal accounting and IPC are implemented; production launch integration is not.





# Replacement controller — Phase B: transaction journal foundation.
# Private storage component. Caller must hold exclusive coordination.
# Not connected to reservation admission or recovery authorization.


class _SyntheticTransactionJournal:
    """Append-only transaction evidence for a single synthetic session."""

    def __init__(
        self,
        directory: Path,
        session_id: str,
        cumulative_allowance: int,
    ):
        self.directory = Path(directory)
        self.path = self.directory / "reservations.journal"
        self.limit = _integer(
            cumulative_allowance, "cumulative allowance"
        )

        if (
            type(session_id) is not str
            or not session_id
            or len(session_id) > 128
        ):
            raise ReservationBlocked("invalid journal session identity")

        self.session_id = session_id

    def _initialize_locked(self) -> None:
        """Create an empty journal without replacing prior evidence."""
        try:
            fd = os.open(
                self.path,
                os.O_WRONLY
                | os.O_CREAT
                | os.O_EXCL
                | os.O_NOFOLLOW,
                0o600,
            )

            try:
                os.fsync(fd)
            finally:
                os.close(fd)

            _sync_directory(self.directory)

        except OSError as exc:
            raise ReservationBlocked(
                "journal initialization failed"
            ) from exc

    def _validate(self, records: list) -> tuple:
        """Reconstruct committed accounting and any unresolved intent."""
        committed = []
        identities = set()
        total = 0
        pending = None

        fields = {
            "schema",
            "seq",
            "session_id",
            "attempt_id",
            "allowance",
            "prior_reserved_total",
            "new_reserved_total",
            "phase",
        }

        for sequence, record in enumerate(records, start=1):
            if type(record) is not dict or set(record) != fields:
                raise ReservationBlocked("invalid journal record")

            if (
                _integer(record["schema"], "journal schema") != SCHEMA
                or _integer(record["seq"], "journal sequence") != sequence
                or record["session_id"] != self.session_id
            ):
                raise ReservationBlocked("inconsistent journal identity")

            identity = record["attempt_id"]
            amount = _integer(record["allowance"], "journal allowance")
            prior = _integer(
                record["prior_reserved_total"], "journal prior total"
            )
            updated = _integer(
                record["new_reserved_total"], "journal updated total"
            )

            if (
                type(identity) is not str
                or not identity
                or len(identity) > 128
                or amount == 0
                or prior != total
                or amount > self.limit - total
                or updated != total + amount
            ):
                raise ReservationBlocked("invalid journal accounting")

            phase = record["phase"]

            if phase == "INTENT":
                if pending is not None or identity in identities:
                    raise ReservationBlocked(
                        "duplicate or overlapping journal intent"
                    )

                pending = record.copy()
                identities.add(identity)

            elif phase == "COMMITTED":
                if pending is None:
                    raise ReservationBlocked("commit without intent")

                expected = pending.copy()
                expected["phase"] = "COMMITTED"
                expected["seq"] = sequence

                if record != expected:
                    raise ReservationBlocked(
                        "commit contradicts journal intent"
                    )

                committed.append({
                    "id": identity,
                    "reserved": amount,
                })

                total = updated
                pending = None

            else:
                raise ReservationBlocked("unsupported journal phase")

        return committed, total, pending

    def _read_locked(self) -> list:
        """Read complete journal records without modifying evidence."""
        try:
            fd = os.open(
                self.path,
                os.O_RDONLY | os.O_NOFOLLOW,
            )

            with os.fdopen(fd, "rb") as stream:
                payload = stream.read()

            if payload and not payload.endswith(b"\n"):
                raise ReservationBlocked("incomplete journal record")

            records = [
                json.loads(
                    line,
                    object_pairs_hook=_unique_json_object,
                )
                for line in payload.splitlines()
            ]

        except (OSError, ValueError) as exc:
            raise ReservationBlocked(
                "journal read failed"
            ) from exc

        self._validate(records)
        return records

    def _append_locked(self, record: dict) -> None:
        """Validate and synchronize one record; never retry a failure."""
        records = self._read_locked()
        self._validate(records + [record])

        payload = (
            json.dumps(
                record,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
            + b"\n"
        )

        try:
            fd = os.open(
                self.path,
                os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW,
            )

            try:
                written = os.write(fd, payload)

                if written != len(payload):
                    raise OSError("short journal write")

                os.fsync(fd)
            finally:
                os.close(fd)

            _sync_directory(self.directory)

        except OSError as exc:
            raise ReservationBlocked(
                "journal publication durability uncertain"
            ) from exc

    def _state_locked(self) -> tuple:
        """Return committed records, total and unresolved intent."""
        return self._validate(self._read_locked())



# Replacement controller — Phase C: integrated accounting.
# Private single-threaded owner-side component.
# IPC, retry authorization and observational recovery are implemented; production launch integration remains pending.


class _SyntheticRequestRejected(ReservationBlocked):
    """Ordinary deterministic rejection; no storage uncertainty."""


class _SyntheticAdmissionOwner:
    """Private synthetic accounting owner; no worker launcher."""

    def __init__(self, directory: Path, cumulative_allowance: int):
        self.directory = Path(directory)
        self.limit = _integer(
            cumulative_allowance, "cumulative allowance"
        )

        if (
            not self.directory.is_dir()
            or self.directory.is_symlink()
        ):
            raise ReservationBlocked("invalid synthetic session directory")

        self.lock = self.directory / "reservations.lock"
        self.session = self.directory / "session.json"

        self._owner_pid = None
        self._session_id = None
        self._opening_attempted = False
        self._active = False
        self._tainted = False

        self.ledger = self.directory / "reservations.json"
        self.hold = self.directory / "reservations.hold"
        self._journal = None
        self._ready = False
        self._checkpoint = ()
        self._owner_thread = None
        self._attempt_authorizations = ()

    def _require_accounting_owner(self) -> None:
        import threading

        self._require_live_owner()

        if (
            not self._ready
            or self._owner_thread != threading.get_ident()
        ):
            raise ReservationBlocked("no live accounting authority")

    def _quarantine(self) -> None:
        self._tainted = True
        self._active = False
        self._ready = False

    def _payload(self, attempts: list) -> bytes:
        return json.dumps(
            {
                "schema": SCHEMA,
                "limit": self.limit,
                "reserved_total": sum(
                    item["reserved"] for item in attempts
                ),
                "attempts": attempts,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")

    def _record_hold_locked(self, phase: str) -> None:
        """Best-effort evidence; never replace an existing hold."""
        payload = json.dumps(
            {
                "schema": SCHEMA,
                "session_id": self._session_id,
                "phase": phase,
                "state": "UNRESOLVED",
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")

        fd = os.open(
            self.hold,
            os.O_CREAT | os.O_EXCL
            | os.O_WRONLY | os.O_NOFOLLOW,
            0o600,
        )

        try:
            if os.write(fd, payload) != len(payload):
                raise OSError("short hold write")

            os.fsync(fd)
        finally:
            os.close(fd)

        _sync_directory(self.directory)

    def _latch_failure(self, phase: str) -> None:
        """Disable live admission even if hold persistence fails."""
        self._quarantine()

        try:
            with _exclusive_lock(self.lock):
                self._record_hold_locked(phase)
        except (OSError, ReservationBlocked):
            # Durable OPEN evidence still prevents session adoption.
            # Never clear, replace or retry a failed hold.
            pass

    @classmethod
    def provision(
        cls,
        parent: Path,
        fixture_name: str,
        cumulative_allowance: int,
        session_id: str,
        authorizations,
    ):
        """Create a new synthetic fixture; never adopt an existing one.

        External authorization for new fixture provisioning is a
        separate responsibility. This method does not authenticate
        callers, establish missing-directory history, or clear holds.
        """

        parent = Path(parent)

        limit = _integer(
            cumulative_allowance,
            "cumulative allowance",
        )

        if (
            type(session_id) is not str
            or not session_id
            or len(session_id) > 128
        ):
            raise ReservationBlocked("invalid session identity")

        if (
            type(fixture_name) is not str
            or not fixture_name
            or fixture_name in {".", ".."}
            or "/" in fixture_name
            or chr(0) in fixture_name
        ):
            raise ReservationBlocked("invalid fixture identity")

        directory = parent / fixture_name

        validated_authorizations = cls._validate_authorizations(
            session_id, authorizations,
        )

        try:
            if (
                not parent.is_dir()
                or parent.is_symlink()
                or parent.stat().st_uid != os.getuid()
                or parent.stat().st_mode & 0o077
            ):
                raise ReservationBlocked(
                    "invalid provisioning parent"
                )

            directory.mkdir(mode=0o700)

            _sync_directory(parent)

        except OSError as exc:
            raise ReservationBlocked(
                "exclusive provisioning failed"
            ) from exc

        # Never remove a failed fixture or adopt an existing one.
        owner = cls(directory, limit)
        owner._attempt_authorizations = validated_authorizations

        import threading

        if (
            type(session_id) is not str
            or not session_id
            or len(session_id) > 128
        ):
            raise ReservationBlocked("invalid session identity")

        if owner._opening_attempted or owner._tainted:
            raise ReservationBlocked("session cannot be reopened")

        owner._opening_attempted = True

        try:
            if any(owner.directory.iterdir()):
                raise ReservationBlocked(
                    "prior session evidence requires recovery clearance"
                )

            with _exclusive_lock(owner.lock, initialize=True):
                entries = {
                    entry.name
                    for entry in owner.directory.iterdir()
                }

                if entries != {owner.lock.name}:
                    raise ReservationBlocked(
                        "unexpected initialization evidence"
                    )

                owner._owner_pid = os.getpid()
                owner._session_id = session_id
                owner._owner_thread = threading.get_ident()

                session_payload = json.dumps(
                    owner._session_record(session_id),
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")

                _write_atomic(owner.session, session_payload)

                owner._journal = _SyntheticTransactionJournal(
                    owner.directory,
                    session_id,
                    owner.limit,
                )

                owner._journal._initialize_locked()

                _write_atomic(
                    owner.ledger,
                    owner._payload([]),
                )

                owner._checkpoint = ()

                attempts, total = owner._reconcile_locked()

                if attempts != [] or total != 0:
                    raise ReservationBlocked(
                        "nonempty initial accounting state"
                    )

            # No admission authority before successful initialization,
            # reconciliation and lock release.
            owner._active = True
            owner._ready = True

        except BaseException:
            owner._quarantine()
            raise

        return owner

    def open_session(self, session_id: str) -> None:
        """Existing-directory initialization is prohibited."""

        raise ReservationBlocked(
            "direct session initialization prohibited"
        )


    def verify_live_session(self) -> None:
        """Verify live authority and complete accounting consistency."""
        self._snapshot()

    def _verify_session_locked(self) -> None:
        fd = os.open(
            self.session,
            os.O_RDONLY | os.O_NOFOLLOW,
        )

        with os.fdopen(fd, "rb") as stream:
            actual = json.load(
                stream,
                object_pairs_hook=_unique_json_object,
            )

        expected = self._session_record(self._session_id)

        if (
            type(actual) is not dict
            or set(actual) != set(expected)
            or any(
                type(actual[key]) is not type(value)
                or actual[key] != value
                for key, value in expected.items()
            )
        ):
            raise ReservationBlocked(
                "contradictory durable session record"
            )

    def _reconcile_locked(self) -> tuple:
        """Require journal, ledger and live checkpoint agreement."""
        self._verify_session_locked()

        entries = {entry.name for entry in self.directory.iterdir()}

        if self.hold.name in entries:
            raise ReservationBlocked("session recovery hold exists")

        if any(name.startswith(".mc03-") for name in entries):
            raise ReservationBlocked("abandoned publication evidence")

        if "reservations.uncertain" in entries:
            raise ReservationBlocked("legacy uncertainty evidence")

        attempts, total, pending = self._journal._state_locked()

        if pending is not None:
            raise ReservationBlocked("unresolved transaction intent")

        fd = os.open(
            self.ledger,
            os.O_RDONLY | os.O_NOFOLLOW,
        )

        with os.fdopen(fd, "rb") as stream:
            actual = stream.read()

        if actual != self._payload(attempts):
            raise ReservationBlocked("journal and ledger disagree")

        checkpoint = tuple(
            (item["id"], item["reserved"])
            for item in attempts
        )

        if checkpoint != self._checkpoint:
            raise ReservationBlocked("live accounting checkpoint mismatch")

        return attempts, total

    def _reserve(self, identity: str, allowance: int) -> int:
        """Owner-side reservation only; not an IPC or launch interface."""
        self._require_accounting_owner()

        try:
            amount = _integer(allowance, "attempt allowance")
        except ReservationBlocked as exc:
            raise _SyntheticRequestRejected(str(exc)) from exc

        if (
            amount == 0
            or type(identity) is not str
            or not identity
            or len(identity) > 128
        ):
            raise _SyntheticRequestRejected("invalid reservation request")

        phase = "VALIDATION"

        try:
            with _exclusive_lock(self.lock):
                attempts, total = self._reconcile_locked()
                self._require_attempt_authorization(
                    identity, amount, attempts,
                )

                if any(item["id"] == identity for item in attempts):
                    raise _SyntheticRequestRejected(
                        "duplicate attempt identity"
                    )

                if amount > self.limit - total:
                    raise _SyntheticRequestRejected(
                        "cumulative allowance exhausted"
                    )

                updated = attempts + [
                    {"id": identity, "reserved": amount}
                ]

                intent = {
                    "schema": SCHEMA,
                    "seq": len(attempts) * 2 + 1,
                    "session_id": self._session_id,
                    "attempt_id": identity,
                    "allowance": amount,
                    "prior_reserved_total": total,
                    "new_reserved_total": total + amount,
                    "phase": "INTENT",
                }

                phase = "INTENT"
                self._journal._append_locked(intent)

                phase = "LEDGER"
                _write_atomic(self.ledger, self._payload(updated))

                phase = "COMMITTED"

                commit = intent.copy()
                commit["seq"] += 1
                commit["phase"] = "COMMITTED"

                self._journal._append_locked(commit)

                self._checkpoint = tuple(
                    (item["id"], item["reserved"])
                    for item in updated
                )

                phase = "POST_COMMIT_VALIDATION"

                verified, verified_total = self._reconcile_locked()

                if (
                    verified != updated
                    or verified_total != total + amount
                ):
                    raise ReservationBlocked(
                        "post-commit accounting mismatch"
                    )

            return total + amount

        except _SyntheticRequestRejected:
            raise

        except BaseException as exc:
            self._latch_failure(phase)

            if isinstance(exc, (OSError, ValueError)):
                raise ReservationBlocked(
                    "reservation durability uncertain"
                ) from exc

            raise

    def _snapshot(self) -> tuple[int, int]:
        self._require_accounting_owner()

        try:
            with _exclusive_lock(self.lock):
                _, total = self._reconcile_locked()

            return total, self.limit - total

        except BaseException as exc:
            self._latch_failure("SNAPSHOT")

            if isinstance(exc, (OSError, ValueError)):
                raise ReservationBlocked(
                    "accounting verification failed"
                ) from exc

            raise

    def _session_record(self, session_id: str) -> dict:
        return {
            "schema": SCHEMA,
            "session_id": session_id,
            "state": "OPEN",
            "owner_pid": os.getpid(),
            "limit": self.limit,
            "requires_recovery_clearance": True,
        }

    def _require_live_owner(self) -> None:
        """Reject fresh instances, inherited owners and tainted owners."""

        if (
            self._tainted
            or not self._active
            or self._owner_pid != os.getpid()
            or self._session_id is None
        ):
            raise ReservationBlocked("no active live session authority")

    @staticmethod
    def _validate_authorizations(session_id, authorizations):
        if type(authorizations) not in (tuple, list):
            raise ReservationBlocked(
                "invalid authorization manifest"
            )

        records = []
        seen = set()

        required = {
            "session_id",
            "attempt_id",
            "allowance",
            "original_attempt_id",
        }

        for entry in authorizations:
            if type(entry) is not dict or set(entry) != required:
                raise ReservationBlocked(
                    "invalid authorization record"
                )

            approved_session = entry["session_id"]
            identity = entry["attempt_id"]
            prior = entry["original_attempt_id"]

            if (
                type(approved_session) is not str
                or approved_session != session_id
            ):
                raise ReservationBlocked(
                    "authorization session mismatch"
                )

            if (
                type(identity) is not str
                or not identity
                or len(identity) > 128
                or identity in seen
            ):
                raise ReservationBlocked(
                    "invalid authorization identity"
                )

            amount = _integer(
                entry["allowance"],
                "authorized allowance",
            )

            if amount == 0:
                raise ReservationBlocked(
                    "invalid authorized allowance"
                )

            if prior is not None and (
                type(prior) is not str
                or not prior
                or len(prior) > 128
                or prior == identity
            ):
                raise ReservationBlocked(
                    "invalid authorization lineage"
                )

            seen.add(identity)

            records.append((
                approved_session,
                identity,
                amount,
                prior,
            ))

        return tuple(records)

    def _require_attempt_authorization(
        self,
        identity,
        allowance,
        committed,
    ):
        authorization = next(
            (
                record
                for record in self._attempt_authorizations
                if record[1] == identity
            ),
            None,
        )

        if authorization is None:
            raise _SyntheticRequestRejected(
                "attempt not independently authorized"
            )

        approved_session, _, amount, prior = authorization

        if approved_session != self._session_id:
            raise _SyntheticRequestRejected(
                "authorization session mismatch"
            )

        if amount != allowance:
            raise _SyntheticRequestRejected(
                "authorization allowance mismatch"
            )

        committed_ids = {
            item["id"] for item in committed
        }

        if identity in committed_ids:
            raise _SyntheticRequestRejected(
                "duplicate attempt identity"
            )

        if prior is not None and prior not in committed_ids:
            raise _SyntheticRequestRejected(
                "original attempt not established"
            )



# Replacement controller — Phase D: local IPC foundation.
# Cooperative synthetic processes only; not an OS security sandbox.
# Recovery and retry authorization are implemented; worker lifecycle verification is synthetic and test-only.


_IPC_MAX_FRAME = 4096
_IPC_TIMEOUT = 5.0


def _ipc_remaining(deadline):
    import time

    remaining = deadline - time.monotonic()

    if remaining <= 0:
        raise ReservationBlocked("IPC deadline exceeded")

    return remaining


def _ipc_read_exact(connection, length, deadline):
    result = bytearray()

    while len(result) < length:
        connection.settimeout(_ipc_remaining(deadline))

        chunk = connection.recv(length - len(result))

        if not chunk:
            raise ReservationBlocked("IPC connection closed")

        result.extend(chunk)

    return bytes(result)


def _ipc_receive(connection, deadline):
    header = _ipc_read_exact(connection, 4, deadline)
    length = int.from_bytes(header, "big")

    if not 0 < length <= _IPC_MAX_FRAME:
        raise ReservationBlocked("invalid IPC frame length")

    payload = _ipc_read_exact(connection, length, deadline)

    try:
        message = json.loads(
            payload,
            object_pairs_hook=_unique_json_object,
        )
    except (ValueError, RecursionError) as exc:
        raise ReservationBlocked("invalid IPC message") from exc

    if type(message) is not dict:
        raise ReservationBlocked("invalid IPC message structure")

    return message


def _ipc_send(connection, message, deadline):
    payload = json.dumps(
        message,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")

    if not 0 < len(payload) <= _IPC_MAX_FRAME:
        raise ReservationBlocked("invalid outgoing IPC frame")

    connection.settimeout(_ipc_remaining(deadline))

    connection.sendall(
        len(payload).to_bytes(4, "big") + payload
    )


class _SyntheticAdmissionEndpoint:
    """Single-threaded endpoint owned by the accounting owner."""

    def __init__(self, owner):
        import secrets

        owner._require_accounting_owner()

        self._owner = owner
        self._session_id = owner._session_id
        self._token = secrets.token_hex(32)
        self.path = owner.directory / "admission.sock"
        self._listener = None
        self._started = False

    def _start(self):
        import socket
        import stat

        self._owner._require_accounting_owner()

        if self._started:
            raise ReservationBlocked("endpoint cannot be restarted")

        self._started = True

        listener = socket.socket(
            socket.AF_UNIX,
            socket.SOCK_STREAM,
        )

        try:
            directory = self._owner.directory.stat()

            if (
                directory.st_uid != os.getuid()
                or stat.S_IMODE(directory.st_mode) & 0o077
            ):
                raise ReservationBlocked(
                    "IPC directory must be owner-private"
                )

            if os.path.lexists(self.path):
                raise ReservationBlocked("existing IPC endpoint")

            listener.bind(str(self.path))
            os.chmod(self.path, 0o600)
            listener.listen(8)

            self._listener = listener

        except BaseException as exc:
            listener.close()
            self._owner._latch_failure("IPC_INITIALIZATION")

            if isinstance(exc, OSError):
                raise ReservationBlocked(
                    "IPC initialization failed"
                ) from exc

            raise

    def _dispatch(self, request):
        import hmac

        operation = request.get("operation")

        expected = {
            "schema",
            "session_id",
            "token",
            "operation",
        }

        if operation == "reserve":
            expected |= {"attempt_id", "allowance"}
        elif operation != "snapshot":
            raise _SyntheticRequestRejected(
                "unsupported IPC operation"
            )

        if set(request) != expected:
            raise _SyntheticRequestRejected(
                "invalid IPC request fields"
            )

        if (
            type(request["schema"]) is not int
            or request["schema"] != SCHEMA
            or type(request["session_id"]) is not str
            or request["session_id"] != self._session_id
            or type(request["token"]) is not str
            or not request["token"].isascii()
            or not hmac.compare_digest(
                request["token"],
                self._token,
            )
        ):
            raise _SyntheticRequestRejected(
                "unauthorized IPC request"
            )

        if operation == "reserve":
            total = self._owner._reserve(
                request["attempt_id"],
                request["allowance"],
            )

            return {
                "schema": SCHEMA,
                "status": "GRANTED",
                "total": total,
            }

        reserved, remaining = self._owner._snapshot()

        return {
            "schema": SCHEMA,
            "status": "SNAPSHOT",
            "reserved": reserved,
            "remaining": remaining,
        }

    def _serve_one(self):
        import socket
        import threading
        import time

        if (
            self._listener is None
            or self._owner._owner_pid != os.getpid()
            or self._owner._owner_thread != threading.get_ident()
        ):
            raise ReservationBlocked("no live IPC owner")

        self._listener.settimeout(_IPC_TIMEOUT)

        try:
            connection, _ = self._listener.accept()
        except socket.timeout:
            return False
        except OSError as exc:
            self._owner._latch_failure("IPC_ACCEPT")
            raise ReservationBlocked("IPC accept failed") from exc

        with connection:
            deadline = time.monotonic() + _IPC_TIMEOUT

            try:
                request = _ipc_receive(connection, deadline)
                response = self._dispatch(request)

            except (
                ReservationBlocked,
                OSError,
                ValueError,
                RecursionError,
            ):
                response = {
                    "schema": SCHEMA,
                    "status": "BLOCKED",
                }

            try:
                _ipc_send(connection, response, deadline)

            except (OSError, ReservationBlocked):
                # A lost response never refunds a durable charge.
                pass

        return True

    def _close(self):
        """Disable admission; preserve OPEN and accounting evidence."""
        import threading

        if (
            self._owner._owner_pid != os.getpid()
            or self._owner._owner_thread != threading.get_ident()
        ):
            raise ReservationBlocked("unauthorized endpoint closure")

        self._owner._quarantine()

        if self._listener is not None:
            self._listener.close()
            self._listener = None

        # Preserve the endpoint pathname as prior-session evidence.
        # No replacement owner or subsequent session is enabled.


class SyntheticReservationClient:
    """Synthetic participant; never opens ledger or journal files."""

    def __init__(self, endpoint, session_id, token):
        self.endpoint = str(endpoint)
        self.session_id = session_id
        self._token = token

    def _request(self, operation, **fields):
        import socket
        import time

        request = {
            "schema": SCHEMA,
            "session_id": self.session_id,
            "token": self._token,
            "operation": operation,
            **fields,
        }

        deadline = time.monotonic() + _IPC_TIMEOUT

        try:
            with socket.socket(
                socket.AF_UNIX,
                socket.SOCK_STREAM,
            ) as connection:
                connection.settimeout(
                    _ipc_remaining(deadline)
                )

                connection.connect(self.endpoint)

                _ipc_send(connection, request, deadline)
                response = _ipc_receive(
                    connection,
                    deadline,
                )

        except (
            OSError,
            ReservationBlocked,
            ValueError,
            TypeError,
            RecursionError,
        ) as exc:
            raise ReservationBlocked(
                "IPC outcome unavailable; no launch authorized"
            ) from exc

        if (
            type(response.get("schema")) is not int
            or response["schema"] != SCHEMA
        ):
            raise ReservationBlocked("invalid IPC response schema")

        if response.get("status") == "BLOCKED":
            raise ReservationBlocked("owner blocked request")

        return response

    def reserve(self, identity, allowance):
        response = self._request(
            "reserve",
            attempt_id=identity,
            allowance=allowance,
        )

        if (
            set(response) != {"schema", "status", "total"}
            or response["status"] != "GRANTED"
        ):
            raise ReservationBlocked("invalid reservation response")

        total = _integer(
            response["total"],
            "response total",
        )

        amount = _integer(
            allowance,
            "requested allowance",
        )

        if amount == 0 or total < amount:
            raise ReservationBlocked("contradictory response total")

        return total

    def snapshot(self):
        response = self._request("snapshot")

        if (
            set(response) != {
                "schema",
                "status",
                "reserved",
                "remaining",
            }
            or response["status"] != "SNAPSHOT"
        ):
            raise ReservationBlocked("invalid snapshot response")

        reserved = _integer(
            response["reserved"],
            "response reserved",
        )

        remaining = _integer(
            response["remaining"],
            "response remaining",
        )

        _integer(reserved + remaining, "response limit")

        return reserved, remaining



def inspect_synthetic_recovery(
    directory: Path,
    session_id: str,
    cumulative_allowance: int,
):
    """Inspect retained synthetic accounting without authorizing admission.

    The result describes currently visible evidence only. It does not
    establish owner death, authenticate independent recovery clearance,
    prove missing-directory history, or authorize another session.

    A pending INTENT retains its full allowance regardless of whether
    ledger publication occurred. No accounting evidence is repaired,
    removed, created, or refunded by this function.
    """
    import stat

    directory = Path(directory)

    limit = _integer(
        cumulative_allowance,
        "cumulative allowance",
    )

    if (
        type(session_id) is not str
        or not session_id
        or len(session_id) > 128
    ):
        raise ReservationBlocked("invalid recovery session identity")

    def reject(reason):
        raise ReservationBlocked(reason)

    def canonical(value):
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")

    def validate_regular(metadata):
        if not stat.S_ISREG(metadata.st_mode):
            reject("nonregular recovery evidence")

        if metadata.st_uid != os.getuid():
            reject("unexpected recovery evidence owner")

        if metadata.st_mode & 0o077:
            reject("insecure recovery evidence permissions")

        if metadata.st_nlink != 1:
            reject("unexpected recovery evidence hard links")

    def read_regular(path):
        fd = os.open(
            path,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
        )

        with os.fdopen(fd, "rb") as stream:
            validate_regular(os.fstat(stream.fileno()))
            return stream.read()

    try:
        metadata = directory.lstat()

        if not stat.S_ISDIR(metadata.st_mode):
            reject("invalid recovery fixture directory")

        if metadata.st_uid != os.getuid():
            reject("invalid recovery fixture owner")

        if metadata.st_mode & 0o077:
            reject("insecure recovery fixture permissions")

        lock_path = directory / "reservations.lock"

        fd = os.open(
            lock_path,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
        )

        with os.fdopen(fd, "rb") as lock_stream:
            validate_regular(
                os.fstat(lock_stream.fileno())
            )

            # Cooperating writers use an exclusive flock.
            # Never create or replace a missing lock.
            fcntl.flock(
                lock_stream.fileno(),
                fcntl.LOCK_SH | fcntl.LOCK_NB,
            )

            try:
                raw = read_regular(
                    directory / "session.json"
                )

                record = json.loads(
                    raw,
                    object_pairs_hook=_unique_json_object,
                )

                required = {
                    "schema",
                    "session_id",
                    "state",
                    "owner_pid",
                    "limit",
                    "requires_recovery_clearance",
                }

                if type(record) is not dict:
                    reject("invalid recovery session record")

                if set(record) != required:
                    reject("invalid recovery session fields")

                if (
                    type(record["schema"]) is not int
                    or record["schema"] != SCHEMA
                ):
                    reject("invalid recovery session schema")

                if (
                    type(record["session_id"]) is not str
                    or record["session_id"] != session_id
                ):
                    reject("recovery session identity mismatch")

                if record["state"] != "OPEN":
                    reject("unrecognized recovery session state")

                if (
                    type(record["owner_pid"]) is not int
                    or record["owner_pid"] <= 0
                ):
                    reject("invalid recorded owner PID")

                if (
                    type(record["limit"]) is not int
                    or record["limit"] != limit
                ):
                    reject("recovery session allowance mismatch")

                if record["requires_recovery_clearance"] is not True:
                    reject("invalid recovery clearance requirement")

                if raw != canonical(record):
                    reject("noncanonical recovery session record")

                journal_path = (
                    directory / "reservations.journal"
                )

                # Validate and read journal evidence through the
                # same nonblocking, no-follow file descriptor.
                journal_raw = read_regular(journal_path)

                if journal_raw and not journal_raw.endswith(b"\n"):
                    reject("incomplete recovery journal record")

                journal_records = [
                    json.loads(
                        line,
                        object_pairs_hook=_unique_json_object,
                    )
                    for line in journal_raw.splitlines()
                ]

                journal = _SyntheticTransactionJournal(
                    directory,
                    session_id,
                    limit,
                )

                committed, total, pending = (
                    journal._validate(journal_records)
                )

                unresolved = (
                    0 if pending is None
                    else pending["allowance"]
                )

                charge = total + unresolved

                if not 0 <= charge <= limit:
                    reject("invalid reconstructed charge")

                actual = read_regular(
                    directory / "reservations.json"
                )

                expected = canonical({
                    "schema": SCHEMA,
                    "limit": limit,
                    "reserved_total": total,
                    "attempts": committed,
                })

                if pending is None:
                    if actual != expected:
                        reject("committed ledger contradiction")

                    accounting = "COMMITTED_MATCH"

                else:
                    proposed = canonical({
                        "schema": SCHEMA,
                        "limit": limit,
                        "reserved_total": charge,
                        "attempts": committed + [{
                            "id": pending["attempt_id"],
                            "reserved": pending["allowance"],
                        }],
                    })

                    if actual == expected:
                        accounting = "INTENT_PRE_PUBLICATION"

                    elif actual == proposed:
                        accounting = "INTENT_POST_PUBLICATION"

                    else:
                        reject("unrecognized publication state")

                required_names = {
                    "reservations.lock",
                    "session.json",
                    "reservations.journal",
                    "reservations.json",
                }

                uncertainty = []

                for entry in directory.iterdir():
                    name = entry.name

                    if name in required_names:
                        continue

                    if name == "admission.sock":
                        endpoint_metadata = entry.lstat()

                        if (
                            not stat.S_ISSOCK(
                                endpoint_metadata.st_mode
                            )
                            or endpoint_metadata.st_uid != os.getuid()
                            or endpoint_metadata.st_mode & 0o077
                        ):
                            reject("invalid retained IPC endpoint")

                        continue

                    if (
                        name == "reservations.hold"
                        or name == "reservations.uncertain"
                        or name.startswith(".mc03-")
                    ):
                        uncertainty.append(name)
                        continue

                    reject("unrecognized recovery evidence")

                result = {
                    "schema": SCHEMA,
                    "session_id": session_id,
                    "recorded_owner_pid": record["owner_pid"],
                    "limit": limit,
                    "classification": (
                        "UNRESOLVED_EVIDENCE"
                        if uncertainty or pending is not None
                        else "RECONSTRUCTED"
                    ),
                    "accounting": accounting,
                    "committed": committed,
                    "committed_total": total,
                    "pending": pending,
                    "unresolved_allowance": unresolved,
                    "conservative_charge": charge,
                    "uncertainty": sorted(uncertainty),
                    "owner_death_established": False,
                    "recovery_authorized": False,
                    "admission_authorized": False,
                }

            finally:
                fcntl.flock(
                    lock_stream.fileno(),
                    fcntl.LOCK_UN,
                )

        return result

    except (
        OSError,
        ValueError,
        RecursionError,
    ) as exc:
        raise ReservationBlocked(
            "recovery evidence inspection failed"
        ) from exc
