"""Synthetic worker address-space acceptance, without historical inputs."""

import json
import subprocess
import sys
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

import mc03_synthetic_orchestration as orchestration
from mc03_synthetic_reservation import SyntheticReservationClient


def _worker_run(source):
    return subprocess.run(
        [sys.executable, "-I", "-B", "-u", "-c", source, "complete"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=5,
    )


def _allocation_probe(source):
    anchor = "mode = sys.argv[1]\n"
    assert source.count(anchor) == 1

    probe = """
import mmap
try:
    allocation = mmap.mmap(-1, 256 * 1024 * 1024 + 1)
except (OSError, MemoryError):
    sys.exit(8)
else:
    allocation.close()
    sys.exit(0)

"""
    return source.replace(anchor, probe + anchor, 1)


def _operation_run(source):
    calls = []

    def reserve(self, identity, allowance):
        calls.append((identity, allowance))
        return allowance

    client = SyntheticReservationClient(
        "unused-synthetic-endpoint",
        "synthetic-test",
        "unused-synthetic-token",
    )

    with tempfile.TemporaryDirectory(prefix="mc03-as-test-") as directory:
        parent = Path(directory).resolve()

        with (
            patch.object(SyntheticReservationClient, "reserve", reserve),
            patch.object(orchestration, "_WORKER", source),
        ):
            result = orchestration.SyntheticOperation(
                client,
                [
                    orchestration.SyntheticAttempt("a", 4, "complete"),
                    orchestration.SyntheticAttempt("b", 6, "complete"),
                ],
                5,
            ).run(parent=parent, operation_id="operation-a")

        failed = json.loads(
            (parent / "operation-a" / "failed.json").read_text()
        )
        complete_exists = (
            parent / "operation-a" / "complete.json"
        ).exists()

    return result, calls, failed, complete_exists


class SyntheticAddressSpaceTests(unittest.TestCase):
    def assert_failed_after_one_reservation(self, source):
        result, calls, failed, complete_exists = _operation_run(source)

        self.assertFalse(result.successful)
        self.assertEqual(result.reason, "worker-failed")
        self.assertEqual(result.granted, ("a",))
        self.assertEqual(result.launched, ("a",))
        self.assertEqual(result.completed, ())
        self.assertEqual(len(result.returncodes), 1)
        self.assertEqual(result.returncodes[0][0], "a")
        self.assertNotEqual(result.returncodes[0][1], 0)
        self.assertEqual(calls, [("a", 4)])
        self.assertEqual(failed["phase"], "FAILED")
        self.assertFalse(failed["details"]["result"]["successful"])
        self.assertFalse(complete_exists)

    def test_live_limit_with_allocation_probe(self):
        result = _worker_run(orchestration._WORKER)

        if result.returncode != 0:
            self.skipTest(
                "host cannot establish the synthetic address-space limit"
            )

        constrained = _worker_run(
            _allocation_probe(orchestration._WORKER)
        )

        limit_line = "_SYNTHETIC_AS_LIMIT = 256 * 1024 * 1024"
        self.assertEqual(orchestration._WORKER.count(limit_line), 1)
        control_source = orchestration._WORKER.replace(
            limit_line,
            "_SYNTHETIC_AS_LIMIT = 512 * 1024 * 1024",
            1,
        )
        control = _worker_run(_allocation_probe(control_source))

        self.assertEqual(constrained.returncode, 8, constrained.stderr)
        self.assertEqual(control.returncode, 0, control.stderr)

    def test_live_unsupported_limit_fails_closed(self):
        result = _worker_run(orchestration._WORKER)

        if result.returncode == 0:
            self.skipTest("host enforces the synthetic address-space limit")

        self.assertTrue(
            any(
                marker in result.stderr
                for marker in (
                    "resource.setrlimit",
                    "resource.getrlimit",
                    "limit unavailable",
                )
            ),
            result.stderr,
        )
        self.assert_failed_after_one_reservation(orchestration._WORKER)

    def test_setrlimit_failure_fails_closed(self):
        prefix = """
import sys
import types
fake = types.ModuleType("resource")
fake.RLIMIT_AS = 1
def unavailable(*args):
    raise OSError("synthetic limit unavailable")
fake.setrlimit = unavailable
sys.modules["resource"] = fake
"""
        self.assert_failed_after_one_reservation(
            prefix + orchestration._WORKER
        )

    def test_mismatched_reported_limit_fails_closed(self):
        prefix = """
import sys
import types
resource = types.ModuleType("resource")
resource.RLIMIT_AS = 1
resource.setrlimit = lambda *args: None
resource.getrlimit = lambda *args: (-1, -1)
sys.modules["resource"] = resource
"""
        source = prefix + orchestration._WORKER
        result = _worker_run(source)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("limit unavailable", result.stderr)
        self.assert_failed_after_one_reservation(source)


if __name__ == "__main__":
    unittest.main()
