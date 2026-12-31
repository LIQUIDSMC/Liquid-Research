# MC03 operational decision

Status: draft for the owner. MC03 remains OPEN. H2 remains SEALED.
This document requests a decision on the next development step. It grants
no historical access or numerical operating approval.

## Recommended next step

Continue with an isolated synthetic integration of the existing LRS3
reservation controller and stage admission rules. Keep shared L1 code under
the platform owner's control. Where integration requires an L1 change,
send the specific interface and ownership question to that owner.

Use the existing Pi3 timing and allocation evidence. The 45 timing tests
and competing reservation test establish synthetic behavior. They leave
historical launcher integration, destination allocation and full operation
limits unresolved.

## Decisions needed before historical operation

| Area | Evidence and decision needed |
|---|---|
| Verification | Define the purpose and number of footer, column, hash and destination reads. Set a cumulative requested byte limit for each stage. The count scenario reserves 2,348,810,240 bytes for 28 attempts. |
| Physical I/O | Choose an enforceable device control or explicitly accept residual uncertainty under a bounded requested read policy. Process counters do not establish a device ceiling. |
| Acquisition | Identify the destination and transfer method. Establish source and destination byte limits, transfer time and partial output retention. One full path based copy at the candidate inventory ceiling is 1,100,000,000 logical bytes. |
| Retained storage | Set an aggregate allocation ceiling covering reports, temporary files, failures, prior artifacts and filesystem overhead. Define how other writers are controlled or how the residual risk is accepted. The 1 GiB free space floor is cooperative. |
| Timing | Set stage and operation deadlines after measuring overhead on the intended launcher. The 28 count and 48 analytical worker scenarios total 22,800 worker seconds before orchestration, acquisition, hashing, publication and cleanup. |
| Integration | Establish the owning launcher and bind durable reservations before each launch. Block on uncertain accounting or termination. Retain failed charges and evidence. |

## Scope of the next decision

The proposed next step uses fabricated inputs in isolated storage to validate
admission, publication, recovery and timing at the intended integration
boundary. Record measurements and remaining limitations together. Request
independent review of the resulting material implementation and the
consolidated numerical decision when ready.

Historical verification, acquisition and analysis each require a separate
owner decision identifying the exact scope, approved limits and retention
location. No automatic progression, retries or refunds are proposed.

The detailed candidate values and evidence references are in
`MC03_NUMERICAL_BUDGET_PROPOSAL.md`. The owner must resolve the limits above
before those candidates can become operating budgets.
