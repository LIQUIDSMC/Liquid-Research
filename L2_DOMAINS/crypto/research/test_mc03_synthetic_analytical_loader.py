"""Exercise the actual shared loader with generated Parquet only."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile

from L1_CORE.market_data_platform.research import (
    pi5_loader_profiler as fixture,
    run_trade_flow_vs_momentum_screen as runner,
)
from mc03_synthetic_analytical_loader import (
    ANALYTICAL_TOTAL_READ_BYTES,
    ANALYTICAL_WORKER_READ_BYTES,
    synthetic_analytical_reads,
)
import mc03_synthetic_reservation as reservation


def test_loader_charges_both_passes(tmp_path):
    parent = tmp_path / "private"
    parent.mkdir(mode=0o700)
    root = parent / "synthetic-trades"
    fixture.build_fixture(root, 6000, files_per_partition=2)
    fixtures = {p: p.read_bytes() for p in root.glob("date=*/*.parquet")}
    assert len(fixtures) == 6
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
            with synthetic_analytical_reads(client, "worker-0", fixtures) as budget:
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
