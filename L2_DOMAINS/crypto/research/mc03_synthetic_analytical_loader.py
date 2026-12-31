"""Exercise the shared loader with in-memory synthetic Parquet and read charges.

Run only in an isolated process. The adapter replaces the loader's Parquet
interface for the duration of the context. It never opens source paths.
"""

from contextlib import contextmanager
import os
from pathlib import Path
import stat
from threading import Lock
from types import SimpleNamespace

from mc03_synthetic_read_budget import SyntheticBudgetStream, SyntheticReadBudget
from mc03_synthetic_reservation import SyntheticReservationClient
from mc03_bounded_file_reader import BoundedFileReader


ANALYTICAL_WORKER_READ_BYTES = 512 * 1024 * 1024
ANALYTICAL_TOTAL_READ_BYTES = 48 * ANALYTICAL_WORKER_READ_BYTES
_adapter_lock = Lock()


@contextmanager
def synthetic_analytical_reads(client, worker_id, fixtures):
    """Reserve one full worker allowance before exposing synthetic reads.

    The reservation owner must provision the 24 GiB cumulative allowance
    and authorize the worker identities. Charges survive errors.
    """
    if type(client) is not SyntheticReservationClient:
        raise ValueError("synthetic reservation client required")
    if type(fixtures) is not dict or not fixtures or any(
        not isinstance(path, Path) or type(data) is not bytes
        for path, data in fixtures.items()
    ):
        raise ValueError("synthetic path to bytes mapping required")
    from L1_CORE.market_data_platform.research import (
        run_trade_flow_vs_momentum_screen as runner,
    )
    import pyarrow as pa
    import pyarrow.parquet as pq

    if not _adapter_lock.acquire(blocking=False):
        raise RuntimeError("synthetic loader adapter already active")
    original = runner.pq
    try:
        reserved, remaining = client.snapshot()
        if reserved + remaining != ANALYTICAL_TOTAL_READ_BYTES:
            raise ValueError("incorrect analytical cumulative allowance")
        client.reserve(worker_id, ANALYTICAL_WORKER_READ_BYTES)
        budget = SyntheticReadBudget(ANALYTICAL_WORKER_READ_BYTES)

        def read_table(path, *, columns):
            key = Path(path)
            if key not in fixtures:
                raise OSError("path outside synthetic fixture mapping")
            with pa.PythonFile(SyntheticBudgetStream(fixtures[key], budget), mode="r") as stream:
                return pq.read_table(stream, columns=columns, use_threads=False)

        runner.pq = SimpleNamespace(read_table=read_table)
        yield budget
    finally:
        runner.pq = original
        _adapter_lock.release()


@contextmanager
def synthetic_file_analytical_reads(client, worker_id, root, identities):
    """Use pinned files in a private generated fixture through the shared loader."""
    root = Path(root)
    if (
        not root.is_absolute() or root.resolve(strict=True) != root
        or root.stat().st_uid != os.getuid()
        or stat.S_IMODE(root.stat().st_mode) != 0o700
        or not (root / ".mc03-synthetic-fixture").is_file()
        or type(client) is not SyntheticReservationClient
        or type(identities) is not dict or not identities
    ):
        raise ValueError("private synthetic fixture required")
    from L1_CORE.market_data_platform.research import (
        run_trade_flow_vs_momentum_screen as runner,
    )
    import pyarrow as pa
    import pyarrow.parquet as pq

    if not _adapter_lock.acquire(blocking=False):
        raise RuntimeError("synthetic loader adapter already active")
    original = runner.pq
    root_fd = None
    try:
        reserved, remaining = client.snapshot()
        if reserved + remaining != ANALYTICAL_TOTAL_READ_BYTES:
            raise ValueError("incorrect analytical cumulative allowance")
        client.reserve(worker_id, ANALYTICAL_WORKER_READ_BYTES)
        budget = SyntheticReadBudget(ANALYTICAL_WORKER_READ_BYTES)
        root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)

        def read_table(path, *, columns):
            path = Path(path)
            if path not in identities:
                raise OSError("path outside synthetic fixture manifest")
            relative = path.relative_to(root)
            with pa.PythonFile(
                BoundedFileReader(root_fd, relative, identities[path], budget),
                mode="r",
            ) as stream:
                return pq.read_table(stream, columns=columns, use_threads=False)

        runner.pq = SimpleNamespace(read_table=read_table)
        yield budget
    finally:
        runner.pq = original
        if root_fd is not None:
            os.close(root_fd)
        _adapter_lock.release()
