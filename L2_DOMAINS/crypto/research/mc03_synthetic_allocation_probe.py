"""Bounded synthetic filesystem probe. No historical or production paths."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time


def _sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _capacity(path):
    info = os.statvfs(path)
    return {
        "available_bytes": info.f_bavail * info.f_frsize,
        "available_inodes": info.f_favail,
    }


def _worker(root, index):
    # The third worker leaves a durable partial file and exits unsuccessfully.
    size = 65536 if index == 2 else 1048576
    temporary = root / f"worker-{index}.tmp"
    with temporary.open("xb") as stream:
        stream.write(b"x" * size)
        stream.flush()
        os.fsync(stream.fileno())
    if index != 2:
        os.link(temporary, root / f"worker-{index}.bin", follow_symlinks=False)
    _sync_directory(root)
    return 7 if index == 2 else 0


def _measure(root):
    unique = {}
    path_logical = 0
    path_allocated = 0
    for path in sorted(root.iterdir()):
        info = path.lstat()
        if not path.is_file() or path.is_symlink():
            raise RuntimeError("unexpected probe entry")
        key = (info.st_dev, info.st_ino)
        unique[key] = (info.st_size, info.st_blocks * 512)
        path_logical += info.st_size
        path_allocated += info.st_blocks * 512
    return {
        "path_logical_bytes": path_logical,
        "path_allocated_bytes": path_allocated,
        "unique_file_logical_bytes": sum(x[0] for x in unique.values()),
        "unique_file_allocated_bytes": sum(x[1] for x in unique.values()),
        "directory_allocated_bytes": root.stat().st_blocks * 512,
        "unique_file_inodes": len(unique),
    }


def run(parent):
    parent = Path(parent)
    if not parent.is_absolute() or parent.resolve(strict=True) != parent:
        raise ValueError("canonical absolute parent required")
    root = Path(tempfile.mkdtemp(prefix="lrs3-mc03-allocation-", dir=parent))
    before = _capacity(root)
    started = time.monotonic()
    read_fd, write_fd = os.pipe()
    children = []
    try:
        for index in range(3):
            pid = os.fork()
            if pid == 0:
                os.close(write_fd)
                try:
                    if os.read(read_fd, 1) != b"x":
                        os._exit(1)
                    os.close(read_fd)
                    os._exit(_worker(root, index))
                except BaseException:
                    os._exit(1)
            children.append(pid)
    finally:
        os.close(read_fd)
        os.write(write_fd, b"x" * len(children))
        os.close(write_fd)
    codes = [os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) for pid in children]
    _sync_directory(root)
    measured = _measure(root)
    if codes != [0, 0, 7]:
        raise RuntimeError(f"unexpected worker results: {codes}; retained at {root}")
    if measured["unique_file_inodes"] != 3 or measured["unique_file_logical_bytes"] != 2162688:
        raise RuntimeError(f"unexpected allocation fixture: {measured}; retained at {root}")
    report = {
        "scope": "synthetic-only",
        "root": str(root),
        "worker_exit_codes": codes,
        "elapsed_seconds": time.monotonic() - started,
        "capacity_before": before,
        "capacity_after": _capacity(root),
        "allocation_before_report": measured,
        "limitations": [
            "Concurrent fixture writers have separate names and no admission ledger.",
            "Allocation excludes the report and filesystem-wide metadata.",
            "Free-space snapshots include unrelated filesystem activity.",
            "No hard quota, historical budget or production safety is established.",
        ],
    }
    payload = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode()
    with (root / "probe-report.json").open("xb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    _sync_directory(root)
    return report, hashlib.sha256(payload).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent", required=True)
    args = parser.parse_args()
    report, digest = run(args.parent)
    print(json.dumps(report, indent=2, sort_keys=True))
    print("Report SHA-256:", digest)
