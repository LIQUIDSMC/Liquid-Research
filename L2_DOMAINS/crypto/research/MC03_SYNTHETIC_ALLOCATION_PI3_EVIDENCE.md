# MC03 Pi3 synthetic allocation probe

Status: draft evidence for independent review. MC03 remains OPEN and H2 SEALED.
No historical execution or numerical approval is granted.

The probe ran on liquid-pi in a new private directory under /home/kristo.
The retained directory is
`/home/kristo/lrs3-mc03-allocation-review-LyPnWtFF`.
The source SHA-256 is `39adff8246bbcdda4a7cc41090856af80d6a243158657f0906395c4e7be8ae06`.
The report SHA-256 is `a56e7ad75f12c7b78ae32e58c2aa06bef5ccf5c2cf70dc267fd67dbc3c9cf9f2` and the log SHA-256 is
`7fb2e48f590f6f1f60c332e91d4c3126ffac201c55d1593237b326788ee4fcc1`. The remote exit code was 0. Source and evidence hashes
were checked after transfer.

Three synthetic processes were released together. Two published hard links
to 1 MiB files and retained the temporary names. One retained a 64 KiB
partial and exited with code 7. Before report publication the fixture had
4,259,840 path-based logical bytes, 2,162,688 unique-file allocated bytes,
three unique file inodes and 4,096 directory allocated bytes. The probe took
0.19070658925920725 seconds. Allocation uses st_blocks times 512.

The before/after free-space snapshots include unrelated filesystem activity.
The probe excludes report allocation and filesystem-wide metadata from its
allocation measurement. It has no admission ledger, hard quota or control
over unrelated writers. Its controlled partial is not a crash or power-loss
test. It cannot establish an aggregate retained-allocation ceiling, full-stage
deadline or historical resource budget. No historical paths were accessed.
