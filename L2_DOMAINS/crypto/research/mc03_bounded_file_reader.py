"""Bounded file streams for the LRS3 integration prototype.

Callers supply a pinned file identity. Opening a stream is an explicit
operation. This module provides no historical execution entry point.
"""

import io
import os
from pathlib import Path
import stat


class FileIdentityError(OSError):
    pass


def file_identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


class BoundedFileReader(io.RawIOBase):
    """Charge every pread to a shared budget, including repeated ranges."""

    def __init__(self, root_fd, relative, expected_identity, budget):
        super().__init__()
        self._fd = None
        self._offset = 0
        self._budget = budget
        parts = Path(relative).parts
        if (
            not parts or Path(relative).is_absolute()
            or any(part in (".", "..") for part in parts)
        ):
            raise ValueError("relative file path required")
        directory = os.dup(root_fd)
        try:
            for part in parts[:-1]:
                next_fd = os.open(
                    part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                    dir_fd=directory,
                )
                os.close(directory)
                directory = next_fd
            fd = os.open(
                parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                dir_fd=directory,
            )
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or file_identity(info) != expected_identity:
                    raise FileIdentityError("file identity mismatch")
                self._identity = expected_identity
                self._size = info.st_size
                self._fd = fd
            except BaseException:
                os.close(fd)
                raise
        finally:
            os.close(directory)

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        self._checkClosed()
        return self._offset

    def seek(self, offset, whence=io.SEEK_SET):
        self._checkClosed()
        if whence == io.SEEK_SET:
            position = offset
        elif whence == io.SEEK_CUR:
            position = self._offset + offset
        elif whence == io.SEEK_END:
            position = self._size + offset
        else:
            raise ValueError("invalid seek mode")
        if position < 0:
            raise ValueError("negative seek")
        self._offset = position
        return position

    def read(self, size=-1):
        self._checkClosed()
        remaining = max(0, self._size - self._offset)
        if size is None or size == -1:
            size = remaining
        if type(size) is not int or size < 0:
            raise ValueError("invalid read size")
        size = min(size, remaining)
        self._budget.charge(size)
        if file_identity(os.fstat(self._fd)) != self._identity:
            raise FileIdentityError("file changed before read")
        data = os.pread(self._fd, size, self._offset)
        if len(data) != size or file_identity(os.fstat(self._fd)) != self._identity:
            raise FileIdentityError("file changed during read")
        self._offset += len(data)
        return data

    def readinto(self, buffer):
        view = memoryview(buffer).cast("B")
        data = self.read(len(view))
        view[:len(data)] = data
        return len(data)

    def close(self):
        if self._fd is not None:
            fd, self._fd = self._fd, None
            os.close(fd)
        super().close()
