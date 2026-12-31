"""Measure a bounded local synthetic copy in a new private directory."""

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


def run(parent):
    parent = Path(parent)
    if not parent.is_absolute() or parent.resolve(strict=True) != parent:
        raise ValueError("canonical absolute parent required")
    root = Path(tempfile.mkdtemp(prefix="lrs3-mc03-transfer-", dir=parent))
    chunk = bytes(range(256)) * 4096
    source = root / "synthetic-source.bin"
    with source.open("xb") as stream:
        for _ in range(8):
            stream.write(chunk)
        stream.flush()
        os.fsync(stream.fileno())
    _sync_directory(root)

    started = time.monotonic()
    digest = hashlib.sha256()
    temporary = root / "copy.tmp"
    with source.open("rb") as reader, temporary.open("xb") as writer:
        while data := reader.read(len(chunk)):
            digest.update(data)
            writer.write(data)
        writer.flush()
        os.fsync(writer.fileno())
    os.link(temporary, root / "copy.bin")
    _sync_directory(root)
    copy_seconds = time.monotonic() - started

    started = time.monotonic()
    check = hashlib.sha256()
    with (root / "copy.bin").open("rb") as stream:
        while data := stream.read(len(chunk)):
            check.update(data)
    verify_seconds = time.monotonic() - started
    if check.digest() != digest.digest():
        raise RuntimeError("synthetic copy digest mismatch")

    with (root / "failed.tmp").open("xb") as stream:
        stream.write(chunk)
        stream.flush()
        os.fsync(stream.fileno())
    _sync_directory(root)
    unique = {}
    for path in root.iterdir():
        info = path.stat()
        unique[(info.st_dev, info.st_ino)] = (info.st_size, info.st_blocks * 512)
    report = {
        "scope": "synthetic-local-only",
        "root": str(root),
        "payload_bytes": 8 * len(chunk),
        "partial_bytes": len(chunk),
        "copy_seconds": copy_seconds,
        "destination_verify_seconds": verify_seconds,
        "sha256": digest.hexdigest(),
        "unique_file_inodes": len(unique),
        "unique_file_logical_bytes": sum(v[0] for v in unique.values()),
        "unique_file_allocated_bytes": sum(v[1] for v in unique.values()),
        "directory_allocated_bytes": root.stat().st_blocks * 512,
    }
    raw = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode()
    with (root / "report.json").open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    _sync_directory(root)
    return report


if __name__ == "__main__":
    import sys
    print(json.dumps(run(sys.argv[1]), indent=2, sort_keys=True))
