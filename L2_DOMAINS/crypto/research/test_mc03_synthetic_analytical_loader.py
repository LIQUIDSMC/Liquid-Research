"""Exercise the actual shared loader with generated Parquet only."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile

import pytest

from L1_CORE.market_data_platform.research import (
    pi5_loader_profiler as fixture,
    run_trade_flow_vs_momentum_screen as runner,
)
from mc03_synthetic_analytical_loader import (
    ANALYTICAL_TOTAL_READ_BYTES,
    ANALYTICAL_WORKER_READ_BYTES,
    synthetic_file_analytical_reads,
    synthetic_analytical_reads,
)
from mc03_bounded_file_reader import BoundedFileReader, FileIdentityError, file_identity
from mc03_synthetic_read_budget import ReadBudgetExceeded, SyntheticReadBudget
import mc03_synthetic_reservation as reservation


@pytest.mark.parametrize("file_backed", [False, True])
def test_loader_charges_both_passes(tmp_path, file_backed):
    parent = tmp_path / "private"
    parent.mkdir(mode=0o700)
    root = parent / "synthetic-trades"
    fixture.build_fixture(root, 6000, files_per_partition=2)
    fixtures = {p: p.read_bytes() for p in root.glob("date=*/*.parquet")}
    assert len(fixtures) == 6
    (root / ".mc03-synthetic-fixture").touch()
    identities = {path: file_identity(path.stat()) for path in fixtures}
    session = "synthetic-analytical-reads"
    manifest = [{
        "session_id": session, "attempt_id": "worker-0",
        "allowance": ANALYTICAL_WORKER_READ_BYTES, "original_attempt_id": None,
    }]
    with tempfile.TemporaryDirectory(prefix="mc03-reads-", dir="/tmp") as ipc:
        owner = reservation._SyntheticAdmissionOwner.provision(
            Path(ipc), "ledger", ANALYTICAL_TOTAL_READ_BYTES, session, manifest
        )
        endpoint = reservation._SyntheticAdmissionEndpoint(owner)
        endpoint._start()
        client = reservation.SyntheticReservationClient(
            endpoint.path, session, endpoint._token
        )

        def load():
            adapter = (
                synthetic_file_analytical_reads(client, "worker-0", root, identities)
                if file_backed
                else synthetic_analytical_reads(client, "worker-0", fixtures)
            )
            with adapter as budget:
                partitions = [(day, root / ("date=" + day)) for day in fixture.DATES]
                start, end = runner._day_bounds_ms(fixture.TARGET_DATE)
                count, _ = runner.count_target_rows(partitions, "BTC-USD", start, end)
                arrays = runner.load_instrument_day(
                    partitions, "BTC-USD", start, end, count
                )
                return count, len(arrays[0]), budget.requested

        try:
            with ThreadPoolExecutor(max_workers=1) as executor:
                result = executor.submit(load)
                assert endpoint._serve_one()  # snapshot
                assert endpoint._serve_one()  # reservation
                count, loaded, requested = result.result(timeout=30)
            assert count == loaded == 6000
            assert 0 < requested <= ANALYTICAL_WORKER_READ_BYTES
            assert owner._snapshot() == (
                ANALYTICAL_WORKER_READ_BYTES,
                ANALYTICAL_TOTAL_READ_BYTES - ANALYTICAL_WORKER_READ_BYTES,
            )
        finally:
            endpoint._close()


def test_file_identity_and_budget_fail_closed(tmp_path):
    path = tmp_path / "synthetic.bin"
    path.write_bytes(b"abcdef")
    identity = file_identity(path.stat())
    import os
    fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        budget = SyntheticReadBudget(4)
        with BoundedFileReader(fd, path.name, identity, budget) as reader:
            assert reader.read(4) == b"abcd"
            reader.seek(0)
            with pytest.raises(ReadBudgetExceeded):
                reader.read(1)
        path.write_bytes(b"changed")
        with pytest.raises(FileIdentityError):
            BoundedFileReader(fd, path.name, identity, budget)
        assert budget.requested == 4
    finally:
        os.close(fd)
