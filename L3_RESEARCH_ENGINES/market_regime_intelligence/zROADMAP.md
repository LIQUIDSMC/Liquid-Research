# LRS4 Market Regime Intelligence — Roadmap

## 1. Purpose and ownership

Owner: LRS4 Market Regimes.

This roadmap tracks the controlled implementation, verification,
authorization, and research progression of Market Regime Intelligence.

LRS4 studies whether causally observable market regimes explain variation
in the behavior of an inherited, frozen LRS3 research candidate.

LRS4 must not redefine inherited LRS3 observation construction, eligibility,
ranking, timing, or other frozen upstream semantics.

This roadmap is a planning and execution-control document. It does not
authorize methodology changes, historical data access, outcome inspection,
production transfer, or autonomous AI operation.

## 2. Authority and operating rules

Repository operating workflow:
`L0_PLATFORM/zHANDOFF.md`

Architecture:
`L0_PLATFORM/zARCHITECTURE.md`

Portfolio priorities:
`L0_PLATFORM/zROADMAP.md`

Engine methodology:
`LRS4_Experiment_v1_Pre-Inference_Freeze.md`
`LRS4_Experiment_v2_Pre-Inference_Methodology.md`

Formal methodology freeze:
`methodology_evidence/METHODOLOGY_FREEZE_RECORD.md`

The Experiment-v2 methodology was formally frozen on 2026-10-27.
Its canonical SHA256 is:
`9868c96a48dcec9a080de7ac5b02af15bba388905222cb84fd2a647fc8ffaed2`

The freeze covered methodology only. The freeze record withheld
implementation authorization and outcome inspection at that checkpoint.
Later implementation commits exist; they do not independently establish
research-outcome authorization or scientific readiness.

Do not edit frozen methodology without explicit owner-authorized
amendment and applicable independent review.

## 3. Three-level execution tracking

ROADMAP: this permanent Markdown file defines objectives and major
checkpoints.

MAJOR CHECKLIST: every substantive development response displays all
major checkpoints for the active roadmap objective.

MINOR CHECKLIST: every substantive development response displays the
tasks required to complete the active major checkpoint.

Each executable command heading includes its STEP identifier.

Minor tasks require verified completion evidence. Major checkpoints
require completed minor tasks, acceptance criteria, and applicable audits.
Roadmap objectives require all their major checkpoints and objective-level
gates to pass.

Do not equate a test run, commit, push, or audit verdict with scientific
validity, profitability, or deployment authorization.

## 4. Current planning state

Active roadmap objective: R2 (PLANNED; implementation unauthorized).
Active major checkpoint: M2.3 (PREPARATION COMPLETE; IMPLEMENTATION UNAUTHORIZED).
Next action: await explicit owner authorization before beginning
Experiment-v2 implementation work. R1 governance acceptance is complete.

The repository inventory identified Experiment-v2 contracts, D1/D0,
D2, D3, D4, Gate-2 numeric and episode diagnostics, and Gate-2 evidence
assembly modules with associated tests.

Instrument Path execution and final observation projection remain the
next implementation priorities. Existing contracts do not prove that
these execution stages are implemented.

Historical outcome inspection: NOT AUTHORIZED by this roadmap.
Production transfer and broader pilot: NOT AUTHORIZED by this roadmap.

## 5. Roadmap objectives and major checkpoints

### R1 — Establish execution governance and roadmap

Status: COMPLETE; independent governance acceptance PASS.

- [x] M1.1 Confirm LRS4 mission and ownership.
- [x] M1.2 Define roadmap, major checklist, and minor checklist hierarchy.
- [x] M1.3 Define independent Gemini audit and remediation workflow.
- [x] M1.4 Identify repository operating and methodological authorities.
- [x] M1.5 Complete governance-rule verification and audit.
- [x] M1.6 Create and verify the LRS4 root roadmap.
- [x] M1.7 Verify roadmap completeness, references, and consistency.
- [x] M1.8 Obtain independent audit PASS for proposed documentation.
- [x] M1.9 Review staged changes, commit, push, and verify results.

Acceptance: verified roadmap, operating-rule consistency, independent
audit PASS, and completed controlled Git change.

### R2 — Complete Experiment-v2 implementation

Status: PLANNED; historical implementation evidence exists.
The methodology freeze did not authorize implementation.
Further implementation requires explicit owner authorization.

- [x] M2.1 Verify existing D1/D0 through D4 contracts and implementations.
  Acceptance evidence: independent audit VERDICT: PASS at repository
  revision `324c1e17524f378c1a2130c7a99ff1411c727665`.
  Existing D1/D0, D2, D3, and D4 implementations and governing
  methodology/invariants reviewed; 57/57 synthetic tests passed.
  Frozen methodology unchanged; no implementation changes authorized.
  Nonblocking future M3/M4 coverage recommendations: additional D2
  exact-grid extrema, D3 invalid-value/provenance combinations, and
  D4 single-cell censoring combinations.
  Acceptance does not authorize M2.3+ implementation, historical
  outcome inspection, or production transfer.
- [x] M2.2 Verify existing Gate-2 diagnostics and evidence assembly.

  Acceptance evidence: independent audit PASS; formally accepted at
  `b1e37f6d4bfab3d18b6ccaa05c16b9a288a2fdb2` following source
  inspection and 91/91 individually passing synthetic tests.
  Frozen methodology unchanged; tracked worktree clean at verification.
  Nonblocking qualification: I27 defensive branch is pre-empted by
  earlier integrity checks on internally consistent inputs.
  Future M2.3+ obligation: preserve detailed Gate-2 diagnostics through
  authorized Instrument Path integration.
  Acceptance does not authorize further implementation or historical research.
- [ ] M2.3 Implement frozen Instrument Path routing and provenance.
- [ ] M2.4 Implement final-path observation projection.
- [ ] M2.5 Verify terminal states and integrity-failure propagation.
- [ ] M2.6 Document implementation interfaces and evidence.

Acceptance: all required execution stages conform to frozen methodology
under synthetic tests and reviewed implementation evidence.

Instrument Path must preserve permitted routing, entered-window order,
terminal distinctions, and the exclusive VIABLE-path authority of W*.

Final projection must consume the realized-window authoritative D3,
apply SH_path stage ordering, and preserve strict-C10 semantics.

### R3 — Verify integrated synthetic conformance

Status: PENDING.

- [ ] M3.1 Construct deterministic end-to-end synthetic fixtures.
- [ ] M3.2 Verify primary and authorized fallback routing.
- [ ] M3.3 Verify D0, Gate-2, and integrity terminal cases.
- [ ] M3.4 Verify final observation projection and provenance.
- [ ] M3.5 Run applicable regression and conformance tests.
- [ ] M3.6 Reconcile evidence against frozen invariant authority.

Acceptance: reproducible synthetic conformance evidence with no
unresolved blocking failures. Synthetic tests do not establish
historical performance or predictive value.

### R4 — Complete independent implementation review

Status: PENDING.

- [ ] M4.1 Assemble implementation and synthetic evidence packet.
- [ ] M4.2 Audit conformance to frozen methodology and interfaces.
- [ ] M4.3 Resolve every blocking audit finding.
- [ ] M4.4 Obtain fresh independent PASS.
- [ ] M4.5 Record the controlled implementation completion decision.

Acceptance: documented audit PASS and traceable resolution of findings.
Implementation completion is not historical research authorization.

### R5 — Prepare historical research authorization

Status: BLOCKED pending implementation and review prerequisites.

- [ ] M5.1 Identify approved historical data and sealed boundaries.
- [ ] M5.2 Define exact read-only research execution scope.
- [ ] M5.3 Define provenance, reproducibility, and resource controls.
- [ ] M5.4 Assemble owner authorization and risk packet.
- [ ] M5.5 Obtain explicit owner authorization before execution.
- [ ] M5.6 Record the approved execution constraints.

Acceptance: explicit, scoped authorization. No sealed reserve or
production data may be accessed merely because a roadmap item exists.

### R6 — Conduct authorized historical research

Status: NOT AUTHORIZED.

- [ ] M6.1 Verify authorization, frozen inputs, and data boundaries.
- [ ] M6.2 Execute the approved frozen research pipeline.
- [ ] M6.3 Preserve exclusions, terminal states, and provenance.
- [ ] M6.4 Produce reproducible empirical evidence.
- [ ] M6.5 Verify result integrity and completeness.
- [ ] M6.6 Record authorized execution completion.

Acceptance: reproducible results within the exact authorized scope.
No adaptive methodological changes based on observed outcomes.

### R7 — Evaluate statistical evidence and robustness

Status: PENDING; depends on authorized empirical evidence.

- [ ] M7.1 Apply frozen comparison and inference methodology.
- [ ] M7.2 Evaluate uncertainty under authorized procedures.
- [ ] M7.3 Conduct authorized robustness checks.
- [ ] M7.4 Document sample, censoring, and selection limitations.
- [ ] M7.5 Assess evidence without post-outcome threshold changes.
- [ ] M7.6 Obtain applicable independent review.

Acceptance: transparent, reproducible interpretation with limitations.
No automatic claim of predictive value or profitability.

### R8 — Document findings and continuation decision

Status: PENDING.

- [ ] M8.1 Document empirical findings and provenance.
- [ ] M8.2 Separate observations from interpretations.
- [ ] M8.3 Record limitations and unresolved questions.
- [ ] M8.4 Present bounded continuation alternatives.
- [ ] M8.5 Obtain and record owner continuation decision.

Acceptance: reviewed research record and explicit owner decision.

### R9 — Establish supervised AI-agent operations

Status: FUTURE; no autonomous operation authorized.

- [ ] M9.1 Define agent authority, permissions, and prohibited actions.
- [ ] M9.2 Define daily roadmap and checkpoint reporting.
- [ ] M9.3 Define evidence-based completion and resume procedures.
- [ ] M9.4 Integrate independent audits and escalation gates.
- [ ] M9.5 Define monitoring and notification boundaries.
- [ ] M9.6 Test supervised thread and agent handoffs.
- [ ] M9.7 Obtain separate authorization for any actual agent operation.

Acceptance: supervised, tested, explicitly authorized operating process.
Planning an agent does not authorize deployment or unattended execution.

## 6. Independent Gemini audit workflow

At major decisions and applicable precommit gates, prepare an independent
audit packet using actual repository authority, proposed changes, diffs,
tests, and observed evidence.

Require one formal verdict:

`VERDICT: PASS`
`VERDICT: CHANGES REQUIRED`

On CHANGES REQUIRED, record each blocking finding as a minor task,
correct the issue, verify the correction, and request a fresh audit.
Do not advance or commit until the applicable audit passes.

Preserve the independent precommit audit and staged-diff review required
by `L0_PLATFORM/zHANDOFF.md`.

An audit PASS does not authorize historical research, methodology
amendment, production deployment, or autonomous operation.

## 7. Evidence and status discipline

Use these distinctions consistently:

VERIFIED: directly supported by current inspected evidence.
HISTORICAL: supported by dated records but not necessarily rerun.
PENDING: planned work without completion evidence.
BLOCKED: prerequisite or authorization missing.
NOT AUTHORIZED: action cannot begin without explicit owner permission.

Record source paths, relevant revisions, test commands and results,
audit verdicts, and blockers when marking checkpoints complete.

Never infer runtime health, experimental outcomes, or readiness from
the presence of source files.

## 8. Change control and handoff

Inspect before editing. Keep changes bounded. Preserve unrelated files,
untracked archives, frozen methodology, and sealed research boundaries.

Follow the repository's WRITE, VERIFY, DIFF, independent AUDIT,
remediation, fresh PASS, exact STAGE, staged DIFF, COMMIT, PUSH sequence.

A new AI or thread must inspect current repository authority and
reconstruct the active roadmap objective, major checkpoint, minor tasks,
blockers, and next authorized action before continuing.

The user runs every terminal command. Assistants do not directly edit
repository files, run commands, perform Git operations, or operate
infrastructure.

## 9. Parked research concepts

External-event intelligence and probability forecasting are PARKED.
They require separate user prioritization, scope definition, and
methodological authorization before becoming active work.

They must not displace the current Experiment-v2 implementation path.
