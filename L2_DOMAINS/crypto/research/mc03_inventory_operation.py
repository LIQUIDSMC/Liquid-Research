"""One-off MC03 metadata inventory launcher; no historical run is approved.

An owner decision outside this program must approve the exact authorization
record before anyone invokes this launcher on Pi3. The record is an operator
attestation, not a cryptographic proof of owner approval. No automatic retry.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import pwd
import re
import secrets
import socket
import stat
import subprocess
import sys
import time

from mc03_metadata_inventory import (
    InventoryIncomplete,
    InventoryLimits,
    InventoryObservation,
    REQUIRED_PARTITIONS,
    scan_metadata,
)


SCHEMA = "lrs3-mc03-metadata-inventory-v1"
AUTH_SCHEMA = "lrs3-mc03-metadata-inventory-authorization-v1"
SOURCE_ROOT = Path("/mnt/lrs001/data/market_data_platform/canonical/trades")
RETENTION_ROOT = Path("/home/kristo/lrs3-mc03-metadata-inventory-v2")
HOST = "liquid-pi"
MAX_AUTH_BYTES = 16_384
MAX_RECORD_BYTES = 65_536
# Candidate one-off output safeguards; no historical approval is implied.
MAX_OUTPUT_ALLOCATED_BYTES = 1_048_576
MIN_AVAILABLE_BYTES = 1_073_741_824
MIN_FREE_INODES = 8
PUBLICATION_MARGIN_BYTES = 65_536
SOURCE_FILES = (
    "L2_DOMAINS/crypto/research/mc03_metadata_inventory.py",
    "L2_DOMAINS/crypto/research/mc03_inventory_operation.py",
)
_ID = re.compile(r"[0-9a-f]{32}\Z")
_COMMIT = re.compile(r"[0-9a-f]{40}\Z")
_SHA = re.compile(r"[0-9a-f]{64}\Z")
_DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


class OperationBlocked(RuntimeError):
    """The attempt cannot safely proceed or claim completion."""


def _utc(value):
    if type(value) is not str or not value.endswith("Z"):
        raise OperationBlocked("invalid UTC window")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise OperationBlocked("invalid UTC window") from exc
    if parsed.utcoffset().total_seconds() != 0:
        raise OperationBlocked("invalid UTC window")
    return parsed


def _now_utc():
    return datetime.now(timezone.utc)


def _timestamp():
    return _now_utc().isoformat(timespec="microseconds").replace("+00:00", "Z")


def _read_authorization(path):
    path = Path(path)
    if not path.is_absolute():
        raise OperationBlocked("authorization path must be absolute")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OperationBlocked("authorization is not a regular file")
        data = os.read(fd, MAX_AUTH_BYTES + 1)
    finally:
        os.close(fd)
    if len(data) > MAX_AUTH_BYTES:
        raise OperationBlocked("authorization record too large")
    try:
        record = json.loads(data)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OperationBlocked("invalid authorization JSON") from exc
    if type(record) is not dict:
        raise OperationBlocked("invalid authorization record")
    return record


def _identity():
    """Pin both source files to the checked-out commit, without network access."""
    repo = Path(__file__).resolve(strict=True).parents[3]
    if Path(scan_metadata.__code__.co_filename).resolve(strict=True) != repo / SOURCE_FILES[0]:
        raise OperationBlocked("scanner import differs from pinned source")
    try:
        commit = subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            stderr=subprocess.DEVNULL,
            timeout=10,
        ).decode("ascii").strip()
        if _COMMIT.fullmatch(commit) is None:
            raise OperationBlocked("invalid implementation commit")
        digests = {}
        for relative in SOURCE_FILES:
            current = (repo / relative).read_bytes()
            committed = subprocess.check_output(
                ["git", "-C", str(repo), "show", f"{commit}:{relative}"],
                stderr=subprocess.DEVNULL,
                timeout=10,
            )
            if current != committed:
                raise OperationBlocked("implementation differs from commit")
            digests[relative] = hashlib.sha256(current).hexdigest()
        return {"implementation_commit": commit, "source_sha256": digests}
    except (OSError, subprocess.SubprocessError, UnicodeError) as exc:
        raise OperationBlocked("cannot pin implementation identity") from exc


def _validate_authorization(record, identity):
    expected = {
        "schema", "authorization_id", "owner_decision_reference", "host",
        "executor", "source_root", "receipt_dates", "retention_root",
        "limits", "implementation_commit", "source_sha256",
        "not_before_utc", "not_after_utc", "output_limits",
    }
    if set(record) != expected or record["schema"] != AUTH_SCHEMA:
        raise OperationBlocked("authorization schema mismatch")
    aid = record["authorization_id"]
    if type(aid) is not str or _ID.fullmatch(aid) is None:
        raise OperationBlocked("invalid authorization identifier")
    ref = record["owner_decision_reference"]
    if type(ref) is not str or not 1 <= len(ref) <= 256:
        raise OperationBlocked("missing owner decision reference")
    if (
        record["host"] != HOST
        or socket.gethostname() != HOST
        or record["executor"] != pwd.getpwuid(os.getuid()).pw_name
        or record["source_root"] != str(SOURCE_ROOT)
        or record["retention_root"] != str(RETENTION_ROOT)
        or record["receipt_dates"] != list(REQUIRED_PARTITIONS)
    ):
        raise OperationBlocked("operation scope mismatch")
    if (
        record["implementation_commit"] != identity["implementation_commit"]
        or record["source_sha256"] != identity["source_sha256"]
    ):
        raise OperationBlocked("implementation identity mismatch")
    raw_limits = record["limits"]
    if type(raw_limits) is not dict or set(raw_limits) != {
        "max_paths", "max_logical_bytes", "max_seconds"
    }:
        raise OperationBlocked("invalid limits record")
    limits = InventoryLimits(**raw_limits)
    try:
        limits.validate()
    except ValueError as exc:
        raise OperationBlocked("invalid stop limits") from exc
    raw_output = record["output_limits"]
    if (type(raw_output) is not dict
            or any(type(value) is not int for value in raw_output.values())
            or raw_output != {
        "max_allocated_bytes": MAX_OUTPUT_ALLOCATED_BYTES,
        "min_available_bytes": MIN_AVAILABLE_BYTES,
        "min_free_inodes": MIN_FREE_INODES,
    }):
        raise OperationBlocked("output limits mismatch")
    window_start = _utc(record["not_before_utc"])
    window_end = _utc(record["not_after_utc"])
    if window_start >= window_end:
        raise OperationBlocked("invalid authorization window")
    now = _now_utc()
    if not window_start <= now < window_end:
        raise OperationBlocked("outside authorization window")
    return limits


def _encode(record):
    try:
        payload = (json.dumps(record, sort_keys=True, separators=(",", ":"),
                              allow_nan=False) + "\n").encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise OperationBlocked("invalid evidence record") from exc
    if len(payload) > MAX_RECORD_BYTES:
        raise OperationBlocked("evidence record too large")
    return payload


def _write_exclusive(directory_fd, name, payload):
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                 0o600, dir_fd=directory_fd)
    try:
        remaining = memoryview(payload)
        while remaining:
            written = os.write(fd, remaining)
            if written <= 0:
                raise OperationBlocked("evidence write failed")
            remaining = remaining[written:]
        os.fsync(fd)
    finally:
        os.close(fd)


class AttemptPublisher:
    """Single-root, append-only evidence; retain until separate owner decision.

    Free-space admission is cooperative. A non-cooperating writer using the
    same filesystem can consume space after a check; no filesystem quota is
    claimed. The fixed claim blocks concurrent launchers using this root.
    """

    def __init__(self, root, authorization_id):
        self._fd = None
        self._root_fd = None
        self._claim_fd = None
        self._started = False
        self._terminal = False
        self.path = None
        root = Path(root)
        if not root.is_absolute() or root.resolve(strict=True) != root:
            raise OperationBlocked("retention root must be canonical")
        root_fd = os.open(root, _DIR_FLAGS)
        self._root_fd = root_fd
        try:
            info = os.fstat(root_fd)
            if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
                raise OperationBlocked("retention root ownership or mode invalid")
            with os.scandir(root_fd) as entries:
                if next(entries, None) is not None:
                    raise OperationBlocked("one-off retention root is not empty")
            self._root_baseline_blocks = info.st_blocks
            self._check_free(MAX_OUTPUT_ALLOCATED_BYTES, 5)
            claim_fd = os.open(
                ".single-attempt-claim",
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                0o600,
                dir_fd=root_fd,
            )
            try:
                os.fsync(claim_fd)
            finally:
                os.close(claim_fd)
            os.fsync(root_fd)
            os.mkdir(authorization_id, 0o700, dir_fd=root_fd)
            claim_fd = os.open(authorization_id, _DIR_FLAGS, dir_fd=root_fd)
            self._claim_fd = claim_fd
            os.fsync(root_fd)
            attempt_name = "attempt-" + secrets.token_hex(16)
            os.mkdir(attempt_name, 0o700, dir_fd=claim_fd)
            self._fd = os.open(attempt_name, _DIR_FLAGS, dir_fd=claim_fd)
            os.fsync(claim_fd)
            self.path = root / authorization_id / attempt_name
            self._check_allocated(0)
        except FileExistsError as exc:
            self.close()
            raise OperationBlocked("authorization identifier already used") from exc
        except BaseException:
            self.close()
            raise

    def _capacity(self):
        v = os.fstatvfs(self._root_fd)
        if v.f_frsize <= 0 or v.f_bavail < 0 or v.f_favail < 0:
            raise OperationBlocked("unknown evidence filesystem capacity")
        if v.f_flag & getattr(os, "ST_RDONLY", 1):
            raise OperationBlocked("evidence filesystem is read-only")
        return v.f_bavail * v.f_frsize, v.f_favail, v.f_frsize

    def _check_free(self, additional_bytes, additional_inodes):
        available, free_inodes, _ = self._capacity()
        if (available < MIN_AVAILABLE_BYTES + additional_bytes
                or free_inodes < MIN_FREE_INODES + additional_inodes):
            raise OperationBlocked("evidence space or inode floor not met")

    def _allocated_bytes(self):
        root_growth = max(0, os.fstat(self._root_fd).st_blocks - self._root_baseline_blocks)
        blocks = root_growth + os.fstat(self._claim_fd).st_blocks + os.fstat(self._fd).st_blocks
        claim = os.stat(".single-attempt-claim", dir_fd=self._root_fd,
                        follow_symlinks=False)
        if not stat.S_ISREG(claim.st_mode):
            raise OperationBlocked("invalid one-off claim evidence")
        blocks += claim.st_blocks
        seen = set()
        with os.scandir(self._fd) as entries:
            for entry in entries:
                info = entry.stat(follow_symlinks=False)
                if not stat.S_ISREG(info.st_mode):
                    raise OperationBlocked("unexpected evidence entry")
                key = (info.st_dev, info.st_ino)
                if key not in seen:
                    seen.add(key)
                    blocks += info.st_blocks
        return blocks * 512

    def _check_allocated(self, additional_bytes):
        if self._allocated_bytes() + additional_bytes > MAX_OUTPUT_ALLOCATED_BYTES:
            raise OperationBlocked("evidence allocation allowance exceeded")

    def _publish(self, name, record):
        if self._fd is None:
            raise OperationBlocked("evidence publisher unavailable")
        payload = _encode(record)
        _, _, fragment = self._capacity()
        projected = ((len(payload) + fragment - 1) // fragment) * fragment
        projected += PUBLICATION_MARGIN_BYTES
        self._check_allocated(projected)
        self._check_free(projected, 1)
        temp_name = ".tmp-" + secrets.token_hex(16)
        _write_exclusive(self._fd, temp_name, payload)
        self._check_allocated(PUBLICATION_MARGIN_BYTES)
        self._check_free(PUBLICATION_MARGIN_BYTES, 0)
        # A hard-link publish is no-overwrite; retain the temporary evidence.
        os.link(temp_name, name, src_dir_fd=self._fd, dst_dir_fd=self._fd,
                follow_symlinks=False)
        os.fsync(self._fd)
        self._check_allocated(0)
        self._check_free(0, 0)

    def begin(self, record):
        if self._started or self._terminal:
            raise OperationBlocked("attempt already started")
        self._started = True
        self._publish("000-start.json", record)

    def finish(self, successful, record):
        if not self._started or self._terminal:
            raise OperationBlocked("terminal publication blocked")
        self._terminal = True
        name = "001-complete.json" if successful else "001-incomplete.json"
        self._publish(name, record)

    def close(self):
        for attr in ("_fd", "_claim_fd", "_root_fd"):
            fd = getattr(self, attr)
            if fd is not None:
                setattr(self, attr, None)
                os.close(fd)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()


def _validated_rows(observation, limits):
    if type(observation) is not InventoryObservation:
        raise OperationBlocked("invalid inventory observation")
    rows = []
    paths = logical = 0
    if len(observation.partitions) != len(REQUIRED_PARTITIONS):
        raise OperationBlocked("incomplete partition observation")
    for expected, item in zip(REQUIRED_PARTITIONS, observation.partitions):
        if (type(item) is not tuple or len(item) != 3 or item[0] != expected
                or type(item[1]) is not int or item[1] < 0
                or type(item[2]) is not int or item[2] < 0):
            raise OperationBlocked("invalid partition observation")
        paths += item[1]
        logical += item[2]
        rows.append({"receipt_date": expected, "path_count": item[1],
                     "path_based_logical_bytes": item[2]})
    if (type(observation.paths) is not int or observation.paths != paths
            or type(observation.logical_bytes) is not int
            or observation.logical_bytes != logical
            or paths > limits.max_paths or logical > limits.max_logical_bytes
            or type(observation.multiply_linked_paths) is not int
            or not 0 <= observation.multiply_linked_paths <= paths
            or type(observation.elapsed_seconds) not in (int, float)
            or not math.isfinite(observation.elapsed_seconds)
            or not 0 <= observation.elapsed_seconds < limits.max_seconds):
        raise OperationBlocked("invalid inventory totals")
    return rows


def _failure(exc):
    if isinstance(exc, InventoryIncomplete):
        reasons = {"unexpected_name", "nonregular_entry", "invalid_size", "path_limit",
                   "byte_limit", "partition_changed", "deadline_exceeded", "metadata_access"}
        reason = exc.reason if exc.reason in reasons else "unspecified"
        partition = exc.partition_date if exc.partition_date in REQUIRED_PARTITIONS else None
        error_number = exc.errno if type(exc.errno) is int and 0 < exc.errno < 4096 else None
        return {"error_class": "inventory_incomplete", "reason_code": reason,
                "receipt_date": partition, "os_errno": error_number,
                "diagnostic": "Inventory did not complete; no counts accepted"}
    elif isinstance(exc, ValueError):
        code = "invalid_input"
    elif isinstance(exc, OSError):
        code = "metadata_access_error"
    else:
        code = "operation_error"
    return {"error_class": code, "diagnostic": "Inventory did not complete; no counts accepted"}


def run_from_file(authorization_path, *, scanner=scan_metadata):
    """Run once on Pi3 only after an external, exact-scoped owner decision."""
    record = _read_authorization(authorization_path)
    identity = _identity()
    limits = _validate_authorization(record, identity)
    started = time.monotonic()
    deadline = started + limits.max_seconds
    with AttemptPublisher(RETENTION_ROOT, record["authorization_id"]) as publisher:
        common = {
            "schema": SCHEMA,
            "attempt_id": publisher.path.name,
            "authorization_id": record["authorization_id"],
            "owner_decision_reference": record["owner_decision_reference"],
            "host": HOST,
            "source_root": str(SOURCE_ROOT),
            "receipt_dates": list(REQUIRED_PARTITIONS),
            "retention_path": str(publisher.path),
            "implementation_commit": identity["implementation_commit"],
            "source_sha256": identity["source_sha256"],
            "limits": record["limits"],
            "output_limits": record["output_limits"],
        }
        publisher.begin({**common, "state": "INCOMPLETE", "utc": _timestamp(),
                         "elapsed_seconds": 0.0})
        try:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise OperationBlocked("operation deadline expired")
            scan_limits = InventoryLimits(limits.max_paths,
                                          limits.max_logical_bytes, remaining)
            observation = scanner(SOURCE_ROOT, scan_limits)
            rows = _validated_rows(observation, scan_limits)
            if time.monotonic() >= deadline:
                raise OperationBlocked("operation deadline expired")
            if _now_utc() >= _utc(record["not_after_utc"]):
                raise OperationBlocked("authorization window expired")
        except Exception as exc:
            publisher.finish(False, {**common, "state": "INCOMPLETE",
                                     "utc": _timestamp(),
                                     "elapsed_seconds": time.monotonic() - started,
                                     **_failure(exc)})
            raise OperationBlocked("inventory incomplete") from exc
        publisher.finish(True, {**common, "state": "COMPLETE",
                                "utc": _timestamp(),
                                "elapsed_seconds": time.monotonic() - started,
                                "scan_elapsed_seconds": observation.elapsed_seconds,
                                "partitions": rows, "total_paths": observation.paths,
                                "total_path_based_logical_bytes": observation.logical_bytes,
                                "multiply_linked_paths": observation.multiply_linked_paths,
                                "source_snapshot": "directory signatures only; not atomic or content identity"})
        return publisher.path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorization", required=True,
                        help="absolute path to separately owner-approved JSON record")
    args = parser.parse_args()
    try:
        print(run_from_file(args.authorization))
    except Exception:
        print("BLOCKED OR INCOMPLETE; inspect retained attempt evidence", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
