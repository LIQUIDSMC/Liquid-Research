"""Synthetic-only tests for the R03-MC03 reservation prototype."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mc03_synthetic_reservation import MAX_INTEGER, ReservationBlocked




# Replacement durability regressions.
# Preserve the legacy F11/F12 cases until controlled API retirement.


@pytest.mark.parametrize(
    "boundary, expected_total, expected_faults",
    [
        (
            "intent",
            3,
            ["intent append", "hold creation"],
        ),
        (
            "ledger_sync",
            7,
            ["ledger directory sync", "hold creation"],
        ),
    ],
    ids=["F11-R", "F12-R"],
)
def test_replacement_persistent_storage_failure(
    tmp_path,
    monkeypatch,
    boundary,
    expected_total,
    expected_faults,
):
    import errno
    import json
    import mc03_synthetic_reservation as module

    directory = tmp_path / "replacement"
    directory.mkdir()

    owner = module._SyntheticAdmissionOwner(directory, 10)
    assert not list(directory.iterdir())
    directory.rmdir()
    owner = module._SyntheticAdmissionOwner.provision(
        directory.parent,
        directory.name,
        10,
        'persistent-failure-session', _replacement_attempt_manifest('persistent-failure-session', [('original', 3), ('interrupted', 4), ('post-failure', 1)]),
    )

    assert owner._reserve("original", 3) == 3
    assert owner._snapshot() == (3, 7)

    original_journal = owner._journal.path.read_bytes()
    original_session = owner.session.read_bytes()

    faults = []
    ledger_replaced = False

    real_open = module.os.open
    real_replace = module.os.replace
    real_sync = module._sync_directory

    def fault_open(candidate, flags, *args, **kwargs):
        candidate_path = module.Path(candidate)

        if (
            boundary == "intent"
            and candidate_path == owner._journal.path
            and flags & module.os.O_APPEND
        ):
            faults.append("intent append")
            raise OSError(errno.EIO, "persistent intent failure")

        if (
            candidate_path == owner.hold
            and flags & module.os.O_CREAT
        ):
            faults.append("hold creation")
            raise OSError(errno.EIO, "persistent hold failure")

        return real_open(candidate, flags, *args, **kwargs)

    def track_replace(source, destination, *args, **kwargs):
        nonlocal ledger_replaced

        result = real_replace(
            source,
            destination,
            *args,
            **kwargs,
        )

        if module.Path(destination) == owner.ledger:
            ledger_replaced = True

        return result

    def fault_sync(candidate):
        if (
            boundary == "ledger_sync"
            and ledger_replaced
            and module.Path(candidate) == directory
        ):
            faults.append("ledger directory sync")
            raise OSError(errno.EIO, "persistent directory sync failure")

        return real_sync(candidate)

    monkeypatch.setattr(module.os, "open", fault_open)
    monkeypatch.setattr(module.os, "replace", track_replace)
    monkeypatch.setattr(module, "_sync_directory", fault_sync)

    with pytest.raises(module.ReservationBlocked):
        owner._reserve("interrupted", 4)

    assert faults == expected_faults
    assert ledger_replaced == (boundary == "ledger_sync")

    assert owner._tainted is True
    assert owner._active is False
    assert owner._ready is False

    assert not owner.hold.exists()
    assert owner.session.read_bytes() == original_session

    ledger = json.loads(owner.ledger.read_bytes())

    expected_attempts = [
        {"id": "original", "reserved": 3},
    ]

    if boundary == "ledger_sync":
        expected_attempts.append(
            {"id": "interrupted", "reserved": 4}
        )

    assert ledger == {
        "schema": module.SCHEMA,
        "limit": 10,
        "reserved_total": expected_total,
        "attempts": expected_attempts,
    }

    journal_bytes = owner._journal.path.read_bytes()

    if boundary == "intent":
        assert journal_bytes == original_journal
    else:
        assert journal_bytes.startswith(original_journal)

        appended = journal_bytes[len(original_journal):]
        records = appended.splitlines()

        assert len(records) == 1

        assert json.loads(records[0]) == {
            "schema": module.SCHEMA,
            "seq": 3,
            "session_id": "persistent-failure-session",
            "attempt_id": "interrupted",
            "allowance": 4,
            "prior_reserved_total": 3,
            "new_reserved_total": 7,
            "phase": "INTENT",
        }

    # Restore healthy storage operations. A failed owner must
    # remain quarantined even after the fault disappears.
    monkeypatch.undo()

    def evidence():
        return {
            entry.name: entry.read_bytes()
            for entry in directory.iterdir()
        }

    retained = evidence()

    with pytest.raises(module.ReservationBlocked):
        owner._reserve("post-failure", 1)

    with pytest.raises(module.ReservationBlocked):
        owner._snapshot()

    with pytest.raises(module.ReservationBlocked):
        owner.open_session("persistent-failure-session")

    fresh = module._SyntheticAdmissionOwner(directory, 10)

    with pytest.raises(module.ReservationBlocked):
        fresh.open_session("persistent-failure-session")

    with pytest.raises(module.ReservationBlocked):
        fresh._reserve("fresh-probe", 1)

    with pytest.raises(module.ReservationBlocked):
        fresh._snapshot()

    assert evidence() == retained
    assert faults == expected_faults



# Permanent authenticated IPC failure regressions.
# Independent cooperative synthetic participants only.

_REPLACEMENT_IPC_PARTICIPANT = r"""
import json
import os
import sys

sys.path.insert(0, sys.argv[1])

from mc03_synthetic_reservation import (
    ReservationBlocked,
    SyntheticReservationClient,
)

token = sys.stdin.readline().strip()

client = SyntheticReservationClient(
    sys.argv[2],
    sys.argv[3],
    token,
)

print(json.dumps({"ready": True, "pid": os.getpid()}), flush=True)

for line in sys.stdin:
    request = json.loads(line)

    if request["operation"] == "stop":
        break

    try:
        if request["operation"] == "reserve":
            result = client.reserve(
                request["identity"],
                request["allowance"],
            )
        elif request["operation"] == "snapshot":
            result = client.snapshot()
        else:
            raise AssertionError("unsupported fixture operation")

        response = {
            "pid": os.getpid(),
            "status": "OK",
            "result": result,
        }

    except ReservationBlocked:
        response = {
            "pid": os.getpid(),
            "status": "BLOCKED",
        }

    print(json.dumps(response), flush=True)
"""


def _replacement_ipc_read(process):
    import json
    import select

    readable, _, _ = select.select(
        [process.stdout], [], [], 12
    )

    assert readable, "participant response deadline exceeded"

    line = process.stdout.readline()

    assert line, "participant exited without response"

    return json.loads(line)


def _replacement_ipc_start(endpoint, processes):
    import json
    import os
    import subprocess
    import sys
    from pathlib import Path

    process = subprocess.Popen(
        [
            sys.executable,
            "-u",
            "-c",
            _REPLACEMENT_IPC_PARTICIPANT,
            str(Path(__file__).resolve().parent),
            str(endpoint.path),
            endpoint._session_id,
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )

    processes.append(process)

    process.stdin.write(endpoint._token + "\n")
    process.stdin.flush()

    ready = _replacement_ipc_read(process)

    assert ready == {
        "ready": True,
        "pid": process.pid,
    }

    assert process.pid != os.getpid()

    return process


def _replacement_ipc_request(
    endpoint,
    process,
    operation,
    identity=None,
    allowance=None,
):
    import json

    assert process.poll() is None

    request = {"operation": operation}

    if operation == "reserve":
        request["identity"] = identity
        request["allowance"] = allowance

    process.stdin.write(json.dumps(request) + "\n")
    process.stdin.flush()

    assert endpoint._serve_one() is True

    response = _replacement_ipc_read(process)

    assert response["pid"] == process.pid

    return response


def _replacement_ipc_evidence(directory):
    import stat

    evidence = {}

    for entry in directory.iterdir():
        mode = entry.lstat().st_mode

        if stat.S_ISREG(mode):
            evidence[entry.name] = (
                mode,
                entry.read_bytes(),
            )
        elif stat.S_ISSOCK(mode):
            evidence[entry.name] = (mode, None)
        else:
            raise AssertionError(
                f"unexpected fixture entry: {entry.name}"
            )

    return evidence


@pytest.mark.parametrize(
    "boundary, expected_total, expected_faults",
    [
        (
            "intent",
            3,
            ["intent append", "hold creation"],
        ),
        (
            "ledger_sync",
            7,
            ["ledger directory sync", "hold creation"],
        ),
        (
            "response_loss",
            7,
            ["committed response loss"],
        ),
    ],
    ids=["E01-R", "E02-R", "E03-R"],
)
def test_replacement_ipc_failure_boundaries(
    monkeypatch,
    boundary,
    expected_total,
    expected_faults,
):
    import errno
    import json
    import tempfile
    from pathlib import Path

    import mc03_synthetic_reservation as module

    # Short pathname avoids macOS AF_UNIX pathname limits.
    with tempfile.TemporaryDirectory(
        prefix="mc03-ipc-",
        dir="/tmp",
    ) as temporary:

        directory = Path(temporary) / "a"
        directory.mkdir(mode=0o700)
        processes = []
        endpoint = None

        try:
            owner = module._SyntheticAdmissionOwner(
                directory, 10
            )

            assert not list(directory.iterdir())
            directory.rmdir()
            owner = module._SyntheticAdmissionOwner.provision(
                directory.parent,
                directory.name,
                10,
                'ipc-regression-session', _replacement_attempt_manifest('ipc-regression-session', [('original', 3), ('interrupted', 4), ('independent-attempt', 3), ('exhausted', 1)]),
            )

            endpoint = module._SyntheticAdmissionEndpoint(
                owner
            )

            endpoint._start()

            first = _replacement_ipc_start(
                endpoint, processes
            )

            second = _replacement_ipc_start(
                endpoint, processes
            )

            assert first.pid != second.pid

            def request(process, operation, *args):
                return _replacement_ipc_request(
                    endpoint,
                    process,
                    operation,
                    *args,
                )

            assert request(
                first, "reserve", "original", 3
            )["result"] == 3

            assert request(
                second, "snapshot"
            )["result"] == [3, 7]

            original_session = owner.session.read_bytes()
            original_journal = owner._journal.path.read_bytes()

            faults = []
            ledger_replaced = False

            real_open = module.os.open
            real_replace = module.os.replace
            real_sync = module._sync_directory
            real_send = module._ipc_send

            def fault_open(candidate, flags, *args, **kwargs):
                candidate_path = Path(candidate)

                if (
                    boundary == "intent"
                    and candidate_path == owner._journal.path
                    and flags & module.os.O_APPEND
                ):
                    faults.append("intent append")
                    raise OSError(errno.EIO, "intent failure")

                if (
                    candidate_path == owner.hold
                    and flags & module.os.O_CREAT
                ):
                    faults.append("hold creation")
                    raise OSError(errno.EIO, "hold failure")

                return real_open(
                    candidate, flags, *args, **kwargs
                )

            def track_replace(source, destination, *args, **kwargs):
                nonlocal ledger_replaced

                result = real_replace(
                    source, destination, *args, **kwargs
                )

                if Path(destination) == owner.ledger:
                    ledger_replaced = True

                return result

            def fault_sync(candidate):
                if (
                    boundary == "ledger_sync"
                    and ledger_replaced
                    and Path(candidate) == directory
                ):
                    faults.append("ledger directory sync")
                    raise OSError(errno.EIO, "sync failure")

                return real_sync(candidate)

            def fault_send(connection, message, deadline):
                if message.get("status") == "GRANTED":
                    assert message["total"] == 7

                    faults.append("committed response loss")

                    raise OSError(
                        errno.EPIPE,
                        "injected response loss",
                    )

                return real_send(
                    connection, message, deadline
                )

            with monkeypatch.context() as patch:
                if boundary == "response_loss":
                    patch.setattr(
                        module, "_ipc_send", fault_send
                    )
                else:
                    patch.setattr(
                        module.os, "open", fault_open
                    )
                    patch.setattr(
                        module.os, "replace", track_replace
                    )
                    patch.setattr(
                        module, "_sync_directory", fault_sync
                    )

                assert request(
                    first,
                    "reserve",
                    "interrupted",
                    4,
                )["status"] == "BLOCKED"

                assert faults == expected_faults

            assert owner.session.read_bytes() == original_session

            ledger = json.loads(owner.ledger.read_bytes())

            attempts = [
                {"id": "original", "reserved": 3}
            ]

            if expected_total == 7:
                attempts.append(
                    {"id": "interrupted", "reserved": 4}
                )

            assert ledger == {
                "schema": module.SCHEMA,
                "limit": 10,
                "reserved_total": expected_total,
                "attempts": attempts,
            }

            journal = owner._journal.path.read_bytes()

            assert journal.startswith(original_journal)

            appended = [
                json.loads(line)
                for line in journal[
                    len(original_journal):
                ].splitlines()
            ]

            expected_phases = {
                "intent": [],
                "ledger_sync": ["INTENT"],
                "response_loss": ["INTENT", "COMMITTED"],
            }[boundary]

            assert [
                record["phase"] for record in appended
            ] == expected_phases

            for sequence, record in enumerate(
                appended, start=3
            ):
                assert record == {
                    "schema": module.SCHEMA,
                    "seq": sequence,
                    "session_id": "ipc-regression-session",
                    "attempt_id": "interrupted",
                    "allowance": 4,
                    "prior_reserved_total": 3,
                    "new_reserved_total": 7,
                    "phase": expected_phases[sequence - 3],
                }

            assert not owner.hold.exists()

            retained = _replacement_ipc_evidence(directory)

            if boundary == "response_loss":
                assert owner._tainted is False
                assert owner._ready is True

                assert request(
                    second, "snapshot"
                )["result"] == [7, 3]

                assert request(
                    first,
                    "reserve",
                    "interrupted",
                    1,
                )["status"] == "BLOCKED"

                assert _replacement_ipc_evidence(
                    directory
                ) == retained

                assert request(
                    second,
                    "reserve",
                    "independent-attempt",
                    3,
                )["result"] == 10

                assert request(
                    first, "snapshot"
                )["result"] == [10, 0]

                assert request(
                    first,
                    "reserve",
                    "exhausted",
                    1,
                )["status"] == "BLOCKED"

                final_ledger = json.loads(
                    owner.ledger.read_bytes()
                )

                assert final_ledger["reserved_total"] == 10

                assert final_ledger["attempts"] == attempts + [
                    {
                        "id": "independent-attempt",
                        "reserved": 3,
                    }
                ]

            else:
                assert owner._tainted is True
                assert owner._active is False
                assert owner._ready is False

                assert ledger_replaced == (
                    boundary == "ledger_sync"
                )

                for participant in (first, second):
                    assert request(
                        participant,
                        "reserve",
                        f"post-failure-{participant.pid}",
                        1,
                    )["status"] == "BLOCKED"

                    assert request(
                        participant, "snapshot"
                    )["status"] == "BLOCKED"

                fresh = module._SyntheticAdmissionOwner(
                    directory, 10
                )

                with pytest.raises(module.ReservationBlocked):
                    fresh.open_session("ipc-regression-session")

                with pytest.raises(module.ReservationBlocked):
                    fresh._reserve("replacement-probe", 1)

                with pytest.raises(module.ReservationBlocked):
                    fresh._snapshot()

                assert _replacement_ipc_evidence(
                    directory
                ) == retained

            assert faults == expected_faults

        finally:
            if endpoint is not None:
                endpoint._close()

            for process in processes:
                try:
                    if process.poll() is None:
                        process.kill()

                    process.wait(timeout=5)

                finally:
                    for stream in (
                        process.stdin,
                        process.stdout,
                        process.stderr,
                    ):
                        if stream is not None:
                            stream.close()



# Permanent abrupt owner-death regressions.
# Actual OS process termination; no physical power-loss claim.

_REPLACEMENT_OWNER_DEATH_CHILD = r"""
import json
import os
import signal
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])

import mc03_synthetic_reservation as module

directory = Path(sys.argv[2])
boundary = sys.argv[3]

assert not list(directory.iterdir())
directory.rmdir()
owner = module._SyntheticAdmissionOwner.provision(
    directory.parent,
    directory.name,
    10,
    "owner-death-session", [{'session_id': 'owner-death-session', 'attempt_id': 'original', 'allowance': 3, 'original_attempt_id': None}, {'session_id': 'owner-death-session', 'attempt_id': 'interrupted', 'allowance': 4, 'original_attempt_id': None}],
)

endpoint = module._SyntheticAdmissionEndpoint(owner)
endpoint._start()

assert owner._reserve("original", 3) == 3
assert owner._snapshot() == (3, 7)

def terminate():
    os.kill(os.getpid(), signal.SIGKILL)
    raise AssertionError("SIGKILL unexpectedly returned")

if boundary == "after_intent":
    real_append = owner._journal._append_locked

    def append_and_terminate(record):
        real_append(record)

        if (
            record["phase"] == "INTENT"
            and record["attempt_id"] == "interrupted"
        ):
            terminate()

    owner._journal._append_locked = append_and_terminate

elif boundary == "before_grant":
    real_send = module._ipc_send

    def terminate_before_grant(connection, message, deadline):
        if message.get("status") == "GRANTED":
            assert message["total"] == 7
            terminate()

        return real_send(connection, message, deadline)

    module._ipc_send = terminate_before_grant

print(
    json.dumps({
        "pid": os.getpid(),
        "endpoint": str(endpoint.path),
        "session_id": endpoint._session_id,
        "token": endpoint._token,
    }),
    flush=True,
)

assert endpoint._serve_one() is True

if boundary == "after_grant":
    assert owner._snapshot() == (7, 3)

    print(
        json.dumps({"committed": True, "total": 7}),
        flush=True,
    )

    assert sys.stdin.readline().strip() == "terminate"
    terminate()

raise AssertionError("expected owner termination did not occur")
"""


_REPLACEMENT_OWNER_RESTART_CHILD = r"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])

import mc03_synthetic_reservation as module

owner = module._SyntheticAdmissionOwner(
    Path(sys.argv[2]), 10
)

blocked = []

operations = [
    ("open", lambda: owner.open_session("owner-death-session")),
    ("reserve", lambda: owner._reserve("replacement", 1)),
    ("snapshot", owner._snapshot),
]

for name, operation in operations:
    try:
        operation()
    except module.ReservationBlocked:
        blocked.append(name)
    else:
        raise AssertionError(
            f"replacement operation unexpectedly admitted: {name}"
        )

print(json.dumps({
    "pid": os.getpid(),
    "blocked": blocked,
}))
"""


@pytest.mark.parametrize(
    "boundary, expected_total, expected_phases",
    [
        (
            "after_grant",
            7,
            ["INTENT", "COMMITTED", "INTENT", "COMMITTED"],
        ),
        (
            "after_intent",
            3,
            ["INTENT", "COMMITTED", "INTENT"],
        ),
        (
            "before_grant",
            7,
            ["INTENT", "COMMITTED", "INTENT", "COMMITTED"],
        ),
    ],
    ids=["K01-R", "K02-R", "K03-R"],
)
def test_replacement_abrupt_owner_death(
    boundary,
    expected_total,
    expected_phases,
):
    import json
    import os
    import signal
    import subprocess
    import sys
    import tempfile
    from pathlib import Path

    import mc03_synthetic_reservation as module

    module_directory = str(Path(__file__).resolve().parent)

    with tempfile.TemporaryDirectory(
        prefix="mc03-death-",
        dir="/tmp",
    ) as temporary:

        directory = Path(temporary) / "a"
        directory.mkdir(mode=0o700)

        process = subprocess.Popen(
            [
                sys.executable,
                "-u",
                "-c",
                _REPLACEMENT_OWNER_DEATH_CHILD,
                module_directory,
                str(directory),
                boundary,
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )

        try:
            ready = _replacement_ipc_read(process)

            assert ready["pid"] == process.pid
            assert process.pid != os.getpid()

            assert ready["session_id"] == "owner-death-session"

            assert ready["endpoint"] == str(
                directory / "admission.sock"
            )

            assert process.poll() is None

            client = module.SyntheticReservationClient(
                ready["endpoint"],
                ready["session_id"],
                ready["token"],
            )

            session_path = directory / "session.json"
            ledger_path = directory / "reservations.json"
            journal_path = directory / "reservations.journal"

            original_session = session_path.read_bytes()
            original_journal = journal_path.read_bytes()

            session = json.loads(original_session)

            assert session == {
                "schema": module.SCHEMA,
                "session_id": "owner-death-session",
                "state": "OPEN",
                "owner_pid": process.pid,
                "limit": 10,
                "requires_recovery_clearance": True,
            }

            assert json.loads(ledger_path.read_bytes()) == {
                "schema": module.SCHEMA,
                "limit": 10,
                "reserved_total": 3,
                "attempts": [
                    {"id": "original", "reserved": 3}
                ],
            }

            if boundary == "after_grant":
                assert client.reserve("interrupted", 4) == 7

                confirmation = _replacement_ipc_read(process)

                assert confirmation == {
                    "committed": True,
                    "total": 7,
                }

                process.stdin.write("terminate\n")
                process.stdin.flush()

            else:
                with pytest.raises(module.ReservationBlocked):
                    client.reserve("interrupted", 4)

            assert process.wait(timeout=10) == -signal.SIGKILL

            assert session_path.read_bytes() == original_session

            expected_attempts = [
                {"id": "original", "reserved": 3}
            ]

            if expected_total == 7:
                expected_attempts.append(
                    {"id": "interrupted", "reserved": 4}
                )

            assert json.loads(ledger_path.read_bytes()) == {
                "schema": module.SCHEMA,
                "limit": 10,
                "reserved_total": expected_total,
                "attempts": expected_attempts,
            }

            journal_bytes = journal_path.read_bytes()

            assert journal_bytes.startswith(original_journal)

            records = [
                json.loads(line)
                for line in journal_bytes.splitlines()
            ]

            assert [
                record["phase"] for record in records
            ] == expected_phases

            for sequence, record in enumerate(records, start=1):
                initial = sequence <= 2

                assert record == {
                    "schema": module.SCHEMA,
                    "seq": sequence,
                    "session_id": "owner-death-session",
                    "attempt_id": (
                        "original" if initial else "interrupted"
                    ),
                    "allowance": 3 if initial else 4,
                    "prior_reserved_total": 0 if initial else 3,
                    "new_reserved_total": 3 if initial else 7,
                    "phase": expected_phases[sequence - 1],
                }

            assert not (
                directory / "reservations.hold"
            ).exists()

            retained = _replacement_ipc_evidence(directory)

            with pytest.raises(module.ReservationBlocked):
                client.reserve("post-death", 1)

            with pytest.raises(module.ReservationBlocked):
                client.reserve("interrupted", 4)

            with pytest.raises(module.ReservationBlocked):
                client.snapshot()

            assert _replacement_ipc_evidence(
                directory
            ) == retained

            replacement = subprocess.run(
                [
                    sys.executable,
                    "-u",
                    "-c",
                    _REPLACEMENT_OWNER_RESTART_CHILD,
                    module_directory,
                    str(directory),
                ],
                capture_output=True,
                text=True,
                timeout=15,
            )

            assert replacement.returncode == 0, replacement.stderr

            result = json.loads(replacement.stdout)

            assert result["pid"] != process.pid
            assert result["pid"] != os.getpid()

            assert result["blocked"] == [
                "open", "reserve", "snapshot"
            ]

            assert _replacement_ipc_evidence(
                directory
            ) == retained


            # S11: reconstruct retained accounting after actual owner death.
            # The test harness establishes SIGKILL termination independently;
            # the inspector itself must never claim authenticated owner death.
            assert process.returncode == -signal.SIGKILL

            recovery = subprocess.run(
                [
                    sys.executable,
                    "-u",
                    "-c",
                    _REPLACEMENT_RECOVERY_INSPECTION_CHILD,
                    module_directory,
                    str(directory),
                    "owner-death-session",
                ],
                capture_output=True,
                text=True,
                timeout=15,
            )

            assert recovery.returncode == 0, recovery.stderr

            recovered = json.loads(recovery.stdout)

            assert set(recovered) == {
                "pid", "report", "blocked"
            }

            assert type(recovered["pid"]) is int
            assert recovered["pid"] > 0
            assert recovered["pid"] != process.pid
            assert recovered["pid"] != os.getpid()

            assert recovered["blocked"] == [
                "open",
                "reserve",
                "snapshot",
                "verify",
                "reprovision",
            ]

            unresolved = 4 if boundary == "after_intent" else 0

            expected_pending = (
                records[-1]
                if boundary == "after_intent"
                else None
            )

            expected_accounting = (
                "INTENT_PRE_PUBLICATION"
                if boundary == "after_intent"
                else "COMMITTED_MATCH"
            )

            expected_classification = (
                "UNRESOLVED_EVIDENCE"
                if boundary == "after_intent"
                else "RECONSTRUCTED"
            )

            assert recovered["report"] == {
                "schema": module.SCHEMA,
                "session_id": "owner-death-session",
                "recorded_owner_pid": process.pid,
                "limit": 10,
                "classification": expected_classification,
                "accounting": expected_accounting,
                "committed": expected_attempts,
                "committed_total": expected_total,
                "pending": expected_pending,
                "unresolved_allowance": unresolved,
                "conservative_charge": 7,
                "uncertainty": [],
                "owner_death_established": False,
                "recovery_authorized": False,
                "admission_authorized": False,
            }

            assert expected_total + unresolved == 7

            assert _replacement_ipc_evidence(
                directory
            ) == retained

            # Inspection cannot enable a previously denied client.
            with pytest.raises(module.ReservationBlocked):
                client.reserve("after-recovery-inspection", 1)

            with pytest.raises(module.ReservationBlocked):
                client.reserve("interrupted", 4)

            with pytest.raises(module.ReservationBlocked):
                client.snapshot()

            assert _replacement_ipc_evidence(
                directory
            ) == retained

            print(
                f"S11 actual owner death: {boundary}; "
                f"terminated owner PID={process.pid}; "
                f"inspector PID={recovered['pid']}; "
                f"committed={expected_total}; "
                f"unresolved={unresolved}; "
                "conservative charge=7; "
                "recovery unauthorized; "
                "admission blocked; evidence unchanged"
            )

        finally:
            if process.poll() is None:
                process.kill()

            try:
                process.wait(timeout=5)
            finally:
                for stream in (
                    process.stdin,
                    process.stdout,
                    process.stderr,
                ):
                    if stream is not None:
                        stream.close()



# Permanent integrated session authority regressions.
# Synthetic accounting fixtures only.


def _replacement_authority_blocked(module, owner):
    with pytest.raises(module.ReservationBlocked):
        owner.verify_live_session()

    with pytest.raises(module.ReservationBlocked):
        owner._snapshot()

    with pytest.raises(module.ReservationBlocked):
        owner._reserve("unauthorized-probe", 1)


def test_replacement_authority_uninitialized(tmp_path):
    import mc03_synthetic_reservation as module

    owner = module._SyntheticAdmissionOwner(tmp_path, 10)

    _replacement_authority_blocked(module, owner)

    assert owner._active is False
    assert owner._ready is False
    assert not list(tmp_path.iterdir())


def test_replacement_authority_initialization_gate(
    tmp_path,
    monkeypatch,
):
    import mc03_synthetic_reservation as module

    assert not list(tmp_path.iterdir())
    tmp_path.rmdir()

    owner = None
    captured = []
    real_constructor = module._SyntheticAdmissionOwner.__init__

    def capture_constructor(instance, directory, cumulative_allowance):
        nonlocal owner

        real_constructor(instance, directory, cumulative_allowance)

        assert owner is None
        assert instance.directory == tmp_path
        assert instance.limit == 10

        owner = instance
        captured.append(instance)

    real_initialize = (
        module._SyntheticTransactionJournal._initialize_locked
    )

    real_write = module._write_atomic

    observed = []

    def inspect_authority(phase):
        assert owner._active is False
        assert owner._ready is False

        _replacement_authority_blocked(module, owner)

        observed.append(phase)

    def inspect_initialize(journal):
        inspect_authority("journal")

        return real_initialize(journal)

    def inspect_write(destination, payload):
        if destination == owner.session:
            inspect_authority("session")

        if destination == owner.ledger:
            inspect_authority("ledger")

        return real_write(destination, payload)

    with monkeypatch.context() as patch:
        patch.setattr(
            module._SyntheticAdmissionOwner,
            "__init__",
            capture_constructor,
        )

        patch.setattr(
            module._SyntheticTransactionJournal,
            "_initialize_locked",
            inspect_initialize,
        )

        patch.setattr(
            module,
            "_write_atomic",
            inspect_write,
        )

        provisioned = module._SyntheticAdmissionOwner.provision(
            tmp_path.parent,
            tmp_path.name,
            10,
            "authority-gate", _replacement_attempt_manifest('authority-gate', ()),
        )

    assert len(captured) == 1
    assert owner is captured[0]
    assert provisioned is owner

    assert observed == ["session", "journal", "ledger"]

    assert owner._active is True
    assert owner._ready is True

    owner.verify_live_session()

    assert owner._snapshot() == (0, 10)


def test_replacement_authority_healthy_reopen_denied(
    tmp_path,
):
    import mc03_synthetic_reservation as module

    owner = module._SyntheticAdmissionOwner(tmp_path, 10)

    assert not list(tmp_path.iterdir())
    tmp_path.rmdir()
    owner = module._SyntheticAdmissionOwner.provision(
        tmp_path.parent,
        tmp_path.name,
        10,
        'healthy-authority', _replacement_attempt_manifest('healthy-authority', (('original', 3),)),
    )

    assert owner._reserve("original", 3) == 3

    owner.verify_live_session()

    assert owner._snapshot() == (3, 7)

    retained = _replacement_ipc_evidence(tmp_path)

    with pytest.raises(module.ReservationBlocked):
        owner.open_session("second-session")

    owner.verify_live_session()

    assert owner._snapshot() == (3, 7)
    assert owner._tainted is False

    assert _replacement_ipc_evidence(tmp_path) == retained


def test_replacement_authority_accounting_quarantine(
    tmp_path,
):
    import mc03_synthetic_reservation as module

    owner = module._SyntheticAdmissionOwner(tmp_path, 10)

    assert not list(tmp_path.iterdir())
    tmp_path.rmdir()
    owner = module._SyntheticAdmissionOwner.provision(
        tmp_path.parent,
        tmp_path.name,
        10,
        'accounting-quarantine', _replacement_attempt_manifest('accounting-quarantine', (('original', 3),)),
    )

    assert owner._reserve("original", 3) == 3

    original_ledger = owner.ledger.read_bytes()
    original_session = owner.session.read_bytes()
    original_journal = owner._journal.path.read_bytes()

    owner.ledger.write_bytes(b"{}")

    with pytest.raises(module.ReservationBlocked):
        owner.verify_live_session()

    assert owner._tainted is True
    assert owner._active is False
    assert owner._ready is False

    assert owner.ledger.read_bytes() == b"{}"
    assert owner.session.read_bytes() == original_session
    assert owner._journal.path.read_bytes() == original_journal

    assert owner.hold.exists()

    # Restoring fixture bytes is not recovery authorization.
    owner.ledger.write_bytes(original_ledger)

    retained = _replacement_ipc_evidence(tmp_path)

    _replacement_authority_blocked(module, owner)

    with pytest.raises(module.ReservationBlocked):
        owner.open_session("unauthorized-reopen")

    assert _replacement_ipc_evidence(tmp_path) == retained


def test_replacement_authority_replacement_denied(
    tmp_path,
):
    import mc03_synthetic_reservation as module

    owner = module._SyntheticAdmissionOwner(tmp_path, 10)

    assert not list(tmp_path.iterdir())
    tmp_path.rmdir()
    owner = module._SyntheticAdmissionOwner.provision(
        tmp_path.parent,
        tmp_path.name,
        10,
        'original-session', _replacement_attempt_manifest('original-session', (('original', 3),)),
    )

    assert owner._reserve("original", 3) == 3

    retained = _replacement_ipc_evidence(tmp_path)

    fresh = module._SyntheticAdmissionOwner(tmp_path, 10)

    with pytest.raises(module.ReservationBlocked):
        fresh.open_session("original-session")

    _replacement_authority_blocked(module, fresh)

    assert fresh._active is False
    assert fresh._ready is False

    owner.verify_live_session()

    assert owner._snapshot() == (3, 7)

    assert _replacement_ipc_evidence(tmp_path) == retained


@pytest.mark.parametrize(
    "boundary",
    ["session", "journal", "ledger"],
    ids=["V06-session", "V07-journal", "V08-ledger"],
)
def test_replacement_authority_initialization_failure(
    tmp_path,
    monkeypatch,
    boundary,
):
    import errno

    import mc03_synthetic_reservation as module

    assert not list(tmp_path.iterdir())
    tmp_path.rmdir()

    owner = None
    captured = []
    real_constructor = module._SyntheticAdmissionOwner.__init__

    def capture_constructor(instance, directory, cumulative_allowance):
        nonlocal owner

        real_constructor(instance, directory, cumulative_allowance)

        assert owner is None
        assert instance.directory == tmp_path
        assert instance.limit == 10

        owner = instance
        captured.append(instance)

    faults = []

    real_write = module._write_atomic

    def fail_write(destination, payload):
        selected = (
            boundary == "session"
            and destination == owner.session
        ) or (
            boundary == "ledger"
            and destination == owner.ledger
        )

        if selected:
            faults.append(boundary)

            raise OSError(
                errno.EIO,
                "injected initialization failure",
            )

        return real_write(destination, payload)

    def fail_journal(journal):
        faults.append("journal")

        raise OSError(
            errno.EIO,
            "injected journal initialization failure",
        )

    with monkeypatch.context() as patch:
        patch.setattr(
            module._SyntheticAdmissionOwner,
            "__init__",
            capture_constructor,
        )

        patch.setattr(
            module,
            "_write_atomic",
            fail_write,
        )

        if boundary == "journal":
            patch.setattr(
                module._SyntheticTransactionJournal,
                "_initialize_locked",
                fail_journal,
            )

        with pytest.raises(module.ReservationBlocked) as failure:
            module._SyntheticAdmissionOwner.provision(
                tmp_path.parent,
                tmp_path.name,
                10,
                "failed-initialization", _replacement_attempt_manifest('failed-initialization', ()),
            )

        cause = failure.value.__cause__

        assert isinstance(cause, OSError)
        assert cause.errno == errno.EIO

    assert faults == [boundary]

    assert len(captured) == 1
    assert owner is captured[0]
    assert owner._tainted is True
    assert owner._active is False
    assert owner._ready is False

    assert owner.lock.exists()

    assert owner.session.exists() == (
        boundary != "session"
    )

    assert (
        tmp_path / "reservations.journal"
    ).exists() == (boundary == "ledger")

    assert not owner.ledger.exists()

    retained = _replacement_ipc_evidence(tmp_path)

    _replacement_authority_blocked(module, owner)

    with pytest.raises(module.ReservationBlocked):
        owner.open_session("unauthorized-retry")

    fresh = module._SyntheticAdmissionOwner(tmp_path, 10)

    with pytest.raises(module.ReservationBlocked):
        fresh.open_session("replacement-session")

    _replacement_authority_blocked(module, fresh)

    with pytest.raises(module.ReservationBlocked):
        module._SyntheticAdmissionOwner.provision(
            tmp_path.parent,
            tmp_path.name,
            10,
            "unauthorized-reprovision", _replacement_attempt_manifest('unauthorized-reprovision', ()),
        )

    assert _replacement_ipc_evidence(tmp_path) == retained
    assert faults == [boundary]



# Permanent legacy admission bypass regressions.
# Temporary compatibility guards must never authorize admission.



# Permanent retirement and sole-authority regressions.

def _replacement_assert_legacy_absent(module):
    assert not hasattr(module, "SyntheticReservationLedger")
    assert not hasattr(module, "SyntheticSessionOwner")


def test_replacement_legacy_empty_directory(tmp_path):
    import mc03_synthetic_reservation as module

    _replacement_assert_legacy_absent(module)
    assert not list(tmp_path.iterdir())

    owner = module._SyntheticAdmissionOwner(tmp_path, 10)
    _replacement_authority_blocked(module, owner)

    assert not list(tmp_path.iterdir())


def test_replacement_legacy_integrated_authority(tmp_path):
    module, owner = _replacement_accounting_owner(tmp_path, attempts=[('original', 3)])

    _replacement_assert_legacy_absent(module)

    assert owner._reserve("original", 3) == 3

    _replacement_assert_accounting(
        module,
        owner,
        [{"id": "original", "reserved": 3}],
    )


def test_replacement_legacy_ledger_bypass(tmp_path):
    module, owner = _replacement_accounting_owner(tmp_path, attempts=[('original', 3)])

    assert owner._reserve("original", 3) == 3

    retained = _replacement_ipc_evidence(tmp_path)

    _replacement_assert_legacy_absent(module)

    for name in ("initialize", "reserve", "snapshot"):
        assert not hasattr(owner, name)

    assert _replacement_ipc_evidence(tmp_path) == retained

    _replacement_assert_accounting(
        module,
        owner,
        [{"id": "original", "reserved": 3}],
    )


def test_replacement_legacy_standalone_adoption(tmp_path):
    module, owner = _replacement_accounting_owner(tmp_path, attempts=[('original', 3)])

    assert owner._reserve("original", 3) == 3

    retained = _replacement_ipc_evidence(tmp_path)

    _replacement_assert_legacy_absent(module)

    replacement = module._SyntheticAdmissionOwner(tmp_path, 10)

    with pytest.raises(module.ReservationBlocked):
        replacement.open_session("accounting-regression")

    _replacement_authority_blocked(module, replacement)

    assert _replacement_ipc_evidence(tmp_path) == retained

    _replacement_assert_accounting(
        module,
        owner,
        [{"id": "original", "reserved": 3}],
    )


def test_replacement_legacy_explicit_base_bypass(tmp_path):
    module, owner = _replacement_accounting_owner(tmp_path, attempts=[('original', 3)])

    assert owner._reserve("original", 3) == 3

    retained = _replacement_ipc_evidence(tmp_path)

    _replacement_assert_legacy_absent(module)

    assert type(owner).__bases__ == (object,)

    for name in ("open_session", "verify_live_session"):
        assert name in type(owner).__dict__

    with pytest.raises(module.ReservationBlocked):
        owner.open_session("bypass")

    assert _replacement_ipc_evidence(tmp_path) == retained

    _replacement_assert_accounting(
        module,
        owner,
        [{"id": "original", "reserved": 3}],
    )


def test_replacement_legacy_exact_budget_retained(tmp_path):
    module, owner = _replacement_accounting_owner(tmp_path, attempts=[('original', 3), ('remaining', 7), ('exhausted', 1)])

    assert owner._reserve("original", 3) == 3

    _replacement_assert_legacy_absent(module)

    retained = _replacement_ipc_evidence(tmp_path)

    replacement = module._SyntheticAdmissionOwner(tmp_path, 10)

    with pytest.raises(module.ReservationBlocked):
        replacement.open_session("accounting-regression")

    _replacement_authority_blocked(module, replacement)

    assert _replacement_ipc_evidence(tmp_path) == retained

    assert owner._reserve("remaining", 7) == 10

    expected = [
        {"id": "original", "reserved": 3},
        {"id": "remaining", "reserved": 7},
    ]

    _replacement_assert_accounting(module, owner, expected)

    retained = _replacement_ipc_evidence(tmp_path)

    with pytest.raises(module.ReservationBlocked):
        owner._reserve("exhausted", 1)

    assert _replacement_ipc_evidence(tmp_path) == retained

    _replacement_assert_accounting(module, owner, expected)





# Migrated core accounting acceptance regressions.
# Accounting coverage only; no worker launch authorization.


def _replacement_accounting_owner(directory, *, attempts, limit=10):
    import mc03_synthetic_reservation as module

    owner = module._SyntheticAdmissionOwner(
        directory,
        limit,
    )

    assert not list(directory.iterdir())
    directory.rmdir()
    owner = module._SyntheticAdmissionOwner.provision(
        directory.parent,
        directory.name,
        limit,
        'accounting-regression', _replacement_attempt_manifest('accounting-regression', attempts),
    )

    return module, owner


def _replacement_assert_accounting(
    module,
    owner,
    expected_attempts,
    *,
    expected_session="accounting-regression",
):
    import json

    total = sum(
        item["reserved"]
        for item in expected_attempts
    )

    expected_ledger = {
        "schema": module.SCHEMA,
        "limit": owner.limit,
        "reserved_total": total,
        "attempts": expected_attempts,
    }

    expected_bytes = json.dumps(
        expected_ledger,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")

    assert owner.ledger.read_bytes() == expected_bytes

    records = [
        json.loads(line)
        for line in owner._journal.path.read_bytes().splitlines()
    ]

    expected_records = []
    prior = 0

    for attempt in expected_attempts:
        updated = prior + attempt["reserved"]

        intent = {
            "schema": module.SCHEMA,
            "seq": len(expected_records) + 1,
            "session_id": expected_session,
            "attempt_id": attempt["id"],
            "allowance": attempt["reserved"],
            "prior_reserved_total": prior,
            "new_reserved_total": updated,
            "phase": "INTENT",
        }

        expected_records.append(intent)

        committed = intent.copy()
        committed["seq"] += 1
        committed["phase"] = "COMMITTED"

        expected_records.append(committed)

        prior = updated

    assert records == expected_records

    owner.verify_live_session()

    assert owner._snapshot() == (
        total,
        owner.limit - total,
    )

    assert owner._active is True
    assert owner._ready is True
    assert owner._tainted is False
    assert not owner.hold.exists()


def test_replacement_accounting_s01_first_reservation(
    tmp_path,
):
    module, owner = _replacement_accounting_owner(
        tmp_path, attempts=[('first', 4)]
    )

    _replacement_assert_accounting(
        module,
        owner,
        [],
    )

    assert owner._reserve("first", 4) == 4

    _replacement_assert_accounting(
        module,
        owner,
        [{"id": "first", "reserved": 4}],
    )


def test_replacement_accounting_s02_exact_budget(
    tmp_path,
):
    module, owner = _replacement_accounting_owner(
        tmp_path, attempts=[('first', 3), ('one-byte-excess', 8), ('exact-remaining', 7)]
    )

    assert owner._reserve("first", 3) == 3

    retained = _replacement_ipc_evidence(tmp_path)

    with pytest.raises(module._SyntheticRequestRejected):
        owner._reserve("one-byte-excess", 8)

    assert _replacement_ipc_evidence(
        tmp_path
    ) == retained

    assert owner._reserve("exact-remaining", 7) == 10

    _replacement_assert_accounting(
        module,
        owner,
        [
            {"id": "first", "reserved": 3},
            {"id": "exact-remaining", "reserved": 7},
        ],
    )


@pytest.mark.parametrize(
    "allowance",
    [
        None,
        -1,
        0,
        1.5,
        True,
        "4",
        2**63,
    ],
    ids=[
        "missing",
        "negative",
        "zero",
        "fractional",
        "boolean",
        "string",
        "overflow",
    ],
)
def test_replacement_accounting_s03_invalid_attempt(
    tmp_path,
    allowance,
):
    module, owner = _replacement_accounting_owner(
        tmp_path, attempts=[('original', 3), ('invalid', 4)]
    )

    assert owner._reserve("original", 3) == 3

    retained = _replacement_ipc_evidence(tmp_path)

    with pytest.raises(module._SyntheticRequestRejected):
        owner._reserve("invalid", allowance)

    assert _replacement_ipc_evidence(
        tmp_path
    ) == retained

    _replacement_assert_accounting(
        module,
        owner,
        [{"id": "original", "reserved": 3}],
    )


@pytest.mark.parametrize(
    "limit",
    [
        None,
        -1,
        1.5,
        True,
        "10",
        2**63,
    ],
    ids=[
        "missing",
        "negative",
        "fractional",
        "boolean",
        "string",
        "overflow",
    ],
)
def test_replacement_accounting_s03_invalid_limit(
    tmp_path,
    limit,
):
    import mc03_synthetic_reservation as module

    with pytest.raises(module.ReservationBlocked):
        module._SyntheticAdmissionOwner(
            tmp_path,
            limit,
        )

    assert not list(tmp_path.iterdir())


def test_replacement_accounting_s05_duplicate_identity(
    tmp_path,
):
    module, owner = _replacement_accounting_owner(
        tmp_path, attempts=[('original', 3), ('distinct', 7)]
    )

    assert owner._reserve("original", 3) == 3

    retained = _replacement_ipc_evidence(tmp_path)

    for allowance in (3, 4, 7):
        with pytest.raises(
            module._SyntheticRequestRejected
        ):
            owner._reserve("original", allowance)

        assert _replacement_ipc_evidence(
            tmp_path
        ) == retained

    _replacement_assert_accounting(
        module,
        owner,
        [{"id": "original", "reserved": 3}],
    )

    assert owner._reserve("distinct", 7) == 10

    _replacement_assert_accounting(
        module,
        owner,
        [
            {"id": "original", "reserved": 3},
            {"id": "distinct", "reserved": 7},
        ],
    )


def test_replacement_accounting_s14_exhaustion(
    tmp_path,
):
    module, owner = _replacement_accounting_owner(
        tmp_path, attempts=[('full-budget', 10), ('excess-one', 1), ('excess-two', 1)]
    )

    assert owner._reserve("full-budget", 10) == 10

    retained = _replacement_ipc_evidence(tmp_path)

    for identity in ("excess-one", "excess-two"):
        with pytest.raises(
            module._SyntheticRequestRejected
        ):
            owner._reserve(identity, 1)

        assert _replacement_ipc_evidence(
            tmp_path
        ) == retained

    _replacement_assert_accounting(
        module,
        owner,
        [{"id": "full-budget", "reserved": 10}],
    )



# Migrated corruption and accounting integrity regressions.
# Synthetic fixtures only; restoration is not recovery clearance.


@pytest.mark.parametrize(
    "condition",
    [
        "missing-ledger",
        "malformed-ledger",
        "boolean-schema",
        "float-schema",
        "float-limit",
        "boolean-total",
        "float-total",
        "unknown-field",
        "duplicate-json-key",
        "unsupported-schema",
        "contradictory-total",
        "duplicate-attempt",
        "missing-journal",
        "malformed-journal",
        "contradictory-journal",
        "missing-session",
        "malformed-session",
        "contradictory-session",
        "joint-accounting-rollback",
        "legacy-uncertainty-marker",
    ],
)
def test_replacement_integrity_s10(
    tmp_path,
    condition,
):
    import json

    module, owner = _replacement_accounting_owner(
        tmp_path, attempts=[('original', 3), ('corruption-probe', 1)]
    )

    empty_ledger = owner.ledger.read_bytes()
    empty_journal = owner._journal.path.read_bytes()

    assert owner._reserve("original", 3) == 3

    _replacement_assert_accounting(
        module,
        owner,
        [{"id": "original", "reserved": 3}],
    )

    original_records = {
        owner.ledger: owner.ledger.read_bytes(),
        owner.session: owner.session.read_bytes(),
        owner._journal.path: (
            owner._journal.path.read_bytes()
        ),
    }

    ledger = json.loads(
        original_records[owner.ledger]
    )

    journal = [
        json.loads(line)
        for line in original_records[
            owner._journal.path
        ].splitlines()
    ]

    session = json.loads(
        original_records[owner.session]
    )

    def canonical(value):
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")

    marker = tmp_path / "reservations.uncertain"

    if condition == "missing-ledger":
        owner.ledger.unlink()

    elif condition == "malformed-ledger":
        owner.ledger.write_bytes(b'{"schema":')

    elif condition == "boolean-schema":
        ledger["schema"] = True
        owner.ledger.write_bytes(canonical(ledger))

    elif condition == "float-schema":
        ledger["schema"] = 1.0
        owner.ledger.write_bytes(canonical(ledger))

    elif condition == "float-limit":
        ledger["limit"] = 10.0
        owner.ledger.write_bytes(canonical(ledger))

    elif condition == "boolean-total":
        ledger["reserved_total"] = True
        owner.ledger.write_bytes(canonical(ledger))

    elif condition == "float-total":
        ledger["reserved_total"] = 3.0
        owner.ledger.write_bytes(canonical(ledger))

    elif condition == "unknown-field":
        ledger["unexpected"] = "synthetic"
        owner.ledger.write_bytes(canonical(ledger))

    elif condition == "duplicate-json-key":
        original = original_records[owner.ledger]

        assert original.startswith(b"{")

        owner.ledger.write_bytes(
            b'{"schema":999,' + original[1:]
        )

    elif condition == "unsupported-schema":
        ledger["schema"] = 999
        owner.ledger.write_bytes(canonical(ledger))

    elif condition == "contradictory-total":
        ledger["reserved_total"] = 2
        owner.ledger.write_bytes(canonical(ledger))

    elif condition == "duplicate-attempt":
        ledger["attempts"].append(
            {"id": "original", "reserved": 3}
        )
        ledger["reserved_total"] = 6

        owner.ledger.write_bytes(canonical(ledger))

    elif condition == "missing-journal":
        owner._journal.path.unlink()

    elif condition == "malformed-journal":
        owner._journal.path.write_bytes(
            original_records[owner._journal.path]
            + b'{"phase":'
        )

    elif condition == "contradictory-journal":
        assert len(journal) == 2

        journal[1]["new_reserved_total"] = 4

        owner._journal.path.write_bytes(
            b"".join(
                canonical(record) + b"\n"
                for record in journal
            )
        )

    elif condition == "missing-session":
        owner.session.unlink()

    elif condition == "malformed-session":
        owner.session.write_bytes(b'{"state":')

    elif condition == "contradictory-session":
        session["session_id"] = "different-session"

        owner.session.write_bytes(
            canonical(session)
        )

    elif condition == "joint-accounting-rollback":
        owner.ledger.write_bytes(empty_ledger)

        owner._journal.path.write_bytes(
            empty_journal
        )

    elif condition == "legacy-uncertainty-marker":
        marker.write_bytes(b"unresolved")

    else:
        raise AssertionError(condition)

    damaged = _replacement_ipc_evidence(
        tmp_path
    )

    assert owner._active is True
    assert owner._ready is True
    assert owner._tainted is False

    # Admission itself must discover the corruption.
    with pytest.raises(module.ReservationBlocked):
        owner._reserve("corruption-probe", 1)

    assert owner._tainted is True
    assert owner._active is False
    assert owner._ready is False

    assert owner.hold.exists()

    quarantined = _replacement_ipc_evidence(
        tmp_path
    )

    # Quarantine may add a hold, but must not
    # repair, overwrite or delete damaged evidence.
    assert set(quarantined) == (
        set(damaged) | {owner.hold.name}
    )

    for name, value in damaged.items():
        assert quarantined[name] == value

    _replacement_authority_blocked(
        module,
        owner,
    )

    fresh = module._SyntheticAdmissionOwner(
        tmp_path,
        10,
    )

    with pytest.raises(module.ReservationBlocked):
        fresh.open_session("accounting-regression")

    _replacement_authority_blocked(
        module,
        fresh,
    )

    assert _replacement_ipc_evidence(
        tmp_path
    ) == quarantined

    # Restore only the synthetic fixture records.
    # Do not remove the recovery hold.
    for destination, payload in (
        original_records.items()
    ):
        destination.write_bytes(payload)

    if marker.exists():
        marker.unlink()

    restored = _replacement_ipc_evidence(
        tmp_path
    )

    assert owner.hold.exists()

    _replacement_authority_blocked(
        module,
        owner,
    )

    with pytest.raises(module.ReservationBlocked):
        owner.open_session("unauthorized-reopen")

    replacement = module._SyntheticAdmissionOwner(
        tmp_path,
        10,
    )

    with pytest.raises(module.ReservationBlocked):
        replacement.open_session(
            "accounting-regression"
        )

    _replacement_authority_blocked(
        module,
        replacement,
    )

    assert _replacement_ipc_evidence(
        tmp_path
    ) == restored

    assert owner.ledger.read_bytes() == (
        original_records[owner.ledger]
    )

    assert owner._journal.path.read_bytes() == (
        original_records[owner._journal.path]
    )

    assert owner.session.read_bytes() == (
        original_records[owner.session]
    )

    assert owner._tainted is True
    assert owner._active is False
    assert owner._ready is False



# Migrated S04 independent process competition.
# Only the integrated owner may mutate accounting.


_REPLACEMENT_COMPETITION_CHILD = r"""
import json
import os
import sys

sys.path.insert(0, sys.argv[1])

import mc03_synthetic_reservation as module

configuration = json.loads(sys.stdin.readline())

client = module.SyntheticReservationClient(
    configuration["endpoint"],
    configuration["session_id"],
    configuration["token"],
)

identity = configuration["identity"]
allowance = configuration["allowance"]
release_fd = configuration["release_fd"]

print(
    json.dumps({
        "status": "READY",
        "pid": os.getpid(),
        "identity": identity,
    }),
    flush=True,
)

try:
    if os.read(release_fd, 1) != b"G":
        raise RuntimeError("Invalid competition release")
finally:
    os.close(release_fd)

try:
    total = client.reserve(identity, allowance)
except module.ReservationBlocked:
    result = {
        "status": "BLOCKED",
        "pid": os.getpid(),
        "identity": identity,
    }
else:
    result = {
        "status": "GRANTED",
        "pid": os.getpid(),
        "identity": identity,
        "total": total,
    }

print(json.dumps(result), flush=True)
"""


@pytest.mark.parametrize(
    "initial,allowance",
    [
        (0, 10),
        (3, 7),
        (3, 4),
    ],
    ids=[
        "full-budget-competition",
        "exact-remaining-competition",
        "combined-overcommit",
    ],
)
def test_replacement_competition_s04(
    initial,
    allowance,
):
    import json
    import os
    import select
    import subprocess
    import sys
    import tempfile
    from pathlib import Path

    module_directory = str(
        Path(__file__).resolve().parent
    )

    def read_result(process):
        ready, _, _ = select.select(
            [process.stdout],
            [],
            [],
            12,
        )

        assert ready, "Participant response timed out"

        line = process.stdout.readline()

        assert line, "Participant exited without response"

        return json.loads(line)

    with tempfile.TemporaryDirectory(
        prefix="mc03-s04-",
        dir="/tmp",
    ) as directory:
        root = Path(directory) / "a"
        root.mkdir(mode=0o700)

        module, owner = _replacement_accounting_owner(
            root, attempts=([('original', initial)] if initial else []) + [('participant-a', allowance), ('participant-b', allowance), ('exhaustion-probe', 1)] + ([('exact-final-remainder', 10 - initial - allowance)] if 10 - initial - allowance else [])
        )

        expected_attempts = []

        if initial:
            assert owner._reserve(
                "original",
                initial,
            ) == initial

            expected_attempts.append({
                "id": "original",
                "reserved": initial,
            })

        endpoint = module._SyntheticAdmissionEndpoint(
            owner
        )

        processes = []
        release_read = None
        release_write = None
        started = False

        try:
            endpoint._start()
            started = True

            release_read, release_write = os.pipe()

            for identity in (
                "participant-a",
                "participant-b",
            ):
                process = subprocess.Popen(
                    [
                        sys.executable,
                        "-u",
                        "-c",
                        _REPLACEMENT_COMPETITION_CHILD,
                        module_directory,
                    ],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    pass_fds=(release_read,),
                )

                processes.append(process)

                configuration = {
                    "endpoint": str(
                        root / "admission.sock"
                    ),
                    "session_id": "accounting-regression",
                    "token": endpoint._token,
                    "identity": identity,
                    "allowance": allowance,
                    "release_fd": release_read,
                }

                process.stdin.write(
                    json.dumps(configuration) + "\n"
                )

                process.stdin.flush()

                ready = read_result(process)

                assert ready == {
                    "status": "READY",
                    "pid": process.pid,
                    "identity": identity,
                }

            assert len({
                os.getpid(),
                processes[0].pid,
                processes[1].pid,
            }) == 3

            assert all(
                process.poll() is None
                for process in processes
            )

            os.close(release_read)
            release_read = None

            before_release = _replacement_ipc_evidence(
                root
            )

            _replacement_assert_accounting(
                module,
                owner,
                expected_attempts,
            )

            assert _replacement_ipc_evidence(
                root
            ) == before_release

            # Both independent participants are ready.
            # Release both before servicing either request.
            assert os.write(release_write, b"GG") == 2

            os.close(release_write)
            release_write = None

            assert endpoint._serve_one() is True
            assert endpoint._serve_one() is True

            results = [
                read_result(process)
                for process in processes
            ]

            for process, result in zip(
                processes,
                results,
            ):
                assert result["pid"] == process.pid

                assert process.wait(timeout=12) == 0

            assert {
                result["identity"]
                for result in results
            } == {
                "participant-a",
                "participant-b",
            }

            assert sorted(
                result["status"]
                for result in results
            ) == ["BLOCKED", "GRANTED"]

            granted = next(
                result
                for result in results
                if result["status"] == "GRANTED"
            )

            denied = next(
                result
                for result in results
                if result["status"] == "BLOCKED"
            )

            expected_total = initial + allowance

            assert granted["total"] == expected_total

            assert "total" not in denied

            expected_attempts.append({
                "id": granted["identity"],
                "reserved": allowance,
            })

            _replacement_assert_accounting(
                module,
                owner,
                expected_attempts,
            )

            assert denied["identity"] not in {
                attempt["id"]
                for attempt in expected_attempts
            }

            retained = _replacement_ipc_evidence(
                root
            )

            # A repeated over-budget request must not
            # mutate accounting or quarantine a healthy owner.
            with pytest.raises(
                module._SyntheticRequestRejected
            ):
                owner._reserve(
                    denied["identity"],
                    allowance,
                )

            assert _replacement_ipc_evidence(
                root
            ) == retained

            remaining = 10 - expected_total

            if remaining:
                assert owner._reserve(
                    "exact-final-remainder",
                    remaining,
                ) == 10

                expected_attempts.append({
                    "id": "exact-final-remainder",
                    "reserved": remaining,
                })

            _replacement_assert_accounting(
                module,
                owner,
                expected_attempts,
            )

            assert owner._snapshot() == (10, 0)

            exhausted = _replacement_ipc_evidence(
                root
            )

            with pytest.raises(
                module._SyntheticRequestRejected
            ):
                owner._reserve(
                    "exhaustion-probe",
                    1,
                )

            assert _replacement_ipc_evidence(
                root
            ) == exhausted

            assert owner._active is True
            assert owner._ready is True
            assert owner._tainted is False

            print(
                "S04 competition:",
                {
                    "owner_pid": os.getpid(),
                    "participant_pids": [
                        process.pid
                        for process in processes
                    ],
                    "initial": initial,
                    "allowance": allowance,
                    "granted": granted["identity"],
                    "denied": denied["identity"],
                    "competition_total": expected_total,
                    "final_total": 10,
                },
            )

        finally:
            for descriptor in (
                release_read,
                release_write,
            ):
                if descriptor is not None:
                    os.close(descriptor)

            for process in processes:
                if process.poll() is None:
                    process.kill()

                process.wait(timeout=5)

                for stream in (
                    process.stdin,
                    process.stdout,
                    process.stderr,
                ):
                    if stream is not None:
                        stream.close()

            if started:
                endpoint._close()


# Additional legacy integrity equivalence regressions.

@pytest.mark.parametrize(
    "condition",
    [
        "incorrect-integer-limit",
        "negative-recorded-reservation",
        "unexpected-reservation-field",
        "equivalent-boolean-total",
        "exhausted-missing-ledger",
        "snapshot-discovers-corruption",
    ],
)
def test_replacement_integrity_equivalence(tmp_path, condition):
    import json

    module, owner = _replacement_accounting_owner(tmp_path, attempts=[('original', 1 if condition == 'equivalent-boolean-total' else 10 if condition == 'exhausted-missing-ledger' else 3), ('corruption-probe', 1)])

    initial = (
        1 if condition == "equivalent-boolean-total"
        else 10 if condition == "exhausted-missing-ledger"
        else 3
    )

    assert owner._reserve("original", initial) == initial

    _replacement_assert_accounting(
        module,
        owner,
        [{"id": "original", "reserved": initial}],
    )

    ledger = json.loads(owner.ledger.read_bytes())

    if condition == "incorrect-integer-limit":
        ledger["limit"] = 999
    elif condition == "negative-recorded-reservation":
        ledger["attempts"][0]["reserved"] = -1
    elif condition == "unexpected-reservation-field":
        ledger["attempts"][0]["extra"] = True
    elif condition == "equivalent-boolean-total":
        assert ledger["reserved_total"] == 1
        ledger["reserved_total"] = True
    elif condition == "exhausted-missing-ledger":
        owner.ledger.unlink()
    elif condition == "snapshot-discovers-corruption":
        ledger["reserved_total"] = 999
    else:
        raise AssertionError(condition)

    if condition != "exhausted-missing-ledger":
        owner.ledger.write_bytes(
            json.dumps(
                ledger,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        )

    damaged = _replacement_ipc_evidence(tmp_path)

    assert owner._active is True
    assert owner._ready is True
    assert owner._tainted is False

    with pytest.raises(module.ReservationBlocked):
        if condition == "snapshot-discovers-corruption":
            owner._snapshot()
        else:
            owner._reserve("corruption-probe", 1)

    assert owner._tainted is True
    assert owner._active is False
    assert owner._ready is False
    assert owner.hold.exists()

    retained = _replacement_ipc_evidence(tmp_path)

    assert set(retained) == set(damaged) | {owner.hold.name}

    for name, value in damaged.items():
        assert retained[name] == value

    _replacement_authority_blocked(module, owner)

    fresh = module._SyntheticAdmissionOwner(tmp_path, 10)

    with pytest.raises(module.ReservationBlocked):
        fresh.open_session("accounting-regression")

    _replacement_authority_blocked(module, fresh)

    assert _replacement_ipc_evidence(tmp_path) == retained



# Permanent initialization synchronization regressions.
# I01 remains an unresolved evidence-free initialization boundary.
# These cases establish process-visible evidence retention, not
# physical power-loss durability or independent recovery clearance.

@pytest.mark.parametrize(
    "boundary,sync_target,expected_names",
    [
        pytest.param(
            "lock-sync",
            1,
            {"reservations.lock"},
            id="I02-lock-sync",
        ),
        pytest.param(
            "session-sync",
            2,
            {"reservations.lock", "session.json"},
            id="I03-session-sync",
        ),
        pytest.param(
            "journal-sync",
            3,
            {
                "reservations.lock",
                "session.json",
                "reservations.journal",
            },
            id="I04-journal-sync",
        ),
        pytest.param(
            "ledger-sync",
            4,
            {
                "reservations.lock",
                "session.json",
                "reservations.journal",
                "reservations.json",
            },
            id="I05-ledger-sync",
        ),
    ],
)
def test_replacement_initialization_sync_failure(
    tmp_path,
    monkeypatch,
    boundary,
    sync_target,
    expected_names,
):
    import errno
    from pathlib import Path

    import mc03_synthetic_reservation as module

    assert not list(tmp_path.iterdir())
    tmp_path.rmdir()

    owner = None
    captured = []
    real_constructor = module._SyntheticAdmissionOwner.__init__

    def capture_constructor(instance, directory, cumulative_allowance):
        nonlocal owner

        real_constructor(instance, directory, cumulative_allowance)

        assert owner is None
        assert instance.directory == tmp_path
        assert instance.limit == 10

        owner = instance
        captured.append(instance)

    real_sync = module._sync_directory
    sync_events = []
    faults = []

    def fail_sync(directory):
        if Path(directory) == tmp_path:
            sync_events.append(
                {item.name for item in tmp_path.iterdir()}
            )

            if len(sync_events) == sync_target:
                faults.append(boundary)

                raise OSError(
                    errno.EIO,
                    f"injected {boundary} failure",
                )

        return real_sync(directory)

    with monkeypatch.context() as patch:
        patch.setattr(
            module._SyntheticAdmissionOwner,
            "__init__",
            capture_constructor,
        )

        patch.setattr(
            module,
            "_sync_directory",
            fail_sync,
        )

        with pytest.raises(module.ReservationBlocked) as failure:
            module._SyntheticAdmissionOwner.provision(
                tmp_path.parent,
                tmp_path.name,
                10,
                "initialization-sync-regression", _replacement_attempt_manifest('initialization-sync-regression', ()),
            )

    cause = failure.value
    observed_eio = False

    while cause is not None:
        if isinstance(cause, OSError) and cause.errno == errno.EIO:
            observed_eio = True
            break

        cause = cause.__cause__

    assert observed_eio
    assert faults == [boundary]
    assert len(sync_events) == sync_target

    expected_sequence = [
        {"reservations.lock"},
        {"reservations.lock", "session.json"},
        {
            "reservations.lock",
            "session.json",
            "reservations.journal",
        },
        {
            "reservations.lock",
            "session.json",
            "reservations.journal",
            "reservations.json",
        },
    ]

    assert sync_events == expected_sequence[:sync_target]

    assert len(captured) == 1
    assert owner is captured[0]
    assert owner._tainted is True
    assert owner._active is False
    assert owner._ready is False

    retained = _replacement_ipc_evidence(tmp_path)

    assert set(retained) == expected_names

    _replacement_authority_blocked(module, owner)

    with pytest.raises(module.ReservationBlocked):
        owner.open_session("unauthorized-retry")

    assert _replacement_ipc_evidence(tmp_path) == retained

    fresh = module._SyntheticAdmissionOwner(tmp_path, 10)

    _replacement_authority_blocked(module, fresh)

    with pytest.raises(module.ReservationBlocked):
        fresh.open_session("unauthorized-replacement")

    _replacement_authority_blocked(module, fresh)

    # Direct initialization is rejected before any
    # initialization attempt or accounting mutation.
    assert fresh._tainted is False
    assert fresh._opening_attempted is False
    assert fresh._active is False
    assert fresh._ready is False

    with pytest.raises(module.ReservationBlocked):
        module._SyntheticAdmissionOwner.provision(
            tmp_path.parent,
            tmp_path.name,
            10,
            "unauthorized-reprovision", _replacement_attempt_manifest('unauthorized-reprovision', ()),
        )

    assert _replacement_ipc_evidence(tmp_path) == retained
    assert faults == [boundary]



# Exclusive provisioning boundary regressions.

def test_replacement_exclusive_provisioning_no_bypass(tmp_path):
    import mc03_synthetic_reservation as module
    import pytest

    directory = tmp_path / "existing"
    directory.mkdir(mode=0o700)

    owner = module._SyntheticAdmissionOwner(directory, 10)

    assert not hasattr(owner, "_initialize_provisioned")
    assert not hasattr(
        module._SyntheticAdmissionOwner,
        "_initialize_provisioned",
    )

    with pytest.raises(module.ReservationBlocked):
        owner.open_session("unauthorized")

    with pytest.raises(module.ReservationBlocked):
        module._SyntheticAdmissionOwner.provision(
            tmp_path, "existing", 10, "unauthorized", _replacement_attempt_manifest('unauthorized', ())
        )

    _replacement_authority_blocked(module, owner)

    assert owner._active is False
    assert owner._ready is False
    assert list(directory.iterdir()) == []

    authorized = module._SyntheticAdmissionOwner.provision(
        tmp_path, "new", 10, "synthetic-provisioning", _replacement_attempt_manifest('synthetic-provisioning', (('original', 3),))
    )

    assert authorized._snapshot() == (0, 10)
    assert authorized._reserve("original", 3) == 3
    assert authorized._snapshot() == (3, 7)

    retained = _replacement_ipc_evidence(tmp_path / "new")

    with pytest.raises(module.ReservationBlocked):
        module._SyntheticAdmissionOwner.provision(
            tmp_path, "new", 10, "replacement", _replacement_attempt_manifest('replacement', ())
        )

    assert _replacement_ipc_evidence(tmp_path / "new") == retained
    assert authorized._snapshot() == (3, 7)


def test_replacement_initialization_lock_create_i01(
    tmp_path, monkeypatch
):
    import errno
    import os

    import mc03_synthetic_reservation as module
    import pytest

    directory = tmp_path / "accounting"
    lock_path = directory / "reservations.lock"

    real_open = module.os.open
    real_constructor = module._SyntheticAdmissionOwner.__init__

    captured = []
    faults = []

    def capture_constructor(instance, directory, cumulative_allowance):
        real_constructor(instance, directory, cumulative_allowance)
        captured.append(instance)

    def fail_lock_create(file, flags, *args, **kwargs):
        if (
            isinstance(file, (str, bytes, os.PathLike))
            and os.fsdecode(file) == str(lock_path)
            and flags & os.O_CREAT
        ):
            faults.append("lock-create")
            raise OSError(errno.EIO, "synthetic I01 lock failure")

        return real_open(file, flags, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(
            module._SyntheticAdmissionOwner,
            "__init__",
            capture_constructor,
        )

        patch.setattr(module.os, "open", fail_lock_create)

        with pytest.raises(module.ReservationBlocked) as failure:
            module._SyntheticAdmissionOwner.provision(
                tmp_path, "accounting", 10, "failed-i01", _replacement_attempt_manifest('failed-i01', ())
            )

    cause = failure.value
    observed_eio = False

    while cause is not None:
        if isinstance(cause, OSError) and cause.errno == errno.EIO:
            observed_eio = True
        cause = cause.__cause__

    assert observed_eio
    assert faults == ["lock-create"]
    assert len(captured) == 1

    owner = captured[0]

    assert owner._tainted is True
    assert owner._active is False
    assert owner._ready is False

    assert directory.is_dir()
    assert list(directory.iterdir()) == []

    _replacement_authority_blocked(module, owner)

    with pytest.raises(module.ReservationBlocked):
        owner.open_session("failed-i01")

    fresh = module._SyntheticAdmissionOwner(directory, 10)

    with pytest.raises(module.ReservationBlocked):
        fresh.open_session("replacement")

    _replacement_authority_blocked(module, fresh)

    assert not hasattr(fresh, "_initialize_provisioned")

    with pytest.raises(module.ReservationBlocked):
        module._SyntheticAdmissionOwner.provision(
            tmp_path, "accounting", 10, "replacement", _replacement_attempt_manifest('replacement', ())
        )

    assert directory.is_dir()
    assert list(directory.iterdir()) == []
    assert faults == ["lock-create"]


def test_replacement_provisioning_parent_sync_failure(
    tmp_path, monkeypatch
):
    import errno

    import mc03_synthetic_reservation as module
    import pytest

    directory = tmp_path / "accounting"

    real_sync = module._sync_directory
    real_constructor = module._SyntheticAdmissionOwner.__init__

    captured = []
    faults = []

    def capture_constructor(instance, directory, cumulative_allowance):
        real_constructor(instance, directory, cumulative_allowance)
        captured.append(instance)

    def fail_parent_sync(path):
        if path == tmp_path:
            assert directory.is_dir()
            faults.append("parent-sync")
            raise OSError(errno.EIO, "synthetic parent sync failure")

        return real_sync(path)

    with monkeypatch.context() as patch:
        patch.setattr(
            module._SyntheticAdmissionOwner,
            "__init__",
            capture_constructor,
        )

        patch.setattr(
            module,
            "_sync_directory",
            fail_parent_sync,
        )

        with pytest.raises(module.ReservationBlocked) as failure:
            module._SyntheticAdmissionOwner.provision(
                tmp_path, "accounting", 10, "failed-parent-sync", _replacement_attempt_manifest('failed-parent-sync', ())
            )

    assert isinstance(failure.value.__cause__, OSError)
    assert failure.value.__cause__.errno == errno.EIO

    assert faults == ["parent-sync"]
    assert captured == []

    assert directory.is_dir()
    assert list(directory.iterdir()) == []

    fresh = module._SyntheticAdmissionOwner(directory, 10)

    with pytest.raises(module.ReservationBlocked):
        fresh.open_session("replacement")

    _replacement_authority_blocked(module, fresh)

    with pytest.raises(module.ReservationBlocked):
        module._SyntheticAdmissionOwner.provision(
            tmp_path, "accounting", 10, "replacement", _replacement_attempt_manifest('replacement', ())
        )

    assert directory.is_dir()
    assert list(directory.iterdir()) == []
    assert faults == ["parent-sync"]



# Independent-process synthetic recovery inspection regressions.

_REPLACEMENT_RECOVERY_INSPECTION_CHILD = r"""
import json
import os
import sys

from pathlib import Path

sys.path.insert(0, sys.argv[1])

import mc03_synthetic_reservation as module

directory = Path(sys.argv[2])
session_id = sys.argv[3]
limit = 10

try:
    report = module.inspect_synthetic_recovery(
        directory,
        session_id,
        limit,
    )
except module.ReservationBlocked:
    report = None

fresh = module._SyntheticAdmissionOwner(
    directory,
    limit,
)

operations = [
    ("open", lambda: fresh.open_session(session_id)),
    ("reserve", lambda: fresh._reserve("replacement", 1)),
    ("snapshot", fresh._snapshot),
    ("verify", fresh.verify_live_session),
    (
        "reprovision",
        lambda: module._SyntheticAdmissionOwner.provision(
            directory.parent,
            directory.name,
            limit,
            session_id, [],
        ),
    ),
]

blocked = []

for name, operation in operations:
    try:
        operation()
    except module.ReservationBlocked:
        blocked.append(name)
    else:
        raise AssertionError(
            f"Unauthorized replacement operation: {name}"
        )

print(json.dumps({
    "pid": os.getpid(),
    "report": report,
    "blocked": blocked,
}))
"""


@pytest.mark.parametrize(
    "scenario",
    [
        "empty",
        "healthy",
        "intent-before",
        "intent-after",
        "committed",
        "missing-ledger",
        "contradictory-ledger",
        "invalid-journal",
    ],
)
def test_replacement_recovery_inspection_s11(
    tmp_path,
    scenario,
):
    import json
    import os
    import subprocess
    import sys

    from pathlib import Path

    import mc03_synthetic_reservation as module

    directory = tmp_path / "accounting"
    session_id = f"synthetic-recovery-{scenario}"

    owner = module._SyntheticAdmissionOwner.provision(
        tmp_path,
        "accounting",
        10,
        session_id, _replacement_attempt_manifest(session_id, (('original', 3), ('interrupted', 4))),
    )

    initial = []

    if scenario != "empty":
        assert owner._reserve("original", 3) == 3

        initial = [
            {"id": "original", "reserved": 3}
        ]

    pending = {
        "schema": module.SCHEMA,
        "seq": 3,
        "session_id": session_id,
        "attempt_id": "interrupted",
        "allowance": 4,
        "prior_reserved_total": 3,
        "new_reserved_total": 7,
        "phase": "INTENT",
    }

    completed = initial + [
        {"id": "interrupted", "reserved": 4}
    ]

    if scenario == "committed":
        assert owner._reserve("interrupted", 4) == 7

    owner._quarantine()

    ledger_path = directory / "reservations.json"
    journal_path = directory / "reservations.journal"

    def canonical(value):
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")

    if scenario in {
        "intent-before",
        "intent-after",
    }:
        with module._exclusive_lock(
            directory / "reservations.lock"
        ):
            owner._journal._append_locked(pending)

            if scenario == "intent-after":
                ledger_path.write_bytes(canonical({
                    "schema": module.SCHEMA,
                    "limit": 10,
                    "reserved_total": 7,
                    "attempts": completed,
                }))

    elif scenario == "missing-ledger":
        ledger_path.unlink()

    elif scenario == "contradictory-ledger":
        ledger_path.write_bytes(canonical({
            "schema": module.SCHEMA,
            "limit": 10,
            "reserved_total": 2,
            "attempts": [
                {"id": "original", "reserved": 2}
            ],
        }))

    elif scenario == "invalid-journal":
        with journal_path.open("ab") as stream:
            stream.write(b'{"phase":')

    retained = _replacement_ipc_evidence(directory)

    module_directory = str(
        Path(module.__file__).resolve().parent
    )

    child = subprocess.run(
        [
            sys.executable,
            "-u",
            "-c",
            _REPLACEMENT_RECOVERY_INSPECTION_CHILD,
            module_directory,
            str(directory),
            session_id,
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )

    assert child.returncode == 0, child.stderr

    result = json.loads(child.stdout)

    assert set(result) == {
        "pid",
        "report",
        "blocked",
    }

    assert type(result["pid"]) is int
    assert result["pid"] > 0
    assert result["pid"] != os.getpid()

    assert result["blocked"] == [
        "open",
        "reserve",
        "snapshot",
        "verify",
        "reprovision",
    ]

    report = result["report"]

    if scenario in {
        "missing-ledger",
        "contradictory-ledger",
        "invalid-journal",
    }:
        assert report is None

    else:
        expected_committed = initial
        expected_total = 0 if scenario == "empty" else 3
        expected_pending = None
        expected_unresolved = 0
        expected_charge = expected_total
        expected_accounting = "COMMITTED_MATCH"
        expected_classification = "RECONSTRUCTED"

        if scenario == "committed":
            expected_committed = completed
            expected_total = 7
            expected_charge = 7

        elif scenario in {
            "intent-before",
            "intent-after",
        }:
            expected_pending = pending
            expected_unresolved = 4
            expected_charge = 7
            expected_classification = "UNRESOLVED_EVIDENCE"

            expected_accounting = (
                "INTENT_PRE_PUBLICATION"
                if scenario == "intent-before"
                else "INTENT_POST_PUBLICATION"
            )

        assert report == {
            "schema": module.SCHEMA,
            "session_id": session_id,
            "recorded_owner_pid": os.getpid(),
            "limit": 10,
            "classification": expected_classification,
            "accounting": expected_accounting,
            "committed": expected_committed,
            "committed_total": expected_total,
            "pending": expected_pending,
            "unresolved_allowance": expected_unresolved,
            "conservative_charge": expected_charge,
            "uncertainty": [],
            "owner_death_established": False,
            "recovery_authorized": False,
            "admission_authorized": False,
        }

    assert _replacement_ipc_evidence(
        directory
    ) == retained

    assert owner._tainted is True
    assert owner._active is False
    assert owner._ready is False

    _replacement_authority_blocked(
        module,
        owner,
    )

    assert _replacement_ipc_evidence(
        directory
    ) == retained

    print(
        f"S11 inspection: {scenario}; "
        f"independent PID={result['pid']}; "
        f"report={report}; "
        "replacement blocked; evidence unchanged"
    )



# Permanent recovery session and filesystem evidence regressions.

@pytest.mark.parametrize(
    "scenario",
    [
        "valid-session",
        "missing-session",
        "malformed-session",
        "duplicate-session-key",
        "unsupported-schema",
        "boolean-schema",
        "wrong-session",
        "wrong-limit",
        "invalid-owner-pid",
        "invalid-clearance",
        "unrecognized-state",
        "symlink-session",
        "missing-lock",
        "symlink-lock",
        "insecure-session-mode",
        "insecure-ledger-mode",
        "insecure-journal-mode",
        "hardlinked-ledger",
        "unknown-evidence",
        "insecure-directory-mode",
        "recovery-hold",
        "legacy-uncertainty",
        "temporary-publication",
        "exclusive-lock-contention",
    ],
)
def test_replacement_recovery_evidence_s11(
    tmp_path,
    scenario,
):
    import contextlib
    import json
    import os
    import stat
    import subprocess
    import sys

    from pathlib import Path

    import mc03_synthetic_reservation as module

    directory = tmp_path / "accounting"
    session_id = f"synthetic-evidence-{scenario}"

    owner = module._SyntheticAdmissionOwner.provision(
        tmp_path,
        "accounting",
        10,
        session_id, _replacement_attempt_manifest(session_id, (('original', 3),)),
    )

    assert owner._reserve("original", 3) == 3

    owner._quarantine()

    session_path = directory / "session.json"
    ledger_path = directory / "reservations.json"
    journal_path = directory / "reservations.journal"
    lock_path = directory / "reservations.lock"

    original_session = session_path.read_bytes()
    session_record = json.loads(original_session)

    def canonical(value):
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")

    def evidence(root):
        retained = {}

        for entry in root.iterdir():
            metadata = entry.lstat()

            if stat.S_ISLNK(metadata.st_mode):
                content = os.readlink(entry)

            elif stat.S_ISREG(metadata.st_mode):
                content = entry.read_bytes()

            elif stat.S_ISSOCK(metadata.st_mode):
                content = None

            else:
                raise AssertionError(
                    f"Unexpected fixture evidence: {entry}"
                )

            retained[entry.name] = (
                metadata.st_mode,
                metadata.st_uid,
                metadata.st_nlink,
                content,
            )

        root_metadata = root.lstat()

        return (
            root_metadata.st_mode,
            root_metadata.st_uid,
            retained,
        )

    changes = {
        "unsupported-schema": ("schema", 999),
        "boolean-schema": ("schema", True),
        "wrong-session": ("session_id", "different-session"),
        "wrong-limit": ("limit", 11),
        "invalid-owner-pid": ("owner_pid", 0),
        "invalid-clearance": (
            "requires_recovery_clearance",
            False,
        ),
        "unrecognized-state": ("state", "CLOSED"),
    }

    uncertainty_names = {
        "recovery-hold": "reservations.hold",
        "legacy-uncertainty": "reservations.uncertain",
        "temporary-publication": ".mc03-interrupted",
    }

    external_evidence = None

    if scenario == "missing-session":
        session_path.unlink()

    elif scenario == "malformed-session":
        session_path.write_bytes(b'{"schema":')

    elif scenario == "duplicate-session-key":
        assert original_session.startswith(b"{")

        session_path.write_bytes(
            b'{"schema":999,' + original_session[1:]
        )

    elif scenario in changes:
        key, value = changes[scenario]

        session_record[key] = value

        session_path.write_bytes(
            canonical(session_record)
        )

    elif scenario == "symlink-session":
        external_evidence = tmp_path / "external-session"

        session_path.rename(external_evidence)
        session_path.symlink_to(external_evidence)

    elif scenario == "missing-lock":
        lock_path.unlink()

    elif scenario == "symlink-lock":
        external_evidence = tmp_path / "external-lock"

        lock_path.rename(external_evidence)
        lock_path.symlink_to(external_evidence)

    elif scenario == "insecure-session-mode":
        session_path.chmod(0o644)

    elif scenario == "insecure-ledger-mode":
        ledger_path.chmod(0o644)

    elif scenario == "insecure-journal-mode":
        journal_path.chmod(0o644)

    elif scenario == "hardlinked-ledger":
        external_evidence = tmp_path / "external-ledger"

        os.link(ledger_path, external_evidence)

        assert ledger_path.stat().st_nlink == 2

    elif scenario == "unknown-evidence":
        unknown = directory / "unexpected-evidence"

        unknown.write_bytes(b"synthetic unknown evidence")
        unknown.chmod(0o600)

    elif scenario == "insecure-directory-mode":
        directory.chmod(0o755)

    elif scenario in uncertainty_names:
        marker = directory / uncertainty_names[scenario]

        marker.write_bytes(b"synthetic unresolved evidence")
        marker.chmod(0o600)

    else:
        assert scenario in {
            "valid-session",
            "exclusive-lock-contention",
        }

    retained = evidence(directory)

    external_retained = None

    if external_evidence is not None:
        external_retained = (
            external_evidence.stat().st_mode,
            external_evidence.stat().st_nlink,
            external_evidence.read_bytes(),
        )

    module_directory = str(
        Path(module.__file__).resolve().parent
    )

    def inspect_independently():
        child = subprocess.run(
            [
                sys.executable,
                "-u",
                "-c",
                _REPLACEMENT_RECOVERY_INSPECTION_CHILD,
                module_directory,
                str(directory),
                session_id,
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )

        assert child.returncode == 0, child.stderr

        result = json.loads(child.stdout)

        assert set(result) == {
            "pid",
            "report",
            "blocked",
        }

        assert type(result["pid"]) is int
        assert result["pid"] > 0
        assert result["pid"] != os.getpid()

        assert result["blocked"] == [
            "open",
            "reserve",
            "snapshot",
            "verify",
            "reprovision",
        ]

        return result

    def expected_report(uncertainty):
        return {
            "schema": module.SCHEMA,
            "session_id": session_id,
            "recorded_owner_pid": os.getpid(),
            "limit": 10,
            "classification": (
                "UNRESOLVED_EVIDENCE"
                if uncertainty
                else "RECONSTRUCTED"
            ),
            "accounting": "COMMITTED_MATCH",
            "committed": [
                {"id": "original", "reserved": 3}
            ],
            "committed_total": 3,
            "pending": None,
            "unresolved_allowance": 0,
            "conservative_charge": 3,
            "uncertainty": uncertainty,
            "owner_death_established": False,
            "recovery_authorized": False,
            "admission_authorized": False,
        }

    coordination = (
        module._exclusive_lock(lock_path)
        if scenario == "exclusive-lock-contention"
        else contextlib.nullcontext()
    )

    with coordination:
        result = inspect_independently()

        if scenario == "valid-session":
            assert result["report"] == expected_report([])

        elif scenario in uncertainty_names:
            assert result["report"] == expected_report([
                uncertainty_names[scenario]
            ])

        else:
            assert result["report"] is None

        assert evidence(directory) == retained

    if scenario == "exclusive-lock-contention":
        # The same retained evidence becomes inspectable
        # after the cooperating writer releases its lock.
        # This still grants no recovery or admission authority.
        after_release = inspect_independently()

        assert after_release["report"] == expected_report([])

        assert evidence(directory) == retained

    if external_evidence is not None:
        assert (
            external_evidence.stat().st_mode,
            external_evidence.stat().st_nlink,
            external_evidence.read_bytes(),
        ) == external_retained

    assert owner._tainted is True
    assert owner._active is False
    assert owner._ready is False

    _replacement_authority_blocked(module, owner)

    assert evidence(directory) == retained

    print(
        f"S11 evidence: {scenario}; "
        f"independent PID={result['pid']}; "
        f"report={result['report']}; "
        "replacement blocked; evidence unchanged"
    )



@pytest.mark.parametrize(
    "damage",
    [
        "symlink-journal",
        "hardlinked-journal",
        "fifo-journal",
        "directory-journal",
        "duplicate-journal-key",
        "unterminated-journal",
    ],
)
def test_replacement_recovery_journal_descriptor_s11(
    tmp_path,
    damage,
):
    import importlib
    import json
    import os
    import stat
    import subprocess
    import sys

    from pathlib import Path

    module = importlib.import_module(
        "mc03_synthetic_reservation"
    )

    session = "journal-descriptor-regression"

    directory = tmp_path / "accounting"

    owner = module._SyntheticAdmissionOwner.provision(
        tmp_path,
        directory.name,
        10,
        session, _replacement_attempt_manifest(session, (('original', 3),)),
    )

    assert owner._reserve("original", 3) == 3
    assert owner._snapshot() == (3, 7)

    owner._quarantine()

    journal = directory / "reservations.journal"
    original_journal = journal.read_bytes()

    assert original_journal.endswith(b"\n")
    assert original_journal

    external = tmp_path / "external-journal"

    external.write_bytes(original_journal)
    external.chmod(0o600)

    if damage == "symlink-journal":
        journal.unlink()
        journal.symlink_to(external)

    elif damage == "hardlinked-journal":
        journal.unlink()
        os.link(external, journal)
        assert journal.stat().st_nlink == 2

    elif damage == "fifo-journal":
        journal.unlink()
        os.mkfifo(journal, 0o600)

    elif damage == "directory-journal":
        journal.unlink()
        journal.mkdir(mode=0o700)

    elif damage == "duplicate-journal-key":
        first, remainder = original_journal.split(
            b"\n",
            1,
        )

        assert first.startswith(b"{")

        record = json.loads(first)

        duplicate = (
            b'{"schema":'
            + str(record["schema"]).encode("ascii")
            + b","
            + first[1:]
        )

        journal.write_bytes(
            duplicate + b"\n" + remainder
        )

    elif damage == "unterminated-journal":
        journal.write_bytes(original_journal[:-1])

    else:
        raise AssertionError(damage)

    def evidence():
        result = {}

        for entry in (
            tmp_path,
            *sorted(tmp_path.rglob("*")),
        ):
            metadata = entry.lstat()

            if stat.S_ISLNK(metadata.st_mode):
                payload = os.readlink(entry)

            elif stat.S_ISREG(metadata.st_mode):
                payload = entry.read_bytes()

            else:
                # Never open FIFOs, directories or sockets.
                payload = None

            result[str(entry.relative_to(tmp_path))] = (
                metadata.st_mode,
                metadata.st_uid,
                metadata.st_nlink,
                metadata.st_dev,
                metadata.st_ino,
                payload,
            )

        return result

    retained = evidence()

    child = subprocess.run(
        [
            sys.executable,
            "-c",
            _REPLACEMENT_RECOVERY_INSPECTION_CHILD,
            str(Path(module.__file__).resolve().parent),
            str(directory),
            session,
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )

    result = json.loads(child.stdout)

    assert result["pid"] != os.getpid()
    assert result["report"] is None

    # The established independent inspection child
    # attempts all five replacement operations.
    assert len(result["blocked"]) == 5
    assert len(set(result["blocked"])) == 5

    assert evidence() == retained
    assert external.read_bytes() == original_journal

    with pytest.raises(module.ReservationBlocked):
        owner._reserve("replacement", 1)

    with pytest.raises(module.ReservationBlocked):
        owner._snapshot()

    assert evidence() == retained

    print(
        f"S11 journal descriptor: {damage}; "
        f"inspector PID={result['pid']}; "
        "inspection blocked; "
        "replacement operations blocked; "
        "evidence unchanged"
    )


def _replacement_attempt_manifest(session_id, attempts):
    """Explicit synthetic fixture authorization records."""
    return [
        {
            "session_id": session_id,
            "attempt_id": identity,
            "allowance": allowance,
            "original_attempt_id": None,
        }
        for identity, allowance in attempts
    ]



# S12 permanent direct-admission acceptance coverage.
# All allowances below are fabricated synthetic test values.


def _replacement_s12_record(session, identity, amount, prior=None):
    return {
        "session_id": session,
        "attempt_id": identity,
        "allowance": amount,
        "original_attempt_id": prior,
    }


def _replacement_s12_owner(tmp_path, session, manifest):
    import mc03_synthetic_reservation as module

    owner = module._SyntheticAdmissionOwner.provision(
        tmp_path,
        "s12-fixture",
        10,
        session,
        manifest,
    )
    return module, owner, tmp_path / "s12-fixture"


def _replacement_s12_rejected(
    module, owner, directory, identity, amount, reason=None
):
    before = _replacement_ipc_evidence(directory)
    snapshot = owner._snapshot()

    with pytest.raises(module._SyntheticRequestRejected) as caught:
        owner._reserve(identity, amount)

    if reason is not None:
        assert reason in str(caught.value)

    assert _replacement_ipc_evidence(directory) == before
    assert owner._snapshot() == snapshot
    assert _replacement_ipc_evidence(directory) == before


def test_replacement_s12_direct_retry_authorization(tmp_path):
    session = "s12-direct-retry"
    manifest = [
        _replacement_s12_record(session, "original", 3),
        _replacement_s12_record(
            session, "approved-retry", 4, "original"
        ),
        _replacement_s12_record(session, "remaining", 3),
    ]

    module, owner, directory = _replacement_s12_owner(
        tmp_path, session, manifest
    )

    assert owner._snapshot() == (0, 10)

    # A separately authorized retry cannot precede its original.
    _replacement_s12_rejected(
        module, owner, directory, "approved-retry", 4
    )

    # Unknown identities cannot obtain accounting authority.
    _replacement_s12_rejected(
        module, owner, directory, "unauthorized-attempt", 1,
        "attempt not independently authorized",
    )

    assert owner._reserve("original", 3) == 3
    assert owner._snapshot() == (3, 7)

    _replacement_assert_accounting(
        module, owner,
        [{"id": "original", "reserved": 3}],
        expected_session=session,
    )

    # Committing the original does not authorize another identity.
    _replacement_s12_rejected(
        module, owner, directory, "unauthorized-retry", 3,
        "attempt not independently authorized",
    )

    # Authorization binds the exact allowance.
    for amount in (3, 5):
        _replacement_s12_rejected(
            module, owner, directory, "approved-retry", amount,
            "authorization allowance mismatch",
        )

    # An authorized retry retains the original charge and adds its own.
    assert owner._reserve("approved-retry", 4) == 7
    assert owner._snapshot() == (7, 3)

    expected_attempts = [
        {"id": "original", "reserved": 3},
        {"id": "approved-retry", "reserved": 4},
    ]

    _replacement_assert_accounting(
        module, owner, expected_attempts,
        expected_session=session,
    )

    _replacement_s12_rejected(
        module, owner, directory, "approved-retry", 4,
        "duplicate attempt identity",
    )

    assert owner._reserve("remaining", 3) == 10
    assert owner._snapshot() == (10, 0)

    _replacement_assert_accounting(
        module, owner,
        expected_attempts + [
            {"id": "remaining", "reserved": 3}
        ],
        expected_session=session,
    )


def test_replacement_s12_retry_cumulative_budget(tmp_path):
    session = "s12-retry-budget"
    manifest = [
        _replacement_s12_record(session, "original", 6),
        _replacement_s12_record(
            session, "over-budget-retry", 5, "original"
        ),
        _replacement_s12_record(
            session, "exact-budget-retry", 4, "original"
        ),
        _replacement_s12_record(
            session, "exhausted-retry", 1, "original"
        ),
    ]

    module, owner, directory = _replacement_s12_owner(
        tmp_path, session, manifest
    )

    assert owner._reserve("original", 6) == 6
    assert owner._snapshot() == (6, 4)

    # Valid retry authorization cannot override cumulative accounting.
    _replacement_s12_rejected(
        module, owner, directory, "over-budget-retry", 5,
        "cumulative allowance exhausted",
    )

    assert owner._reserve("exact-budget-retry", 4) == 10
    assert owner._snapshot() == (10, 0)

    _replacement_s12_rejected(
        module, owner, directory, "exhausted-retry", 1,
        "cumulative allowance exhausted",
    )

    _replacement_assert_accounting(
        module, owner,
        [
            {"id": "original", "reserved": 6},
            {"id": "exact-budget-retry", "reserved": 4},
        ],
        expected_session=session,
    )


def test_replacement_s12_manifest_isolation(tmp_path):
    session = "s12-manifest-isolation"
    manifest = [
        _replacement_s12_record(session, "original", 3),
        _replacement_s12_record(
            session, "approved-retry", 4, "original"
        ),
    ]

    module, owner, directory = _replacement_s12_owner(
        tmp_path, session, manifest
    )

    before = _replacement_ipc_evidence(directory)

    # Mutating caller-owned dictionaries and the source list must
    # not change the authority captured at provisioning time.
    manifest[0]["allowance"] = 1
    manifest[1]["original_attempt_id"] = None
    manifest[1]["allowance"] = 2
    manifest.append(
        _replacement_s12_record(session, "injected", 1)
    )

    assert _replacement_ipc_evidence(directory) == before

    _replacement_s12_rejected(
        module, owner, directory, "approved-retry", 4
    )

    _replacement_s12_rejected(
        module, owner, directory, "original", 1,
        "authorization allowance mismatch",
    )

    _replacement_s12_rejected(
        module, owner, directory, "injected", 1,
        "attempt not independently authorized",
    )

    manifest.clear()

    assert owner._reserve("original", 3) == 3

    _replacement_s12_rejected(
        module, owner, directory, "approved-retry", 2,
        "authorization allowance mismatch",
    )

    assert owner._reserve("approved-retry", 4) == 7
    assert owner._snapshot() == (7, 3)

    _replacement_assert_accounting(
        module, owner,
        [
            {"id": "original", "reserved": 3},
            {"id": "approved-retry", "reserved": 4},
        ],
        expected_session=session,
    )



def test_replacement_s12_ipc_retry_authorization():
    """Independent IPC participants share one authorization authority."""
    session = "s12-ipc-retry"
    manifest = [
        _replacement_s12_record(session, "original", 3),
        _replacement_s12_record(
            session, "approved-retry", 4, "original"
        ),
        _replacement_s12_record(
            session, "over-budget-retry", 4, "original"
        ),
        _replacement_s12_record(session, "remaining", 3),
        _replacement_s12_record(
            session, "exhausted-retry", 1, "original"
        ),
    ]

    import tempfile

    with tempfile.TemporaryDirectory(
        prefix="mc03-ipc-",
        dir="/tmp",
    ) as temporary:
        module, owner, directory = _replacement_s12_owner(
            Path(temporary), session, manifest
        )

        endpoint = None
        processes = []

        try:
            endpoint = module._SyntheticAdmissionEndpoint(owner)
            endpoint._start()

            first = _replacement_ipc_start(endpoint, processes)
            second = _replacement_ipc_start(endpoint, processes)

            assert first.pid != second.pid

            def request(process, operation, *args):
                return _replacement_ipc_request(
                    endpoint, process, operation, *args
                )

            def assert_shared_snapshot(total):
                expected_snapshot = [total, 10 - total]

                for participant in (first, second):
                    assert request(
                        participant, "snapshot"
                    )["result"] == expected_snapshot

                assert owner._snapshot() == tuple(expected_snapshot)

            def reject(process, identity, amount, total):
                assert_shared_snapshot(total)
                before = _replacement_ipc_evidence(directory)

                response = request(
                    process, "reserve", identity, amount
                )

                assert response["status"] == "BLOCKED"
                assert _replacement_ipc_evidence(directory) == before

                assert_shared_snapshot(total)
                assert _replacement_ipc_evidence(directory) == before

                assert owner._active is True
                assert owner._ready is True
                assert owner._tainted is False
                assert not owner.hold.exists()

            def grant(process, identity, amount, total):
                response = request(
                    process, "reserve", identity, amount
                )

                assert response["result"] == total
                assert_shared_snapshot(total)

            assert_shared_snapshot(0)

            # Authorization alone cannot bypass retry lineage.
            reject(second, "approved-retry", 4, 0)

            # A valid IPC connection does not authorize an attempt.
            reject(first, "unauthorized-attempt", 1, 0)

            grant(first, "original", 3, 3)

            expected_attempts = [
                {"id": "original", "reserved": 3},
            ]

            _replacement_assert_accounting(
                module,
                owner,
                expected_attempts,
                expected_session=session,
            )

            # The original reservation does not authorize a new retry.
            reject(second, "unauthorized-retry", 3, 3)

            # Exact allowance enforcement applies across IPC.
            reject(second, "approved-retry", 3, 3)
            reject(second, "approved-retry", 5, 3)

            # A separately authorized retry adds a new durable charge.
            grant(second, "approved-retry", 4, 7)

            expected_attempts.append(
                {"id": "approved-retry", "reserved": 4}
            )

            _replacement_assert_accounting(
                module,
                owner,
                expected_attempts,
                expected_session=session,
            )

            # Switching participants cannot replay a committed identity.
            reject(first, "approved-retry", 4, 7)
            reject(second, "original", 3, 7)

            # Independent authorization cannot override remaining budget.
            reject(first, "over-budget-retry", 4, 7)

            grant(first, "remaining", 3, 10)

            expected_attempts.append(
                {"id": "remaining", "reserved": 3}
            )

            reject(second, "exhausted-retry", 1, 10)

            _replacement_assert_accounting(
                module,
                owner,
                expected_attempts,
                expected_session=session,
            )

        finally:
            try:
                if endpoint is not None:
                    endpoint._close()
            finally:
                for process in processes:
                    try:
                        if process.poll() is None:
                            process.kill()

                        process.wait(timeout=5)
                    finally:
                        for stream in (
                            process.stdin,
                            process.stdout,
                            process.stderr,
                        ):
                            if stream is not None:
                                stream.close()



@pytest.mark.parametrize(
    "case, reason",
    [
        ("manifest-none", "invalid authorization manifest"),
        ("manifest-dict", "invalid authorization manifest"),
        ("manifest-string", "invalid authorization manifest"),
        ("record-none", "invalid authorization record"),
        ("record-missing-field", "invalid authorization record"),
        ("record-extra-field", "invalid authorization record"),
        ("session-mismatch", "authorization session mismatch"),
        ("session-type", "authorization session mismatch"),
        ("identity-empty", "invalid authorization identity"),
        ("identity-type", "invalid authorization identity"),
        ("identity-length", "invalid authorization identity"),
        ("identity-duplicate", "invalid authorization identity"),
        ("allowance-none", "authorized allowance"),
        ("allowance-negative", "authorized allowance"),
        ("allowance-zero", "authorized allowance"),
        ("allowance-float", "authorized allowance"),
        ("allowance-bool", "authorized allowance"),
        ("allowance-string", "authorized allowance"),
        ("allowance-overflow", "authorized allowance"),
        ("lineage-empty", "invalid authorization lineage"),
        ("lineage-type", "invalid authorization lineage"),
        ("lineage-length", "invalid authorization lineage"),
        ("lineage-self", "invalid authorization lineage"),
        ("late-invalid-record", "invalid authorization record"),
        ("late-session-mismatch", "authorization session mismatch"),
        ("late-duplicate", "invalid authorization identity"),
    ],
)
def test_replacement_s12_invalid_manifest_provisioning(
    tmp_path, monkeypatch, case, reason
):
    """Malformed authorization must fail before fixture creation."""
    import mc03_synthetic_reservation as module

    session = "s12-invalid-manifest"
    record = _replacement_s12_record(session, "original", 3)
    manifest = [record]

    if case == "manifest-none":
        manifest = None
    elif case == "manifest-dict":
        manifest = record
    elif case == "manifest-string":
        manifest = "original"
    elif case == "record-none":
        manifest = [None]
    elif case == "record-missing-field":
        del record["original_attempt_id"]
    elif case == "record-extra-field":
        record["unexpected"] = True
    elif case == "session-mismatch":
        record["session_id"] = "different-session"
    elif case == "session-type":
        record["session_id"] = 123
    elif case == "identity-empty":
        record["attempt_id"] = ""
    elif case == "identity-type":
        record["attempt_id"] = 123
    elif case == "identity-length":
        record["attempt_id"] = "x" * 129
    elif case == "identity-duplicate":
        manifest.append(record.copy())
    elif case.startswith("allowance-"):
        record["allowance"] = {
            "allowance-none": None,
            "allowance-negative": -1,
            "allowance-zero": 0,
            "allowance-float": 1.5,
            "allowance-bool": True,
            "allowance-string": "3",
            "allowance-overflow": module.MAX_INTEGER + 1,
        }[case]
    elif case == "lineage-empty":
        record["original_attempt_id"] = ""
    elif case == "lineage-type":
        record["original_attempt_id"] = 123
    elif case == "lineage-length":
        record["original_attempt_id"] = "x" * 129
    elif case == "lineage-self":
        record["original_attempt_id"] = "original"
    elif case == "late-invalid-record":
        manifest.append({})
    elif case == "late-session-mismatch":
        manifest.append(
            _replacement_s12_record(
                "different-session", "retry", 4, "original"
            )
        )
    elif case == "late-duplicate":
        manifest.append(
            _replacement_s12_record(session, "original", 4)
        )
    else:
        pytest.fail(f"unhandled manifest case: {case}")

    # Establish a valid, private provisioning parent.
    tmp_path.chmod(0o700)

    sentinel = tmp_path / "retained-evidence"
    sentinel.write_bytes(b"synthetic pre-existing evidence")

    before = _replacement_ipc_evidence(tmp_path)
    directory = tmp_path / "invalid-fixture"

    assert not directory.exists()

    constructed = []
    real_constructor = module._SyntheticAdmissionOwner.__init__

    def capture_constructor(instance, directory, cumulative_allowance):
        constructed.append(instance)
        real_constructor(instance, directory, cumulative_allowance)

    with monkeypatch.context() as patch:
        patch.setattr(
            module._SyntheticAdmissionOwner,
            "__init__",
            capture_constructor,
        )

        with pytest.raises(module.ReservationBlocked) as caught:
            module._SyntheticAdmissionOwner.provision(
                tmp_path,
                "invalid-fixture",
                10,
                session,
                manifest,
            )

    assert reason in str(caught.value)
    assert constructed == []
    assert not directory.exists()
    assert _replacement_ipc_evidence(tmp_path) == before



def test_replacement_s12_missing_original_lineage(tmp_path):
    """Unrelated reservations cannot satisfy retry lineage."""
    session = "s12-missing-original"

    manifest = [
        _replacement_s12_record(session, "unrelated", 3),
        _replacement_s12_record(
            session, "orphan-retry", 4, "missing-original"
        ),
        _replacement_s12_record(
            session, "valid-retry", 4, "unrelated"
        ),
        _replacement_s12_record(session, "remaining", 3),
    ]

    module, owner, directory = _replacement_s12_owner(
        tmp_path, session, manifest
    )

    _replacement_s12_rejected(
        module, owner, directory, "orphan-retry", 4,
        "original attempt not established",
    )

    assert owner._reserve("unrelated", 3) == 3

    _replacement_s12_rejected(
        module, owner, directory, "orphan-retry", 4,
        "original attempt not established",
    )

    _replacement_s12_rejected(
        module, owner, directory, "missing-original", 1,
        "attempt not independently authorized",
    )

    _replacement_assert_accounting(
        module,
        owner,
        [{"id": "unrelated", "reserved": 3}],
        expected_session=session,
    )

    assert owner._reserve("valid-retry", 4) == 7
    assert owner._reserve("remaining", 3) == 10

    _replacement_assert_accounting(
        module,
        owner,
        [
            {"id": "unrelated", "reserved": 3},
            {"id": "valid-retry", "reserved": 4},
            {"id": "remaining", "reserved": 3},
        ],
        expected_session=session,
    )


def test_replacement_s12_admission_session_mismatch(
    tmp_path, monkeypatch
):
    """Defensive admission validation rejects foreign-session records."""
    session = "s12-session-binding"

    manifest = [
        _replacement_s12_record(session, "original", 3),
        _replacement_s12_record(
            session, "approved-retry", 4, "original"
        ),
    ]

    module, owner, directory = _replacement_s12_owner(
        tmp_path, session, manifest
    )

    assert owner._reserve("original", 3) == 3

    expected_attempts = [
        {"id": "original", "reserved": 3},
    ]

    _replacement_assert_accounting(
        module,
        owner,
        expected_attempts,
        expected_session=session,
    )

    original_manifest = owner._attempt_authorizations

    assert type(original_manifest) is tuple

    foreign_manifest = tuple(
        ("foreign-session", identity, amount, prior)
        if identity == "approved-retry"
        else (approved_session, identity, amount, prior)
        for approved_session, identity, amount, prior
        in original_manifest
    )

    assert foreign_manifest != original_manifest

    assert sum(
        before != after
        for before, after in zip(
            original_manifest, foreign_manifest
        )
    ) == 1

    # Inject inconsistent authorization state only in this
    # synthetic test. No production mutation interface is implied.
    with monkeypatch.context() as patch:
        patch.setattr(
            owner,
            "_attempt_authorizations",
            foreign_manifest,
        )

        _replacement_s12_rejected(
            module, owner, directory, "approved-retry", 4,
            "authorization session mismatch",
        )

        _replacement_assert_accounting(
            module,
            owner,
            expected_attempts,
            expected_session=session,
        )

    assert owner._attempt_authorizations == original_manifest

    assert owner._reserve("approved-retry", 4) == 7

    _replacement_assert_accounting(
        module,
        owner,
        expected_attempts + [
            {"id": "approved-retry", "reserved": 4},
        ],
        expected_session=session,
    )



@pytest.mark.parametrize(
    "boundary, expected_total, expected_records",
    [
        ("intent-before", 3, 2),
        ("intent-after", 3, 3),
        ("ledger-sync", 7, 3),
        ("commit-before", 7, 3),
        ("commit-after", 7, 4),
    ],
)
def test_replacement_s12_retry_durability(
    tmp_path, monkeypatch, boundary,
    expected_total, expected_records,
):
    """Authorized retry failures retain accounting and block admission."""
    import errno
    import json

    session = f"s12-retry-fault-{boundary}"

    manifest = [
        _replacement_s12_record(session, "original", 3),
        _replacement_s12_record(
            session, "approved-retry", 4, "original"
        ),
        _replacement_s12_record(
            session, "another-retry", 1, "original"
        ),
        _replacement_s12_record(session, "independent", 1),
    ]

    module, owner, directory = _replacement_s12_owner(
        tmp_path, session, manifest
    )

    assert owner._reserve("original", 3) == 3

    original_attempts = [
        {"id": "original", "reserved": 3},
    ]

    _replacement_assert_accounting(
        module,
        owner,
        original_attempts,
        expected_session=session,
    )

    original_session = owner.session.read_bytes()
    original_ledger = owner.ledger.read_bytes()
    original_journal = owner._journal.path.read_bytes()

    faults = []
    ledger_replaced = False

    real_append = module._SyntheticTransactionJournal._append_locked
    real_replace = module.os.replace
    real_sync = module._sync_directory

    def injected_failure():
        faults.append(boundary)
        raise OSError(
            errno.EIO,
            f"synthetic retry failure: {boundary}",
        )

    def fault_append(journal, record):
        if journal is not owner._journal:
            return real_append(journal, record)

        if record["attempt_id"] != "approved-retry":
            return real_append(journal, record)

        phase = record["phase"]

        if boundary == "intent-before" and phase == "INTENT":
            injected_failure()

        if boundary == "commit-before" and phase == "COMMITTED":
            injected_failure()

        result = real_append(journal, record)

        if boundary == "intent-after" and phase == "INTENT":
            injected_failure()

        if boundary == "commit-after" and phase == "COMMITTED":
            injected_failure()

        return result

    def track_replace(source, destination, *args, **kwargs):
        nonlocal ledger_replaced

        result = real_replace(
            source, destination, *args, **kwargs
        )

        if module.Path(destination) == owner.ledger:
            ledger_replaced = True

        return result

    def fault_sync(candidate):
        if (
            boundary == "ledger-sync"
            and ledger_replaced
            and module.Path(candidate) == directory
            and not faults
        ):
            injected_failure()

        return real_sync(candidate)

    with monkeypatch.context() as patch:
        patch.setattr(
            module._SyntheticTransactionJournal,
            "_append_locked",
            fault_append,
        )

        patch.setattr(
            module.os,
            "replace",
            track_replace,
        )

        patch.setattr(
            module,
            "_sync_directory",
            fault_sync,
        )

        with pytest.raises(module.ReservationBlocked) as caught:
            owner._reserve("approved-retry", 4)

        assert isinstance(caught.value.__cause__, OSError)
        assert caught.value.__cause__.errno == errno.EIO

    assert faults == [boundary]
    assert ledger_replaced == (expected_total == 7)

    assert owner._tainted is True
    assert owner._active is False
    assert owner._ready is False
    assert owner.session.read_bytes() == original_session

    assert owner.hold.is_file()

    expected_attempts = original_attempts.copy()

    if expected_total == 7:
        expected_attempts.append(
            {"id": "approved-retry", "reserved": 4}
        )

    ledger_bytes = owner.ledger.read_bytes()

    assert json.loads(ledger_bytes) == {
        "schema": module.SCHEMA,
        "limit": 10,
        "reserved_total": expected_total,
        "attempts": expected_attempts,
    }

    if expected_total == 3:
        assert ledger_bytes == original_ledger

    journal_bytes = owner._journal.path.read_bytes()

    assert journal_bytes.startswith(original_journal)

    records = [
        json.loads(line)
        for line in journal_bytes.splitlines()
    ]

    expected_journal = [
        json.loads(line)
        for line in original_journal.splitlines()
    ]

    assert len(expected_journal) == 2

    retry_intent = {
        "schema": module.SCHEMA,
        "seq": 3,
        "session_id": session,
        "attempt_id": "approved-retry",
        "allowance": 4,
        "prior_reserved_total": 3,
        "new_reserved_total": 7,
        "phase": "INTENT",
    }

    if expected_records >= 3:
        expected_journal.append(retry_intent)

    if expected_records == 4:
        retry_commit = retry_intent.copy()
        retry_commit["seq"] = 4
        retry_commit["phase"] = "COMMITTED"
        expected_journal.append(retry_commit)

    assert len(records) == expected_records
    assert records == expected_journal

    if expected_records == 2:
        assert journal_bytes == original_journal

    retained = _replacement_ipc_evidence(directory)

    _replacement_authority_blocked(module, owner)

    for identity, amount in (
        ("approved-retry", 4),
        ("another-retry", 1),
        ("independent", 1),
    ):
        with pytest.raises(module.ReservationBlocked):
            owner._reserve(identity, amount)

        assert _replacement_ipc_evidence(directory) == retained

    with pytest.raises(module.ReservationBlocked):
        owner.open_session(session)

    assert _replacement_ipc_evidence(directory) == retained
    assert faults == [boundary]


    # A replacement owner cannot inherit admission authority
    # from the failed session, even with valid retry records.
    fresh = module._SyntheticAdmissionOwner(directory, 10)

    assert fresh._active is False
    assert fresh._ready is False

    for attempted_session in (
        session,
        "replacement-session",
    ):
        with pytest.raises(module.ReservationBlocked):
            fresh.open_session(attempted_session)

        assert _replacement_ipc_evidence(directory) == retained

    _replacement_authority_blocked(module, fresh)

    for identity, amount in (
        ("original", 3),
        ("approved-retry", 4),
        ("another-retry", 1),
        ("independent", 1),
    ):
        with pytest.raises(module.ReservationBlocked):
            fresh._reserve(identity, amount)

        assert _replacement_ipc_evidence(directory) == retained

    replacement_session = "replacement-session"

    replacement_manifest = [
        _replacement_s12_record(
            replacement_session, "original", 3
        ),
        _replacement_s12_record(
            replacement_session,
            "approved-retry",
            4,
            "original",
        ),
        _replacement_s12_record(
            replacement_session, "independent", 1
        ),
    ]

    for attempted_session, attempted_manifest in (
        (session, manifest),
        (replacement_session, replacement_manifest),
    ):
        with pytest.raises(
            module.ReservationBlocked,
            match="exclusive provisioning failed",
        ):
            module._SyntheticAdmissionOwner.provision(
                directory.parent,
                directory.name,
                10,
                attempted_session,
                attempted_manifest,
            )

        assert _replacement_ipc_evidence(directory) == retained

    assert fresh._active is False
    assert fresh._ready is False

    assert owner._tainted is True
    assert owner._active is False
    assert owner._ready is False

    assert owner.session.read_bytes() == original_session
    assert owner.ledger.read_bytes() == ledger_bytes
    assert owner._journal.path.read_bytes() == journal_bytes

    assert _replacement_ipc_evidence(directory) == retained
    assert faults == [boundary]



# Synthetic lifecycle harness.
# No production launcher, arbitrary command, or source-data access.

_REPLACEMENT_SYNTHETIC_WORKER = """
import json
import os
import sys
import time

mode = sys.argv[1]

assert mode in ("complete", "crash", "timeout")

print(
    json.dumps({"started": True, "pid": os.getpid()}),
    flush=True,
)

if mode == "crash":
    os._exit(23)

if mode == "timeout":
    time.sleep(60)
    raise AssertionError("synthetic timeout was not enforced")

print(
    json.dumps({
        "status": "COMPLETE",
        "reported_requested_bytes": 0,
    }),
    flush=True,
)
"""


def _replacement_synthetic_launch(
    client, identity, allowance, mode,
):
    """Reserve through IPC before invoking a fixed test worker."""
    import subprocess
    import sys

    if mode not in ("complete", "crash", "timeout"):
        raise ValueError("unsupported synthetic worker mode")

    total = client.reserve(identity, allowance)

    process = subprocess.Popen(
        [
            sys.executable,
            "-I",
            "-B",
            "-u",
            "-c",
            _REPLACEMENT_SYNTHETIC_WORKER,
            mode,
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        close_fds=True,
    )

    return total, process


def _replacement_synthetic_collect(process, *, timeout=5):
    """Collect a fixed synthetic worker and reap on timeout."""
    import subprocess

    timed_out = False

    try:
        stdout, stderr = process.communicate(
            timeout=timeout
        )
    except subprocess.TimeoutExpired:
        timed_out = True
        process.kill()
        stdout, stderr = process.communicate(
            timeout=5
        )
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)

    return {
        "timed_out": timed_out,
        "returncode": process.returncode,
        "stdout": stdout,
        "stderr": stderr,
    }



def _replacement_lifecycle_request(
    module, endpoint, identity, allowance, mode,
):
    """Service one real IPC launch request on the owner thread."""
    import os
    import threading
    from concurrent.futures import ThreadPoolExecutor

    assert endpoint._owner._owner_pid == os.getpid()
    assert endpoint._owner._owner_thread == threading.get_ident()

    client = module.SyntheticReservationClient(
        endpoint.path,
        endpoint._session_id,
        endpoint._token,
    )

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(
            _replacement_synthetic_launch,
            client,
            identity,
            allowance,
            mode,
        )

        try:
            assert endpoint._serve_one() is True
            return future.result(timeout=12)

        except BaseException:
            # If launch succeeded but orchestration failed,
            # terminate and reap the isolated synthetic worker.
            if not future.cancel():
                try:
                    _, process = future.result(timeout=12)
                except Exception:
                    pass
                else:
                    if process.poll() is None:
                        process.kill()
                    process.communicate(timeout=5)
            raise



def test_replacement_lifecycle_s01_durable_before_launch(
    monkeypatch,
):
    import json
    import os
    import subprocess
    import sys
    import tempfile
    from pathlib import Path

    session = "lifecycle-s01"
    identity = "first-worker"
    allowance = 4

    with tempfile.TemporaryDirectory(
        prefix="mc03-life-", dir="/tmp"
    ) as temporary:

        manifest = [
            _replacement_s12_record(
                session, identity, allowance
            ),
        ]

        module, owner, directory = _replacement_s12_owner(
            Path(temporary), session, manifest
        )

        endpoint = module._SyntheticAdmissionEndpoint(owner)
        process = None
        launches = []

        expected_attempts = [
            {"id": identity, "reserved": allowance},
        ]

        expected_ledger = {
            "schema": module.SCHEMA,
            "limit": 10,
            "reserved_total": allowance,
            "attempts": expected_attempts,
        }

        intent = {
            "schema": module.SCHEMA,
            "seq": 1,
            "session_id": session,
            "attempt_id": identity,
            "allowance": allowance,
            "prior_reserved_total": 0,
            "new_reserved_total": allowance,
            "phase": "INTENT",
        }

        committed = dict(
            intent, seq=2, phase="COMMITTED"
        )

        real_popen = subprocess.Popen

        def checked_popen(command, *args, **kwargs):
            assert command == [
                sys.executable,
                "-I",
                "-B",
                "-u",
                "-c",
                _REPLACEMENT_SYNTHETIC_WORKER,
                "complete",
            ]

            # Read persisted evidence at the invocation
            # boundary without invoking owner-only methods
            # from the participant thread.
            ledger = json.loads(owner.ledger.read_bytes())

            records = [
                json.loads(line)
                for line in
                owner._journal.path.read_bytes().splitlines()
            ]

            assert ledger == expected_ledger
            assert records == [intent, committed]
            assert not owner.hold.exists()

            launches.append({
                "ledger": ledger,
                "records": records,
            })

            return real_popen(command, *args, **kwargs)

        try:
            endpoint._start()

            assert owner._snapshot() == (0, 10)
            assert launches == []

            with monkeypatch.context() as patch:
                patch.setattr(
                    subprocess, "Popen", checked_popen
                )

                total, process = _replacement_lifecycle_request(
                    module,
                    endpoint,
                    identity,
                    allowance,
                    "complete",
                )

            assert total == allowance
            assert len(launches) == 1
            assert process.pid != os.getpid()

            result = _replacement_synthetic_collect(process)

            assert result["timed_out"] is False
            assert result["returncode"] == 0
            assert result["stderr"] == ""

            messages = [
                json.loads(line)
                for line in result["stdout"].splitlines()
            ]

            assert messages == [
                {"started": True, "pid": process.pid},
                {
                    "status": "COMPLETE",
                    "reported_requested_bytes": 0,
                },
            ]

            _replacement_assert_accounting(
                module,
                owner,
                expected_attempts,
                expected_session=session,
            )

            assert owner._snapshot() == (4, 6)
            assert len(launches) == 1

        finally:
            try:
                if process is not None:
                    if process.poll() is None:
                        process.kill()
                    process.communicate(timeout=5)
            finally:
                endpoint._close()



@pytest.mark.parametrize(
    "boundary, identity, allowance",
    [
        ("unauthorized", "unknown-worker", 4),
        ("allowance-mismatch", "approved-worker", 3),
        ("over-budget", "oversized-worker", 11),
        ("intent-failure", "approved-worker", 4),
    ],
)
def test_replacement_lifecycle_s06_no_launch(
    monkeypatch, boundary, identity, allowance,
):
    import errno
    import subprocess
    import tempfile
    from pathlib import Path

    session = "lifecycle-s06"

    with tempfile.TemporaryDirectory(
        prefix="mc03-life-", dir="/tmp"
    ) as temporary:

        manifest = [
            _replacement_s12_record(
                session, "approved-worker", 4
            ),
            _replacement_s12_record(
                session, "oversized-worker", 11
            ),
        ]

        module, owner, directory = _replacement_s12_owner(
            Path(temporary), session, manifest
        )

        endpoint = module._SyntheticAdmissionEndpoint(owner)

        launches = []
        faults = []

        def forbidden_popen(*args, **kwargs):
            launches.append("unexpected-launch")
            raise AssertionError(
                "worker invoked without successful reservation"
            )

        def fail_append(*args, **kwargs):
            faults.append("intent-failure")
            raise OSError(
                errno.EIO,
                "synthetic pre-INTENT storage failure",
            )

        try:
            endpoint._start()

            assert owner._snapshot() == (0, 10)

            initial = _replacement_ipc_evidence(directory)
            initial_ledger = owner.ledger.read_bytes()
            initial_journal = owner._journal.path.read_bytes()

            with monkeypatch.context() as patch:
                patch.setattr(
                    subprocess, "Popen", forbidden_popen
                )

                if boundary == "intent-failure":
                    patch.setattr(
                        module._SyntheticTransactionJournal,
                        "_append_locked",
                        fail_append,
                    )

                with pytest.raises(
                    module.ReservationBlocked
                ):
                    _replacement_lifecycle_request(
                        module,
                        endpoint,
                        identity,
                        allowance,
                        "complete",
                    )

                assert launches == []

                assert owner.ledger.read_bytes() == (
                    initial_ledger
                )

                assert owner._journal.path.read_bytes() == (
                    initial_journal
                )

                if boundary == "intent-failure":
                    assert faults == ["intent-failure"]
                    assert owner.hold.exists()

                    retained = _replacement_ipc_evidence(
                        directory
                    )

                    # A subsequent valid request must not
                    # launch after accounting quarantine.
                    with pytest.raises(
                        module.ReservationBlocked
                    ):
                        _replacement_lifecycle_request(
                            module,
                            endpoint,
                            "approved-worker",
                            4,
                            "complete",
                        )

                    assert launches == []
                    assert faults == ["intent-failure"]

                    _replacement_authority_blocked(
                        module, owner
                    )

                    assert owner._tainted is True
                    assert owner._active is False
                    assert owner._ready is False

                    assert _replacement_ipc_evidence(
                        directory
                    ) == retained

                else:
                    assert faults == []
                    assert owner._snapshot() == (0, 10)
                    assert not owner.hold.exists()

                    assert _replacement_ipc_evidence(
                        directory
                    ) == initial

                    _replacement_assert_accounting(
                        module,
                        owner,
                        [],
                        expected_session=session,
                    )

            assert launches == []

        finally:
            endpoint._close()



def test_replacement_lifecycle_s07_interrupted_prelaunch(
    monkeypatch,
):
    import os
    import signal
    import subprocess
    import tempfile
    from pathlib import Path

    session = "lifecycle-s07"
    identity = "interrupted-worker"
    allowance = 4

    with tempfile.TemporaryDirectory(
        prefix="mc03-life-", dir="/tmp"
    ) as temporary:

        manifest = [
            _replacement_s12_record(
                session, identity, allowance
            ),
        ]

        module, owner, directory = _replacement_s12_owner(
            Path(temporary), session, manifest
        )

        endpoint = module._SyntheticAdmissionEndpoint(owner)
        participants = []
        launches = []

        expected_attempts = [
            {"id": identity, "reserved": allowance},
        ]

        def forbidden_popen(*args, **kwargs):
            launches.append("unexpected-launch")
            raise AssertionError(
                "worker invoked after interrupted admission"
            )

        try:
            endpoint._start()

            assert owner._snapshot() == (0, 10)

            # Independent requesting process. This participant
            # performs reservation IPC but has no worker launcher.
            participant = _replacement_ipc_start(
                endpoint, participants
            )

            assert participant.pid != os.getpid()
            assert participant.poll() is None

            with monkeypatch.context() as patch:
                patch.setattr(
                    subprocess, "Popen", forbidden_popen
                )

                response = _replacement_ipc_request(
                    endpoint,
                    participant,
                    "reserve",
                    identity,
                    allowance,
                )

                assert response["result"] == allowance
                assert participant.poll() is None

                _replacement_assert_accounting(
                    module,
                    owner,
                    expected_attempts,
                    expected_session=session,
                )

                assert owner._snapshot() == (4, 6)

                retained = _replacement_ipc_evidence(
                    directory
                )

                # Actual abrupt participant death after
                # successful reservation, before worker launch.
                participant.kill()

                assert participant.wait(timeout=5) == (
                    -signal.SIGKILL
                )

                assert launches == []

                assert _replacement_ipc_evidence(
                    directory
                ) == retained

                _replacement_assert_accounting(
                    module,
                    owner,
                    expected_attempts,
                    expected_session=session,
                )

                assert owner._snapshot() == (4, 6)

                # The interrupted identity cannot be reused
                # to obtain another launch authorization.
                with pytest.raises(
                    module.ReservationBlocked
                ):
                    _replacement_lifecycle_request(
                        module,
                        endpoint,
                        identity,
                        allowance,
                        "complete",
                    )

                assert launches == []

                assert _replacement_ipc_evidence(
                    directory
                ) == retained

                _replacement_assert_accounting(
                    module,
                    owner,
                    expected_attempts,
                    expected_session=session,
                )

                assert owner._snapshot() == (4, 6)
                assert not owner.hold.exists()

            assert launches == []

        finally:
            try:
                for participant in participants:
                    if participant.poll() is None:
                        participant.kill()

                    participant.wait(timeout=5)

                    for stream in (
                        participant.stdin,
                        participant.stdout,
                        participant.stderr,
                    ):
                        if stream is not None:
                            stream.close()
            finally:
                endpoint._close()



@pytest.mark.parametrize(
    "mode",
    ["crash", "timeout"],
)
def test_replacement_lifecycle_s08_worker_failure(
    monkeypatch, mode,
):
    import json
    import os
    import select
    import signal
    import subprocess
    import tempfile
    from pathlib import Path

    session = "lifecycle-s08"
    identity = "failed-worker"
    allowance = 4

    with tempfile.TemporaryDirectory(
        prefix="mc03-life-", dir="/tmp"
    ) as temporary:

        manifest = [
            _replacement_s12_record(
                session, identity, allowance
            ),
        ]

        module, owner, directory = _replacement_s12_owner(
            Path(temporary), session, manifest
        )

        endpoint = module._SyntheticAdmissionEndpoint(owner)
        process = None
        unexpected_launches = []

        expected_attempts = [
            {"id": identity, "reserved": allowance},
        ]

        def forbidden_popen(*args, **kwargs):
            unexpected_launches.append("duplicate-launch")
            raise AssertionError(
                "failed worker identity launched again"
            )

        try:
            endpoint._start()

            assert owner._snapshot() == (0, 10)

            total, process = _replacement_lifecycle_request(
                module,
                endpoint,
                identity,
                allowance,
                mode,
            )

            assert total == allowance
            assert process.pid != os.getpid()

            _replacement_assert_accounting(
                module,
                owner,
                expected_attempts,
                expected_session=session,
            )

            assert owner._snapshot() == (4, 6)

            retained = _replacement_ipc_evidence(
                directory
            )

            # Establish actual worker startup before
            # collecting its crash or enforcing timeout.
            readable, _, _ = select.select(
                [process.stdout], [], [], 5
            )

            assert readable, (
                "synthetic worker startup deadline exceeded"
            )

            started_line = process.stdout.readline()

            assert started_line

            assert json.loads(started_line) == {
                "started": True,
                "pid": process.pid,
            }

            if mode == "timeout":
                assert process.poll() is None

                result = _replacement_synthetic_collect(
                    process, timeout=1
                )

                assert result["timed_out"] is True

                assert result["returncode"] == (
                    -signal.SIGKILL
                )

            else:
                result = _replacement_synthetic_collect(
                    process, timeout=5
                )

                assert result["timed_out"] is False
                assert result["returncode"] == 23

            assert process.poll() is not None

            # Neither failure mode may report completion.
            assert result["stdout"] == ""
            assert result["stderr"] == ""

            assert _replacement_ipc_evidence(
                directory
            ) == retained

            _replacement_assert_accounting(
                module,
                owner,
                expected_attempts,
                expected_session=session,
            )

            assert owner._snapshot() == (4, 6)

            # Failed worker identities remain non-reusable.
            with monkeypatch.context() as patch:
                patch.setattr(
                    subprocess, "Popen", forbidden_popen
                )

                with pytest.raises(
                    module.ReservationBlocked
                ):
                    _replacement_lifecycle_request(
                        module,
                        endpoint,
                        identity,
                        allowance,
                        "complete",
                    )

                assert unexpected_launches == []

            assert _replacement_ipc_evidence(
                directory
            ) == retained

            _replacement_assert_accounting(
                module,
                owner,
                expected_attempts,
                expected_session=session,
            )

            assert owner._snapshot() == (4, 6)
            assert not owner.hold.exists()
            assert unexpected_launches == []

        finally:
            try:
                if process is not None:
                    if process.poll() is None:
                        process.kill()

                    process.communicate(timeout=5)
            finally:
                endpoint._close()



@pytest.mark.parametrize(
    "reported_bytes",
    [0, 2, 4, -1, 11],
    ids=[
        "zero-consumption",
        "partial-consumption",
        "full-consumption",
        "negative-consumption",
        "excessive-consumption",
    ],
)
def test_replacement_lifecycle_s13_completion_isolation(
    monkeypatch, reported_bytes,
):
    import json
    import os
    import subprocess
    import tempfile
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path

    session = "lifecycle-s13"
    identity = "completed-worker"
    allowance = 4

    with tempfile.TemporaryDirectory(
        prefix="mc03-life-", dir="/tmp"
    ) as temporary:

        manifest = [
            _replacement_s12_record(
                session, identity, allowance
            ),
        ]

        module, owner, directory = _replacement_s12_owner(
            Path(temporary), session, manifest
        )

        endpoint = module._SyntheticAdmissionEndpoint(owner)
        process = None
        unexpected_launches = []

        expected_attempts = [
            {"id": identity, "reserved": allowance},
        ]

        def forbidden_popen(*args, **kwargs):
            unexpected_launches.append("unexpected-launch")
            raise AssertionError(
                "completion report triggered worker launch"
            )

        try:
            endpoint._start()

            assert owner._snapshot() == (0, 10)

            total, process = _replacement_lifecycle_request(
                module,
                endpoint,
                identity,
                allowance,
                "complete",
            )

            assert total == allowance
            assert process.pid != os.getpid()

            _replacement_assert_accounting(
                module,
                owner,
                expected_attempts,
                expected_session=session,
            )

            retained = _replacement_ipc_evidence(
                directory
            )

            result = _replacement_synthetic_collect(
                process
            )

            assert result["timed_out"] is False
            assert result["returncode"] == 0
            assert result["stderr"] == ""

            messages = [
                json.loads(line)
                for line in result["stdout"].splitlines()
            ]

            assert messages == [
                {"started": True, "pid": process.pid},
                {
                    "status": "COMPLETE",
                    "reported_requested_bytes": 0,
                },
            ]

            # Actual completion does not release capacity.
            assert owner._snapshot() == (4, 6)

            assert _replacement_ipc_evidence(
                directory
            ) == retained

            client = module.SyntheticReservationClient(
                endpoint.path,
                endpoint._session_id,
                endpoint._token,
            )

            # Confirm the authenticated request reaches
            # the owner's dispatch boundary.
            dispatched = []
            real_dispatch = type(endpoint)._dispatch

            def track_dispatch(self, request):
                dispatched.append(dict(request))
                return real_dispatch(self, request)

            with monkeypatch.context() as patch:
                patch.setattr(
                    subprocess, "Popen", forbidden_popen
                )

                patch.setattr(
                    type(endpoint),
                    "_dispatch",
                    track_dispatch,
                )

                with ThreadPoolExecutor(
                    max_workers=1
                ) as executor:

                    future = executor.submit(
                        client._request,
                        "completion",
                        attempt_id=identity,
                        reported_requested_bytes=reported_bytes,
                    )

                    assert endpoint._serve_one() is True

                    with pytest.raises(
                        module.ReservationBlocked
                    ):
                        future.result(timeout=12)

                assert len(dispatched) == 1

                request = dispatched[0]

                assert request["operation"] == "completion"
                assert request["session_id"] == session
                assert request["token"] == endpoint._token
                assert request["attempt_id"] == identity

                assert request["reported_requested_bytes"] == (
                    reported_bytes
                )

                assert unexpected_launches == []

                assert _replacement_ipc_evidence(
                    directory
                ) == retained

                assert owner._snapshot() == (4, 6)

                # Completion cannot make the original
                # reservation identity reusable.
                with pytest.raises(
                    module.ReservationBlocked
                ):
                    _replacement_lifecycle_request(
                        module,
                        endpoint,
                        identity,
                        allowance,
                        "complete",
                    )

                assert unexpected_launches == []

            _replacement_assert_accounting(
                module,
                owner,
                expected_attempts,
                expected_session=session,
            )

            assert _replacement_ipc_evidence(
                directory
            ) == retained

            assert owner._snapshot() == (4, 6)
            assert not owner.hold.exists()
            assert unexpected_launches == []

        finally:
            try:
                if process is not None:
                    if process.poll() is None:
                        process.kill()

                    process.communicate(timeout=5)
            finally:
                endpoint._close()



def test_replacement_lifecycle_s14_exhaustion(
    monkeypatch,
):
    import json
    import os
    import subprocess
    import tempfile
    from pathlib import Path

    session = "lifecycle-s14"
    first_identity = "exhausting-worker"
    second_identity = "subsequent-worker"

    with tempfile.TemporaryDirectory(
        prefix="mc03-life-", dir="/tmp"
    ) as temporary:

        manifest = [
            _replacement_s12_record(
                session, first_identity, 10
            ),
            _replacement_s12_record(
                session, second_identity, 1
            ),
        ]

        module, owner, directory = _replacement_s12_owner(
            Path(temporary), session, manifest
        )

        endpoint = module._SyntheticAdmissionEndpoint(owner)
        process = None
        unexpected_launches = []

        expected_attempts = [
            {"id": first_identity, "reserved": 10},
        ]

        def forbidden_popen(*args, **kwargs):
            unexpected_launches.append("unexpected-launch")
            raise AssertionError(
                "worker invoked after allowance exhaustion"
            )

        try:
            endpoint._start()

            assert owner._snapshot() == (0, 10)

            total, process = _replacement_lifecycle_request(
                module,
                endpoint,
                first_identity,
                10,
                "complete",
            )

            assert total == 10
            assert process.pid != os.getpid()

            _replacement_assert_accounting(
                module,
                owner,
                expected_attempts,
                expected_session=session,
            )

            assert owner._snapshot() == (10, 0)

            retained = _replacement_ipc_evidence(
                directory
            )

            result = _replacement_synthetic_collect(
                process
            )

            assert result["timed_out"] is False
            assert result["returncode"] == 0
            assert result["stderr"] == ""

            messages = [
                json.loads(line)
                for line in result["stdout"].splitlines()
            ]

            assert messages == [
                {"started": True, "pid": process.pid},
                {
                    "status": "COMPLETE",
                    "reported_requested_bytes": 0,
                },
            ]

            # Successful completion does not restore capacity.
            assert owner._snapshot() == (10, 0)

            assert _replacement_ipc_evidence(
                directory
            ) == retained

            # The subsequent identity is independently
            # authorized but cannot fit the remaining budget.
            with monkeypatch.context() as patch:
                patch.setattr(
                    subprocess, "Popen", forbidden_popen
                )

                for _ in range(3):
                    with pytest.raises(
                        module.ReservationBlocked
                    ):
                        _replacement_lifecycle_request(
                            module,
                            endpoint,
                            second_identity,
                            1,
                            "complete",
                        )

                    assert unexpected_launches == []

                    assert _replacement_ipc_evidence(
                        directory
                    ) == retained

                    assert owner._snapshot() == (10, 0)

                # Direct admission must also reject the
                # same independently authorized identity.
                with pytest.raises(
                    module._SyntheticRequestRejected
                ):
                    owner._reserve(second_identity, 1)

                assert unexpected_launches == []

                assert _replacement_ipc_evidence(
                    directory
                ) == retained

            _replacement_assert_accounting(
                module,
                owner,
                expected_attempts,
                expected_session=session,
            )

            assert owner._snapshot() == (10, 0)
            assert not owner.hold.exists()
            assert unexpected_launches == []

            assert _replacement_ipc_evidence(
                directory
            ) == retained

        finally:
            try:
                if process is not None:
                    if process.poll() is None:
                        process.kill()

                    process.communicate(timeout=5)
            finally:
                endpoint._close()



_REPLACEMENT_S07_LAUNCH_PARTICIPANT = """
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])

import mc03_synthetic_reservation as module
import test_mc03_synthetic_reservation as harness

socket_path = sys.argv[2]
session = sys.argv[3]
marker = Path(sys.argv[4])
identity = sys.argv[5]
allowance = int(sys.argv[6])
token = sys.stdin.readline().rstrip("\\n")

client = module.SyntheticReservationClient(
    socket_path, session, token
)

real_popen = subprocess.Popen
launch_count = 0


def observed_popen(args, *positional, **kwargs):
    global launch_count

    assert args == [
        sys.executable,
        "-I",
        "-B",
        "-u",
        "-c",
        harness._REPLACEMENT_SYNTHETIC_WORKER,
        "complete",
    ]

    assert launch_count == 0

    with marker.open("x", encoding="utf-8") as handle:
        json.dump(
            {"invoked": True, "participant_pid": os.getpid()},
            handle,
        )
        handle.flush()
        os.fsync(handle.fileno())

    launch_count += 1
    return real_popen(args, *positional, **kwargs)


class BarrierClient:
    def reserve(self, requested_identity, requested_allowance):
        assert requested_identity == identity
        assert requested_allowance == allowance

        total = client.reserve(
            requested_identity, requested_allowance
        )

        print(
            json.dumps({
                "phase": "GRANTED_BEFORE_LAUNCH",
                "pid": os.getpid(),
                "total": total,
            }),
            flush=True,
        )

        assert sys.stdin.readline() == "RELEASE\\n"

        return total


subprocess.Popen = observed_popen

worker = None

try:
    print(
        json.dumps({
            "phase": "READY",
            "pid": os.getpid(),
        }),
        flush=True,
    )

    total, worker = harness._replacement_synthetic_launch(
        BarrierClient(),
        identity,
        allowance,
        "complete",
    )

    result = harness._replacement_synthetic_collect(worker)

    print(
        json.dumps({
            "phase": "FINISHED",
            "pid": os.getpid(),
            "worker_pid": worker.pid,
            "total": total,
            "launch_count": launch_count,
            "result": result,
        }),
        flush=True,
    )

finally:
    subprocess.Popen = real_popen

    if worker is not None:
        if worker.poll() is None:
            worker.kill()
        worker.communicate(timeout=5)
"""


@pytest.mark.parametrize(
    "interrupt",
    [True, False],
    ids=["sigkill-before-launch", "positive-launch-control"],
)
def test_replacement_lifecycle_s07_launch_capable_participant(
    monkeypatch,
    interrupt,
):
    import json
    import os
    import signal
    import subprocess
    import sys
    import tempfile
    from pathlib import Path

    session = "lifecycle-s07-launch-capable"
    identity = "authorized-worker"
    allowance = 4

    with tempfile.TemporaryDirectory(
        prefix="mc03-life-", dir="/tmp"
    ) as temporary:

        parent = Path(temporary)

        module, owner, directory = _replacement_s12_owner(
            parent,
            session,
            [
                _replacement_s12_record(
                    session, identity, allowance
                ),
            ],
        )

        marker = parent / "worker-invoked.json"
        endpoint = module._SyntheticAdmissionEndpoint(owner)
        participant = None
        unexpected_launches = []

        expected_attempts = [
            {"id": identity, "reserved": allowance},
        ]

        def forbidden_popen(*args, **kwargs):
            unexpected_launches.append("unexpected-launch")
            raise AssertionError(
                "duplicate reservation invoked a worker"
            )

        try:
            endpoint._start()

            assert owner._snapshot() == (0, 10)
            assert not marker.exists()

            participant = subprocess.Popen(
                [
                    sys.executable,
                    "-I",
                    "-B",
                    "-u",
                    "-c",
                    _REPLACEMENT_S07_LAUNCH_PARTICIPANT,
                    str(Path(__file__).resolve().parent),
                    str(endpoint.path),
                    endpoint._session_id,
                    str(marker),
                    identity,
                    str(allowance),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                close_fds=True,
            )

            participant.stdin.write(endpoint._token + "\n")
            participant.stdin.flush()

            assert _replacement_ipc_read(participant) == {
                "phase": "READY",
                "pid": participant.pid,
            }

            assert participant.pid != os.getpid()
            assert endpoint._serve_one() is True

            assert _replacement_ipc_read(participant) == {
                "phase": "GRANTED_BEFORE_LAUNCH",
                "pid": participant.pid,
                "total": allowance,
            }

            assert participant.poll() is None
            assert not marker.exists()

            _replacement_assert_accounting(
                module,
                owner,
                expected_attempts,
                expected_session=session,
            )

            retained = _replacement_ipc_evidence(directory)

            if interrupt:
                # The actual launch-capable participant is
                # killed while blocked after its IPC grant.
                participant.kill()

                assert participant.wait(timeout=5) == (
                    -signal.SIGKILL
                )

                assert not marker.exists()
                assert participant.stdout.read() == ""
                assert participant.stderr.read() == ""

            else:
                # Identical participant and launch helper,
                # but release the deterministic barrier.
                participant.stdin.write("RELEASE\n")
                participant.stdin.flush()

                response = _replacement_ipc_read(participant)

                assert participant.wait(timeout=5) == 0
                assert participant.stderr.read() == ""
                assert participant.stdout.read() == ""

                assert response["phase"] == "FINISHED"
                assert response["pid"] == participant.pid
                assert response["total"] == allowance
                assert response["launch_count"] == 1

                worker_pid = response["worker_pid"]

                assert worker_pid != participant.pid
                assert worker_pid != os.getpid()

                assert json.loads(marker.read_text()) == {
                    "invoked": True,
                    "participant_pid": participant.pid,
                }

                result = response["result"]

                assert result["timed_out"] is False
                assert result["returncode"] == 0
                assert result["stderr"] == ""

                assert [
                    json.loads(line)
                    for line in result["stdout"].splitlines()
                ] == [
                    {"started": True, "pid": worker_pid},
                    {
                        "status": "COMPLETE",
                        "reported_requested_bytes": 0,
                    },
                ]

            assert owner._snapshot() == (4, 6)

            assert _replacement_ipc_evidence(
                directory
            ) == retained

            marker_before = (
                marker.read_bytes()
                if marker.exists()
                else None
            )

            with monkeypatch.context() as patch:
                patch.setattr(
                    subprocess, "Popen", forbidden_popen
                )

                with pytest.raises(module.ReservationBlocked):
                    _replacement_lifecycle_request(
                        module,
                        endpoint,
                        identity,
                        allowance,
                        "complete",
                    )

            assert unexpected_launches == []

            assert (
                marker.read_bytes()
                if marker.exists()
                else None
            ) == marker_before

            _replacement_assert_accounting(
                module,
                owner,
                expected_attempts,
                expected_session=session,
            )

            assert owner._snapshot() == (4, 6)
            assert not owner.hold.exists()

            assert _replacement_ipc_evidence(
                directory
            ) == retained

        finally:
            try:
                if participant is not None:
                    if participant.poll() is None:
                        participant.kill()

                    participant.wait(timeout=5)

                    for stream in (
                        participant.stdin,
                        participant.stdout,
                        participant.stderr,
                    ):
                        if stream is not None:
                            stream.close()
            finally:
                endpoint._close()
