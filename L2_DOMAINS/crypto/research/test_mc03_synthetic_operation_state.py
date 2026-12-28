"""Synthetic durable operation evidence regression tests."""

import json
import os
import stat

import pytest

import mc03_synthetic_operation_state as state

from mc03_synthetic_operation_state import (
    OperationStateBlocked,
    SyntheticOperationState,
)


@pytest.fixture
def parent(tmp_path):
    return tmp_path.resolve()


def read_record(directory, phase):
    return json.loads(
        (directory / (phase.lower() + ".json")).read_bytes()
    )


@pytest.mark.parametrize("successful", [True, False])
def test_terminal_publication(parent, successful):
    with SyntheticOperationState(parent, "operation-a") as writer:
        writer.begin({"attempts": 2})
        directory = writer.directory

        assert read_record(directory, "INCOMPLETE") == {
            "schema": state.SCHEMA,
            "operation_id": "operation-a",
            "phase": "INCOMPLETE",
            "details": {"attempts": 2},
        }

        writer.finish(successful, {"completed": int(successful)})

    phase = "COMPLETE" if successful else "FAILED"
    opposite = "FAILED" if successful else "COMPLETE"

    assert read_record(directory, phase)["phase"] == phase
    assert not (directory / (opposite.lower() + ".json")).exists()
    assert (directory / "incomplete.json").exists()

    assert stat.S_IMODE(directory.stat().st_mode) == 0o700

    for record in directory.iterdir():
        assert stat.S_IMODE(record.stat().st_mode) == 0o600


def test_interrupted_operation(parent):
    with SyntheticOperationState(parent, "interrupted") as writer:
        writer.begin({"attempts": 1})
        directory = writer.directory

    assert {p.name for p in directory.iterdir()} == {
        "incomplete.json"
    }


def test_duplicate_identity_preserves_evidence(parent):
    with SyntheticOperationState(parent, "duplicate") as writer:
        writer.begin({"original": True})
        directory = writer.directory

    original = (directory / "incomplete.json").read_bytes()

    with pytest.raises(FileExistsError):
        SyntheticOperationState(parent, "duplicate")

    assert (directory / "incomplete.json").read_bytes() == original


def test_duplicate_begin(parent):
    with SyntheticOperationState(parent, "duplicate-begin") as writer:
        writer.begin({"original": True})

        with pytest.raises(OperationStateBlocked):
            writer.begin({"original": False})

        assert read_record(
            writer.directory, "INCOMPLETE"
        )["details"] == {"original": True}


def test_terminal_before_begin(parent):
    with SyntheticOperationState(parent, "premature") as writer:
        with pytest.raises(OperationStateBlocked):
            writer.finish(True, {})

        assert list(writer.directory.iterdir()) == []


def test_duplicate_terminal(parent):
    with SyntheticOperationState(parent, "terminal") as writer:
        writer.begin({})
        writer.finish(False, {"reason": "synthetic-failure"})

        with pytest.raises(OperationStateBlocked):
            writer.finish(True, {})

        assert not (writer.directory / "complete.json").exists()


@pytest.mark.parametrize(
    "identity",
    ["", "../escape", "a/b", ".", "a" * 65, None],
)
def test_invalid_identity(parent, identity):
    with pytest.raises(OperationStateBlocked):
        SyntheticOperationState(parent, identity)

    assert list(parent.iterdir()) == []


@pytest.mark.parametrize(
    "details",
    [
        {"invalid": float("nan")},
        {"invalid": object()},
        {"oversized": "x" * 65536},
    ],
)
def test_invalid_record_blocks_publication(parent, details):
    with SyntheticOperationState(parent, "invalid") as writer:
        with pytest.raises(OperationStateBlocked):
            writer.begin(details)

        with pytest.raises(OperationStateBlocked):
            writer.finish(True, {})

        assert list(writer.directory.iterdir()) == []


def test_existing_record_never_overwritten(parent):
    with SyntheticOperationState(parent, "collision") as writer:
        record = writer.directory / "incomplete.json"
        record.write_bytes(b"existing evidence")

        with pytest.raises(FileExistsError):
            writer.begin({})

        assert record.read_bytes() == b"existing evidence"

        with pytest.raises(OperationStateBlocked):
            writer.finish(True, {})


def test_begin_file_sync_failure(parent, monkeypatch):
    with SyntheticOperationState(parent, "begin-sync") as writer:

        def failed_sync(fd):
            raise OSError("injected fsync failure")

        with monkeypatch.context() as patch:
            patch.setattr(os, "fsync", failed_sync)

            with pytest.raises(OSError):
                writer.begin({})

        assert (writer.directory / "incomplete.json").exists()

        with pytest.raises(OperationStateBlocked):
            writer.finish(True, {})

        assert not (writer.directory / "complete.json").exists()


def test_terminal_directory_sync_failure(parent, monkeypatch):
    with SyntheticOperationState(parent, "terminal-sync") as writer:
        writer.begin({})

        def failed_sync(fd):
            raise OSError("injected directory sync failure")

        with monkeypatch.context() as patch:
            patch.setattr(state, "_sync_directory", failed_sync)

            with pytest.raises(OSError):
                writer.finish(True, {})

        # A visible terminal file is not proof of durable success.
        assert (writer.directory / "complete.json").exists()
        assert (writer.directory / "incomplete.json").exists()

        with pytest.raises(OperationStateBlocked):
            writer.finish(False, {})

        assert not (writer.directory / "failed.json").exists()


def test_closed_writer_blocks_publication(parent):
    writer = SyntheticOperationState(parent, "closed")
    writer.close()

    with pytest.raises(OperationStateBlocked):
        writer.begin({})

    assert list(writer.directory.iterdir()) == []
