"""Synthetic-only launcher and durable-evidence acceptance tests."""

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import mc03_inventory_operation as operation
from mc03_metadata_inventory import (
    InventoryIncomplete,
    InventoryObservation,
    REQUIRED_PARTITIONS,
)


class InventoryOperationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="mc03-launcher-")
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name).resolve()
        self.source = self.base / "source"
        self.source.mkdir()
        self.retention = self.base / "retained"
        self.retention.mkdir(mode=0o700)
        self.auth_path = self.base / "approval.json"
        self.identity = {
            "implementation_commit": "a" * 40,
            "source_sha256": {relative: "b" * 64 for relative in operation.SOURCE_FILES},
        }
        now = datetime.now(timezone.utc)
        self.auth = {
            "schema": operation.AUTH_SCHEMA,
            "authorization_id": "c" * 32,
            "owner_decision_reference": "synthetic-test-only",
            "host": operation.HOST,
            "executor": __import__("pwd").getpwuid(os.getuid()).pw_name,
            "source_root": str(self.source),
            "receipt_dates": list(REQUIRED_PARTITIONS),
            "retention_root": str(self.retention),
            "limits": {"max_paths": 2, "max_logical_bytes": 20, "max_seconds": 10},
            "output_limits": {"max_allocated_bytes": operation.MAX_OUTPUT_ALLOCATED_BYTES,
                              "min_available_bytes": operation.MIN_AVAILABLE_BYTES,
                              "min_free_inodes": operation.MIN_FREE_INODES},
            **self.identity,
            "not_before_utc": (now - timedelta(minutes=1)).isoformat().replace("+00:00", "Z"),
            "not_after_utc": (now + timedelta(minutes=1)).isoformat().replace("+00:00", "Z"),
        }
        self._write_auth()
        for name, value in (
            ("SOURCE_ROOT", self.source),
            ("RETENTION_ROOT", self.retention),
            ("_identity", lambda: self.identity),
            ("socket.gethostname", lambda: operation.HOST),
        ):
            p = patch.object(operation, name, value) if "." not in name else patch(
                "mc03_inventory_operation." + name, value
            )
            p.start()
            self.addCleanup(p.stop)

    def _write_auth(self):
        self.auth_path.write_text(json.dumps(self.auth))

    def _attempt(self):
        claims = [p for p in self.retention.iterdir() if p.is_dir()]
        self.assertEqual(len(claims), 1)
        self.assertTrue((self.retention / ".single-attempt-claim").exists())
        attempts = list(claims[0].iterdir())
        self.assertEqual(len(attempts), 1)
        return attempts[0]

    def _observation(self):
        return InventoryObservation(
            tuple((day, 1 if index == 0 else 0, 10 if index == 0 else 0)
                  for index, day in enumerate(REQUIRED_PARTITIONS)),
            1, 10, 0.01, 0,
        )

    def test_complete_evidence_and_no_repeat(self):
        seen = []

        def scanner(root, limits):
            seen.append((root, limits))
            self.assertTrue((self._attempt() / "000-start.json").exists())
            return self._observation()

        path = operation.run_from_file(self.auth_path, scanner=scanner)
        self.assertEqual(path, self._attempt())
        self.assertEqual(len(seen), 1)
        report = json.loads((path / "001-complete.json").read_text())
        self.assertEqual(report["state"], "COMPLETE")
        self.assertEqual(report["total_paths"], 1)
        self.assertEqual(len(report["partitions"]), 28)
        self.assertFalse((path / "001-incomplete.json").exists())
        with self.assertRaisesRegex(operation.OperationBlocked, "not empty"):
            operation.run_from_file(self.auth_path, scanner=scanner)
        self.assertEqual(len(seen), 1)

    def test_source_error_retains_incomplete_without_complete(self):
        def scanner(root, limits):
            raise InventoryIncomplete("unexpected-source-name.parquet")

        with self.assertRaisesRegex(operation.OperationBlocked, "incomplete"):
            operation.run_from_file(self.auth_path, scanner=scanner)
        path = self._attempt()
        self.assertTrue((path / "000-start.json").exists())
        self.assertFalse((path / "001-complete.json").exists())
        report = json.loads((path / "001-incomplete.json").read_text())
        self.assertEqual(report["error_class"], "inventory_incomplete")
        self.assertNotIn("unexpected-source-name", json.dumps(report))

    def test_failure_details_are_bounded_and_allowlisted(self):
        failure = InventoryIncomplete("private filename", reason="metadata_access",
                                      partition_date=REQUIRED_PARTITIONS[0], errno=2)
        with self.assertRaises(operation.OperationBlocked):
            operation.run_from_file(self.auth_path,
                                    scanner=lambda *_: (_ for _ in ()).throw(failure))
        report = json.loads((self._attempt() / "001-incomplete.json").read_text())
        self.assertEqual(report["reason_code"], "metadata_access")
        self.assertEqual(report["receipt_date"], REQUIRED_PARTITIONS[0])
        self.assertEqual(report["os_errno"], 2)
        self.assertNotIn("private filename", json.dumps(report))
        invalid = operation._failure(InventoryIncomplete(
            "private", reason="private", partition_date="private", errno=-1))
        self.assertEqual(invalid["reason_code"], "unspecified")
        self.assertIsNone(invalid["receipt_date"])
        self.assertIsNone(invalid["os_errno"])

    def test_invalid_observation_fails_closed(self):
        bad = InventoryObservation(self._observation().partitions[:-1], 1, 10, 0.01, 0)
        with self.assertRaises(operation.OperationBlocked):
            operation.run_from_file(self.auth_path, scanner=lambda *_: bad)
        path = self._attempt()
        self.assertTrue((path / "001-incomplete.json").exists())
        self.assertFalse((path / "001-complete.json").exists())

    def test_window_expiry_after_scan_is_incomplete(self):
        start = datetime.now(timezone.utc)
        self.auth["not_after_utc"] = (start + timedelta(seconds=5)).isoformat().replace("+00:00", "Z")
        self._write_auth()
        ticks = iter((start, start, start + timedelta(seconds=6),
                      start + timedelta(seconds=6)))
        with patch("mc03_inventory_operation._now_utc", lambda: next(ticks)):
            with self.assertRaisesRegex(operation.OperationBlocked, "incomplete"):
                operation.run_from_file(self.auth_path,
                                        scanner=lambda *_: self._observation())
        path = self._attempt()
        self.assertTrue((path / "001-incomplete.json").exists())
        self.assertFalse((path / "001-complete.json").exists())

    def test_invalid_scanner_input_is_mapped_to_incomplete(self):
        with self.assertRaisesRegex(operation.OperationBlocked, "incomplete"):
            operation.run_from_file(self.auth_path,
                                    scanner=lambda *_: (_ for _ in ()).throw(ValueError("bad")))
        report = json.loads((self._attempt() / "001-incomplete.json").read_text())
        self.assertEqual(report["error_class"], "invalid_input")

    def test_full_operation_deadline_expiry_is_incomplete(self):
        ticks = iter((0.0, 0.1, 10.1, 10.1))
        with patch("mc03_inventory_operation.time.monotonic", lambda: next(ticks)):
            with self.assertRaisesRegex(operation.OperationBlocked, "incomplete"):
                operation.run_from_file(self.auth_path,
                                        scanner=lambda *_: self._observation())
        path = self._attempt()
        self.assertTrue((path / "001-incomplete.json").exists())
        self.assertFalse((path / "001-complete.json").exists())

    def test_scope_and_window_fail_before_attempt_or_scan(self):
        for changed in (
            {"source_root": "/wrong"},
            {"receipt_dates": list(REQUIRED_PARTITIONS[:-1])},
            {"implementation_commit": "d" * 40},
            {"not_after_utc": "2020-01-01T00:00:00Z"},
            {"limits": {"max_paths": 250001, "max_logical_bytes": 20, "max_seconds": 10}},
            {"output_limits": {"max_allocated_bytes": 2,
                               "min_available_bytes": operation.MIN_AVAILABLE_BYTES,
                               "min_free_inodes": operation.MIN_FREE_INODES}},
            {"output_limits": {"max_allocated_bytes": float(operation.MAX_OUTPUT_ALLOCATED_BYTES),
                               "min_available_bytes": operation.MIN_AVAILABLE_BYTES,
                               "min_free_inodes": operation.MIN_FREE_INODES}},
        ):
            with self.subTest(changed=changed):
                self.auth.update(changed)
                self._write_auth()
                with self.assertRaises(operation.OperationBlocked):
                    operation.run_from_file(self.auth_path,
                                            scanner=lambda *_: self.fail("source scanned"))
                self.assertEqual(list(self.retention.iterdir()), [])
                self.auth = self._fresh_auth()

    def _fresh_auth(self):
        now = datetime.now(timezone.utc)
        return {
            "schema": operation.AUTH_SCHEMA,
            "authorization_id": "c" * 32,
            "owner_decision_reference": "synthetic-test-only",
            "host": operation.HOST,
            "executor": __import__("pwd").getpwuid(os.getuid()).pw_name,
            "source_root": str(self.source),
            "receipt_dates": list(REQUIRED_PARTITIONS),
            "retention_root": str(self.retention),
            "limits": {"max_paths": 2, "max_logical_bytes": 20, "max_seconds": 10},
            "output_limits": {"max_allocated_bytes": operation.MAX_OUTPUT_ALLOCATED_BYTES,
                              "min_available_bytes": operation.MIN_AVAILABLE_BYTES,
                              "min_free_inodes": operation.MIN_FREE_INODES},
            **self.identity,
            "not_before_utc": (now - timedelta(minutes=1)).isoformat().replace("+00:00", "Z"),
            "not_after_utc": (now + timedelta(minutes=1)).isoformat().replace("+00:00", "Z"),
        }

    def test_abrupt_exit_retains_start_without_terminal(self):
        def scanner(*_):
            raise SystemExit(19)

        with self.assertRaises(SystemExit):
            operation.run_from_file(self.auth_path, scanner=scanner)
        path = self._attempt()
        self.assertTrue((path / "000-start.json").exists())
        self.assertFalse((path / "001-complete.json").exists())
        self.assertFalse((path / "001-incomplete.json").exists())

    def test_terminal_publication_failure_keeps_start(self):
        original = operation.os.link

        def fail_complete(source, target, *args, **kwargs):
            if target == "001-complete.json":
                raise OSError("injected publication failure")
            return original(source, target, *args, **kwargs)

        with patch("mc03_inventory_operation.os.link", fail_complete):
            with self.assertRaises(OSError):
                operation.run_from_file(self.auth_path,
                                        scanner=lambda *_: self._observation())
        path = self._attempt()
        self.assertTrue((path / "000-start.json").exists())
        self.assertFalse((path / "001-complete.json").exists())
        self.assertFalse((path / "001-incomplete.json").exists())
        self.assertTrue(any(p.name.startswith(".tmp-") for p in path.iterdir()))

    def test_auth_symlink_and_retention_symlink_rejected(self):
        auth_link = self.base / "auth-link"
        auth_link.symlink_to(self.auth_path)
        with self.assertRaises(OSError):
            operation.run_from_file(auth_link, scanner=lambda *_: self.fail("scan"))
        self.assertEqual(list(self.retention.iterdir()), [])
        other = self.base / "other"
        other.mkdir()
        link = self.base / "retention-link"
        link.symlink_to(other, target_is_directory=True)
        with patch.object(operation, "RETENTION_ROOT", link):
            self.auth["retention_root"] = str(link)
            self._write_auth()
            with self.assertRaises(operation.OperationBlocked):
                operation.run_from_file(self.auth_path,
                                        scanner=lambda *_: self.fail("scan"))
        self.assertEqual(list(other.iterdir()), [])

    def test_preclaim_space_and_inode_failures_do_not_scan(self):
        for free_blocks, free_inodes in ((1, 100), (1_000_000_000, 1)):
            with self.subTest(free_blocks=free_blocks, free_inodes=free_inodes):
                snapshot = SimpleNamespace(f_frsize=4096, f_bavail=free_blocks,
                                           f_favail=free_inodes, f_flag=0)
                with patch("mc03_inventory_operation.os.fstatvfs", return_value=snapshot):
                    with self.assertRaisesRegex(operation.OperationBlocked, "floor"):
                        operation.run_from_file(
                            self.auth_path, scanner=lambda *_: self.fail("source scanned"))
                self.assertEqual(list(self.retention.iterdir()), [])
        with patch("mc03_inventory_operation.os.fstatvfs", side_effect=OSError("unknown")):
            with self.assertRaises(OSError):
                operation.run_from_file(
                    self.auth_path, scanner=lambda *_: self.fail("source scanned"))
        self.assertEqual(list(self.retention.iterdir()), [])

    def test_retention_root_contention_blocks_before_claim(self):
        (self.retention / "unrelated").write_text("do not remove")
        with self.assertRaisesRegex(operation.OperationBlocked, "not empty"):
            operation.run_from_file(self.auth_path,
                                    scanner=lambda *_: self.fail("source scanned"))
        self.assertEqual((self.retention / "unrelated").read_text(), "do not remove")

    def test_terminal_allocation_overage_retains_start(self):
        original = operation.AttemptPublisher._allocated_bytes

        def overage_at_terminal(publisher):
            if publisher._terminal:
                return operation.MAX_OUTPUT_ALLOCATED_BYTES
            return original(publisher)

        with patch.object(operation.AttemptPublisher, "_allocated_bytes",
                          overage_at_terminal):
            with self.assertRaisesRegex(operation.OperationBlocked, "allocation"):
                operation.run_from_file(self.auth_path,
                                        scanner=lambda *_: self._observation())
        path = self._attempt()
        self.assertTrue((path / "000-start.json").exists())
        self.assertFalse((path / "001-complete.json").exists())

    def test_terminal_free_space_drop_retains_start(self):
        original = operation.AttemptPublisher._capacity

        def low_at_terminal(publisher):
            available, inodes, fragment = original(publisher)
            if publisher._terminal:
                return operation.MIN_AVAILABLE_BYTES - 1, inodes, fragment
            return available, inodes, fragment

        with patch.object(operation.AttemptPublisher, "_capacity", low_at_terminal):
            with self.assertRaisesRegex(operation.OperationBlocked, "floor"):
                operation.run_from_file(self.auth_path,
                                        scanner=lambda *_: self._observation())
        path = self._attempt()
        self.assertTrue((path / "000-start.json").exists())
        self.assertFalse((path / "001-complete.json").exists())


if __name__ == "__main__":
    unittest.main()
