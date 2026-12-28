"""Observational inspection of synthetic operation evidence.

No recovery clearance, retry permission, historical authorization
or confirmation of prior publication durability.
"""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat

from mc03_synthetic_operation_state import (
    SCHEMA,
    MAX_RECORD_BYTES,
)


_ALLOWED = {
    "incomplete.json": "INCOMPLETE",
    "failed.json": "FAILED",
    "complete.json": "COMPLETE",
}


@dataclass(frozen=True)
class RecoveryObservation:
    classification: str
    records: tuple
    reason: str
    resume_authorized: bool = False
    retry_authorized: bool = False
    completion_confirmed: bool = False


def _unique_object(pairs):
    result = {}

    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")

        result[key] = value

    return result


def _reject_constant(value):
    raise ValueError("invalid JSON constant")


def _signature(info):
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _read_record(directory_fd, name, identity):
    flags = (
        os.O_RDONLY
        | os.O_NOFOLLOW
        | os.O_NONBLOCK
    )

    fd = os.open(name, flags, dir_fd=directory_fd)

    try:
        before = os.fstat(fd)

        if (
            not stat.S_ISREG(before.st_mode)
            or stat.S_IMODE(before.st_mode) != 0o600
            or before.st_uid != os.getuid()
            or before.st_nlink != 1
            or not 0 < before.st_size <= MAX_RECORD_BYTES
        ):
            raise ValueError("invalid record metadata")

        payload = bytearray()

        while len(payload) <= MAX_RECORD_BYTES:
            chunk = os.read(
                fd,
                min(
                    8192,
                    MAX_RECORD_BYTES + 1 - len(payload),
                ),
            )

            if not chunk:
                break

            payload.extend(chunk)

        after = os.fstat(fd)

        current = os.stat(
            name,
            dir_fd=directory_fd,
            follow_symlinks=False,
        )

        if (
            len(payload) != before.st_size
            or len(payload) > MAX_RECORD_BYTES
            or _signature(before) != _signature(after)
            or _signature(after) != _signature(current)
        ):
            raise ValueError("record changed during inspection")

        record = json.loads(
            payload.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )

        if (
            type(record) is not dict
            or set(record) != {
                "schema",
                "operation_id",
                "phase",
                "details",
            }
            or record["schema"] != SCHEMA
            or record["operation_id"] != identity
            or record["phase"] != _ALLOWED[name]
            or type(record["details"]) is not dict
        ):
            raise ValueError("invalid operation record")

        return record

    finally:
        os.close(fd)


def inspect_operation(directory):
    """Classify visible evidence without authorizing execution."""

    fd = None
    observed = []

    try:
        directory = Path(directory)

        if (
            not directory.is_absolute()
            or directory.resolve(strict=True) != directory
            or re.fullmatch(
                r"[A-Za-z0-9_-]{1,64}",
                directory.name,
            ) is None
        ):
            raise ValueError("invalid operation directory path")

        fd = os.open(
            directory,
            os.O_RDONLY
            | os.O_DIRECTORY
            | os.O_NOFOLLOW,
        )

        before = os.fstat(fd)

        if (
            not stat.S_ISDIR(before.st_mode)
            or stat.S_IMODE(before.st_mode) != 0o700
            or before.st_uid != os.getuid()
        ):
            raise ValueError("invalid directory metadata")

        names = set()

        with os.scandir(fd) as entries:
            for entry in entries:
                if entry.name not in _ALLOWED:
                    raise ValueError("unexpected operation artifact")

                names.add(entry.name)

        for name in sorted(names):
            _read_record(fd, name, directory.name)
            observed.append(name)

        after = os.fstat(fd)
        current = directory.stat(follow_symlinks=False)

        if (
            _signature(before) != _signature(after)
            or _signature(after) != _signature(current)
        ):
            raise ValueError("directory changed during inspection")

        if not names:
            classification = "EMPTY_UNCONFIRMED"

        elif "incomplete.json" not in names:
            raise ValueError("missing initial evidence")

        elif {
            "failed.json",
            "complete.json",
        }.issubset(names):
            raise ValueError("contradictory terminal evidence")

        elif "complete.json" in names:
            classification = "COMPLETE_UNCONFIRMED"

        elif "failed.json" in names:
            classification = "FAILED_UNCONFIRMED"

        else:
            classification = "INCOMPLETE"

        return RecoveryObservation(
            classification=classification,
            records=tuple(observed),
            reason="observational evidence only",
        )

    except Exception as exc:
        return RecoveryObservation(
            classification="BLOCKED_UNCERTAIN",
            records=tuple(observed),
            reason=type(exc).__name__,
        )

    finally:
        if fd is not None:
            os.close(fd)
