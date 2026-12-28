"""Durable execution integration and publication fault tests."""

import json
import subprocess

from concurrent.futures import ThreadPoolExecutor

import pytest

import mc03_synthetic_orchestration as orchestration
import mc03_synthetic_operation_state as state

from mc03_synthetic_durable_execution import execute_durable
from mc03_synthetic_orchestration import SyntheticAttempt

from test_mc03_synthetic_orchestration_integration import (
    real_admission,
    assert_accounting,
)


def run_durable(
    context,
    parent,
    attempts,
    requests,
    identity="operation-a",
):
    module, owner, endpoint, session = context

    client = module.SyntheticReservationClient(
        endpoint.path,
        endpoint._session_id,
        endpoint._token,
    )

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(
            execute_durable,
            client,
            attempts,
            5,
            parent,
            identity,
        )

        for _ in range(requests):
            assert endpoint._serve_one() is True

        return future.result(timeout=12)


def read_record(parent, phase, identity="operation-a"):
    return json.loads(
        (
            parent / identity / (phase.lower() + ".json")
        ).read_bytes()
    )


def test_durable_success(real_admission, tmp_path):
    parent = tmp_path.resolve()

    result = run_durable(
        real_admission,
        parent,
        [
            SyntheticAttempt("a", 4, "complete"),
            SyntheticAttempt("b", 6, "complete"),
        ],
        requests=2,
    )

    assert result.successful

    initial = read_record(parent, "INCOMPLETE")
    terminal = read_record(parent, "COMPLETE")

    assert initial["details"]["scope"] == "synthetic-only"
    assert len(initial["details"]["attempts"]) == 2
    assert terminal["details"]["result"]["successful"]
    assert terminal["details"]["result"]["completed"] == [
        "a", "b"
    ]

    assert not (
        parent / "operation-a" / "failed.json"
    ).exists()

    assert_accounting(
        real_admission, [("a", 4), ("b", 6)], 10
    )


def test_incomplete_precedes_reservation(
    real_admission, tmp_path, monkeypatch
):
    parent = tmp_path.resolve()

    module, owner, endpoint, session = real_admission

    original = module.SyntheticReservationClient.reserve
    observed = []

    def checked_reserve(self, identity, allowance):
        record = read_record(parent, "INCOMPLETE")

        assert record["phase"] == "INCOMPLETE"
        assert record["details"]["session_id"] == session

        observed.append(identity)

        return original(self, identity, allowance)

    monkeypatch.setattr(
        module.SyntheticReservationClient,
        "reserve",
        checked_reserve,
    )

    result = run_durable(
        real_admission,
        parent,
        [SyntheticAttempt("a", 4, "complete")],
        requests=1,
    )

    assert result.successful
    assert observed == ["a"]

    assert_accounting(real_admission, [("a", 4)], 4)


@pytest.mark.parametrize(
    "identity, mode, reason, accounting",
    [
        ("a", "fail", "worker-failed", [("a", 4)]),
        (
            "unknown",
            "complete",
            "reservation-blocked-or-uncertain",
            [],
        ),
    ],
)
def test_durable_failure(
    real_admission,
    tmp_path,
    identity,
    mode,
    reason,
    accounting,
):
    parent = tmp_path.resolve()

    result = run_durable(
        real_admission,
        parent,
        [SyntheticAttempt(identity, 4, mode)],
        requests=1,
    )

    assert not result.successful
    assert result.reason == reason

    terminal = read_record(parent, "FAILED")

    assert not terminal["details"]["result"]["successful"]
    assert terminal["details"]["result"]["reason"] == reason

    assert not (
        parent / "operation-a" / "complete.json"
    ).exists()

    assert_accounting(
        real_admission,
        accounting,
        sum(amount for _, amount in accounting),
    )


def test_resource_limit_failure_retains_charge_and_stops(
    real_admission, tmp_path, monkeypatch
):
    parent = tmp_path.resolve()
    module, owner, endpoint, session = real_admission
    original_reserve = module.SyntheticReservationClient.reserve
    requests = []

    def tracked_reserve(self, identity, allowance):
        requests.append(identity)
        if identity != "a":
            raise AssertionError("admission continued after worker failure")
        return original_reserve(self, identity, allowance)

    unavailable_resource = """
import sys
import types
resource = types.ModuleType("resource")
resource.RLIMIT_AS = 1
def unavailable(*args):
    raise OSError("synthetic limit unavailable")
resource.setrlimit = unavailable
sys.modules["resource"] = resource
"""

    monkeypatch.setattr(
        module.SyntheticReservationClient,
        "reserve",
        tracked_reserve,
    )
    monkeypatch.setattr(
        orchestration,
        "_WORKER",
        unavailable_resource + orchestration._WORKER,
    )

    result = run_durable(
        real_admission,
        parent,
        [
            SyntheticAttempt("a", 4, "complete"),
            SyntheticAttempt("b", 6, "complete"),
        ],
        requests=1,
    )

    assert not result.successful
    assert result.reason == "worker-failed"
    assert result.granted == ("a",)
    assert result.launched == ("a",)
    assert result.completed == ()
    assert result.returncodes == (("a", 1),)
    assert requests == ["a"]
    assert read_record(parent, "INCOMPLETE")
    assert read_record(parent, "FAILED")["details"]["result"][
        "successful"
    ] is False
    assert not (parent / "operation-a" / "complete.json").exists()
    assert_accounting(real_admission, [("a", 4)], 4)


def test_begin_failure_blocks_admission(
    real_admission, tmp_path, monkeypatch
):
    parent = tmp_path.resolve()

    module, owner, endpoint, session = real_admission

    original = state._publish_exclusive

    def failed_begin(fd, name, payload):
        if name == "incomplete.json":
            raise OSError("injected initial publication failure")

        return original(fd, name, payload)

    def forbidden(*args, **kwargs):
        pytest.fail("admission or launch after publication failure")

    monkeypatch.setattr(
        state, "_publish_exclusive", failed_begin
    )

    monkeypatch.setattr(
        module.SyntheticReservationClient,
        "reserve",
        forbidden,
    )

    monkeypatch.setattr(subprocess, "Popen", forbidden)

    with pytest.raises(OSError, match="initial publication"):
        run_durable(
            real_admission,
            parent,
            [SyntheticAttempt("a", 4, "complete")],
            requests=0,
        )

    assert_accounting(real_admission, [], 0)

    assert not (
        parent / "operation-a" / "complete.json"
    ).exists()


def test_terminal_failure_retains_reservation(
    real_admission, tmp_path, monkeypatch
):
    parent = tmp_path.resolve()

    original = state._publish_exclusive

    def failed_terminal(fd, name, payload):
        if name == "complete.json":
            raise OSError("injected terminal publication failure")

        return original(fd, name, payload)

    monkeypatch.setattr(
        state, "_publish_exclusive", failed_terminal
    )

    with pytest.raises(OSError, match="terminal publication"):
        run_durable(
            real_admission,
            parent,
            [SyntheticAttempt("a", 4, "complete")],
            requests=1,
        )

    assert read_record(parent, "INCOMPLETE")

    assert not (
        parent / "operation-a" / "complete.json"
    ).exists()

    assert_accounting(real_admission, [("a", 4)], 4)


def test_uncertain_terminal_sync_never_returns_success(
    real_admission, tmp_path, monkeypatch
):
    parent = tmp_path.resolve()

    original = state._sync_directory

    def failed_terminal_sync(fd):
        if (
            parent / "operation-a" / "complete.json"
        ).exists():
            raise OSError("injected terminal sync failure")

        return original(fd)

    monkeypatch.setattr(
        state, "_sync_directory", failed_terminal_sync
    )

    with pytest.raises(OSError, match="terminal sync"):
        run_durable(
            real_admission,
            parent,
            [SyntheticAttempt("a", 4, "complete")],
            requests=1,
        )

    # Visible evidence remains uncertain.
    assert read_record(parent, "INCOMPLETE")
    assert read_record(parent, "COMPLETE")

    assert_accounting(real_admission, [("a", 4)], 4)


def test_duplicate_operation_blocks_new_admission(
    real_admission, tmp_path, monkeypatch
):
    parent = tmp_path.resolve()

    result = run_durable(
        real_admission,
        parent,
        [SyntheticAttempt("a", 4, "complete")],
        requests=1,
    )

    assert result.successful

    module, owner, endpoint, session = real_admission

    directory = parent / "operation-a"

    original = {
        path.name: path.read_bytes()
        for path in directory.iterdir()
    }

    def forbidden(*args, **kwargs):
        pytest.fail("duplicate operation reached admission")

    monkeypatch.setattr(
        module.SyntheticReservationClient,
        "reserve",
        forbidden,
    )

    with pytest.raises(FileExistsError):
        run_durable(
            real_admission,
            parent,
            [SyntheticAttempt("b", 6, "complete")],
            requests=0,
        )

    assert {
        path.name: path.read_bytes()
        for path in directory.iterdir()
    } == original

    assert_accounting(real_admission, [("a", 4)], 4)
