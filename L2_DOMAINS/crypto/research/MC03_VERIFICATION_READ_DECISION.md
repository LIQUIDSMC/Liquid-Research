# R03-MC03 verification read budget proposal

Status: DRAFT for independent review. No verification, acquisition, or
historical execution is authorized. MC03 remains OPEN and H2 remains SEALED.

The v3 inventory observed 28 partitions, 227,731 paths and 1,009,697,774
path-based logical bytes. It did not read payloads or measure physical I/O.
The prior completed partition counts recorded 539,887,459 requested bytes.
That historical observation is not a budget for a new verification stage.

## Candidate count-stage reservation

The existing L1 counter's per-attempt limits are 12,000 files, 80 MiB
logical bytes, 80 MiB requested reads, 2,000,000 decoded rows, 300 seconds,
and 256 MiB virtual address space. A candidate initial pass of 28 attempts
would reserve 28 x 83,886,080 = 2,348,810,240 requested bytes and at most
8,400 worker seconds. These are arithmetic upper bounds for count workers
only, pending independent review and separate approval.

Reserve the full allowance durably before each launch. Serialize admission,
retain the charge on failure or interruption, and block on ambiguous recovery.
No automatic retry, refund or extra worker is included. The synthetic
reservation controller has no approved production launch integration.
The L1 worker must not be modified by LRS3 without the platform owner's gate.

## Unresolved limits

Hashing and additional verification reads need their own cumulative budgets.
Requested bytes do not measure physical device I/O. A physical I/O limit
or independently accepted alternative remains necessary. The count-worker
sum excludes launch, termination and publication overhead. Acquisition,
destination allocation, retained failures and full-stage deadlines remain
unapproved. Resolve these and validate the actual launcher before any run.
