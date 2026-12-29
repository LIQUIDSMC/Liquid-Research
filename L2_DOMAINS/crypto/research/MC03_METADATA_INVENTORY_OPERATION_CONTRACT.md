# R03-MC03 — proposed one-off metadata inventory operation contract

Status: **PROPOSAL ONLY — NOT EXECUTABLE OR AUTHORIZED**. This document does
not approve a numerical MC03 budget, historical source access, or a Pi3 run.
MC03, MC07, MC09, and MC10 remain OPEN; H2 remains SEALED. The implementation
currently available is the audited metadata scanner primitive in
`mc03_metadata_inventory.py`. It has no launcher or durable evidence publisher.

## 1. Exact measurement scope

- Host: Pi3 (`liquid-pi`). One attempt only, after a separate exact-scoped
  owner authorization. The authorized executor, time window, code revision,
  and output root must be named in that authorization.
- Source root: `/mnt/lrs001/data/market_data_platform/canonical/trades`.
- Direct receipt-date children only: 2026-07-21 through 2026-08-10 and
  2026-08-25 through 2026-08-31, inclusive (28 directories). No substituted,
  missing, extra, nested, or sealed-H2 partition may satisfy the scope.
  On-disk names use `date=YYYY-MM-DD`, as in the storage writer and partition
  counter. Authorization and evidence retain ISO dates.
- `scandir` and non-following `stat` metadata only. No Parquet open, footer,
  column, payload, hash, analytical kernel, depth access, transfer, source
  write, or production-service action. Reject unexpected names, entry types,
  symlinks, missing partitions, and metadata access errors. Root and partition
  opens must reject symlinks. No automatic retry or next-stage progression.

## 2. Proposed stop limits and their meaning

For this **single measurement attempt only**, propose at most 250,000 source
paths, 1,100,000,000 path-based logical bytes, and 1,800 monotonic seconds.
These are candidate fail-closed stop limits, **not** approved historical
operating budgets. A path consumes one count before further enumeration; an
entry whose size would exceed the byte limit fails the attempt. Deadline
checks are cooperative and cannot guarantee a hard real-time completion
boundary. Path-based bytes count hard-linked paths separately; they do not
represent unique-inode allocation, payload reads, or transfer volume.

The existing 227,731-path and 1,009,697,774-byte record supports preliminary
sizing only. The existing partition-worker timing records do not measure a
complete standalone inventory. A successful attempt would supply a current
metadata observation for inventory-ceiling review, not establish the
verification, physical-I/O, acquisition, analytical, or storage budgets.

For this one-off evidence output, propose a separate **1,048,576-byte
per-attempt allocated-file-and-directory allowance**, a **1,073,741,824-byte
minimum available-space floor**, and at least eight free inodes after the
attempt's expected five new inodes. These are candidate cooperative output
controls, not an approved aggregate retained-storage budget or filesystem
quota. The launcher must require these exact values in the owner-approved
authorization record, check `statvfs` before its one-off claim and before each
record publication, and account for unique file inodes, retained `.tmp-*`
names, claim/attempt directories, and root-directory growth using allocated
blocks. An absent or uncertain measurement fails closed. Recheck after
publication; if the check fails or its durability is uncertain, never
automatically accept a visible COMPLETE record. Other writers on the same
filesystem can consume space after a check; this one-off operation assumes
no non-cooperating concurrent writer or retention-root contention. The
preflight free-space snapshot is not a reservation or approval.

## 3. Proposed attempt and retention contract

Proposed Pi3 retention root:
`/home/kristo/lrs3-mc03-metadata-inventory-v1/`. Before an authorized run,
the executor must verify the root is an approved non-symlink location outside
canonical data, with sufficient available space under a separately reviewed
output allowance. It must be empty before the one-off attempt. Create and
durably retain a fixed exclusive claim in the root before creating the
authorization-ID directory; an existing claim or root entry blocks any
further attempt. Create a new unpredictable attempt subdirectory with mode
`0700`; refuse an existing target. Never overwrite a prior attempt or delete
any retained artifact. Retain the claim, all records, partials, and temporary
files until a separate owner decision explicitly authorizes their disposal;
there is no automatic retention expiry. The exact attempt path must be recorded before source
enumeration.

The v1 attempt was consumed and remains INCOMPLETE. Its evidence stays at
the original root. The proposed replacement launcher targets the separate
empty root `/home/kristo/lrs3-mc03-metadata-inventory-v2/` for one new attempt.
Creation, exact code review, output preflight, and a new owner decision are
required before any retry. The previous authorization cannot be reused.
The v2 attempt also remains INCOMPLETE after an ENOENT at the first date.
Preserve both roots. The proposed corrected launcher targets the separate
`/home/kristo/lrs3-mc03-metadata-inventory-v3/` root. Any new attempt requires
review of the corrected code and a new exact owner decision.

The launcher must validate an immutable authorization record against host,
source root, all 28 dates, code revision and hash, stop limits, retention root,
and one-attempt/time-window scope **before** opening a source directory.
It must write and fsync a bounded `000-start.json` record, then fsync its
directory, before enumeration. The start record marks the attempt INCOMPLETE.
An authorized operator must treat an absent terminal record, crash, lost
connection, uncertain state, or publication error as INCOMPLETE. No restart
or replacement attempt is implied.

After scanning, validate the complete 28-partition observation and write one
bounded terminal record using a new temporary file, fsync, no-overwrite
publication, and directory fsync. Success produces `001-complete.json` only
after all validation and publication steps succeed. A handled error produces
`001-incomplete.json` with a bounded diagnostic; inability to publish that
record leaves the durable start record as INCOMPLETE. A partial scan never
produces COMPLETE. If the terminal record or directory durability is uncertain,
the attempt requires independent inspection and cannot be used as COMPLETE.

Each JSON record has a proposed maximum of 65,536 encoded bytes. The launcher
must bound diagnostics, stdout/stderr, and any temporary artifact; output and
retained-attempt space allowance still need independent review and explicit
owner approval. No source file
names or data values are retained. Retain all start, terminal, and temporary
evidence until a separately authorized retention or deletion decision.

## 4. Required record fields

Both records: schema version, attempt identifier, state, host, exact source
root, 28 allowlisted dates, implementation commit and source SHA-256,
authorization identifier, three stop limits, retention path, UTC timestamp,
and a monotonically measured elapsed duration where applicable. These fields
describe the operation and do not authenticate source contents.

`001-complete.json` additionally contains exactly 28 ordered rows of
`receipt_date`, `path_count`, and `path_based_logical_bytes`; total paths,
total path-based logical bytes, multiply linked path count, and scan elapsed
seconds. Totals must recompute from rows and satisfy the limits. The report
must state that directory signature checks detect some concurrent changes
but do not provide an atomic snapshot or content identity.

`001-incomplete.json` contains a bounded error class and diagnostic, with no
claim of complete counts. Redact unbounded exception strings and do not
publish a partial result as a manifest. The start record alone is sufficient
to establish an incomplete attempted operation after a crash.
The proposed diagnostic extension records an allowlisted reason code, an
allowlisted receipt date when known, and a bounded OS errno when available.
It excludes source filenames and raw exception messages. Earlier incomplete
attempts cannot be retrospectively assigned a specific cause from this change.

## 5. Gates before any Pi3 execution

1. Implement a one-off launcher, authorization validation, bounded durable
   publisher, and synthetic failure tests within LRS3 ownership. Confirm
   the existing scanner and launcher together satisfy this contract.
2. Verify the exact diff and tests, then obtain an independent formal PASS
   on the **complete operational packet**, including source, output format,
   failure paths, retention controls, and numerical interpretation. A design
   review of this document alone is insufficient.
3. Obtain separate explicit owner authorization naming Pi3, the exact source
   and 28 dates, one attempt, code revision/hash, stop limits, output root,
   executor, and time window. General permission to continue engineering or
   send an audit packet is not that historical-operation authorization.
4. Execute once only within the authorized window. Preserve and independently
   review the result before any numerical-budget decision. Verification reads,
   acquisition, analysis, deployment, and sealed-H2 access require separate
   gates and remain blocked by this contract.
