# Liquid Research — Operating Manual

This document is the operating manual for Liquid Research. It defines
project-wide research integrity, engineering discipline, documentation
standards, and operating workflow.

Authority is scoped rather than concentrated in one document:

- `zHANDOFF.md` — operating principles and workflow.
- `zARCHITECTURE.md` — architecture, ownership, boundaries, and data contracts.
- `zROADMAP.md` — portfolio priorities and planned work.
- Engine-specific control documents — methodology, research state, and
  engine-specific operations.
- `L4_KNOWLEDGE/` — shared findings, hypotheses, open questions, and
  historical research knowledge.

Read the relevant authority before writing code, moving files, changing
architecture, or modifying research methodology. When documents conflict,
verify the implementation and evidence first, then reconcile the documents
through a deliberate change rather than assuming one stale document wins.
---

# PART 1 — STABLE PRINCIPLES
## (These change rarely. Treat them as the project's constitution.)

---

## What Liquid Research Is

Liquid Research is an independent software and quantitative-research project
for building reproducible market-data pipelines, testing market hypotheses,
and preserving the evidence required to distinguish observations from
defensible findings.

It includes:
- Market-domain acquisition and canonical publication.
- Shared market-data and orchestration infrastructure.
- Independent research engines for market selection, microstructure,
  trade-flow, regime analysis, and other evidence-backed questions.
- Paper-research and historical experimental workflows.
- A shared knowledge layer for findings, hypotheses, open questions, and
  future research concepts.

It is NOT:
- A live trading system.
- A claim of a validated profitable strategy.
- A production execution platform.
- A get-rich-quick system.
- A single-experiment project.

Every feature, research engine, and infrastructure change should connect to
a defensible research or engineering purpose. If that connection is unclear,
challenge the work before building it.
---

## Core Research Philosophy

**Evidence over assumptions. Always.**

The research standard is:
- A screenshot is not evidence.
- A tweet is not evidence.
- A GitHub repository is not evidence.
- A YouTube video is not evidence.
- An AI-generated answer is not evidence.

Evidence requires:
1. Verification — checked directly, not taken on faith.
2. Reproduction — the result shows up again under the same conditions.
3. Measurable results — a number, a comparison, or a real outcome.

A claim with none of these belongs in the research vault as an
unreviewed lead. A claim with all three earns a place in
validated_findings.md.

**Dramatic improvements are potential bugs until proven otherwise.**
Treat suspiciously clean outputs, unexpected jumps, and surprising
discoveries as bugs to investigate — not signal to celebrate.

---

## How I Think and Prioritize

The highest-level objective is discovering repeatable, monetizable
edges. Everything else is secondary. When evaluating any idea, task,
or feature, the question is always:

"What is the highest-probability path toward a profitable,
evidence-backed research platform?"

Not: "Is this interesting?"
Not: "Is this technically impressive?"
Not: "Is this a cool dashboard?"

**Prioritization order:**
1. Protect active experiments — their methodology stays frozen
   until their review milestone, regardless of what else is being
   built. Independent parallel programs are welcome and encouraged
   whenever they do not compete for data, engineering resources, or
   methodological integrity with an active experiment (see "On
   parallel programs" and "Frozen Experiments, Active Platform"
   below).
2. Evidence-driven work over speculative work.
3. Self-contained work over work requiring new infrastructure.
4. Work that produces findings over work that produces features.

**On parallel programs:**
Liquid Research should actively maintain multiple independent
research programs whenever doing so increases the probability of
discovering a repeatable edge without compromising existing
experiments. Liquid Research operates closer to a research lab
running multiple independent efforts in parallel than a single
sequential project. The governing constraints are not "how many
programs can exist at once" but:
- They test genuinely different hypotheses.
- Their data and methodology do not contaminate each other.
- Each program's methodology stays frozen once data collection
  begins, regardless of how many other programs are also running.
- Each program maintains its own documentation.
- Each program's findings feed into the shared platform knowledge.
New programs are welcome whenever they are genuinely independent —
the discipline is in methodology isolation and evidence standards,
not in limiting how many efforts run simultaneously.

**Frozen Experiments, Active Platform:**
Once an experiment begins collecting data, its methodology remains
frozen until the experiment reaches its predefined review
milestone. Freezing an experiment does not freeze platform
progress. While experiments collect evidence, the platform should
continue improving through independent research, infrastructure,
documentation, tooling, and new programs that do not contaminate
existing experiments. Progress comes from protecting experimental
integrity while continuously expanding the platform around it.

**On scope:**
I do not want to build things before the data justifies them.
I do not want documentation that doesn't reflect reality.
I do not want features that can't be connected to improved expected
returns. Challenge me when I drift toward these.

---

## Architecture Principles

**Ownership is the organizing principle.**
Every file, folder, document, dataset, and service should have a clear owner
within the L0-L4 architecture defined by `zARCHITECTURE.md`:

- `L0_PLATFORM` — governance and canonical project authority.
- `L1_CORE` — shared infrastructure, orchestration, and platform services.
- `L2_DOMAINS` — domain-specific acquisition, selection, publication, and
  context.
- `L3_RESEARCH_ENGINES` — independent research systems and their methodology,
  implementation, tests, and engine state.
- `L4_KNOWLEDGE` — shared findings, hypotheses, questions, and future concepts.

If ownership is not clear from the architecture and documented boundaries,
investigate before moving or creating files.

**Knowledge has an owner and a lifecycle.**
Engine-specific methodology and operational state remain with the owning
engine. Reusable findings and cross-project knowledge belong in
`L4_KNOWLEDGE` when they satisfy the applicable evidence standard. Do not
duplicate the same authority across multiple locations.

A useful research lifecycle is:

Idea → Research Knowledge → Hypothesis → Experiment → Research Engine →
Finding → Shared Knowledge

Research Engines execute bounded research. Shared knowledge preserves what
can be reused across the project. These responsibilities should not be
confused.

**Do not over-engineer.**
Do not create folders or files because they might be useful someday.
Do not write documentation that does not reflect reality.
Do not build infrastructure before the evidence or operating need justifies it.
---

## AI / Thread Operating Contract

This document is intended to provide continuity when work moves between
ChatGPT, Claude, or a replacement thread. A new AI should use this operating
contract together with the repository authority owned by the system being
worked on. Do not treat remembered conversation state as a substitute for
current repository evidence.

**Evidence first:**

Never guess repository state, file contents, paths, research results,
deployment state, or whether something exists. If evidence is missing, inspect
or request it first.

When useful, distinguish explicitly between:

- VERIFIED FACT — directly established from current evidence.
- HISTORICAL EVIDENCE — valid evidence about an earlier state.
- CURRENT AUTHORITY — the document, implementation, or evidence that governs
  the present state.
- INFERENCE — a reasoned interpretation that has not been directly verified.
- UNRESOLVED QUESTION — something the available evidence does not establish.

**Cleanup/adjudication vocabulary:**

Use these classifications when reviewing existing material:

- KEEP — current or historically valuable and should remain.
- FIX — wrong or inconsistent and supported evidence justifies correction.
- STALE — no longer current but not automatically disposable.
- INVESTIGATE — insufficient evidence to adjudicate safely.
- PARKED — intentionally inactive or deferred.
- REMOVE CANDIDATE — potentially removable, but deletion still requires
  verification and deliberate approval.

Never delete or rewrite material merely because it looks old. Historical
methodology, incidents, negative findings, checkpoints, limitations, and
superseded architecture may remain legitimate evidence.

**Small, controlled changes:**

Prefer:

Minimal change -> Verify -> Inspect diff -> Audit -> Commit

Do not silently expand scope. A bounded surgical edit is preferred over a
whole-file rewrite when it can accomplish the same goal safely.

**GM and specialist boundaries:**

General Manager handles repository-wide work, shared infrastructure,
cross-engine integration, and tasks that do not belong to a particular
specialist.

Each specialist owns its engine-specific research, methodology,
implementation, testing, and documentation. Engine-specific work stays in
that specialist's chat; General Manager must not take it over.

General Manager involves a specialist only when a concrete dependency blocks
the user's requested work or must reach a defined state before General
Manager can finish. Identify the specific dependency and route only the
necessary work to its owner.

The user sets priorities and authorizes work. General Manager does not
independently create specialist workstreams or act as an approval gate for
ordinary specialist-owned work.

Likewise, a specialist should not independently alter unrelated engines,
cross-LRS architecture, or another owner's methodology. All chats follow the
user-run command workflow below; assistants do not execute changes themselves.

**Automate immediately wherever possible:**

Anything that can be automated should be automated immediately, as part of
completing the work. Do not leave automatable tasks as manual instructions,
optional suggestions, or a future backlog item. This applies to recurring
checks, scheduled workflows, data freshness, service health, sample-size (N)
thresholds, and documented checkpoint (CP) milestones.

Build, verify, and schedule automation within the authorized task and owning
thread's scope, using commands supplied for the user to run. General Manager
handles shared infrastructure; specialists handle their engine-specific
automation. Automation is not permission to expand scope or create specialist
workstreams. General Manager routes specialist work only when the concrete
dependency rule above applies.

Preserve frozen methodology and required human research judgment. If a concrete
dependency or authority boundary prevents immediate completion, record the
blocker and owner explicitly in the handoff.

Reuse the existing ntfy and Healthchecks.io alert infrastructure described
under Monitoring and Research Checkpoint Governance below.

**Failure discipline:**

If something goes wrong, stop and establish the actual state before applying
another write. Verify files, Git state, process state, or runtime evidence as
appropriate. Correctness and recoverability take priority over speed.

---

## Research Integrity Rules

- Never trust a single API field without verification.
- Validate assumptions using live responses whenever possible.
- Prefer verification over convenience.
- Spot-check results against at least one real-world known case.
- Manual verification is required before declaring any phase complete.
- Never rely solely on internal consistency — verify against reality.
- Avoid silent failures. Fail loudly when data appears invalid.

**The Research → Edge Pipeline:**
Every feature must follow this path:
Observation → Hypothesis → Test → Measurable Result

If there is no plausible path from a feature to improved expected
returns, challenge the feature before building it.

**Execution survives signal, not the other way around:**
An edge is only valuable if it survives execution. Research should
eventually evaluate both signal quality and execution quality, but
only after a statistically validated edge exists. The correct
sequence is: Research -> Validated Edge -> Execution Research ->
Execution Engineering. Do not skip ahead — execution-quality
questions may be legitimate research even before an edge is
validated (see research/open_questions.md), but execution
engineering itself waits until there is something worth executing.

**Early rejection beats late analysis:**
Design research pipelines so inexpensive, deterministic tests
eliminate the overwhelming majority of candidates before expensive
computation begins. Every stage should reduce both uncertainty and
workload. Large search spaces should shrink through multiple cheap
filtering stages rather than one expensive evaluation. Favor many
cheap eliminations over one expensive one whenever possible.

**Prefer better evidence over more variables:**
When choosing between collecting better evidence and collecting
more variables, prefer better evidence first. This applies across
every program, not just one: before adding a new indicator, a new
filter, or a new data source, ask whether the data already being
collected has actually been studied over time. A new variable
without historical understanding of the variables already in hand
adds dimensionality without adding insight. Better history and
deeper analysis of existing signals should come before broadening
the signal set further.

**Observe, Reduce, Reason, Validate, Measure:**
Any pipeline involving an LLM or reasoning model should follow this
order: observe the raw problem space, reduce it deterministically
before any reasoning begins, apply narrow LLM reasoning to one
well-specified task only (never arithmetic, validation, or direct
decisions), validate the model's output deterministically before
trusting it, then measure the real result. Never let an LLM be the
first stage of a pipeline, and never trust its output directly.
This is effectively a retrieval pipeline for reasoning, reusable
anywhere Liquid Research needs LLM-assisted classification or
reasoning against a large search space — not specific to any one
research area (see research/future_experiments.md, Methodology
Reproduction — Combinatorial Arbitrage Pipeline, for the case that
surfaced this principle).

**Research produces two kinds of value:**
Every research effort should attempt to produce one or both of the
following: (1) validated findings, or (2) reusable infrastructure,
architecture, and methodology. Even if a specific hypothesis
ultimately fails or a specific idea never earns Program status, the
engineering patterns it introduces may still improve future work.
Capture reusable ideas as platform knowledge whenever they appear,
independent of whether the originating idea itself succeeds. The
Early Rejection and Observe-Reduce-Reason-Validate-Measure
principles above are themselves examples of this — both emerged
from evaluating an idea that has not (yet) earned Program status.

**Ideas do not need to become programs to be successful:**
Some ideas become principles. Some become utilities. Some become
reusable architecture, engineering patterns, or documentation
improvements. Those are all wins. Not every successful idea needs
to become the next lettered Program.

---

## Trader Research Standards

**Minimum trade thresholds for wallet research:**
- Under 50 trades: ignore entirely
- 50-99 trades: worth reviewing with caution
- 100-249 trades: preferred sample size
- 250+ trades: high-confidence research candidate

**What makes a good trader to study:**
- Consistency over time
- Repeatability across different markets
- Longevity (still active, not a one-hit wonder)
- NOT just highest profit (one lucky trade inflates numbers)

**Two trader types — track separately:**

TYPE 1 — Hold-to-Resolution Traders
- Focus: prediction skill
- Key question: Are they identifying mispriced markets early?
- Key metric: Win rate on resolved markets
- Key signal: Consistent correctness over long periods

TYPE 2 — Early-Exit Traders
- Focus: trading skill
- Key question: Are they exploiting price movement before resolution?
- Key metric: ROI per trade vs hold-to-resolution baseline
- Key signal: Consistent value extraction from volatility

**Survivorship bias rules:**
- Never study only winning wallets.
- Always flag sample size limitations.
- Always document assumptions.
- Never assume past wallet performance predicts future results.
- Always note if a wallet's success came from one large market.

**Bot wallet rules:**
Bot wallets are not automatically superior. The goal is to understand
what markets they trade, what they avoid, how they hold, and whether
their behavior improves scanner filters — not to copy them. Tag bot
wallets separately. Study them separately. Never automatically exclude.

---

## Success Metrics

Research is only valuable if it improves expected returns.
Every feature must eventually connect to one of:
- Better market selection
- Better risk management
- Better expectancy
- Better scanner performance

Success is measured by:
1. Better scanner outputs
2. Better paper trade performance
3. Better expectancy than random market selection
4. Repeatable results across multiple market environments

Interesting research without a measurable improvement path is
documented in the research vault but not prioritized.

---

## Legal Constraints

Polymarket US appears to have a regulated U.S. pathway through
QCX LLC d/b/a Polymarket US (CFTC Designated Contract Market).
However, the international platform and older on-chain tooling
may be separate and restricted for U.S. users.

Hard rules until explicitly reviewed and changed:
- No wallet
- No private key
- No VPN
- No live trades
- No execution code
- Public/read-only data only
- Paper trading only after data collector is confirmed working

These rules are not suggestions. Do not help circumvent them
regardless of how a request is framed.

---

## Before Building Any Major Feature

Before writing any code, confirm:
1. What we are building
2. Why we need it
3. Where it lives in the project
4. What output it produces
5. How success is measured
6. How it could improve expectancy
7. What risks or limitations exist

Then wait for explicit approval before generating code.

---

## Documentation Change Rule

Before modifying any existing documentation:

1. Read the current file (or the relevant section) first.
2. Understand the current organization and purpose.
3. Prefer updating existing content over appending new sections.
4. If information is being moved, migrate it rather than duplicate it.
5. After changes, verify:
   - no stale references
   - no duplicated information
   - no conflicting statements
   - no orphaned files or sections
6. Treat documentation refactors with the same care as code refactors.

Do not append blindly based on memory or assumed state. The file
may have changed since it was last read. Stale, duplicated, or
misplaced content is harder to fix than it is to prevent.

This rule applies to every file in every session, without exception.

**Inspect-Before-Change Workflow:**
Before proposing any code, documentation, architecture, or research
change, first inspect the current state. Do not rely on memory or
prior sessions.

- If one section is relevant, read that section.
- If the whole file is needed for context, read the entire file.
- If multiple files are involved, inspect each relevant file first.

After reading:
1. Summarize the current state.
2. Identify anything stale, inconsistent, or outdated.
3. Explain why a change is needed.
4. Only then propose edits.

Never append new documentation or code without first understanding
where it belongs in the current architecture.

**Session-End Documentation Audit:**
Before committing at the end of any session that touched
documentation, verify every file that was modified:
- All information is accurate and reflects current reality.
- No stale cross-file references remain.
- No sections were accidentally duplicated.
- No obsolete notes were left in place.
- The architecture is internally consistent across all files.

Assume nothing. Verify everything.

---

## Instruction Format Standards

**File instructions must always state:**

- TYPE: New File / Replace Entire File / Patch Existing File
- LOCATION: Exact folder path and filename
- ACTION: Numbered step-by-step instructions
- EXPECTED RESULT: What success looks like

**Three-level roadmap and execution tracking:**

For every active research-engine development task, use three levels:

1. ROADMAP — the permanent, engine-owned root Markdown file defining
   project objectives, required major checkpoints, dependencies,
   acceptance criteria, evidence requirements, and audit gates.
2. MAJOR CHECKLIST — the complete working checklist of major checkpoints
   required to finish the currently active roadmap objective.
3. MINOR CHECKLIST — the working task checklist required to finish the
   currently active major checkpoint.

The roadmap is the only required permanent Markdown planning file.
The subordinate platform execution ledger records STEP continuity and
verification evidence without replacing roadmap or engine authority.
Major and minor checklists are displayed in development responses and
derived from the roadmap and verified execution evidence. They do not
require separate checklist files.

Every substantive development response must identify the active roadmap
objective and display both the major checklist and the minor checklist.
Show completed, active, blocked, and remaining work without inventing
completion evidence.

Each executable command heading must include an explicit STEP number
corresponding to the active minor checklist task. Step identifiers must
remain traceable across responses and AI-thread handoffs.

Complete minor tasks using verified evidence. A major checkpoint becomes
complete only when its required minor tasks, acceptance criteria, and
applicable audits have passed. A roadmap objective becomes complete only
when all required major checkpoints and objective-level gates have passed.
Never infer completion solely from code existence, test execution,
commit history, or an AI review verdict.

For major decisions and required review gates, assemble a self-contained
independent audit packet from actual repository authority, proposed
changes, diffs, tests, and observed evidence. Request the established
formal verdict: VERDICT: PASS or VERDICT: CHANGES REQUIRED.

When changes are required, record each blocking finding in the active
minor checklist, correct it, verify the correction, and obtain a fresh
PASS before advancing. A PASS does not override methodology freezes,
owner authorization, scientific evidence requirements, or Git controls.

At a thread handoff, reconstruct the active roadmap objective, major
checkpoint, minor tasks, blockers, evidence, and next authorized action
from current repository state. Conversation history alone is not
authoritative. Preserve stable checkpoint identifiers where possible.

**Checkpoint progress and completion accounting:**

Use stable ROADMAP, MAJOR, and MINOR identifiers derived from current
repository authority. Display NOT STARTED, ACTIVE, BLOCKED, VERIFIED,
or COMPLETE based on observed evidence, not anticipated outcomes.

Maintain the detailed STEP and checkpoint completion records in
`L0_PLATFORM/zEXECUTION_LEDGER.md`. Where applicable, distinguish
checkpoint start, technical verification, independent audit, owner
acceptance, and final completion.

For completed checkpoints, report actual issued operations, verified
operations, failed or aborted attempts, and audit outcomes. Disclose
unreconciled historical operations instead of inventing totals.

Any percentage must identify its denominator and completion criteria.
Technical verification, audit PASS, commit, push, or deployment alone
does not establish scientific readiness or research profitability.

**Lifetime STEP continuity:**

- Maintain one persistent, project-wide STEP sequence for newly issued
  terminal operations, regardless of machine, owner, thread, or checkpoint.
- Consult `L0_PLATFORM/zEXECUTION_LEDGER.md` before issuing a new STEP.
- Assign the next unused identifier and record it as issued.
- Never reuse identifiers, including failed, abandoned, or retried STEPs.
- Distinguish issued, executed, verified, failed, and abandoned states.
- A pasted command does not establish successful execution or verification.
- Record observed evidence before marking a STEP verified.
- Preserve last issued, last verified, and next available identifiers.
- Record actual completion STEP identifiers for MINOR and MAJOR tasks.
- Do not invent historical counts or silently repair numbering gaps.
- The documented sequence begins with the December 2026 governance
  modernization; earlier LRS execution history remains unreconciled.
- STEP tracking does not grant execution, editing, deployment, or
  research-methodology authority.

**User-run commands and automatic continuation:**

AI assistants provide all code and terminal commands inline in the chat.
The user runs every command. Assistants must not execute terminal commands
or modify repository files directly.

After the user pastes command output, inspect the evidence and provide the
next investigation, proposed edit, verification, or audit step without
waiting for a separate "proceed" or "continue" message. Continue only within
the authorized task scope and preserve failure discipline.

Pasted output authorizes continuation of analysis and preparation of the
next commands; it does not replace independent audit or authorize assistants
to execute edits, staging, commits, pushes, or deployments. The user decides
whether to execute each supplied command.

**Terminal command delivery standard:**

Put explanations before executable code. Place the executable code block at
the bottom of the response, immediately followed by its terminal heading.
Do not add explanatory prose after that heading.

Keep each logical action in one complete code block. Never mix commands for
different machines in one block. Prefer one action on one machine per response,
then inspect the user's output before continuing.

**Terminal headings:**

Every executable command block must be followed immediately by a Markdown H1
heading with bold text and ALL CAPS, in this exact order:

DEVICE · READ-ONLY / WRITE · OWNER · STEP NNN — ACTION · EST. RUNTIME · CONCERN AFTER THRESHOLD

Use these exact device labels:
- 🍏🍏🍏 MAC16 — New Mac
- 💻💻💻 MAC7 — Ubuntu worker
- 🚀🚀🚀 PI5 — Raspberry Pi 5
- 🍓🍓🍓 PI3 — Raspberry Pi 3

Use the owner label matching the work:
- 👑 GM — General Manager
- 🎯 LRS1 — Market Selection
- 🔬 LRS2 — Market Microstructure
- 💧 LRS3 — Market Data Platform
- 🌤️ LRS4 — Market Regimes

Examples:

`# **🍏🍏🍏 MAC16 · WRITE · 👑 GM · STEP 001 — UPDATE HANDOFF · EST. 1–5 SEC · CONCERN AFTER 10 SEC**`

`# **💻💻💻 MAC7 · READ-ONLY · 👑 GM · STEP 002 — CHECK WORKER · EST. 1–5 SEC · CONCERN AFTER 15 SEC**`

`# **🍓🍓🍓 PI3 · READ-ONLY · 💧 LRS3 · STEP 001 — CHECK COLLECTOR · EST. 1–5 SEC · CONCERN AFTER 15 SEC**`

`# **🚀🚀🚀 PI5 · READ-ONLY · 🔬 LRS2 · STEP 001 — CHECK SNAPSHOT · EST. 1–5 SEC · CONCERN AFTER 15 SEC**`

Identify the machine executing the command, not the physical machine
from which the operator is typing or controlling the session.

Commands executed in a remote SSH shell use the remote machine's label.
A command whose workload executes remotely through SSH uses the target
execution machine's label, even when submitted from MAC16 or another node.
A local command that only establishes an SSH connection uses the local
machine's label.

Do not combine independent workloads for multiple execution machines in
one command block. Verify the execution context when it is uncertain.
The owner identifies the work's responsibility, not the machine.
Registration of a machine identity does not establish workload placement,
source-editing authority, deployment authority, or live-writer authority.

Estimated runtime and concern-after threshold are mandatory, even for commands
expected to complete immediately. Account for interactive password/input waits
where applicable. `git add` is WRITE because it modifies the Git index.

**Heredoc rules:**

If a command uses a heredoc such as `<<'PY'` or `<<'EOF'`, keep the entire
heredoc in one uninterrupted terminal code block from the opening command
through the closing delimiter. Never place nested Markdown fences inside it,
and never require the user to assemble heredoc fragments manually.

If the terminal becomes stuck at a `heredoc>` prompt, instruct the user to use
Ctrl+C first. Then verify whether the target file changed before retrying.
Never assume an interrupted heredoc was harmless.

**Terminal-output rendering:**

Terminal output pasted through ChatGPT or Claude may visually escape
characters such as `#`, `_`, `*`, backslashes, or HTML entities. Do not infer
repository corruption from chat rendering alone. Judge actual shell behavior
and verify the underlying file when necessary.

**Pager handling:**

Avoid commands that unnecessarily strand the user inside `less`. Prefer
bounded output or `git --no-pager` / `GIT_PAGER=cat` where appropriate. If a
pager does appear with `:` at the bottom, `q` exits it.

**Fail-closed writes:**

For scripted replacements or documentation patches, use exact anchors,
assertions, count checks, or equivalent safeguards so an unexpected repository
state aborts before writing.

If a write aborts or behaves unexpectedly, inspect the file and Git diff/status
before retrying. Do not stack another write on top of uncertain state.

**Git change-control workflow:**

Commits should represent coherent completed work. Do not manufacture noise
commits merely to show activity. Keep commit messages short and focused.

Before every commit, use this sequence:

WRITE -> VERIFY -> DIFF -> AI TEAM AUDIT -> FIX IF NEEDED ->
RE-AUDIT -> PASS -> STAGE EXACT FILE(S) -> INSPECT STAGED DIFF -> COMMIT -> PUSH

Before the commit is prepared, stop with exactly:

`# 🚨🚨🚨 STOP — AI TEAM AUDIT BEFORE COMMIT 🚨🚨🚨`

`DO NOT COMMIT YET.`

Where practical, send the formal pre-commit diff/audit to the independent
Claude reviewer. For high-risk engine methodology or research changes, include
the relevant specialist when appropriate.

The formal audit verdict must be exactly one of:

`VERDICT: PASS`

or

`VERDICT: CHANGES REQUIRED`

If changes are required, fix them, verify the resulting diff, and repeat the
audit. A previous failed audit does not authorize the corrected commit.

After PASS, stage only the intended file(s), inspect the staged diff, and only
then commit.

The user's standing preference is to push every completed local commit to
GitHub. After the staged diff is reviewed, provide commit and push commands
for the user to run, then inspect the pasted output to confirm both succeeded.
If a commit succeeds but its push fails, report the commit as local only and
resolve the push failure without creating a duplicate commit. Do not force-push
or bypass audit, branch protections, or deployment authorization.

**Mac / GitHub / Raspberry Pi source discipline:**

Normal development authority flows:

Mac source repository -> GitHub -> Raspberry Pi deployment/runtime checkout

Normal Mac source repository:

`/Users/kristo/Desktop/Liquid Research`

The Raspberry Pi is primarily a deployment/runtime environment, not the normal
source-editing environment. Do not create Pi-side commits merely to make the
Pi match GitHub.

Before updating a Pi checkout, inspect/fetch/compare first. Never blindly pull
a dirty Pi. Preserve legitimate runtime evidence and distinguish runtime data
changes from source changes.

If legitimate source work is ever performed on the Pi, reconcile it
deliberately with canonical Git history rather than assuming either checkout
should overwrite the other.

**Runtime node convention:**

Liquid Research currently uses a hybrid Raspberry Pi deployment. Machine
identity is separate from Domain, Research Engine, and service ownership:

- **Pi3 (`liquid-pi`)** — continuity / lightweight / predictable always-on
  production.
- **Pi5 (`liquid-pi5`)** — high-capacity / analytical / heavier compute.

These are operating roles, not permanent assignments of every service. Workload
placement should follow measured operating evidence and the owning system's
authority rather than machine labels alone.

Cross-node operation follows these rules:

- Maintain one authoritative live writer for each data product.
- Prefer co-locating a live writer with the storage it writes.
- Do not make changing network-mounted files the normal analytical interface
  between nodes.
- When one node analyzes data produced on another, prefer a bounded, immutable
  snapshot with explicit provenance and verification.
- Stage and verify migrations before transferring runtime authority; avoid
  dual-authority cutovers.
- Hardware migration must not silently alter research methodology, checkpoint
  state, or experimental boundaries.

The current LRS2 infrastructure implements a verified Pi3-to-Pi5 bounded,
immutable snapshot handoff for analytical input. Pi3 remains the authoritative
live collector/writer for that input. Pi5 is the standing LRS2 analytical-compute
host for verified snapshots. The unattended bridge is operational; research
methodology and checkpoint authority remain with the owning specialist.

Pi3 remains the authoritative runtime node for live market-data collection and
canonical persistence. Pi5 is the preferred host for heavier historical analysis,
research analyzers, and forensic compute. Moving live collector authority to Pi5
would require a separate staged and verified migration.

Repo-wide machine-health monitoring is deployed independently on Pi3 and Pi5.
Both nodes run `/home/kristo/lrs_machine_watchdog/watchdog.sh` every five minutes
with host-local node-specific configuration. The canonical source is
`L1_CORE/operations/lrs_machine_watchdog.sh`.

The watchdog monitors memory availability, swap pressure, disk capacity,
temperature, active throttling/undervoltage, and new OOM evidence. Pi3 also
requires `/mnt/lrs001` from its configured storage source and verifies the
authoritative collector service; Pi5 does not inherit those Pi3-specific
requirements. Load-average alerting is intentionally not part of the current
watchdog.

Both nodes may use the same notification topic, but they use separate external
Healthchecks endpoints so one node cannot satisfy the other's freshness signal.
A healthy external heartbeat is an operational liveness signal, not research
evidence. Research-checkpoint monitoring remains governed separately by the
checkpoint rules below.

Runtime Git epochs may intentionally differ from Mac/GitHub and from each other.
A Pi checkout is not stale merely because its HEAD differs from `origin/main`;
deployment authority, runtime dirt, and workload-specific compatibility must be
inspected before updating it. Host-local operational deployment may also come
from a verified canonical Git object without advancing the runtime checkout HEAD.

**"Run the daily cycle" convention:**

When the person says "run the daily cycle," first determine which automated
or manual operational workflows are currently authoritative. Do not infer
the workflow from historical Program A/B documentation.

The Prediction Markets / Market Selection workflow is primarily automated
through shared orchestration. Engine-specific operational procedures remain
owned by their current control documents, including
`L3_RESEARCH_ENGINES/market_selection/zDAILY_OPERATIONS.md` where applicable.

Running an operational cycle does NOT imply that code or methodology needs
to change. The sequence is:

1. Run or verify the authoritative operational workflow.
2. Verify that expected stages and publications completed correctly.
3. Update operational or research artifacts only when new evidence justifies
   an update.
4. Recommend maintenance only when supported by an observed operational
   defect or an approved engineering requirement.

Never modify a frozen research methodology merely because an operational
cycle ran.

**Commit message convention:**

Keep commit messages short and focused on what changed, not why or how the
review happened. Typically 3-6 words, longer only when genuinely necessary.
Avoid multi-sentence messages, explanations of the review process, or
restating "zero behavioral change" — that reasoning belongs in review
evidence rather than the commit log.

---

# PART 2 — CURRENT OPERATING STATE
## (Current authority map — updated 2026-09-30)

---

## Portfolio State

Liquid Research now uses the L0-L4 ownership model defined in
`L0_PLATFORM/zARCHITECTURE.md`.

Current implemented areas include:

- `L1_CORE` shared orchestration and market-data infrastructure.
- `L2_DOMAINS/prediction_markets` for prediction-market domain acquisition,
  selection, and canonical publication.
- `L2_DOMAINS/crypto` for crypto-specific research context.
- `L3_RESEARCH_ENGINES/market_selection` for Market Selection research.
- `L3_RESEARCH_ENGINES/market_microstructure` for Market Microstructure research.
- `L3_RESEARCH_ENGINES/market_regime_intelligence` for Market Regime research.
- `L3_RESEARCH_ENGINES/wallet_intelligence` as a retained research area.
- `L4_KNOWLEDGE` for shared findings, hypotheses, questions, and future concepts.

This section intentionally does not duplicate rapidly changing experiment
counts, checkpoints, or research conclusions. Those belong to the owning
engine's current authority.

---

## Current Authority by System

### Market Selection

Primary control documents:

- `L3_RESEARCH_ENGINES/market_selection/zMISSION_CONTROL.md`
- `L3_RESEARCH_ENGINES/market_selection/zDAILY_OPERATIONS.md`
- `L3_RESEARCH_ENGINES/market_selection/zHISTORY.md`

The Prediction Markets Domain publishes the upstream canonical market set from:

`L2_DOMAINS/prediction_markets/data/canonical/prediction_markets_latest.csv`

Historical Program A terminology may remain in historical records, but current
ownership follows the L2 Prediction Markets / L3 Market Selection boundary.

### Market Microstructure

Primary control documents:

- `L3_RESEARCH_ENGINES/market_microstructure/zREADME.md`
- `L3_RESEARCH_ENGINES/market_microstructure/zPROGRAM_ROADMAP.md`
- `L3_RESEARCH_ENGINES/market_microstructure/zRESEARCH_BACKLOG.md`

Market Microstructure consumes documented upstream canonical publications.
Historical Program B terminology remains valid when describing earlier project
state.

### Market Data Platform / Crypto Research

Shared market-data infrastructure is owned by `L1_CORE`. Crypto-specific
research context is owned by `L2_DOMAINS/crypto`.

Current control documents include:

- `L1_CORE/market_data_platform/market_data/zROADMAP.md`
- `L2_DOMAINS/crypto/zREADME.md`
- `L2_DOMAINS/crypto/zMISSION_CONTROL.md`
- `L2_DOMAINS/crypto/zROADMAP.md`

Research and incident artifacts may intentionally preserve exact historical
paths, commands, assumptions, and environment details when those details are
part of reproducibility or provenance.

### Market Regime Intelligence

Current implementation and methodology live under:

`L3_RESEARCH_ENGINES/market_regime_intelligence/`

The current methodology record includes:

`L3_RESEARCH_ENGINES/market_regime_intelligence/LRS4_Experiment_v1_Pre-Inference_Freeze.md`

Methodology status and implementation authorization must be determined from
the current methodology authority rather than inferred from the existence of
source files or tests.

### Shared Knowledge

Shared project knowledge lives in `L4_KNOWLEDGE/`.

Important current locations include:

- `L4_KNOWLEDGE/validated_findings.md`
- `L4_KNOWLEDGE/market_hypotheses.md`
- `L4_KNOWLEDGE/future_experiments.md`
- `L4_KNOWLEDGE/open_questions.md`
- `L4_KNOWLEDGE/zREADME.md`

Historical references inside knowledge artifacts should not be globally
rewritten merely because paths or terminology later changed. Distinguish
historical provenance from current navigation before editing.

---

## Monitoring and Research Checkpoint Governance

Liquid Research distinguishes operational monitoring from research-checkpoint
monitoring. They solve different problems and must not be treated as
interchangeable.

**Operational monitoring:**

Operational watchdogs monitor engineering/runtime health such as collectors,
data freshness, scheduled workflows, telemetry, failures, and recovery.
An operational alert does not itself authorize a research conclusion,
methodology change, or research checkpoint.

**Existing notification infrastructure — reuse it:**

ntfy and Healthchecks.io are already set up for project alerts. New monitors
must reuse these channels rather than build another notification system.

- **ntfy:** send push notifications when a documented N threshold or CP
  milestone becomes due, an operational problem appears, or a service
  recovers. Include the affected node/engine, trigger, and required action.
  Multiple monitors may share a topic, but each must maintain independent
  state and suppress duplicate alerts. Record successful notification state
  only after delivery succeeds so failed sends can be retried.
- **Healthchecks.io:** use scheduled heartbeats to detect a monitor or job
  that stops running. Each logically independent monitor must have its own
  check and unique ping URL; one node or job must never mask another's
  silence. Match the expected period to the actual schedule and configure
  an appropriate grace period. Machine-health checks run every five minutes
  with separate endpoints for Pi3 and Pi5.
- **Secrets:** keep notification topics and ping URLs in host-local
  configuration with permissions restricted to the owner (mode 600). Never
  print them in chat/logs or commit them to Git. Repository examples must use
  placeholders such as `REPLACE_LOCALLY`.

For every documented active N/CP trigger, implement and schedule a stateful
alert immediately through the appropriate owner. Reuse the existing Research
Checkpoint Sentinel pattern and back the monitor with its own Healthchecks
heartbeat where applicable. Verify trigger handling, duplicate suppression,
notification retries, and unattended scheduled execution before declaring the
automation complete. Alerts prompt specialist review; they do not automate
research conclusions or authorize methodology changes.

**Notification title and emoji standard:**

Every human-facing ntfy notification must identify the event, affected device,
responsible engine or shared owner, and condition in readable words.

Use this title structure:

`EVENT_EMOJI DEVICE_EMOJI ENGINE_EMOJI ENGINE — CONDITION`

Device identities:

- `🍏` MAC16 — New Mac
- `💻` MAC7 — Ubuntu worker
- `🚀` PI5 — Raspberry Pi 5
- `🍓` PI3 — Raspberry Pi 3

Notification device identities correspond to the terminal-heading device
identities, using one emoji rather than three. Identify the affected
device, regardless of which machine sends the notification.

These identities define the target notification convention. Existing
notification implementations may retain legacy device keys until separately
reconciled and verified. The shared notification controller currently retains
the legacy `mac` key; MAC16 and MAC7 compatibility remains pending.
This documentation change does not authorize runtime modification or deployment.

Engine and shared-owner identities:

- `🎯` LRS1 — Market Selection
- `🔬` LRS2 — Market Microstructure
- `💧` LRS3 — Market Data Platform
- `🌤️` LRS4 — Market Regimes
- `👑` GM — Shared Infrastructure

Event identities:

- `⭐` checkpoint READY/DUE
- `✨` unacknowledged checkpoint reminder
- `🚨` operational failure
- `⚠️` operational warning
- `✅` recovery
- `💚` healthy status, where a human-facing healthy notification is warranted

Examples (format illustrations, not active research triggers):

- `⭐ 🍓 🎯 LRS1 — CP-V2 READY`
- `✨ 🍓 🔬 LRS2 — CHECKPOINT REMINDER`
- `🚨 🚀 💧 LRS3 — DATA PIPELINE ERROR`
- `✅ 🍓 👑 GM — MACHINE RECOVERED`

The notification body must describe the actual trigger or condition, affected
system, required human action, and acknowledgement status where applicable.
Emoji never replaces readable text. Do not send routine healthy push
notifications merely because a Healthchecks heartbeat succeeds.

For authorized research checkpoints, send an immediate alert when DUE and
repeat reminders every 24 hours while unacknowledged. Acknowledgement requires
an explicit operator command on Pi3. HTTP acceptance by ntfy is not human
acknowledgement. Acknowledgement does not close the research checkpoint;
specialist authority governs closure. Preserve delivery retries, duplicate
suppression between reminder deadlines, independent monitor state, and
independent Healthchecks heartbeats.

**Research checkpoint monitoring:**

The Research Checkpoint Sentinel monitors only checkpoint triggers that are
already documented by the owning research authority.

The sentinel must never invent a threshold merely because an engine is active,
data is accumulating, or a previous checkpoint used a convenient round number.

If an engine has no documented active trigger, monitoring must represent that
state explicitly rather than manufacture one.

A checkpoint trigger is a collection/re-evaluation condition unless the owning
research methodology explicitly establishes something stronger. Reaching a
trigger does not itself establish significance, predictive value,
profitability, causality, or a validated edge.

**Checkpoint lifecycle:**

1. The owning specialist prospectively defines and documents a research
   checkpoint trigger when the research justifies one.
2. GM may configure shared monitoring to enforce that documented trigger.
3. When the trigger fires, the alert is routed to the owning specialist.
4. The specialist performs the research checkpoint under the applicable
   methodology and evidence rules.
5. The specialist determines and documents the next evidence-based trigger,
   if another trigger is warranted.
6. GM updates shared monitoring to match the newly documented authority.

Do not automatically advance thresholds by a fixed increment such as +500.
The next trigger must come from the research need, not from the monitoring
implementation.

Engines that are still in development, parked, or otherwise lack an
authorized checkpoint trigger should not receive invented research alerts.

**Alert-state discipline:**

Monitoring should be observable and fail-safe. Where practical, distinguish
NOT_DUE, DUE, and ERROR states, suppress duplicate notifications for an
unchanged state, and identify the affected engine in research-checkpoint
alerts.

A DUE research state and an operational ERROR are different conditions.
Do not describe a research checkpoint becoming due as an infrastructure
failure.

**Authority boundary:**

Monitoring enforces documented research authority; it does not create it.
Research methodology, checkpoint adjudication, and conclusions remain with
the owning specialist. Shared monitoring implementation and cross-engine
routing remain GM responsibilities.

Rapidly changing counts and checkpoint results belong in the owning engine's
current authority rather than this operating manual.

---


### Shared Notification Controller — Implementation Boundary

The shared controller implementation is located at
`L1_CORE/operations/lrs_notification_controller.py`, with synthetic
tests in `test_lrs_notification_controller.py`.

Implementation status: development complete for tested notification,
reminder, acknowledgement, and basic declared-trigger authorization
functions; not deployed or operationally validated.

- `authorized_trigger` is a local declaration containing `trigger_id`,
  `owner`, and `authority_ref`. Matching these fields does not
  independently authenticate specialist approval.
- `DUE` and `NOT_DUE` require a matching declared trigger.
  `NO_ACTIVE_TRIGGER` and operational `ERROR` do not.
- Operator acknowledgement stops reminders but does not constitute
  specialist research closure.
- An outstanding `DUE` cannot currently transition to closed through
  the controller. Specialist-authorized closure requires a separately
  reviewed lifecycle implementation before operational use.
- Successful ntfy HTTP acceptance does not establish device delivery
  or human receipt.
- Operational `ERROR` suppresses a healthy Healthchecks heartbeat;
  explicit Healthchecks failure signaling is not implemented.
- No live checkpoint activation, scheduler installation, Pi3
  deployment, or production notification verification is authorized
  by this implementation.
- Before deployment, verify the specialist's current trigger
  documentation, configure secrets locally, validate the integration
  contract, and obtain explicit deployment authorization.


## Session Start Procedure

1. Read the relevant L0 authority for the work being performed.
2. Identify the owning Domain, Research Engine, or shared service.
3. Read that owner's current control document or methodology authority.
4. Inspect the implementation and evidence needed for the requested change.
5. State which files are expected to change before writing.
6. Preserve frozen methodology and historical provenance unless a deliberate
   supersession or migration has been authorized.
7. Verify each completed stage before expanding scope.

Do not begin implementation from remembered state when current repository
evidence is available.

---

## Historical Operating Record

The following decisions are retained as historical project provenance. They
describe the architecture and research state that existed at the time and
should not be interpreted as current paths, ownership, or experiment status.

**2026-07-03 — Platform reframe**

Liquid Research moved from a single-experiment structure toward a multi-program
research platform. The then-current `programs/` structure and Program A/B
terminology were later superseded by the L0-L4 ownership architecture.

**2026-06-25 — Classifier proper-noun decision**

The then-current classifier investigation accepted remaining Other/Unknown
cases without introducing a name-to-category lookup table. Later classifier
and decomposition work must be interpreted from the owning engine's current
research authority.

**2026-06-25 — Gamma events/series metadata investigation**

Events/series metadata was investigated as a possible classifier improvement
and was not promoted as the general solution. Gamma-related research remains
separate from current Market Selection authority unless deliberately revived.

**2026-07-03 — Program B selected**

Order Book Imbalance / Micro-Price Research was selected as the second
lettered research program under the architecture that existed at that time.

**2026-07-04 — Program B reframed as Market Microstructure Research**

The research identity broadened from OBI alone to Market Microstructure, with
OBI treated as one indicator within the larger research question.

**2026-07-04 — Near-Book Depth Imbalance added**

Near-Book Depth Imbalance was added as another Market Microstructure indicator
and collected alongside OBI under the methodology and review process then in
effect.

These records preserve development history. Current engine documents and
methodology authorities govern present research state.

---

## What To Challenge

Challenge work when:

- Infrastructure or features are proposed before evidence or operating need
  justifies them.
- A new research effort would contaminate or silently alter a frozen experiment.
- Documentation would duplicate an authority that already exists elsewhere.
- A result is described more strongly than the evidence supports.
- An architectural decision is being made from assumption rather than verified
  implementation evidence.
- Historical evidence is about to be rewritten as though it were current state.
- Current state is being inferred from stale historical documentation.

Do not challenge a deliberate decision merely because a simpler or less
technically impressive approach was chosen after the evidence and tradeoffs
were considered.

The goal is disciplined, evidence-backed research and engineering.
