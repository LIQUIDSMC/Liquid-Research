"""Synthetic integration of durable reservations and retained output files."""

import multiprocessing
import os
from pathlib import Path
import tempfile

import mc03_synthetic_reservation as reservation


_ALLOWANCE = 1024 * 1024
_SESSION = "synthetic-allocation-admission"


def _participant(endpoint, token, output, index, start, admitted_count, results):
    client = reservation.SyntheticReservationClient(endpoint, _SESSION, token)
    if not start.wait(timeout=10):
        results.put((index, "start-timeout"))
        return
    try:
        client.reserve(f"attempt-{index}", _ALLOWANCE)
    except reservation.ReservationBlocked:
        results.put((index, "blocked"))
        return

    # A controlled partial retains its full reservation.
    with admitted_count.get_lock():
        partial = admitted_count.value == 0
        admitted_count.value += 1
    size = 65536 if partial else _ALLOWANCE
    temporary = Path(output) / f"attempt-{index}.tmp"
    with temporary.open("xb") as stream:
        stream.write(b"x" * size)
        stream.flush()
        os.fsync(stream.fileno())
    if not partial:
        os.link(temporary, Path(output) / f"attempt-{index}.bin")
    results.put((index, "partial" if partial else "complete"))


def test_competing_reservations_precede_retained_outputs(tmp_path):
    output = tmp_path / "outputs"
    output.mkdir(mode=0o700)
    manifest = [
        {
            "session_id": _SESSION,
            "attempt_id": f"attempt-{index}",
            "allowance": _ALLOWANCE,
            "original_attempt_id": None,
        }
        for index in range(3)
    ]
    # Keep the Unix socket path short on Linux and macOS.
    with tempfile.TemporaryDirectory(prefix="mc03-ipc-", dir="/tmp") as ipc:
        owner = reservation._SyntheticAdmissionOwner.provision(
            Path(ipc), "ledger", 2 * _ALLOWANCE, _SESSION, manifest
        )
        endpoint = reservation._SyntheticAdmissionEndpoint(owner)
        endpoint._start()
        context = multiprocessing.get_context("fork")
        start = context.Event()
        admitted_count = context.Value("i", 0)
        results = context.Queue()
        workers = [
            context.Process(
                target=_participant,
                args=(endpoint.path, endpoint._token, output, i, start, admitted_count, results),
            )
            for i in range(3)
        ]
        try:
            for worker in workers:
                worker.start()
            start.set()
            for _ in workers:
                assert endpoint._serve_one()
            outcomes = dict(results.get(timeout=10) for _ in workers)
            for worker in workers:
                worker.join(timeout=10)
                assert worker.exitcode == 0
            assert list(outcomes.values()).count("blocked") == 1
            assert list(outcomes.values()).count("partial") == 1
            assert list(outcomes.values()).count("complete") == 1
            admitted = {i for i, status in outcomes.items() if status != "blocked"}
            assert len(admitted) == 2
            assert owner._snapshot() == (2 * _ALLOWANCE, 0)
            for index, status in outcomes.items():
                temporary = output / f"attempt-{index}.tmp"
                published = output / f"attempt-{index}.bin"
                if status == "blocked":
                    assert not temporary.exists() and not published.exists()
                elif status == "partial":
                    assert temporary.stat().st_size == 65536
                    assert not published.exists()
                else:
                    assert status == "complete"
                    assert temporary.stat().st_size == _ALLOWANCE
                    assert temporary.samefile(published)
        finally:
            for worker in workers:
                if worker.pid is not None and worker.is_alive():
                    worker.terminate()
                    worker.join(timeout=10)
            results.close()
            endpoint._close()
