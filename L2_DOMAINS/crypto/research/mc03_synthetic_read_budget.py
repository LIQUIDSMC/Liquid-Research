"""Requested read accounting for in-memory synthetic Parquet fixtures."""

import io
from threading import Lock


class ReadBudgetExceeded(OSError):
    pass


class SyntheticReadBudget:
    """Charge requested bytes before reads. Seeks and failures never refund."""

    def __init__(self, limit):
        if type(limit) is not int or limit <= 0:
            raise ValueError("positive integer read limit required")
        self.limit = limit
        self._requested = 0
        self._lock = Lock()

    @property
    def requested(self):
        with self._lock:
            return self._requested

    def charge(self, size):
        if type(size) is not int or size < 0:
            raise ValueError("invalid read size")
        with self._lock:
            if size > self.limit - self._requested:
                raise ReadBudgetExceeded("synthetic requested read limit exceeded")
            self._requested += size


class SyntheticBudgetStream(io.RawIOBase):
    """A seekable stream over generated memory bytes with a shared budget."""

    def __init__(self, data, budget):
        super().__init__()
        if type(data) is not bytes or type(budget) is not SyntheticReadBudget:
            raise ValueError("synthetic bytes and budget required")
        self._stream = io.BytesIO(data)
        self._size = len(data)
        self._budget = budget

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        self._checkClosed()
        return self._stream.tell()

    def seek(self, offset, whence=io.SEEK_SET):
        self._checkClosed()
        return self._stream.seek(offset, whence)

    def read(self, size=-1):
        self._checkClosed()
        if size is None or size == -1:
            size = max(0, self._size - self._stream.tell())
        if type(size) is not int or size < 0:
            raise ValueError("invalid read size")
        self._budget.charge(size)
        return self._stream.read(size)

    def readinto(self, buffer):
        view = memoryview(buffer).cast("B")
        data = self.read(len(view))
        view[:len(data)] = data
        return len(data)

    def close(self):
        self._stream.close()
        super().close()
