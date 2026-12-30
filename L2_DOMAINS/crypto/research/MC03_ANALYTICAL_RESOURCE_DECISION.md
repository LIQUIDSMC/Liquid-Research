# R03-MC03 analytical resource decision proposal

Status: DRAFT for independent review. MC03 remains OPEN and H2 remains SEALED.
No historical execution or numerical approval is granted.

The combined Pi5 synthetic stress case took 194.433410 seconds and peaked at
229,343,232 bytes RSS. It reused fabricated fixture data across 48 shifted
instrument-day invocations. RSS does not measure virtual address space, and
this run does not establish historical worker performance.

## Candidate controls

| Resource | Candidate | Enforcement requirement |
|---|---:|---|
| Worker count | 48 sequential | Admit one worker at a time against pinned inputs |
| Worker address space | 2 GiB | Apply RLIMIT_AS before numerical imports |
| Worker runtime | 300 seconds | External monotonic timeout and bounded process-group termination |
| Aggregate worker runtime | 14,400 seconds | Charge full allowance before each launch |
| Report size | 1 MiB per worker | Bound output before publication |

These values are candidates based on synthetic configuration and 48 x 300
seconds. Aggregate worker time excludes orchestration, termination, I/O,
verification and acquisition. The two-second termination grace and reaping
require separate full-stage accounting. Retain failed attempts and prohibit
automatic retries or refunds. A timeout or uncertain termination blocks
progression. No historical worker is authorized.

## Outstanding evidence

Validate the actual launcher, durable admission and failure handling with
synthetic fixtures on the target host. Establish full-stage elapsed limits,
report and temporary allocation, retained failure ceilings and input
identity. Historical performance and virtual memory demand remain unknown.
Shared platform changes require the owning specialist's decision.
