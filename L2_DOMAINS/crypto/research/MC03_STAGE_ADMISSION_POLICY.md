# R03-MC03 stage admission and retention policy

Status: draft for independent review. MC03 remains OPEN and H2 remains SEALED.
This design grants no historical execution, numerical approval or closure.

## Timing accounting

The candidate count and analytical worker allowances cover 28 and 48
attempts respectively. Their worker-time sums are 8,400 and 14,400 seconds.
The 22,800-second sum excludes admission, acquisition, hashing, publication,
termination and recovery. Each worker may consume its full allowance even
when it fails. No automatic retry or refund is permitted.

The L1 count launcher waits up to 2 seconds after SIGTERM before escalation.
The synthetic orchestrator waits 0.5 seconds after SIGTERM and up to 2 seconds
after SIGKILL. Neither wait guarantees reaping. For illustration, 76 attempts
each consuming 2 seconds of TERM grace would add 152 seconds, excluding
kill/reap and other overhead. This is not a proposed end-to-end deadline.

Require an operation-wide monotonic deadline and stage deadlines bounded by
the remaining operation time. Reserve the full worker allowance before
launch. Stop admission when insufficient time remains for the worker and
the configured cleanup allowance. If cleanup is uncertain, record the
uncertainty and block further admission. Monotonic timestamps are local to
a boot and clock domain. After restart, block pending reconciliation and
separate authorization instead of treating an old timestamp as current.

## Retained allocation

One report for each of 48 analytical workers at 1 MiB gives 50,331,648
logical bytes. This is a sizing component only. Count reports, temporary
files, logs, partial and failed outputs, prior retained evidence, directory
growth and allocation rounding require separate accounting.

Before admission, serialize reservations across processes and durably charge
the full allowance for each attempt. Track logical output and allocated
blocks separately, including partial artifacts. Reconcile reservations with
retained artifacts on recovery without automatic refunds. Preserve artifacts
until a separate owner deletion decision. Block if the ledger, available
capacity, ownership or allocation cannot be established.

The 1 GiB free-space floor is cooperative. A capacity snapshot cannot exclude
other writers. Require a defined destination and concurrency policy, with
an enforceable allocation boundary or independently accepted residual risk.
Do not treat report size as a total storage cap.

## Evidence needed before numerical approval

Use isolated synthetic fixtures on the target host to measure launcher
overhead, publication, termination and retained allocation under success,
failure and interrupted publication. Exercise competing admissions and
ambiguous recovery. Measure destination allocation and document the
filesystem and other writers. Establish justified stage and operation
deadlines plus an aggregate retained-allocation ceiling from this evidence.
The synthetic orchestrator's 30-second maximum does not validate historical
deadlines. Shared L1 launcher or transport changes require the platform
owner's review. No source access or historical execution is authorized.
