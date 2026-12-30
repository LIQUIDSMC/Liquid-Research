# R03-MC03 acquisition and retained storage proposal

Status: DRAFT for review. MC03 remains OPEN and H2 remains SEALED. No
historical transfer, source access, deletion or numerical approval is granted.

## Evidence and sizing

The v3 inventory observed 1,009,697,774 path-based logical bytes across
227,731 paths, including 3,092 multiply linked paths. At the proposed
inventory ceiling a copy of every path once would request up to
1,100,000,000 source bytes and write up to the same logical payload bytes.
Two full copies would imply 2,200,000,000 logical payload bytes retained.
These scenarios assume no deduplication and exclude filesystem overhead,
temporary files, reports and any additional verification reads. They do not
establish actual destination allocation or transfer time.

The retained 64 MiB synthetic local copy took 0.359088297 seconds, with
destination verification taking 0.055050136 seconds. A controlled failure
retained 16 MiB of its 64 MiB reservation. Network transfer was not tested.
The synthetic storage admission test used a fixed allocation snapshot and
1 GiB free-space reserve. It did not establish concurrent allocation safety.

## Proposed admission rules

Reserve the full approved destination allowance before starting a copy.
Account separately for logical payload, unique allocated blocks, filesystem
and directory overhead, temporary files, reports and retained failed attempts.
Use a serialized, durable ledger with no automatic refund or retry. Block if
prior retained allocation or the free-space floor cannot be established.
Preserve partial outputs until a separate owner deletion decision. A free-space
check is cooperative and cannot reserve capacity against other writers.

The 1 GiB floor is a candidate cooperative safeguard. A hard allocation cap,
aggregate retained-storage cap, transfer deadline and full-stage deadline
remain unapproved. Determine destination filesystem and transfer method,
measure synthetic allocation overhead and interruption behavior, and obtain
independent review of the proposed caps and concurrency policy. Network
performance cannot be extrapolated from the local fixture.

Shared transport changes require the platform owner's review. Validate the
actual launcher and its storage admission before requesting exact owner
authorization for any historical acquisition. No automatic progression from
inventory or verification is permitted.
