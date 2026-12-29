"""Bounded metadata-only inventory primitive for the declared MC03 scope.

This module has no CLI, historical launcher, evidence publisher, or approved
historical numerical budget. Calling it on production data requires a separate
reviewed operation contract and explicit authorization. It never opens files.
"""

from dataclasses import dataclass
from contextlib import ExitStack
from datetime import date, timedelta
import math
import os
from pathlib import Path
import stat
import time
import uuid


def _dates(first, last):
    start = date.fromisoformat(first)
    end = date.fromisoformat(last)
    return tuple(
        (start + timedelta(days=offset)).isoformat()
        for offset in range((end - start).days + 1)
    )


REQUIRED_PARTITIONS = (
    *_dates("2026-07-21", "2026-08-10"),
    *_dates("2026-08-25", "2026-08-31"),
)

# Candidate stop limits for this prototype, not approved historical budgets.
MAX_PROTOTYPE_PATHS = 250_000
MAX_PROTOTYPE_LOGICAL_BYTES = 1_100_000_000
MAX_PROTOTYPE_SECONDS = 1_800


class InventoryIncomplete(RuntimeError):
    """No complete inventory result may be used after a failed scan."""

    def __init__(self, message, *, reason="unspecified", partition_date=None, errno=None):
        super().__init__(message)
        self.reason = reason
        self.partition_date = partition_date
        self.errno = errno


@dataclass(frozen=True)
class InventoryLimits:
    max_paths: int
    max_logical_bytes: int
    max_seconds: float

    def validate(self):
        if (
            type(self.max_paths) is not int
            or not 0 < self.max_paths <= MAX_PROTOTYPE_PATHS
        ):
            raise ValueError("invalid path limit")
        if (
            type(self.max_logical_bytes) is not int
            or not 0 < self.max_logical_bytes <= MAX_PROTOTYPE_LOGICAL_BYTES
        ):
            raise ValueError("invalid logical-byte limit")
        if (
            type(self.max_seconds) not in (int, float)
            or not math.isfinite(self.max_seconds)
            or not 0 < self.max_seconds <= MAX_PROTOTYPE_SECONDS
        ):
            raise ValueError("invalid time limit")


@dataclass(frozen=True)
class InventoryObservation:
    partitions: tuple
    paths: int
    logical_bytes: int
    elapsed_seconds: float
    multiply_linked_paths: int


def _signature(info):
    return (
        info.st_dev,
        info.st_ino,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _check_name(name):
    if type(name) is not str or len(name) != 44 or not name.endswith(".parquet"):
        raise InventoryIncomplete("unexpected partition entry name", reason="unexpected_name")
    try:
        valid = str(uuid.UUID(name[:-8])) + ".parquet" == name
    except ValueError:
        valid = False
    if not valid:
        raise InventoryIncomplete("unexpected partition entry name", reason="unexpected_name")


def scan_metadata(root, limits, *, clock=time.monotonic):
    """Inspect only metadata in 28 allowlisted directories, without file opens.

    The caller must retain INCOMPLETE evidence on any exception. Directory
    signature checks detect some concurrent changes, not a stable snapshot or
    source-content integrity. Path-based logical bytes count hard links twice.
    """
    if type(limits) is not InventoryLimits:
        raise ValueError("invalid inventory limits")
    limits.validate()
    if not callable(clock):
        raise ValueError("invalid clock")
    path = Path(root)
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ValueError("root must be an absolute path without symlinks")

    started = clock()
    if not math.isfinite(started):
        raise ValueError("invalid clock value")
    deadline = started + limits.max_seconds

    def tick():
        current = clock()
        if not math.isfinite(current) or current >= deadline:
            raise InventoryIncomplete("inventory deadline exceeded", reason="deadline_exceeded", partition_date=partition_date)
        return current

    total_paths = total_bytes = linked = 0
    partitions = []
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    partition_date = None

    try:
        with ExitStack() as root_stack:
            root_fd = os.open(path, directory_flags)
            root_stack.callback(os.close, root_fd)
            for partition_date in REQUIRED_PARTITIONS:
                tick()
                with ExitStack() as partition_stack:
                    partition_fd = os.open(
                        "date=" + partition_date, directory_flags, dir_fd=root_fd
                    )
                    partition_stack.callback(os.close, partition_fd)
                    before = _signature(os.fstat(partition_fd))
                    count = logical = 0
                    with os.scandir(partition_fd) as entries:
                        for entry in entries:
                            tick()
                            _check_name(entry.name)
                            info = entry.stat(follow_symlinks=False)
                            if not stat.S_ISREG(info.st_mode) or info.st_nlink < 1:
                                raise InventoryIncomplete("nonregular source entry", reason="nonregular_entry", partition_date=partition_date)
                            if info.st_size < 0:
                                raise InventoryIncomplete("invalid source size", reason="invalid_size", partition_date=partition_date)
                            if total_paths >= limits.max_paths:
                                raise InventoryIncomplete("inventory path limit exceeded", reason="path_limit", partition_date=partition_date)
                            if info.st_size > limits.max_logical_bytes - total_bytes:
                                raise InventoryIncomplete("inventory logical-byte limit exceeded", reason="byte_limit", partition_date=partition_date)
                            count += 1
                            logical += info.st_size
                            total_paths += 1
                            total_bytes += info.st_size
                            linked += int(info.st_nlink > 1)
                    tick()
                    if _signature(os.fstat(partition_fd)) != before:
                        raise InventoryIncomplete("partition changed during inventory", reason="partition_changed", partition_date=partition_date)
                    partitions.append((partition_date, count, logical))
            ended = tick()
    except InventoryIncomplete as exc:
        if exc.partition_date is None:
            exc.partition_date = partition_date
        raise
    except (OSError, ValueError) as exc:
        raise InventoryIncomplete("inventory metadata access failed", reason="metadata_access", partition_date=partition_date, errno=getattr(exc, "errno", None)) from exc

    return InventoryObservation(
        partitions=tuple(partitions),
        paths=total_paths,
        logical_bytes=total_bytes,
        elapsed_seconds=ended - started,
        multiply_linked_paths=linked,
    )
