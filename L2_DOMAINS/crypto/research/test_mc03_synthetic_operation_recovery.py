"""Observational recovery regression tests."""

import json
import os

import pytest

from mc03_synthetic_operation_state import (
    SCHEMA,
    SyntheticOperationState,
)

from mc03_synthetic_operation_recovery import (
    inspect_operation,
)


@pytest.fixture
def parent(tmp_path):
    return tmp_path.resolve()


def create_operation(parent, terminal=None):
    with SyntheticOperationState(parent, "operation-a") as writer:
        writer.begin({"scope": "synthetic-only"})

        if terminal is not None:
            writer.finish(terminal, {"successful": terminal})

        return writer.directory


def assert_observation(directory, classification):
    result = inspect_operation(directory)

    assert result.classification == classification
    assert result.resume_authorized is False
    assert result.retry_authorized is False
    assert result.completion_confirmed is False

    return result


def write_record(directory, phase):
    path = directory / (phase.lower() + ".json")

    path.write_text(json.dumps({
        "schema": SCHEMA,
        "operation_id": directory.name,
        "phase": phase,
        "details": {},
    }))

    path.chmod(0o600)
    return path


@pytest.mark.parametrize(
    "terminal, classification",
    [
        (None, "INCOMPLETE"),
        (True, "COMPLETE_UNCONFIRMED"),
        (False, "FAILED_UNCONFIRMED"),
    ],
)
def test_valid_observations(parent, terminal, classification):
    directory = create_operation(parent, terminal)

    before = {
        path.name: path.read_bytes()
        for path in directory.iterdir()
    }

    assert_observation(directory, classification)

    after = {
        path.name: path.read_bytes()
        for path in directory.iterdir()
    }

    assert before == after


def test_empty_operation(parent):
    with SyntheticOperationState(parent, "empty") as writer:
        directory = writer.directory

    assert_observation(directory, "EMPTY_UNCONFIRMED")


def test_missing_directory(parent):
    assert_observation(
        parent / "missing",
        "BLOCKED_UNCERTAIN",
    )


def test_missing_initial_evidence(parent):
    directory = create_operation(parent, True)

    (directory / "incomplete.json").unlink()

    assert_observation(directory, "BLOCKED_UNCERTAIN")


def test_contradictory_terminal_records(parent):
    directory = create_operation(parent, True)

    write_record(directory, "FAILED")

    assert_observation(directory, "BLOCKED_UNCERTAIN")


def test_unexpected_artifact(parent):
    directory = create_operation(parent)

    (directory / "unexpected.txt").write_text("synthetic")

    assert_observation(directory, "BLOCKED_UNCERTAIN")


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"{",
        b"not-json",
        b"{}",
        b"[]",
        b"x" * 65537,
        bytes([255, 254]),
        b'{"schema":1,"schema":2}',
        b'{"value":NaN}',
    ],
)
def test_corrupt_records(parent, payload):
    directory = create_operation(parent)

    (directory / "incomplete.json").write_bytes(payload)

    assert_observation(directory, "BLOCKED_UNCERTAIN")


@pytest.mark.parametrize(
    "field, value",
    [
        ("schema", "invalid-schema"),
        ("operation_id", "wrong-operation"),
        ("phase", "COMPLETE"),
        ("details", []),
        ("unexpected", True),
    ],
)
def test_invalid_record_fields(parent, field, value):
    directory = create_operation(parent)
    path = directory / "incomplete.json"

    record = json.loads(path.read_bytes())
    record[field] = value
    path.write_text(json.dumps(record))

    assert_observation(directory, "BLOCKED_UNCERTAIN")


def test_unsafe_record_permissions(parent):
    directory = create_operation(parent)

    (directory / "incomplete.json").chmod(0o644)

    assert_observation(directory, "BLOCKED_UNCERTAIN")


def test_unsafe_directory_permissions(parent):
    directory = create_operation(parent)

    directory.chmod(0o755)

    assert_observation(directory, "BLOCKED_UNCERTAIN")


def test_symlink_record(parent):
    directory = create_operation(parent)
    path = directory / "incomplete.json"

    outside = parent / "outside.json"
    outside.write_bytes(path.read_bytes())
    outside.chmod(0o600)

    path.unlink()
    path.symlink_to(outside)

    assert_observation(directory, "BLOCKED_UNCERTAIN")


def test_hardlinked_record(parent):
    directory = create_operation(parent)

    os.link(
        directory / "incomplete.json",
        parent / "duplicate.json",
    )

    assert_observation(directory, "BLOCKED_UNCERTAIN")


def test_fifo_record(parent):
    directory = create_operation(parent)
    path = directory / "incomplete.json"

    path.unlink()
    os.mkfifo(path, 0o600)

    assert_observation(directory, "BLOCKED_UNCERTAIN")


def test_symlink_directory(parent):
    directory = create_operation(parent)

    alias = parent / "alias"
    alias.symlink_to(directory, target_is_directory=True)

    assert_observation(alias, "BLOCKED_UNCERTAIN")


def test_relative_directory():
    assert_observation(
        "operation-a",
        "BLOCKED_UNCERTAIN",
    )


def test_uncertain_terminal_publication(parent, monkeypatch):
    import mc03_synthetic_operation_state as state

    with SyntheticOperationState(parent, "uncertain") as writer:
        writer.begin({})

        def failed_sync(fd):
            raise OSError("injected directory sync failure")

        with monkeypatch.context() as patch:
            patch.setattr(
                state, "_sync_directory", failed_sync
            )

            with pytest.raises(OSError):
                writer.finish(True, {"successful": True})

        directory = writer.directory

    assert (directory / "complete.json").exists()

    assert_observation(
        directory,
        "COMPLETE_UNCONFIRMED",
    )
