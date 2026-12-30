# R03-MC03 inventory numerical decision proposal

Status: proposed for independent review. MC03 remains OPEN. No historical
operation or numerical budget is authorized by this proposal.

The completed v3 metadata record in
`methodology_evidence/MC03_V3_COMPLETE.json` (SHA-256
`c9026f40c41ad6976502eee401aa156186cccaadd7b958952749355f8e07a466`)
observed 28 partitions, 227,731 paths, 1,009,697,774 path-based logical bytes,
3,092 multiply linked paths and 23.749638774 seconds of scanning. Total
operation elapsed time was 23.792886632 seconds. Directory signatures do not
provide an atomic snapshot or content identity.

| Resource | Candidate ceiling | Evidence and enforcement |
|---|---:|---|
| Paths | 250,000 | 22,269 above observed; scanner checks before counting an additional path |
| Logical bytes | 1,100,000,000 | 90,302,226 above observed; scanner checks path size before admission |
| Elapsed seconds | 1,800 | 1,776.25 above observed scan time; cooperative monotonic checks, not a hard timeout |

These are proposed stop limits for the measured scope of 28 dates only. A
single observation does not guarantee future capacity. Hard links count once
per path. Logical bytes do not measure physical allocation or disk reads.
The v3 output guard separately checks a cooperative 1 MiB allocation allowance,
1 GiB free-space floor and eight free inodes. Concurrent external writers
can invalidate a capacity snapshot.

## Remaining decisions

Verification requires a separately authorized cumulative requested-read
reservation, hashing allowance, worker limits and full-stage deadline.
The 28 x 80 MiB count scenario equals 2,348,810,240 requested bytes and is
not an approved verification budget. Physical I/O remains unmeasured.
Acquisition requires separate transfer, destination allocation, runtime and
interrupted-artifact limits. Analytical worker, orchestration, report,
retention and full-operation limits remain independently unresolved.

Request independent review of the inventory proposal and its enforcement
boundaries. Any subsequent numerical approval and operation authorization
remain separate. MC07, MC09 and MC10 remain open. H2 remains sealed.
