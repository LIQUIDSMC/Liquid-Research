"""Synthetic-only durable orchestration entry point.

Public operation execution requires durable initial and terminal
evidence. No historical authorization or automatic retry.
"""

from mc03_synthetic_orchestration import SyntheticOperation


def execute_durable(
    client,
    attempts,
    deadline_seconds,
    parent,
    operation_id,
):
    operation = SyntheticOperation(
        client,
        attempts,
        deadline_seconds,
    )

    return operation.run(
        parent=parent,
        operation_id=operation_id,
    )
