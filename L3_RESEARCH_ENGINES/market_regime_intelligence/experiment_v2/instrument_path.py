"""Frozen Experiment-v2 Instrument Path routing and provenance.

Consumes authoritative WindowEvaluationResult values. Gate-2 evidence,
diagnostic calculations, final observation projection, and research access
remain outside this module.
"""

from collections.abc import Callable

from .gate2_integrity import Gate2IntegrityError
from .contracts import (
    InstrumentPathProvenance,
    PathD0Terminal,
    PathGate2Terminal,
    PathIntegrityFailure,
    PathViable,
    WindowD0Terminal,
    WindowGate2Completed,
    WindowIntegrityFailure,
)

WindowEvaluator = Callable[
    [str],
    WindowD0Terminal | WindowGate2Completed | WindowIntegrityFailure,
]


def execute_instrument_path(
    evaluate_window: WindowEvaluator,
) -> PathViable | PathGate2Terminal | PathD0Terminal | PathIntegrityFailure:
    """Execute 4h primary and at most one authorized fallback."""

    entered = []

    def evaluate(requested_window: str):
        try:
            result = evaluate_window(requested_window)
        except Gate2IntegrityError as exc:
            return PathIntegrityFailure(
                tag="INTEGRITY_FAILURE",
                invariant=exc.invariant,
                provenance=exc.provenance,
            )
        except (ValueError, TypeError, AttributeError, IndexError) as exc:
            return PathIntegrityFailure(
                tag="INTEGRITY_FAILURE",
                invariant="INSTRUMENT_PATH_EVALUATOR_EXCEPTION",
                provenance=(
                    f"Evaluator failed for {requested_window}: "
                    f"{type(exc).__name__}: {exc}"
                ),
            )

        if type(result) is WindowGate2Completed:
            actual_window = result.evidence.window
        elif type(result) in (WindowD0Terminal, WindowIntegrityFailure):
            actual_window = result.window
        else:
            return PathIntegrityFailure(
                tag="INTEGRITY_FAILURE",
                invariant="INSTRUMENT_PATH_RESULT_TYPE",
                provenance=f"Invalid evaluation result for {requested_window}",
            )

        if actual_window != requested_window:
            return PathIntegrityFailure(
                tag="INTEGRITY_FAILURE",
                invariant="INSTRUMENT_PATH_WINDOW_IDENTITY",
                provenance=(
                    f"Requested {requested_window}; received {actual_window}"
                ),
            )

        return result

    requested_window = "4h"

    for _ in range(2):
        result = evaluate(requested_window)

        if type(result) is PathIntegrityFailure:
            return result

        entered.append(result)

        if type(result) is WindowIntegrityFailure:
            return PathIntegrityFailure(
                tag="INTEGRITY_FAILURE",
                invariant=result.invariant,
                provenance=result.provenance,
            )

        if type(result) is WindowD0Terminal:
            return PathD0Terminal(
                tag="D0_TERMINAL",
                provenance=InstrumentPathProvenance(
                    entered=tuple(entered),
                    h_path=None,
                ),
            )

        evidence = result.evidence
        action = evidence.action

        if action == "PROCEED_TO_STAGE_2":
            h_path = {
                "4h": "VIABLE",
                "24h": "VIABLE_AFTER_24H_FALLBACK",
                "1h": "VIABLE_AFTER_1H_FALLBACK",
            }[requested_window]

            return PathViable(
                tag="VIABLE",
                realized_window=requested_window,
                provenance=InstrumentPathProvenance(
                    entered=tuple(entered),
                    h_path=h_path,
                ),
            )

        if action == "TERMINATE_INSTRUMENT_V1":
            return PathGate2Terminal(
                tag="GATE2_TERMINAL",
                provenance=InstrumentPathProvenance(
                    entered=tuple(entered),
                    h_path=evidence.disposition,
                ),
            )

        if len(entered) == 1:
            if action == "EVALUATE_24H_FALLBACK":
                requested_window = "24h"
                continue

            if action == "EVALUATE_1H_FALLBACK":
                requested_window = "1h"
                continue

        return PathIntegrityFailure(
            tag="INTEGRITY_FAILURE",
            invariant="INSTRUMENT_PATH_ROUTING",
            provenance=(
                f"Unauthorized routing action {action} "
                f"at {requested_window}"
            ),
        )

    return PathIntegrityFailure(
        tag="INTEGRITY_FAILURE",
        invariant="INSTRUMENT_PATH_ROUTING",
        provenance="Instrument Path exhausted without terminal result",
    )
