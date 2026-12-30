# R03-MC03 hashing and repeated I/O decision proposal

Status: DRAFT. No historical reads, acquisition or execution authorized.
MC03 remains OPEN and H2 remains SEALED.

The v3 metadata inventory measured 1,009,697,774 path-based logical bytes
across 227,731 paths, including 3,092 multiply linked paths. It did not
measure content identity, unique allocation or physical device I/O.

## Proposed accounting approach

For a single full pass over the observed paths, the observed logical read
volume would be 1,009,697,774 bytes if each path were read once in full.
At the proposed inventory ceiling, reserve up to 1,100,000,000 requested
payload bytes per full pass. Two full passes would require 2,200,000,000
requested bytes under that scenario. These are sizing scenarios, not
approved budgets. Footer/column reads, destination verification, retries,
and any extra hashing pass must be accounted separately before admission.

Reserve the full approved allowance before each attempt, persist the charge,
serialize admission, retain charges on failure and block on ambiguous state.
Do not deduplicate hard links without an approved identity policy. Enforce
read lengths before issuing reads and stop on overage. A new attempt requires
separate approval. The synthetic reservation controller still needs reviewed
operational integration with the owning launcher.

## Physical I/O boundary

Synthetic Pi5 reads showed 201,326,592 logical bytes and 134,217,728 process
read_bytes after advisory eviction. Cached reads reported zero read_bytes.
These observations are not a device I/O ceiling. Cache state, read ahead,
filesystem metadata and other writers can change physical I/O. Establish
an enforceable device control or obtain independent acceptance of a bounded
requested-read policy with explicit residual physical I/O uncertainty.
Do not infer a hard device limit from logical bytes or process counters.

## Remaining gates

Decide exact pass purposes and counts, source and destination hash coverage,
full-stage deadlines, failure retention, and acquisition allocation and
transfer budgets. Validate fail-closed integration synthetically and obtain
independent review and separate owner authorization before any historical
operation. Shared L1 changes require the platform owner's decision.
