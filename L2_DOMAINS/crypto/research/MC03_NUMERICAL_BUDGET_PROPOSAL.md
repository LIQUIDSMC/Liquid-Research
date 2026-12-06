# MC03 — Numerical Resource Budget Proposal

Status: DRAFT / UNAPPROVED
Baseline: 27dba09f7c774546ef4fb4b4a9668c750fa6f0ee
Historical execution: NOT AUTHORIZED
H2: SEALED

## 1. Evidence sources

- TIME_CONDITIONING_CAPACITY_CHECKPOINT.md
- TIME_CONDITIONING_EXPLORATORY_DRAFT.md
- MC03_SYNTHETIC_RESERVATION_ACCEPTANCE.md
- Crypto zROADMAP.md
- L1 partition_population_count.py
- L1 evidence_copy.py
- L1 transport_protocol.py
- L1 transport_receiver.py

The intervening LRS4 commit changes no LRS3 or shared L1 files.

## 2. Existing capacity evidence

- Observed partitions: 28.
- Observed paths: 227,731.
- Observed logical bytes: 1,009,697,774.
- Completed partition-count requested reads: 539,887,459 bytes.
- Synthetic combined stress runtime: 194.433410 seconds.
- Synthetic combined stress peak RSS: 229,343,232 bytes.

RSS is not address-space consumption.
Synthetic profiling is not historical capacity validation.

## 3. Candidate numerical ceilings

All values remain unapproved for the proposed historical operation.

| Resource | Candidate ceiling | Basis |
|---|---:|---|
| Inventory paths | 250,000 | 9.78% above observed |
| Inventory logical bytes | 1,100,000,000 | 8.94% above observed |
| Inventory elapsed | 1,800 seconds | Existing draft; evidence incomplete |
| Count attempt files | 12,000 | Existing L1 ceiling |
| Count attempt logical bytes | 80 MiB | Existing L1 ceiling |
| Count attempt requested reads | 80 MiB | Existing L1 ceiling |
| Count attempt decoded rows | 2,000,000 | Existing L1 ceiling |
| Count cumulative reservation | 2,348,810,240 bytes | 28 full allowances |
| Count worker runtime | 300 seconds | Existing L1 ceiling |
| Count worker address space | 256 MiB | Existing L1 configuration |
| Analytical worker runtime | 300 seconds | Existing exploratory draft |
| Analytical worker address space | 2 GiB | Existing synthetic configuration |
| Analytical worker count | 48 sequential | Existing exploratory design |
| Analytical aggregate worker runtime | 14,400 seconds | 48 x 300 seconds |
| Analytical report size | 1 MiB per worker | Existing draft |
| Minimum destination free space | 1 GiB | Cooperative synthetic safeguard |

Inventory margins are arithmetic headroom, not guarantees.
Synthetic combined profiling reused fixture data and does not
represent 48 independent historical loading and analytical workers.

## 4. Reservation accounting

Reserve the entire authorized per-attempt allowance before launch.

- Initial scenario: 28 attempts, 2,348,810,240 bytes.
- One additional attempt: 2,432,696,320 bytes.
- Two additional attempts: 2,516,582,400 bytes.

Additional attempts are arithmetic scenarios, not retry permissions.
No refunds, automatic retries, or admission under uncertain accounting.

Requested-read reservations do not measure physical device I/O.
The count allowance excludes separate verification and acquisition reads.

## 5. Enforcement mapping

| Control | Existing mechanism | Remaining requirement |
|---|---|---|
| Partition requested reads | L1 Budget.fetch | Bind allowance to authorized launch |
| Cumulative reservations | LRS3 synthetic controller | Operational integration |
| Worker memory | L1 RLIMIT_AS | Verify applicable launcher |
| Worker runtime | L1 external timeout | Separate full-stage deadline |
| Inventory paths and bytes | Per-partition controls | Corpus-wide enforcement |
| Acquisition logical bytes | L1 synthetic transport | Historical applicability |
| Destination free space | Cooperative capacity checks | Allocation and concurrent writers |
| Payload verification | SHA-256 mechanisms | Cumulative verification-read accounting |
| Failed attempts | Existing retention mechanisms | Aggregate retained-storage ceiling |

Existing direct worker entry points do not enforce LRS3 admission.
Retrospective aggregation is not preventive cumulative enforcement.

Synthetic transport defaults are not historical acquisition limits.
Cooperative deadline and capacity checks are not hard physical
resource guarantees.

## 6. Blocking numerical gaps

No numerical value is assigned without supporting evidence.

- Complete inventory elapsed-time evidence.
- Cumulative verification and hashing reads.
- Repeated physical device I/O.
- Acquisition source reads, destination allocation and transfer runtime.
- Temporary files and aggregate retained failed-attempt storage.
- Full-stage and full-operation elapsed time.

Count worker caps total 8,400 seconds.
Analytical worker caps total 14,400 seconds.

Their sum, 22,800 seconds, excludes orchestration, termination,
verification, acquisition and other overhead.
It is not an end-to-end deadline.

## 7. Failure policy

Exhausted, missing, invalid or uncertain budgets block admission.
Resource-limit failures must not produce successful completion records.
Retain incomplete and failed attempts.
Do not automatically retry, refund reservations or delete evidence.
Operations with unresolved mandatory ceilings remain blocked.

## 8. Ownership and restrictions

LRS3 owns crypto-specific numerical requirements and admission design.
Shared L1 remains unchanged.
Existing synthetic transport controls are reuse candidates only.

No historical source access, acquisition, deployment or outcome
computation is authorized by this proposal.

MC03 remains OPEN pending numerical justification, enforcement
mapping, synthetic acceptance, independent review and explicit
authorization.
