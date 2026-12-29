"""Synthetic-only tests for the MC03 metadata inventory primitive."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mc03_metadata_inventory import (
    InventoryIncomplete,
    InventoryLimits,
    REQUIRED_PARTITIONS,
    scan_metadata,
)


NAME = "12345678-1234-1234-1234-123456789abc.parquet"


class MetadataInventoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="mc03-inventory-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        for day in REQUIRED_PARTITIONS:
            (self.root / ("date=" + day)).mkdir()
        self.first = self.root / ("date=" + REQUIRED_PARTITIONS[0])
        self.limits = InventoryLimits(2, 10, 10)

    def test_exact_counts_and_caps(self):
        (self.first / NAME).write_bytes(b"1234567890")
        second = self.root / ("date=" + REQUIRED_PARTITIONS[1]) / NAME
        os.link(self.first / NAME, second)
        result = scan_metadata(self.root, InventoryLimits(2, 20, 10))
        self.assertEqual(len(result.partitions), 28)
        self.assertEqual(result.paths, 2)
        self.assertEqual(result.logical_bytes, 20)
        self.assertEqual(result.multiply_linked_paths, 2)
        self.assertEqual(result.partitions[0], (REQUIRED_PARTITIONS[0], 1, 10))

    def test_path_and_byte_overage_fail_closed(self):
        (self.first / NAME).write_bytes(b"1234567890")
        (self.root / ("date=" + REQUIRED_PARTITIONS[1]) / NAME).write_bytes(b"1")
        with self.assertRaisesRegex(InventoryIncomplete, "path limit"):
            scan_metadata(self.root, InventoryLimits(1, 20, 10))
        with self.assertRaisesRegex(InventoryIncomplete, "logical-byte limit"):
            scan_metadata(self.root, InventoryLimits(2, 10, 10))

    def test_symlink_and_unexpected_entry_fail_closed(self):
        (self.first / NAME).symlink_to(self.root / ("date=" + REQUIRED_PARTITIONS[1]))
        with self.assertRaisesRegex(InventoryIncomplete, "nonregular"):
            scan_metadata(self.root, self.limits)
        (self.first / NAME).unlink()
        (self.first / "unknown.parquet").write_bytes(b"")
        with self.assertRaisesRegex(InventoryIncomplete, "unexpected"):
            scan_metadata(self.root, self.limits)

    def test_source_payload_is_never_opened(self):
        (self.first / NAME).write_bytes(b"opaque payload")
        real_open = os.open
        opened = []

        def directories_only(path, flags, *args, **kwargs):
            opened.append(str(path))
            if str(path).endswith(".parquet"):
                raise AssertionError("source payload opened")
            return real_open(path, flags, *args, **kwargs)

        with patch("mc03_metadata_inventory.os.open", directories_only):
            result = scan_metadata(self.root, InventoryLimits(1, 20, 10))
        self.assertEqual(result.paths, 1)
        self.assertNotIn(NAME, opened)

    def test_missing_partition_and_root_symlink_fail_closed(self):
        (self.root / ("date=" + REQUIRED_PARTITIONS[-1])).rmdir()
        with self.assertRaisesRegex(InventoryIncomplete, "metadata access") as caught:
            scan_metadata(self.root, self.limits)
        self.assertEqual(caught.exception.reason, "metadata_access")
        self.assertEqual(caught.exception.partition_date, REQUIRED_PARTITIONS[-1])
        self.assertIsNotNone(caught.exception.errno)
        link = self.root.parent / (self.root.name + "-link")
        link.symlink_to(self.root, target_is_directory=True)
        self.addCleanup(link.unlink)
        with self.assertRaises(ValueError):
            scan_metadata(link, self.limits)

    def test_deadline_and_invalid_limits_fail_closed(self):
        ticks = iter([0.0, 0.0, 10.0])
        with self.assertRaisesRegex(InventoryIncomplete, "deadline"):
            scan_metadata(self.root, self.limits, clock=lambda: next(ticks))
        for bad in (
            InventoryLimits(True, 1, 1),
            InventoryLimits(250_001, 1, 1),
            InventoryLimits(1, 0, 1),
            InventoryLimits(1, 1_100_000_001, 1),
            InventoryLimits(1, 1, float("nan")),
            InventoryLimits(1, 1, 1_801),
        ):
            with self.assertRaises(ValueError):
                scan_metadata(self.root, bad)


if __name__ == "__main__":
    unittest.main()
