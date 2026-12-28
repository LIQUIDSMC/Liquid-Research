"""Synthetic-only durable operation evidence.

No recovery clearance, automatic retry, historical authorization
or production integration. Records are append-only through this API.
"""

import json
import os
from pathlib import Path
import re
import stat


SCHEMA = "mc03-synthetic-operation-v1"
MAX_RECORD_BYTES = 65536

_IDENTITY = re.compile(r"[A-Za-z0-9_-]{1,64}")


class OperationStateBlocked(RuntimeError):
    """Operation evidence could not be established safely."""


def _encode(record):
    try:
        payload = (
            json.dumps(
                record,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            ) + "\n"
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise OperationStateBlocked(
            "invalid operation record"
        ) from exc

    if len(payload) > MAX_RECORD_BYTES:
        raise OperationStateBlocked(
            "operation record exceeds synthetic limit"
        )

    return payload


def _sync_directory(fd):
    os.fsync(fd)


def _publish_exclusive(directory_fd, name, payload):
    flags = (
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | os.O_NOFOLLOW
    )

    fd = os.open(
        name, flags, 0o600, dir_fd=directory_fd
    )

    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())

        _sync_directory(directory_fd)

    except BaseException:
        # Retain partial or uncertain evidence.
        # Never delete, overwrite or retry publication.
        raise


class SyntheticOperationState:
    """Single-owner, single-use synthetic evidence writer."""

    def __init__(self, parent, operation_id):
        if (
            type(operation_id) is not str
            or _IDENTITY.fullmatch(operation_id) is None
        ):
            raise OperationStateBlocked(
                "invalid synthetic operation identity"
            )

        parent = Path(parent)

        if not parent.is_absolute():
            raise OperationStateBlocked(
                "operation parent must be absolute"
            )

        if parent.resolve(strict=True) != parent:
            raise OperationStateBlocked(
                "operation parent must be canonical"
            )

        self.operation_id = operation_id
        self.directory = parent / operation_id
        self._fd = None
        self._started = False
        self._terminal = False
        self._blocked = False
        self._used = False

        flags = (
            os.O_RDONLY
            | os.O_DIRECTORY
            | os.O_NOFOLLOW
        )

        parent_fd = os.open(parent, flags)

        try:
            os.mkdir(
                operation_id,
                mode=0o700,
                dir_fd=parent_fd,
            )

            self._fd = os.open(
                operation_id,
                flags,
                dir_fd=parent_fd,
            )

            info = os.fstat(self._fd)

            if (
                not stat.S_ISDIR(info.st_mode)
                or stat.S_IMODE(info.st_mode) != 0o700
                or info.st_uid != os.getuid()
            ):
                raise OperationStateBlocked(
                    "invalid operation directory"
                )

            _sync_directory(parent_fd)

        except BaseException:
            self.close()
            raise

        finally:
            os.close(parent_fd)

    def _publish(self, phase, details):
        if self._fd is None or self._blocked:
            raise OperationStateBlocked(
                "operation evidence writer unavailable"
            )

        if type(details) is not dict:
            raise OperationStateBlocked(
                "invalid operation details"
            )

        record = {
            "schema": SCHEMA,
            "operation_id": self.operation_id,
            "phase": phase,
            "details": details,
        }

        try:
            payload = _encode(record)

            _publish_exclusive(
                self._fd,
                phase.lower() + ".json",
                payload,
            )

        except BaseException:
            self._blocked = True
            raise

    def begin(self, details):
        if self._used or self._terminal:
            raise OperationStateBlocked(
                "operation already initialized"
            )

        self._used = True
        self._publish("INCOMPLETE", details)
        self._started = True

    def finish(self, successful, details):
        if type(successful) is not bool:
            raise OperationStateBlocked(
                "invalid terminal status"
            )

        if (
            not self._started
            or self._terminal
            or self._blocked
        ):
            raise OperationStateBlocked(
                "terminal publication blocked"
            )

        self._terminal = True

        phase = "COMPLETE" if successful else "FAILED"
        self._publish(phase, details)

    def close(self):
        if self._fd is not None:
            fd = self._fd
            self._fd = None
            os.close(fd)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()
