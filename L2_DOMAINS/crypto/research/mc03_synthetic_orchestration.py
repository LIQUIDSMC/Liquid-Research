"""Synthetic-only sequential reservation-to-launch orchestration.

No historical inputs, arbitrary commands, automatic retries,
production entry point or historical numerical authorization.
RLIMIT_AS limits virtual address space; target-host enforcement
requires a separate synthetic acceptance test.

Operation results are process-local. Durable reservation accounting
belongs exclusively to the existing synthetic reservation controller.
"""

from dataclasses import asdict, dataclass
from threading import Lock
from mc03_synthetic_operation_state import SyntheticOperationState
import math
import os
import signal
import subprocess
import sys
import time

from mc03_synthetic_reservation import SyntheticReservationClient


_WORKER = """
import resource
_SYNTHETIC_AS_LIMIT = 256 * 1024 * 1024
resource.setrlimit(resource.RLIMIT_AS, (_SYNTHETIC_AS_LIMIT, _SYNTHETIC_AS_LIMIT))
if resource.getrlimit(resource.RLIMIT_AS) != (_SYNTHETIC_AS_LIMIT, _SYNTHETIC_AS_LIMIT):
    raise RuntimeError("synthetic address-space limit unavailable")

import signal
import sys
import time

mode = sys.argv[1]

if mode == "complete":
    sys.exit(0)

if mode == "fail":
    sys.exit(7)

if mode == "wait":
    time.sleep(60)

if mode == "resist":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    time.sleep(60)

sys.exit(9)
"""

_MODES = frozenset({
    "complete", "fail", "wait", "resist"
})

_TERM_WAIT_SECONDS = 0.5
_KILL_WAIT_SECONDS = 2.0
_CLEANUP_WAIT_SECONDS = _TERM_WAIT_SECONDS + _KILL_WAIT_SECONDS


@dataclass(frozen=True)
class SyntheticAttempt:
    identity: str
    allowance: int
    mode: str


@dataclass(frozen=True)
class SyntheticOperationResult:
    successful: bool
    reason: str
    granted: tuple
    launched: tuple
    completed: tuple
    returncodes: tuple
    elapsed_seconds: float
    termination_escalations: int
    cleanup_uncertain: bool


def _validate_attempts(attempts):
    if type(attempts) not in (tuple, list):
        raise ValueError("invalid synthetic attempt sequence")

    if not attempts or len(attempts) > 64:
        raise ValueError("invalid synthetic attempt count")

    seen = set()

    for attempt in attempts:
        if type(attempt) is not SyntheticAttempt:
            raise ValueError("invalid synthetic attempt")

        if (
            type(attempt.identity) is not str
            or not attempt.identity
            or len(attempt.identity) > 128
            or attempt.identity in seen
        ):
            raise ValueError("invalid attempt identity")

        if (
            type(attempt.allowance) is not int
            or attempt.allowance <= 0
            or attempt.allowance > 2**63 - 1
        ):
            raise ValueError("invalid synthetic allowance")

        if (
            type(attempt.mode) is not str
            or attempt.mode not in _MODES
        ):
            raise ValueError("invalid synthetic worker mode")

        seen.add(attempt.identity)

    return tuple(attempts)


def _terminate(process):
    """Bound cleanup waits; report uncertainty rather than success."""
    escalated = False

    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    except OSError:
        return None, escalated, True

    try:
        return process.wait(timeout=_TERM_WAIT_SECONDS), escalated, False
    except subprocess.TimeoutExpired:
        escalated = True
    except OSError:
        return None, escalated, True

    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except OSError:
        return None, escalated, True

    try:
        return process.wait(timeout=_KILL_WAIT_SECONDS), escalated, False
    except (subprocess.TimeoutExpired, OSError):
        return None, escalated, True


class SyntheticOperation:
    """Single-use synthetic operation with a shared monotonic deadline."""

    def __init__(self, client, attempts, deadline_seconds, worker_seconds=1.0):
        if type(client) is not SyntheticReservationClient:
            raise ValueError("invalid synthetic reservation client")

        if (
            type(deadline_seconds) not in (int, float)
            or not math.isfinite(deadline_seconds)
            or not 0 < deadline_seconds <= 30
        ):
            raise ValueError("invalid synthetic deadline")

        if (
            type(worker_seconds) not in (int, float)
            or not math.isfinite(worker_seconds)
            or not 0 < worker_seconds <= 30
        ):
            raise ValueError("invalid synthetic worker allowance")

        self._client = client
        self._attempts = _validate_attempts(attempts)
        self._seconds = deadline_seconds
        self._worker_seconds = worker_seconds
        self._used = False
        self._use_lock = Lock()

    def run(self, *, parent, operation_id):
        """Execute once, with mandatory durable operation evidence."""

        with self._use_lock:
            if self._used:
                raise RuntimeError("synthetic operation already used")

            self._used = True

        manifest = [
            asdict(attempt)
            for attempt in self._attempts
        ]

        with SyntheticOperationState(
            parent, operation_id
        ) as writer:

            writer.begin({
                "scope": "synthetic-only",
                "session_id": self._client.session_id,
                "deadline_seconds": self._seconds,
                "worker_seconds": self._worker_seconds,
                "cleanup_wait_seconds": _CLEANUP_WAIT_SECONDS,
                "attempts": manifest,
                "historical_execution_authorized": False,
                "automatic_retry": False,
            })

            result = self._run_workers()

            writer.finish(
                result.successful,
                {
                    "scope": "synthetic-only",
                    "session_id": self._client.session_id,
                    "result": asdict(result),
                    "historical_execution_authorized": False,
                },
            )

        return result

    def _run_workers(self):
        """Private worker loop; public execution requires evidence."""

        started = time.monotonic()
        deadline = started + self._seconds

        granted = []
        launched = []
        completed = []
        returncodes = []
        escalations = 0
        uncertain = False
        reason = "complete"

        for attempt in self._attempts:
            if time.monotonic() >= deadline:
                reason = "deadline-before-reservation"
                break

            if deadline - time.monotonic() < (
                self._worker_seconds + _CLEANUP_WAIT_SECONDS
            ):
                reason = "insufficient-time-before-reservation"
                break

            try:
                self._client.reserve(
                    attempt.identity,
                    attempt.allowance,
                )
            except Exception:
                reason = "reservation-blocked-or-uncertain"
                break

            granted.append(attempt.identity)

            if time.monotonic() >= deadline:
                reason = "deadline-after-reservation"
                break

            worker_started = time.monotonic()
            if deadline - worker_started < (
                self._worker_seconds + _CLEANUP_WAIT_SECONDS
            ):
                reason = "insufficient-time-after-reservation"
                break

            try:
                process = subprocess.Popen(
                    [
                        sys.executable,
                        "-I", "-B", "-u", "-c",
                        _WORKER,
                        attempt.mode,
                    ],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                    close_fds=True,
                )
            except Exception:
                reason = "launch-failed-or-uncertain"
                uncertain = True
                break

            launched.append(attempt.identity)

            try:
                remaining = min(
                    deadline, worker_started + self._worker_seconds
                ) - time.monotonic()

                if remaining <= 0:
                    raise subprocess.TimeoutExpired(
                        process.args, 0
                    )

                code = process.wait(timeout=remaining)

            except subprocess.TimeoutExpired:
                code, escalated, uncertain = _terminate(process)
                escalations += int(escalated)
                returncodes.append((attempt.identity, code))
                reason = "worker-deadline"
                break

            except BaseException as exc:
                code, escalated, uncertain = _terminate(process)
                escalations += int(escalated)
                returncodes.append((attempt.identity, code))

                if not isinstance(exc, Exception):
                    raise

                reason = "worker-wait-failed"
                break

            returncodes.append((attempt.identity, code))

            if code != 0:
                reason = "worker-failed"
                break

            if time.monotonic() >= deadline:
                reason = "deadline-after-worker"
                break

            completed.append(attempt.identity)

        elapsed = time.monotonic() - started

        successful = (
            reason == "complete"
            and len(completed) == len(self._attempts)
            and elapsed < self._seconds
            and not uncertain
        )

        if not successful and reason == "complete":
            reason = "operation-deadline"

        return SyntheticOperationResult(
            successful=successful,
            reason=reason,
            granted=tuple(granted),
            launched=tuple(launched),
            completed=tuple(completed),
            returncodes=tuple(returncodes),
            elapsed_seconds=elapsed,
            termination_escalations=escalations,
            cleanup_uncertain=uncertain,
        )
