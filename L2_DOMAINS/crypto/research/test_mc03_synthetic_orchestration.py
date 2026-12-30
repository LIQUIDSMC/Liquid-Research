"""Permanent synthetic orchestration regression tests.

Reservation responses are substituted in this test group.
Real-controller integration requires separate coverage.
"""

import subprocess
import time

import pytest

import mc03_synthetic_orchestration as orchestration
from mc03_synthetic_orchestration import (
    SyntheticAttempt,
    SyntheticOperation,
)
from mc03_synthetic_reservation import (
    ReservationBlocked,
    SyntheticReservationClient,
)


@pytest.fixture
def admission(monkeypatch):
    calls = []
    state = {"total": 0, "limit": 10}

    def reserve(self, identity, allowance):
        calls.append((identity, allowance))

        if state["total"] + allowance > state["limit"]:
            raise ReservationBlocked("synthetic rejection")

        state["total"] += allowance
        return state["total"]

    monkeypatch.setattr(
        SyntheticReservationClient, "reserve", reserve
    )

    client = SyntheticReservationClient(
        "unused-synthetic-endpoint",
        "synthetic-test",
        "unused-synthetic-token",
    )

    return client, calls, state


def attempt(identity, allowance=4, mode="complete"):
    return SyntheticAttempt(identity, allowance, mode)


def test_sequential_success(admission):
    client, calls, state = admission

    result = _run_with_evidence(SyntheticOperation(
        client,
        [attempt("a"), attempt("b", 6)],
        5,
    ))

    assert result.successful
    assert result.granted == ("a", "b")
    assert result.launched == ("a", "b")
    assert result.completed == ("a", "b")
    assert result.returncodes == (("a", 0), ("b", 0))
    assert calls == [("a", 4), ("b", 6)]
    assert state["total"] == 10
    assert not result.cleanup_uncertain


def test_rejection_prevents_launch(admission, monkeypatch):
    client, calls, state = admission

    def forbidden_launch(*args, **kwargs):
        pytest.fail("worker launched without reservation")

    monkeypatch.setattr(
        subprocess, "Popen", forbidden_launch
    )

    result = _run_with_evidence(SyntheticOperation(
        client,
        [attempt("a", 11), attempt("b")],
        5,
    ))

    assert not result.successful
    assert result.reason == "reservation-blocked-or-uncertain"
    assert result.granted == ()
    assert result.launched == ()
    assert calls == [("a", 11)]
    assert state["total"] == 0


def test_exhaustion_blocks_later_worker(admission):
    client, calls, state = admission

    result = _run_with_evidence(SyntheticOperation(
        client,
        [attempt("a", 10), attempt("b"), attempt("c")],
        5,
    ))

    assert not result.successful
    assert result.granted == ("a",)
    assert result.launched == ("a",)
    assert result.completed == ("a",)
    assert calls == [("a", 10), ("b", 4)]
    assert state["total"] == 10


def test_worker_failure_retains_reservation(admission):
    client, calls, state = admission

    result = _run_with_evidence(SyntheticOperation(
        client,
        [attempt("a", mode="fail"), attempt("b")],
        5,
    ))

    assert not result.successful
    assert result.reason == "worker-failed"
    assert result.granted == ("a",)
    assert result.launched == ("a",)
    assert result.completed == ()
    assert result.returncodes == (("a", 7),)
    assert calls == [("a", 4)]
    assert state["total"] == 4


def test_launch_failure_retains_reservation(
    admission, monkeypatch
):
    client, calls, state = admission

    def failed_launch(*args, **kwargs):
        raise OSError("injected launch failure")

    monkeypatch.setattr(
        subprocess, "Popen", failed_launch
    )

    result = _run_with_evidence(SyntheticOperation(
        client,
        [attempt("a"), attempt("b")],
        5,
    ))

    assert not result.successful
    assert result.reason == "launch-failed-or-uncertain"
    assert result.granted == ("a",)
    assert result.launched == ()
    assert result.cleanup_uncertain
    assert calls == [("a", 4)]
    assert state["total"] == 4


def test_insufficient_time_after_reservation(
    admission, monkeypatch
):
    client, calls, state = admission

    original = SyntheticReservationClient.reserve

    def delayed_reservation(self, identity, allowance):
        total = original(self, identity, allowance)
        time.sleep(0.15)
        return total

    def forbidden_launch(*args, **kwargs):
        pytest.fail("launch after operation deadline")

    monkeypatch.setattr(
        SyntheticReservationClient,
        "reserve",
        delayed_reservation,
    )

    monkeypatch.setattr(
        subprocess, "Popen", forbidden_launch
    )

    result = _run_with_evidence(SyntheticOperation(
        client,
        [attempt("a"), attempt("b")],
        3.6,
    ))

    assert not result.successful
    assert result.reason == "insufficient-time-after-reservation"
    assert result.granted == ("a",)
    assert result.launched == ()
    assert calls == [("a", 4)]
    assert state["total"] == 4


def test_insufficient_time_blocks_reservation(admission, monkeypatch):
    client, calls, state = admission

    def forbidden_launch(*args, **kwargs):
        pytest.fail("launch without full worker and cleanup time")

    monkeypatch.setattr(subprocess, "Popen", forbidden_launch)
    result = _run_with_evidence(SyntheticOperation(
        client, [attempt("a")], 3.4,
    ))

    assert not result.successful
    assert result.reason == "insufficient-time-before-reservation"
    assert result.granted == result.launched == ()
    assert calls == []
    assert state["total"] == 0


@pytest.mark.parametrize(
    "mode, expected_code, escalations",
    [
        ("wait", -15, 0),
        ("resist", -9, 1),
    ],
)
def test_worker_deadline(
    admission, mode, expected_code, escalations
):
    client, calls, state = admission

    result = _run_with_evidence(SyntheticOperation(
        client,
        [attempt("a", mode=mode), attempt("b")],
        5,
    ))

    assert not result.successful
    assert result.reason == "worker-deadline"
    assert result.granted == ("a",)
    assert result.launched == ("a",)
    assert result.completed == ()
    assert result.returncodes == (("a", expected_code),)
    assert result.termination_escalations == escalations
    assert not result.cleanup_uncertain
    assert calls == [("a", 4)]
    assert state["total"] == 4


def test_operation_cannot_be_reused(admission):
    client, calls, state = admission

    operation = SyntheticOperation(
        client, [attempt("a")], 5
    )

    assert _run_with_evidence(operation).successful

    with pytest.raises(RuntimeError):
        _run_with_evidence(operation)

    assert calls == [("a", 4)]


@pytest.mark.parametrize(
    "attempts",
    [
        [],
        [attempt("")],
        [attempt("a", 0)],
        [attempt("a", -1)],
        [attempt("a", True)],
        [attempt("a", 2**63)],
        [attempt("a", mode="arbitrary-command")],
        [attempt("a"), attempt("a")],
        [attempt(str(i)) for i in range(65)],
    ],
)
def test_invalid_attempts(admission, attempts):
    client, calls, state = admission

    with pytest.raises(ValueError):
        SyntheticOperation(client, attempts, 5)

    assert calls == []
    assert state["total"] == 0


@pytest.mark.parametrize(
    "deadline",
    [0, -1, 31, True, float("nan"), float("inf")],
)
def test_invalid_deadlines(admission, deadline):
    client, calls, state = admission

    with pytest.raises(ValueError):
        SyntheticOperation(
            client, [attempt("a")], deadline
        )

    assert calls == []
    assert state["total"] == 0


@pytest.mark.parametrize(
    "seconds", [0, -1, 31, True, float("nan"), float("inf")],
)
def test_invalid_worker_allowance(admission, seconds):
    client, calls, state = admission
    with pytest.raises(ValueError):
        SyntheticOperation(client, [attempt("a")], 5, seconds)
    assert calls == []
    assert state["total"] == 0


def _run_with_evidence(operation):
    """Exercise the public durable interface in isolated fixtures."""
    from pathlib import Path
    from tempfile import TemporaryDirectory

    with TemporaryDirectory(prefix="mc03-test-state-") as directory:
        return operation.run(
            parent=Path(directory).resolve(),
            operation_id="operation-a",
        )


def test_public_run_requires_evidence(admission, monkeypatch):
    client, calls, state = admission

    def forbidden(*args, **kwargs):
        pytest.fail("worker launch without durable evidence")

    monkeypatch.setattr(subprocess, "Popen", forbidden)

    operation = SyntheticOperation(
        client, [attempt("a")], 5
    )

    with pytest.raises(TypeError):
        operation.run()

    assert calls == []
    assert state["total"] == 0


@pytest.mark.parametrize(
    "missing", ["parent", "operation_id"]
)
def test_partial_evidence_arguments_block_execution(
    admission, tmp_path, monkeypatch, missing
):
    client, calls, state = admission

    def forbidden(*args, **kwargs):
        pytest.fail("worker launch without complete evidence arguments")

    monkeypatch.setattr(subprocess, "Popen", forbidden)

    operation = SyntheticOperation(
        client, [attempt("a")], 5
    )

    arguments = {
        "parent": tmp_path.resolve(),
        "operation_id": "operation-a",
    }

    del arguments[missing]

    with pytest.raises(TypeError):
        operation.run(**arguments)

    assert calls == []
    assert state["total"] == 0
    assert list(tmp_path.iterdir()) == []


def test_invalid_operation_identity_blocks_execution(
    admission, tmp_path, monkeypatch
):
    from mc03_synthetic_operation_state import (
        OperationStateBlocked,
    )

    client, calls, state = admission

    def forbidden(*args, **kwargs):
        pytest.fail("worker launch with invalid operation identity")

    monkeypatch.setattr(subprocess, "Popen", forbidden)

    operation = SyntheticOperation(
        client, [attempt("a")], 5
    )

    with pytest.raises(OperationStateBlocked):
        operation.run(
            parent=tmp_path.resolve(),
            operation_id="../invalid",
        )

    assert calls == []
    assert state["total"] == 0
    assert list(tmp_path.iterdir()) == []

    with pytest.raises(RuntimeError):
        operation.run(
            parent=tmp_path.resolve(),
            operation_id="valid",
        )

    assert calls == []


def test_missing_evidence_parent_blocks_execution(
    admission, tmp_path, monkeypatch
):
    client, calls, state = admission

    def forbidden(*args, **kwargs):
        pytest.fail("worker launch without evidence storage")

    monkeypatch.setattr(subprocess, "Popen", forbidden)

    operation = SyntheticOperation(
        client, [attempt("a")], 5
    )

    with pytest.raises(FileNotFoundError):
        operation.run(
            parent=tmp_path.resolve() / "missing",
            operation_id="operation-a",
        )

    assert calls == []
    assert state["total"] == 0


def test_concurrent_run_admits_only_one_execution(
    admission, tmp_path, monkeypatch
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from mc03_synthetic_operation_state import (
        SyntheticOperationState,
    )

    client, calls, state = admission

    entered = Event()
    release = Event()

    original_begin = SyntheticOperationState.begin

    def paused_begin(self, details):
        original_begin(self, details)
        entered.set()

        if not release.wait(timeout=5):
            raise RuntimeError("test synchronization timeout")

    monkeypatch.setattr(
        SyntheticOperationState, "begin", paused_begin
    )

    operation = SyntheticOperation(
        client, [attempt("a")], 5
    )

    parent = tmp_path.resolve()

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(
            operation.run,
            parent=parent,
            operation_id="first",
        )

        try:
            assert entered.wait(timeout=5)

            second = executor.submit(
                operation.run,
                parent=parent,
                operation_id="second",
            )

            with pytest.raises(RuntimeError, match="already used"):
                second.result(timeout=2)

            assert calls == []
            assert not (parent / "second").exists()

        finally:
            release.set()

        assert first.result(timeout=10).successful

    assert calls == [("a", 4)]
    assert state["total"] == 4
    assert (parent / "first" / "incomplete.json").exists()
    assert (parent / "first" / "complete.json").exists()
    assert not (parent / "second").exists()
