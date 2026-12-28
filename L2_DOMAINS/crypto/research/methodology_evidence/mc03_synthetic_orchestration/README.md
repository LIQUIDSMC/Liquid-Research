# MC03 synthetic orchestration Pi5 test evidence

Scope: fabricated inputs and isolated `/tmp` test files only. No historical
market data, sealed H2, production source checkout, or service was used.
The tested LRS3 source was published in commit
`8f629a07ab2d74ecc31347444145e0bde460670b`; the later
`13cc3c521ae64ba3e2dfb4317116f8c9bd28e2e7` commit changed only the
Crypto roadmap. The 12 copied source and test files in the isolated Pi5
directory were hash checked against the local originals before the combined
run. The targeted run reused that same isolated directory.

- Host: liquid-pi5, Linux aarch64, Python 3.13.5, pytest 9.1.1.
- Combined run: seven MC03 test modules, 266 passed and one skipped in 16.93s.
  [combined_pytest.log](combined_pytest.log), SHA-256
  `ff3fcc6815e51ccc5b567dfa0a82c66008b0513a92b2e977c027128e7ff5ed39`.
  Its compact output does not identify individual tests.
- Named follow-up run: `test_mc03_synthetic_resource_limit.py`,
  `test_mc03_synthetic_durable_execution.py::test_resource_limit_failure_retains_charge_and_stops`,
  and `test_mc03_synthetic_orchestration_integration.py` with `pytest -vv -rA`.
  It reported 12 passed and one skipped in 5.55s.
  [targeted_named_pytest.log](targeted_named_pytest.log), SHA-256
  `6c613cb8759e33cf0154bd54ca90e2e5228c2020c3d423780fca45da64e6e34d`.
  The paired 256 MiB / 512 MiB allocation acceptance test passed. The
  unsupported-host test skipped because this host enforces the synthetic
  address-space limit. The real IPC durable failure test and integration
  tests passed.

These are synthetic target-host results, not RSS, physical-I/O, power-loss,
historical budget, historical execution, or production validation. R03-MC03
and MC07, MC09, and MC10 remain OPEN. H2 remains SEALED.
