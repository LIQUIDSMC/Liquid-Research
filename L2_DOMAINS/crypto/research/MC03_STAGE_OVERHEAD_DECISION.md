# R03-MC03 stage overhead and report retention proposal

Status: draft for independent review. MC03 remains OPEN and H2 remains SEALED.
No historical execution, numerical approval or checkpoint closure is authorized.

The analytical proposal allows 48 sequential workers, each with a 300-second
runtime and a 1 MiB report bound. The arithmetic report scenario is 48 MiB
(50,331,648 bytes) for one report per worker. It excludes temporary files,
stdout/stderr, failed attempts, prior retained artifacts and filesystem
allocation overhead. It is not an aggregate retained-storage allowance.

The 14,400-second analytical worker sum and 8,400-second count worker sum
total 22,800 seconds. These sums exclude launcher, verification, acquisition,
publication, termination and recovery overhead. A two-second termination
grace is a configured wait, not a guarantee of process reaping by that time.

## Required controls

Use a shared monotonic stage deadline and a separate operation deadline.
Reserve each worker's full time and output allowance before launch. Account
for retained failures and temporary allocations in a durable, serialized
ledger. Refuse new work when accounting is uncertain. Retain evidence until
an owner authorizes disposal. Do not automatically retry or refund.

The synthetic orchestrator has a shared deadline and bounded termination
waits. Its synthetic limits do not establish a historical stage deadline.
Validate the actual launcher and retained allocation accounting on the
target host with synthetic fixtures. Establish a justified overhead margin,
aggregate storage ceiling and concurrency policy before approval. The 1 GiB
free-space floor remains cooperative.
