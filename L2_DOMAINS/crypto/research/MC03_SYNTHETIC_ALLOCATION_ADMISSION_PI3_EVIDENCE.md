# MC03 synthetic competing-allocation admission test

Status: draft for independent review. MC03 remains OPEN and H2 SEALED.
No historical execution, numerical approval or checkpoint closure is granted.

The synthetic integration test ran on liquid-pi, Linux 6.18.34+rpt-rpi-v8,
Python 3.13.5 and pytest 9.1.1. The retained private evidence directory is
`/home/kristo/lrs3-mc03-admission-review-AA57Kcx8`. The test exited 0
and reported 1 passed in 0.54 seconds.

Source hashes:
- `mc03_synthetic_reservation.py`: `d806ac93c0ca4ab6e0f1f986cc4ecccb0e7d3dfcdbf230e70a7a7e232712d57e`
- `test_mc03_synthetic_allocation_admission.py`: `61635c93018f67ff25c60a320078daf23206499bd0ea3ae7a3265b69ae00084e`
- `LRS3_MC03_ALLOCATION_ADMISSION_PI3_TEST.log`: `06254aecdf245cc6f8784e134e36703bcc595ac0578b8c5f7f3591bcb399781b`

Three participants compete for two full 1 MiB synthetic reservations.
One is blocked without output, one retains a 64 KiB partial, and one
publishes a hard link to a 1 MiB output. The durable reservation snapshot
remains charged for both full allowances. The test checks these outcomes
without depending on which participant wins admission.

The test exercises serialized logical reservations and synthetic file output.
It does not impose a filesystem quota, measure a general allocation bound,
prove crash durability of output publication, or exclude unrelated writers.
The IPC ledger uses a private /tmp fixture and output uses the test temporary
directory. No historical paths or shared launchers were accessed.
