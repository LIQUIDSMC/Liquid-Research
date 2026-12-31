# MC03 Pi3 synthetic timing verification

Status: evidence for independent review. MC03 remains OPEN and H2 SEALED.
No historical execution, numerical approval or checkpoint closure is granted.

Commit 3a38758 was tested on liquid-pi, Linux 6.18.34+rpt-rpi-v8,
Python 3.13.5. The hash-verified bundle ran the orchestration unit and
real-IPC integration suites using pytest 9.1.1 in isolated temporary storage.
The remote exit code was 0 and the log reports 45 passed in 13.03 seconds.

The retained evidence directory is
`/home/kristo/lrs3-mc03-synthetic-paFdDu31`.
The log `LRS3_MC03_SYNTHETIC_TIMING_PI3_TEST.log` has SHA-256 `f5017858874bd884f8b8da89379fe0f251fe2a3b616b0579074d7667376691a8`.
The home filesystem reported ext2/ext3 via stat. The whole test directory
used 9,818,112 allocated bytes at inspection, including archives, dependencies,
source and retained scratch. This is a point-in-time observation, not a
per-attempt output bound or a concurrency guarantee. The IPC fixture also
uses its own temporary directory under /tmp.

The test covers synthetic admission, worker limits, termination and durable
reservation behavior. It does not validate a historical launcher, physical
I/O, full-stage deadlines, aggregate retained-allocation ceilings, or safety
against concurrent writers. No historical source paths were accessed.
