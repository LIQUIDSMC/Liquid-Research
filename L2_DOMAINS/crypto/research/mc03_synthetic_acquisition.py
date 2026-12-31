"""Local synthetic acquisition fixture. Accepts no source path."""

import hashlib
import os
from pathlib import Path
import stat
import tempfile
import time

from mc03_synthetic_operation_state import SyntheticOperationState
from mc03_synthetic_reservation import _SyntheticAdmissionOwner


_CHUNK = 64 * 1024
_SIZE = 8 * 1024 * 1024
_FIXTURE_ALLOCATION_LIMIT = 32 * 1024 * 1024


def _sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _allocated_bytes(root):
    """Count unique inodes, including directories, within the private fixture."""
    seen = set()
    total = 0

    def failed_walk(error):
        raise error

    for directory, dirs, files in os.walk(root, followlinks=False, onerror=failed_walk):
        for path in [Path(directory), *(Path(directory) / n for n in dirs + files)]:
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode):
                raise OSError("unexpected synthetic symlink")
            key = (info.st_dev, info.st_ino)
            if key not in seen:
                seen.add(key)
                total += info.st_blocks * 512
    return total


def run_synthetic_acquisition(parent, *, fail_after_bytes=None):
    """Create a new fixture and retain all outputs and reservations."""
    parent = Path(parent)
    if not parent.is_absolute() or parent.resolve(strict=True) != parent:
        raise ValueError("canonical private parent required")
    info = parent.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError("operator owned mode 0700 parent required")
    if fail_after_bytes is not None and (
        type(fail_after_bytes) is not int
        or not 0 < fail_after_bytes <= _SIZE
        or fail_after_bytes % _CHUNK
    ):
        raise ValueError("invalid synthetic failure point")

    deadline = time.monotonic() + 30

    def check_time():
        if time.monotonic() >= deadline:
            raise TimeoutError("synthetic acquisition deadline")

    root = Path(tempfile.mkdtemp(prefix="mc03-synthetic-copy-", dir=parent))
    _sync_directory(parent)

    def check_allocation(extra=0):
        check_time()
        if _allocated_bytes(root) + extra > _FIXTURE_ALLOCATION_LIMIT:
            raise OSError("synthetic allocation allowance exhausted")

    fixture = root / "fabricated.bin"
    check_allocation(_SIZE)
    with fixture.open("xb") as stream:
        chunk = bytes(range(256)) * (_CHUNK // 256)
        for _ in range(_SIZE // _CHUNK):
            check_time()
            stream.write(chunk)
        stream.flush()
        os.fsync(stream.fileno())
    _sync_directory(root)
    check_allocation()

    session = "synthetic-acquisition"
    owner = _SyntheticAdmissionOwner.provision(
        root, "reservations", _SIZE, session,
        [{"session_id": session, "attempt_id": "copy",
          "allowance": _SIZE, "original_attempt_id": None}],
    )
    with SyntheticOperationState(root, "operation") as state:
        state.begin({
            "scope": "synthetic-only", "copy_allowance": _SIZE,
            "destination_read_allowance": _SIZE,
            "fixture_allocation_limit": _FIXTURE_ALLOCATION_LIMIT,
            "deadline_seconds": 30, "historical_execution_authorized": False,
        })
        try:
            check_allocation(_SIZE)
            owner._reserve("copy", _SIZE)
            check_allocation(_SIZE)
            digest = hashlib.sha256()
            copied = 0
            verified = 0
            temporary = root / "copy.tmp"
            with fixture.open("rb") as reader, temporary.open("xb") as writer:
                while copied < _SIZE:
                    check_allocation()
                    data = reader.read(min(_CHUNK, _SIZE - copied))
                    if not data:
                        raise OSError("short synthetic source")
                    digest.update(data)
                    writer.write(data)
                    copied += len(data)
                    if fail_after_bytes is not None and copied >= fail_after_bytes:
                        writer.flush()
                        os.fsync(writer.fileno())
                        raise OSError("injected synthetic copy failure")
                writer.flush()
                os.fsync(writer.fileno())
            _sync_directory(root)
            check_allocation()
            verify = hashlib.sha256()
            with temporary.open("rb") as reader:
                while verified < _SIZE:
                    check_time()
                    data = reader.read(min(_CHUNK, _SIZE - verified))
                    if not data:
                        raise OSError("short synthetic destination")
                    verify.update(data)
                    verified += len(data)
            if digest.digest() != verify.digest():
                raise OSError("synthetic digest mismatch")
            check_time()
            os.link(temporary, root / "copy.bin", follow_symlinks=False)
            _sync_directory(root)
            check_allocation()
            result = {
                "scope": "synthetic-only", "root": str(root),
                "copied_bytes": copied, "verified_bytes": verified,
                "fixture_allocated_bytes": _allocated_bytes(root),
                "sha256": digest.hexdigest(), "reserved_bytes": owner._snapshot()[0],
                "historical_execution_authorized": False,
            }
            check_allocation(65536)
        except BaseException as error:
            category = (
                "timeout" if isinstance(error, TimeoutError)
                else "io" if isinstance(error, OSError)
                else "interrupted" if not isinstance(error, Exception)
                else "unexpected"
            )
            try:
                state.finish(False, {
                    "scope": "synthetic-only",
                    "failure_category": category,
                    "historical_execution_authorized": False,
                })
            except BaseException:
                error.add_note("Failure evidence publication was uncertain")
            raise
        state.finish(True, result)
    return result
