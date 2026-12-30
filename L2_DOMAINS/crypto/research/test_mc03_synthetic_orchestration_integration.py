"""Actual IPC and durable reservation integration tests."""

import json
import os
import subprocess
import tempfile
import threading

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from mc03_synthetic_orchestration import (
    SyntheticAttempt,
    SyntheticOperation,
)

from test_mc03_synthetic_reservation import (
    _replacement_s12_record,
    _replacement_s12_owner,
    _replacement_assert_accounting,
)


@pytest.fixture
def real_admission():
    session = "orchestration-integration"

    manifest = [
        _replacement_s12_record(session, "a", 4),
        _replacement_s12_record(session, "b", 6),
        _replacement_s12_record(session, "c", 4),
    ]

    with tempfile.TemporaryDirectory(
        prefix="mc03-int-", dir="/tmp"
    ) as temporary:

        module, owner, directory = _replacement_s12_owner(
            Path(temporary), session, manifest
        )

        endpoint = module._SyntheticAdmissionEndpoint(owner)

        try:
            endpoint._start()
            yield module, owner, endpoint, session
        finally:
            endpoint._close()


def run_operation(
    context, attempts, requests, deadline=5
):
    module, owner, endpoint, session = context

    assert owner._owner_pid == os.getpid()
    assert owner._owner_thread == threading.get_ident()

    client = module.SyntheticReservationClient(
        endpoint.path,
        endpoint._session_id,
        endpoint._token,
    )

    operation = SyntheticOperation(
        client, attempts, deadline
    )

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(_run_with_evidence, operation)

        for _ in range(requests):
            assert endpoint._serve_one() is True

        return future.result(timeout=12)


def assert_accounting(context, attempts, total):
    module, owner, endpoint, session = context

    _replacement_assert_accounting(
        module,
        owner,
        [
            {"id": identity, "reserved": amount}
            for identity, amount in attempts
        ],
        expected_session=session,
    )

    assert owner._snapshot() == (total, 10 - total)


def test_real_sequential_success(real_admission):
    result = run_operation(
        real_admission,
        [
            SyntheticAttempt("a", 4, "complete"),
            SyntheticAttempt("b", 6, "complete"),
        ],
        requests=2,
    )

    assert result.successful
    assert result.granted == ("a", "b")
    assert result.launched == ("a", "b")
    assert result.completed == ("a", "b")

    assert_accounting(
        real_admission, [("a", 4), ("b", 6)], 10
    )


@pytest.mark.parametrize(
    "identity, allowance",
    [("unknown", 4), ("a", 5)],
)
def test_real_authorization_rejection(
    real_admission, monkeypatch, identity, allowance
):
    def forbidden_launch(*args, **kwargs):
        pytest.fail("unauthorized worker launch")

    monkeypatch.setattr(
        subprocess, "Popen", forbidden_launch
    )

    result = run_operation(
        real_admission,
        [SyntheticAttempt(identity, allowance, "complete")],
        requests=1,
    )

    assert not result.successful
    assert result.granted == ()
    assert result.launched == ()
    assert result.reason == "reservation-blocked-or-uncertain"

    assert_accounting(real_admission, [], 0)


def test_real_cumulative_exhaustion(real_admission):
    result = run_operation(
        real_admission,
        [
            SyntheticAttempt("a", 4, "complete"),
            SyntheticAttempt("b", 6, "complete"),
            SyntheticAttempt("c", 4, "complete"),
        ],
        requests=3,
    )

    assert not result.successful
    assert result.granted == ("a", "b")
    assert result.launched == ("a", "b")
    assert result.completed == ("a", "b")
    assert result.reason == "reservation-blocked-or-uncertain"

    assert_accounting(
        real_admission, [("a", 4), ("b", 6)], 10
    )


@pytest.mark.parametrize(
    "mode, reason, code",
    [
        ("fail", "worker-failed", 7),
        ("wait", "worker-deadline", -15),
        ("resist", "worker-deadline", -9),
    ],
)
def test_real_failure_retains_reservation(
    real_admission, mode, reason, code
):
    result = run_operation(
        real_admission,
        [
            SyntheticAttempt("a", 4, mode),
            SyntheticAttempt("b", 6, "complete"),
        ],
        requests=1,
        deadline=5,
    )

    assert not result.successful
    assert result.reason == reason
    assert result.granted == ("a",)
    assert result.launched == ("a",)
    assert result.completed == ()
    assert result.returncodes == (("a", code),)
    assert not result.cleanup_uncertain

    assert_accounting(real_admission, [("a", 4)], 4)


def test_real_durable_before_launch(
    real_admission, monkeypatch
):
    module, owner, endpoint, session = real_admission

    original = subprocess.Popen
    launches = []

    def checked_launch(*args, **kwargs):
        ledger = json.loads(owner.ledger.read_bytes())

        journal = [
            json.loads(line)
            for line in
            owner._journal.path.read_bytes().splitlines()
        ]

        assert ledger["reserved_total"] == 4
        assert ledger["attempts"] == [
            {"id": "a", "reserved": 4}
        ]

        assert journal[-1]["phase"] == "COMMITTED"
        assert journal[-1]["attempt_id"] == "a"
        assert not owner.hold.exists()

        launches.append("a")

        return original(*args, **kwargs)

    monkeypatch.setattr(
        subprocess, "Popen", checked_launch
    )

    result = run_operation(
        real_admission,
        [SyntheticAttempt("a", 4, "complete")],
        requests=1,
    )

    assert result.successful
    assert launches == ["a"]

    assert_accounting(real_admission, [("a", 4)], 4)


def _run_with_evidence(operation):
    """Exercise the public durable interface in isolated fixtures."""
    from pathlib import Path
    from tempfile import TemporaryDirectory

    with TemporaryDirectory(prefix="mc03-test-state-") as directory:
        return operation.run(
            parent=Path(directory).resolve(),
            operation_id="operation-a",
        )
