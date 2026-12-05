"""Synthetic conformance tests for frozen Instrument Path routing."""

import pytest

from .contracts import (
    Gate2Evidence,
    PathD0Terminal,
    PathGate2Terminal,
    PathIntegrityFailure,
    PathViable,
    WindowD0Terminal,
    WindowGate2Completed,
    WindowIntegrityFailure,
)
from .instrument_path import execute_instrument_path


TURNOVER = "EXCESSIVE_EPISODE_TURNOVER"
PERSISTENCE = "TOO_FEW_EPISODES_FROM_EXCESSIVE_PERSISTENCE"
STRUCTURAL = "SEVERE_REGIME_IMBALANCE"
EPISTEMIC = (
    "INDETERMINATE_EPISODE_MORPHOLOGY_FROM_BOUNDARY_CENSORING"
)
CONFLICT = "CONFLICTING_DIRECTIONAL_FAILURES"


def gate(window="4h", reasons=()):
    reasons = frozenset(reasons)

    if not reasons:
        action = "PROCEED_TO_STAGE_2"
        disposition = "VIABLE"
    elif STRUCTURAL in reasons or CONFLICT in reasons:
        action = "TERMINATE_INSTRUMENT_V1"
        disposition = "STRUCTURALLY_INSUFFICIENT"
    elif EPISTEMIC in reasons:
        action = "TERMINATE_INSTRUMENT_V1"
        disposition = "EPISTEMICALLY_INDETERMINATE"
    elif TURNOVER in reasons:
        action = (
            "EVALUATE_24H_FALLBACK"
            if window == "4h"
            else "TERMINATE_INSTRUMENT_V1"
        )
        disposition = "PATHOLOGICALLY_FRAGMENTED"
    elif PERSISTENCE in reasons:
        action = (
            "EVALUATE_1H_FALLBACK"
            if window == "4h"
            else "TERMINATE_INSTRUMENT_V1"
        )
        disposition = "STRUCTURALLY_INSUFFICIENT"
    else:
        raise AssertionError("Unsupported synthetic reason set")

    return WindowGate2Completed(
        tag="GATE2_COMPLETED",
        evidence=Gate2Evidence(
            window=window,
            reasons=reasons,
            action=action,
            disposition=disposition,
        ),
    )


def d0(window="4h", provenance="C1"):
    return WindowD0Terminal(
        tag="D0_TERMINAL",
        window=window,
        reason="NO_TARGET_OBSERVATION_POPULATION",
        provenance=provenance,
    )


def integrity(window="4h"):
    return WindowIntegrityFailure(
        tag="INTEGRITY_FAILURE",
        window=window,
        invariant="I_SYNTHETIC",
        provenance="synthetic upstream failure",
    )


def execute(results):
    calls = []

    def evaluator(window):
        calls.append(window)
        return results[window]

    return execute_instrument_path(evaluator), calls


@pytest.mark.parametrize(
    "results,expected_window,expected_h,expected_calls",
    [
        (
            {"4h": gate()},
            "4h",
            "VIABLE",
            ["4h"],
        ),
        (
            {"4h": gate(reasons=(TURNOVER,)), "24h": gate("24h")},
            "24h",
            "VIABLE_AFTER_24H_FALLBACK",
            ["4h", "24h"],
        ),
        (
            {"4h": gate(reasons=(PERSISTENCE,)), "1h": gate("1h")},
            "1h",
            "VIABLE_AFTER_1H_FALLBACK",
            ["4h", "1h"],
        ),
    ],
)
def test_viable_paths(
    results, expected_window, expected_h, expected_calls
):
    result, calls = execute(results)

    assert type(result) is PathViable
    assert result.realized_window == expected_window
    assert result.provenance.h_path == expected_h
    assert calls == expected_calls
    assert len(result.provenance.entered) == len(calls)


@pytest.mark.parametrize(
    "reasons,expected_h",
    [
        ((STRUCTURAL,), "STRUCTURALLY_INSUFFICIENT"),
        ((EPISTEMIC,), "EPISTEMICALLY_INDETERMINATE"),
        (
            (TURNOVER, PERSISTENCE, CONFLICT),
            "STRUCTURALLY_INSUFFICIENT",
        ),
        (
            (STRUCTURAL, TURNOVER),
            "STRUCTURALLY_INSUFFICIENT",
        ),
    ],
)
def test_primary_terminal_precedence(reasons, expected_h):
    result, calls = execute({"4h": gate(reasons=reasons)})

    assert type(result) is PathGate2Terminal
    assert result.provenance.h_path == expected_h
    assert calls == ["4h"]


@pytest.mark.parametrize(
    "primary_reason,fallback_window,fallback_reasons,expected_h",
    [
        (
            TURNOVER,
            "24h",
            (TURNOVER,),
            "PATHOLOGICALLY_FRAGMENTED",
        ),
        (
            PERSISTENCE,
            "1h",
            (PERSISTENCE,),
            "STRUCTURALLY_INSUFFICIENT",
        ),
        (
            TURNOVER,
            "24h",
            (STRUCTURAL,),
            "STRUCTURALLY_INSUFFICIENT",
        ),
        (
            PERSISTENCE,
            "1h",
            (EPISTEMIC,),
            "EPISTEMICALLY_INDETERMINATE",
        ),
    ],
)
def test_fallback_terminal(
    primary_reason, fallback_window, fallback_reasons, expected_h
):
    primary = gate(reasons=(primary_reason,))
    fallback = gate(fallback_window, fallback_reasons)

    result, calls = execute({
        "4h": primary,
        fallback_window: fallback,
    })

    assert type(result) is PathGate2Terminal
    assert result.provenance.h_path == expected_h
    assert result.provenance.entered == (primary, fallback)
    assert calls == ["4h", fallback_window]


@pytest.mark.parametrize("provenance", ["C1", "C2"])
def test_primary_d0_is_terminal_without_h_path(provenance):
    result, calls = execute({"4h": d0(provenance=provenance)})

    assert type(result) is PathD0Terminal
    assert result.provenance.h_path is None
    assert len(result.provenance.entered) == 1
    assert calls == ["4h"]
    assert not hasattr(result, "realized_window")


@pytest.mark.parametrize(
    "fallback_window,primary_reason",
    [("24h", TURNOVER), ("1h", PERSISTENCE)],
)
def test_fallback_d0_preserves_entered_history(
    fallback_window, primary_reason
):
    primary = gate(reasons=(primary_reason,))
    terminal = d0(fallback_window, "C2")

    result, calls = execute({
        "4h": primary,
        fallback_window: terminal,
    })

    assert type(result) is PathD0Terminal
    assert result.provenance.entered == (primary, terminal)
    assert result.provenance.h_path is None
    assert calls == ["4h", fallback_window]


@pytest.mark.parametrize(
    "fallback_window,primary_reason",
    [("24h", TURNOVER), ("1h", PERSISTENCE)],
)
def test_fallback_integrity_preserves_exact_error(
    fallback_window, primary_reason
):
    result, calls = execute({
        "4h": gate(reasons=(primary_reason,)),
        fallback_window: integrity(fallback_window),
    })

    assert type(result) is PathIntegrityFailure
    assert result.invariant == "I_SYNTHETIC"
    assert result.provenance == "synthetic upstream failure"
    assert not hasattr(result, "realized_window")
    assert calls == ["4h", fallback_window]


def test_primary_integrity_preserves_exact_error():
    result, calls = execute({"4h": integrity()})

    assert type(result) is PathIntegrityFailure
    assert result.invariant == "I_SYNTHETIC"
    assert result.provenance == "synthetic upstream failure"
    assert calls == ["4h"]


@pytest.mark.parametrize(
    "invalid_result",
    [None, object(), "VIABLE", 42],
)
def test_invalid_evaluator_result_fails_closed(invalid_result):
    result, calls = execute({"4h": invalid_result})

    assert type(result) is PathIntegrityFailure
    assert result.invariant == "INSTRUMENT_PATH_RESULT_TYPE"
    assert calls == ["4h"]


@pytest.mark.parametrize(
    "wrong_result",
    [gate("24h"), d0("1h"), integrity("24h")],
)
def test_wrong_primary_window_fails_closed(wrong_result):
    result, calls = execute({"4h": wrong_result})

    assert type(result) is PathIntegrityFailure
    assert result.invariant == "INSTRUMENT_PATH_WINDOW_IDENTITY"
    assert calls == ["4h"]



@pytest.mark.parametrize("fallback", [False, True])
def test_structured_evaluator_exception_preserves_provenance(fallback):
    from .gate2_integrity import Gate2IntegrityError

    calls = []

    def evaluator(window):
        calls.append(window)

        if fallback and window == "4h":
            return gate(reasons=(TURNOVER,))

        raise Gate2IntegrityError(
            "I_SYNTHETIC",
            "exact upstream integrity provenance",
        )

    result = execute_instrument_path(evaluator)

    assert type(result) is PathIntegrityFailure
    assert result.invariant == "I_SYNTHETIC"
    assert result.provenance == "exact upstream integrity provenance"
    assert calls == (["4h", "24h"] if fallback else ["4h"])


@pytest.mark.parametrize("fallback", [False, True])
def test_ordinary_evaluator_exception_fails_closed(fallback):
    calls = []

    def evaluator(window):
        calls.append(window)

        if fallback and window == "4h":
            return gate(reasons=(PERSISTENCE,))

        raise ValueError("synthetic evaluator failure")

    result = execute_instrument_path(evaluator)

    assert type(result) is PathIntegrityFailure
    assert result.invariant == "INSTRUMENT_PATH_EVALUATOR_EXCEPTION"
    assert "ValueError" in result.provenance
    assert "synthetic evaluator failure" in result.provenance

    expected_calls = ["4h", "1h"] if fallback else ["4h"]
    assert calls == expected_calls
    assert expected_calls[-1] in result.provenance
    assert not hasattr(result, "realized_window")


def test_authoritative_evidence_is_preserved():
    primary = gate(reasons=(TURNOVER,))
    fallback = gate("24h")

    result, calls = execute({
        "4h": primary,
        "24h": fallback,
    })

    assert type(result) is PathViable
    assert result.provenance.entered == (primary, fallback)
    assert result.provenance.entered[0].evidence is primary.evidence
    assert result.provenance.entered[1].evidence is fallback.evidence
    assert calls == ["4h", "24h"]
