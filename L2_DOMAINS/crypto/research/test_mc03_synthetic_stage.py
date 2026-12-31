"""Integration checks for the synthetic stage coordinator."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile

import pytest

import mc03_synthetic_reservation as reservation
import mc03_synthetic_stage as stage
from mc03_synthetic_orchestration import SyntheticAttempt


@pytest.mark.parametrize("mode,publication_failure", [
    ("complete", False),
    ("fail", False),
    ("complete", True),
])
def test_stage_retains_charges_and_publishes_terminal_state(
    tmp_path, monkeypatch, mode, publication_failure
):
    session = "synthetic-stage-test"
    manifest = [{
        "session_id": session,
        "attempt_id": "attempt-a",
        "allowance": 4096,
        "original_attempt_id": None,
    }]
    with tempfile.TemporaryDirectory(prefix="mc03-stage-", dir="/tmp") as ipc:
        owner = reservation._SyntheticAdmissionOwner.provision(
            Path(ipc), "ledger", 4096, session, manifest
        )
        endpoint = reservation._SyntheticAdmissionEndpoint(owner)
        endpoint._start()
        client = reservation.SyntheticReservationClient(
            endpoint.path, session, endpoint._token
        )
        if publication_failure:
            def fail_publication(*args, **kwargs):
                raise OSError("synthetic publication failure")
            monkeypatch.setattr(stage, "_publish_exclusive", fail_publication)

        try:
            with ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(
                    stage.run_synthetic_stage,
                    client, [SyntheticAttempt("attempt-a", 4096, mode)], 10,
                    parent=tmp_path.resolve(), stage_id="stage",
                )
                assert endpoint._serve_one()
                if publication_failure:
                    with pytest.raises(OSError, match="synthetic publication"):
                        future.result(timeout=15)
                else:
                    result, in_time = future.result(timeout=15)
                    assert in_time
                    assert result.successful == (mode == "complete")
            assert owner._snapshot() == (4096, 0)
            directory = tmp_path / "stage"
            assert (directory / "incomplete.json").exists()
            if publication_failure:
                assert not (directory / "complete.json").exists()
                assert not (directory / "attempt-0.json").exists()
            else:
                record = json.loads((directory / "attempt-0.json").read_text())
                assert record["completed"] == (mode == "complete")
                assert (directory / f"{'complete' if mode == 'complete' else 'failed'}.json").exists()
        finally:
            endpoint._close()
