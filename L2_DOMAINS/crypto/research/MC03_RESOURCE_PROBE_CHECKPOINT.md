# MC03 — Resource Probe Evidence Checkpoint

## 1. Status and scope

- Repository baseline: c6096dda3bf089b8aa4f4589eb3a1bf1152f2fe2.
- Evidence: operator-reported terminal results, Steps 190–205.
- Independent review: PENDING.
- Numerical resource budgets: UNAPPROVED.
- MC03: OPEN.
- Historical execution: NOT AUTHORIZED.
- H2: SEALED.

This checkpoint supplements the existing numerical budget proposal.
It does not replace, approve or freeze that proposal.
Standalone probes are not operational implementations or permanent
regression tests.

## 2. Retained historical capacity evidence

Steps 190–194 inspected previously generated capacity records,
not historical market-data payloads.

- Validated partition completion records: 28.
- Sum of partition elapsed times: 1266.836860 seconds.
- Minimum partition elapsed: 12.763329 seconds.
- Maximum partition elapsed: 74.971982 seconds.
- Median partition elapsed: 46.461612 seconds.
- Completion observation span: 1867.504003 seconds.
- Final batch marker interval: 991.473577 seconds.
- Final batch processed 21 new partitions and preserved seven.

These measurements describe different intervals.
They are not interchangeable or additive end-to-end runtimes.
The final batch marker interval excludes startup and final publication
overhead. Standalone historical inventory runtime remains unresolved.

Retained combined record:

/home/kristo/lrs3-capacity-tmux-78851f6e1686/combined.json

SHA-256:
08ca48fab946b4ca27389d4ed8cc9417f06d7358d9a8b7d56cbe96e52c0552c9

The retained runner used bounded individual workers but did not enforce
a cumulative verification-read allowance or full-batch deadline.

## 3. Synthetic environment

Step 195 inspected Pi5 capacity.

- Host: liquid-pi5.
- Architecture: aarch64.
- RAM: 16218 MiB total; 15159 MiB available at observation.
- Root filesystem: ext4 on NVMe.
- cgroup v2 and process I/O counters available.
- I/O controller delegation and enforcement were not established.

Pi5 observations do not establish Pi3 performance.

## 4. Verification and I/O evidence

Steps 196–198 used a retained 64 MiB synthetic fixture.

Fixture:
/home/kristo/lrs3-mc03-io-probe-azijesr7/synthetic.bin

SHA-256:
259481b281f5eacb7dc8de64da1b9ddd7594f261866a0d21b8921d99d7a2ab77

Logical and allocated file bytes: 67108864.

Step 196:
- Fixture write and hash: 0.504094392 seconds.
- First verification: 0.054470158 seconds.
- Repeat verification: 0.053282054 seconds.
- Both verification reads reported zero kernel read_bytes.

Step 197:
- First advisory-eviction read: 0.183616491 seconds.
- Cached repeat: 0.054146720 seconds.
- Second advisory-eviction read: 0.175906226 seconds.
- Total logical payload reads: 201326592 bytes.
- Total process read_bytes: 134217728 bytes.
- All three hashes matched.

Advisory cache eviction is not guaranteed physical cache eviction.
Process I/O counters are observations, not hard device I/O ceilings.

Step 198:
- Synthetic cumulative verification allowance: 134217728 bytes.
- Two full verification attempts admitted and completed.
- Third attempt rejected before opening the payload.
- Rejected attempt payload reads and read calls: zero.
- Remaining allowance: zero.

Accounting was process-local and not durable.

## 5. Acquisition evidence

Step 199 performed a local synthetic copy and destination verification.

Destination:
/home/kristo/lrs3-mc03-acquisition-probe-r_lc49ha/acquired.bin

- Source payload reads: 67108864 bytes.
- Destination payload writes: 67108864 bytes.
- Destination verification reads: 67108864 bytes.
- Destination allocated bytes: 67108864.
- Acquisition elapsed: 0.359088949 seconds.
- Destination verification elapsed: 0.055050064 seconds.
- Combined measured elapsed: 0.414828566 seconds.
- Source and destination hashes matched.
- Network acquisition was not tested.

Step 200 injected a controlled exception after 16 MiB.

Retained root:
/home/kristo/lrs3-mc03-interrupted-acquisition-u2iaw5ay

- Original reservation: 67108864 bytes.
- Partial payload retained: 16777216 bytes.
- Reservation refunded: zero.
- Automatic retries: zero.
- INCOMPLETE and FAILED records retained.
- COMPLETE record absent.

This tests controlled exception handling, not abrupt process
termination, power loss or durable reservation recovery.

## 6. Retained storage evidence

Step 201 measured the three retained I/O and acquisition roots.

- Payload logical bytes: 150994944.
- Metadata logical bytes: 274.
- Total file logical bytes: 150995218.
- Directory allocated bytes: 12288.
- Unique-inode allocated bytes: 151015424.
- Unique inodes: eight.

Unique-inode allocation excludes some filesystem-level overhead.
The later inventory fixture is not included in these totals.

Step 202 tested nine synthetic storage admission cases.

- Synthetic aggregate ceiling: 268435456 bytes.
- Retained allocation snapshot: 151015424 bytes.
- Remaining allowance: 117420032 bytes.
- Synthetic minimum free-space reserve: 1073741824 bytes.
- Cases passed: nine of nine.

Exact boundaries were accepted. Excessive requests, insufficient
free space, invalid reservations and unknown accounting were rejected.

The test used a fixed retained-allocation snapshot.
No concurrent allocation or durable storage enforcement was tested.
The synthetic ceiling is not a historical budget proposal.

## 7. Inventory evidence

Step 203 generated 250000 empty files across 28 synthetic directories.

Retained root:
/home/kristo/lrs3-mc03-inventory-probe-rqb8bxyw

- Generation elapsed: 5.969871798 seconds.
- First inventory elapsed: 0.737320179 seconds.
- Second inventory elapsed: 0.735696435 seconds.
- Logical payload bytes: zero.
- Allocated regular-file bytes: zero.

Directory allocation and filesystem metadata overhead were not
included in the reported allocated regular-file bytes.

The empty-file fixture does not reproduce historical file sizes,
storage layout, cache conditions or Pi3 performance.

Step 204:
- Exact 250000-file ceiling accepted.
- A 249999-file allowance rejected the additional file.
- Expired deadline rejected.
- Exact simulated logical-byte ceiling accepted.
- Excessive simulated logical bytes rejected.
- Invalid negative size rejected.
- Cases passed: six of six.
- Exact-ceiling inventory elapsed: 0.859825897 seconds.

Logical-byte tests used simulated metadata.
Deadline enforcement was cooperative.

## 8. Shared operation deadline evidence

Step 205 tested sequential synthetic subprocesses.

Normal operation:
- Two workers launched and completed successfully.

Deadline exhaustion:
- Shared deadline: two seconds.
- Measured elapsed including termination: 2.501312917 seconds.
- Workers launched: two.
- Workers completed: one.
- SIGTERM-resistant worker terminated using SIGKILL.
- Worker return code: -9.
- Subsequent worker admission blocked.
- Automatic retries: zero.
- Operation marked unsuccessful.

Termination exceeded the nominal deadline by approximately
0.501313 seconds.

This demonstrates shared-deadline admission and termination
escalation in an isolated probe. It does not establish a hard
real-time bound, durable failure state or arbitrary descendant cleanup.

## 9. Remaining requirements

The probes support development of resource controls but do not
resolve historical numerical authorization.

Outstanding requirements include:

- Historical standalone inventory runtime justification.
- Approved cumulative verification and hashing allowances.
- Repeated physical device I/O control or an approved alternative.
- Historical acquisition and network-transfer applicability.
- Destination allocation and aggregate retained-storage ceilings.
- Temporary-file, report and failed-attempt storage accounting.
- Concurrent and durable resource admission enforcement.
- Full-stage and full-operation numerical deadline justification.
- Termination and failure-publication overhead.
- Operational integration with the audited reservation controller.
- Permanent synthetic acceptance and regression tests.
- Independent review and explicit authorization.

Shared L1 code was not modified by these probes.
No historical source payloads or sealed H2 data were accessed.
No outcome computation or deployment was performed.

MC03 remains OPEN. H2 remains SEALED.
