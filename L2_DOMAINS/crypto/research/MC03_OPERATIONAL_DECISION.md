# MC03 operational decision

Status: owner approved the proposed limits and integration direction for
continued development. MC03 remains OPEN. H2 remains SEALED.

## Owner decision

The owner approved the operating limits, physical I/O policy and launcher
integration in this conversation. The approval applies to the proposed
limits below for development, except the 2 GiB allocation candidate.
The aggregate allocation ceiling and remaining unquantified limits still
need enforcement evidence and a decision.

For development, interpret the physical I/O policy as bounded requested
reads with residual uncertainty in device I/O. Device read amplification,
cache effects and other writers remain outside that bound. Record this
interpretation for confirmation in any exact historical authorization.
The owner authorized LRS3 integration work. Shared L1 changes remain with
the platform owner.

Historical verification, acquisition and analysis require separate decisions
with exact scopes and enforced limits. The current approval does not specify
those execution records. MC03 closure depends on integration and evidence
for the remaining limits.

## Recommended next step

The isolated synthetic coordinator is published in commit `d44a1c7`.
It connects durable reservations, worker timing and result publication.
Three Pi3 cases passed, covering success, worker failure and publication
failure. The independent source review passed.

The next decision is the destination and launcher ownership for any
operational integration. Keep shared L1 code under the platform owner's
control. Where integration requires an L1 change, send the specific interface
and ownership question to that owner.

For planning, propose a dedicated operator-owned directory at
`/home/kristo/lrs3-mc03-acquisition-v1` on liquid-pi, with mode 0700.
This is a proposed destination. It has not been created or approved for
historical data. Confirm the filesystem, capacity, retention owner and
concurrent writers before using it.

Use an LRS3 coordinator to own admission and evidence. The existing L1
transport receiver is explicitly a Mac local synthetic implementation and
does not support SSH or deployment. Any shared transport changes belong
with the platform owner. The LRS3 coordinator still needs integration with
the chosen acquisition launcher before operational use.

The Pi3 planning check found operator UID 1000, a mode 0700 parent,
45,848,252,416 available bytes and 2,922,027 available inodes. The proposed
destination was absent. These are point in time observations.

## Synthetic transfer measurement

On Pi3, an 8 MiB local synthetic copy with streaming SHA-256 and directory
synchronization took 0.730904 seconds. Destination verification took
0.119277 seconds. A retained 1 MiB partial brought the unique file
allocation to 17,825,792 bytes including the synthetic source. Directory
allocation was 4,096 bytes before report publication.

The probe used private storage under the proposed parent. It did not create
the proposed acquisition directory. Cache state and the local source limit
the interpretation of these timings. Network transfer and historical source
performance remain unmeasured.

The proposed acquisition would hash each source path during its copy and
verify the destination in a separate pass. At the candidate ceiling this
means up to 1,100,000,000 logical source bytes and the same number of
destination verification bytes. Count and other verification reads need
separate allowances. The transfer deadline and aggregate allocation cap
remain open.

Evidence is in `LRS3_MC03_TRANSFER_PI3_REPORT.json` and
`LRS3_MC03_TRANSFER_PI3_PROBE.log`, produced by
`mc03_synthetic_transfer_probe.py`.

## Synthetic acquisition launcher

The draft `mc03_synthetic_acquisition.py` generates its own 8 MiB input
in private storage. It reserves the full copy allowance before writing,
hashes during the copy, verifies the destination, and retains the temporary
file. It records completion after publication. The Pi3 run passed two cases
for successful copying and a controlled failure after 64 KiB. The failure
retained the partial and an incomplete operation record.

The execution log is `LRS3_MC03_SYNTHETIC_ACQUISITION_PI3_TEST.log`.
The fixture uses a cooperative 30 second deadline. It does not enforce a
filesystem quota or account for all controller and operation storage.
Its source and destination are local synthetic files. Independent review
passed for the synthetic fixture in commit `2e106b5`.

The 30 second deadline starts after fixture provisioning and can be exceeded
by blocking I/O. The copy reservation covers 8 MiB of logical payload.
Fixture data, allocation rounding, controller records and directory
growth require separate accounting. On an injected failure the operation
retains `incomplete.json`, the partial file and its reservation.

The remaining decision is the operating budget for the intended destination
and launcher. It must cover total retained allocation, verification reads,
transfer time and physical I/O uncertainty. The synthetic PASS provides
evidence for the fixture behavior only.

The coordinator's deadline is cooperative. Blocking publication can exceed
it. Its output records have a logical size bound, and controller evidence
and filesystem allocation require separate accounting.

## Decisions needed before historical operation

## Proposed planning limits

The owner approved the specified read and worker limits for development.
The 2 GiB allocation figure remains an unapproved planning candidate.
They require enforcement and exact execution scope before historical use.
A limit can stop a valid run before it finishes.

| Scope | Proposed limit | Basis |
|---|---:|---|
| Acquisition source read | 1,100,000,000 bytes | One path based pass at the candidate inventory ceiling, hashing during copy |
| Destination verification read | 1,100,000,000 bytes | One pass over the copied payload |
| Acquisition logical payload | 1,100,000,000 bytes | One copy, without hard link deduplication |
| New acquisition allocation | 2 GiB candidate only | Arithmetic headroom of 1,047,483,648 bytes above one full payload; no enforcement boundary established |
| Acquisition elapsed | 1,800 seconds | Proposed stop budget for planning, subject to measurement on the intended launcher |
| Count requested reads | 2,348,810,240 bytes | 28 full reservations of 80 MiB |
| Count worker time | 8,400 seconds | 28 workers at 300 seconds |
| Analytical worker time | 14,400 seconds | 48 workers at 300 seconds |

The allocation margin is arithmetic headroom. It has no demonstrated
filesystem guarantee. Include all newly retained files, directories,
controller records and failures in admission. Account for prior retained
artifacts separately before admitting a new run. Block if the total cannot
be established. The 1 GiB free space floor is cooperative.

The 1,800 second acquisition limit is a planning choice. The 8 MiB local
probe cannot establish historical transfer speed. Worker sums exclude
orchestration and cleanup. Stage and operation deadlines remain open until
the intended launcher and destination have been measured.

The proposed read policy fuses source hashing with copying. Any additional
source hash, footer or column read needs a separate reservation. The count
allowance covers count reads only. Analysis input reads and any extra
verification passes remain to be quantified. No automatic retries are
included.

The owner must decide whether to accept residual physical I/O uncertainty
under requested byte limits or require enforceable device controls. The
proposed allocation cap also requires an enforceable boundary or explicit
acceptance of the risk from concurrent writers.

### Remaining decisions

| Area | Evidence and decision needed |
|---|---|
| Verification | Define the purpose and number of footer, column, hash and destination reads. Set a cumulative requested byte limit for each stage. The count scenario reserves 2,348,810,240 bytes for 28 attempts. |
| Physical I/O | Choose an enforceable device control or explicitly accept residual uncertainty under a bounded requested read policy. Process counters do not establish a device ceiling. |
| Acquisition | Identify the destination and transfer method. Establish source and destination byte limits, transfer time and partial output retention. One full path based copy at the candidate inventory ceiling is 1,100,000,000 logical bytes. |
| Retained storage | Set an aggregate allocation ceiling covering reports, temporary files, failures, prior artifacts and filesystem overhead. Define how other writers are controlled or how the residual risk is accepted. The 1 GiB free space floor is cooperative. |
| Timing | Set stage and operation deadlines after measuring overhead on the intended launcher. The 28 count and 48 analytical worker scenarios total 22,800 worker seconds before orchestration, acquisition, hashing, publication and cleanup. |
| Integration | Establish the owning launcher and bind durable reservations before each launch. Block on uncertain accounting or termination. Retain failed charges and evidence. |

## Scope of the next decision

Identify the intended destination and owning launcher, then resolve the
limits in the table together. Use fabricated inputs for any further
measurement at that boundary. Record measurements and remaining limitations
together. Request independent review of material implementation changes and
the consolidated numerical decision when ready.

The owner can accept the proposed destination and LRS3 coordination boundary
for planning, or nominate another destination and launcher. Historical
acquisition requires a separate decision on the exact scope and limits.

Historical verification, acquisition and analysis each require a separate
owner decision identifying the exact scope, approved limits and retention
location. No automatic progression, retries or refunds are proposed.

The detailed candidate values and evidence references are in
`MC03_NUMERICAL_BUDGET_PROPOSAL.md`. The owner must resolve the limits above
before those candidates can become operating budgets.

## Synthetic enforcement update

The acquisition fixture now starts its cooperative deadline before creating
the fixture and measures unique inode allocation including directories and
controller records. It checks allocation during copying and before recording
completion. A separate 32 MiB fixture cap covers this small synthetic run.
The 2 GiB acquisition figure remains an unapproved planning candidate.
The 32 MiB fixture check does not enforce it. The 1,800 second stop budget
requires integration with the intended launcher.

Three Pi3 cases passed for successful copy, retained partial failure and
allocation refusal. The log is `LRS3_MC03_SYNTHETIC_LIMITS_PI3_TEST.log`.
Block allocation checks and monotonic checks remain cooperative. Blocking
I/O and filesystem allocation can exceed a check between observations.
Historical launcher integration, complete operation timing and independent
review of this update remain open.

## Analysis read accounting

The shared loader resolves the previous, target and next receipt dates for
each instrument day. Its first pass reads instrument and time columns.
Its second pass reads the required columns. Both visit every file in
those partitions. The 24 research dates and two instruments give 48 workers.

Using the pinned V3 metadata, sum the path based bytes for those three
partitions for each date, multiply by two instruments and two passes.
This gives 10,458,201,080 full file equivalent bytes and 2,390,528 file
visits. The largest worker's two passes total 260,424,674 full file
equivalent bytes. The metadata is not a current content identity.

These figures do not measure requested reads. Parquet can request footer
and column ranges repeatedly. The new synthetic stream charges each read
before returning bytes and shares the budget across passes. Two local
PyArrow 25.0.0 tests passed. A small 11,567 byte fixture requested 34,179
bytes across two passes. The stream accepts in memory bytes only.

The owner approved 512 MiB per analytical worker and 24 GiB across 48
workers for development. This is a stop budget of 25,769,803,776 requested
bytes. The full file equivalent measurement cannot establish that the
budget will suffice for historical input.

The LRS3 synthetic adapter reserves the full worker allowance against the
24 GiB ledger before exposing the shared loader's two passes. It charges
each PyArrow request against the worker budget. The adapter uses generated
Parquet bytes and replaces the loader interface in an isolated process.
Three local tests passed, including the actual loader on 6,000 fabricated
rows and the read guard's refusal path.

The LRS3 file reader now charges each requested read before `pread` and
checks the pinned file identity around the read. The synthetic adapter
exercises it through the shared loader using a private generated fixture.
Five local tests passed, including identity changes and budget exhaustion.
The adapter requires an isolated process because it replaces the loader's
Parquet interface during the call. The shared L1 source remains under
platform ownership.

The file identity check uses device, inode, size and timestamps. It does
not establish content identity or an atomic snapshot. The synthetic
adapter needs independent review and integration with the authorized
launcher and input manifest before historical use.

The corrected fixture records a failed terminal state for errors after
initial evidence publication. If failure publication itself fails, the
original error is preserved and the incomplete record remains. Failures
before initial evidence publication cannot have a terminal record.
Four Pi3 cases covered success, copy failure, allocation refusal and timeout.
The log is `LRS3_MC03_SYNTHETIC_FAILURE_PI3_TEST.log`.

Independent review passed the two corrections in commit `0558ef2`.
The reviewed source SHA-256 is
`6feedb971a2666316a8ee6b7edcd0fec6923fbacf0d3ce79f1e27bef21b97804`.
The reviewed decision SHA-256 is
`228ebe4d6bf991f380b3b044e17e6b5caf69c914654eefd8e7448ed8bd9f5f60`.
The review covers the synthetic fixture and the planning record.
The allocation candidate remains unapproved for operation.
