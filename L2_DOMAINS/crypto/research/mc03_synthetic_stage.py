"""Synthetic coordinator for reservations, worker timing and output evidence."""

from dataclasses import asdict
import json
import os
import time

from mc03_synthetic_operation_state import (
    SyntheticOperationState,
    _publish_exclusive,
)
from mc03_synthetic_orchestration import SyntheticOperation


_OUTPUT_LIMIT = 4096


def run_synthetic_stage(client, attempts, deadline_seconds, *, parent, stage_id):
    """Run once in a new evidence directory. Charges survive any failure.

    The byte allowance covers one result record per granted attempt.
    Controller and operation evidence require separate storage accounting.
    """
    SyntheticOperation(client, attempts, deadline_seconds)
    if any(a.allowance < _OUTPUT_LIMIT for a in attempts):
        raise ValueError("synthetic output allowance is too small")

    deadline = time.monotonic() + deadline_seconds
    with SyntheticOperationState(parent, stage_id) as state:
        state.begin({
            "scope": "synthetic-only",
            "session_id": client.session_id,
            "deadline_seconds": deadline_seconds,
            "output_record_limit": _OUTPUT_LIMIT,
            "historical_execution_authorized": False,
        })
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("stage deadline before worker admission")
        operation = SyntheticOperation(client, attempts, remaining)
        result = operation.run(parent=state.directory, operation_id="workers")
        codes = dict(result.returncodes)
        published = []
        fd = os.open(state.directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            for index, attempt in enumerate(attempts):
                if attempt.identity not in result.granted:
                    continue
                if time.monotonic() >= deadline:
                    raise TimeoutError("stage deadline before publication")
                payload = (json.dumps({
                    "scope": "synthetic-only",
                    "attempt": attempt.identity,
                    "launched": attempt.identity in result.launched,
                    "completed": attempt.identity in result.completed,
                    "returncode": codes.get(attempt.identity),
                }, sort_keys=True, allow_nan=False) + "\n").encode()
                if len(payload) > _OUTPUT_LIMIT:
                    raise ValueError("synthetic output exceeds limit")
                name = f"attempt-{index}.json"
                _publish_exclusive(fd, name, payload)
                published.append(name)
        finally:
            os.close(fd)
        in_time = time.monotonic() < deadline
        state.finish(result.successful and in_time, {
            "scope": "synthetic-only",
            "result": asdict(result),
            "published": published,
            "deadline_met": in_time,
            "historical_execution_authorized": False,
        })
        return result, in_time
