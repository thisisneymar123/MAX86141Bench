"""Compile the actual MAX86141 driver and inspect shared-bus/FIFO wire transactions.

No serial device or PlatformIO installation is used. The fakes log lifecycle,
GPIO, SPI settings, commands and each transferred FIFO byte, not a reimplementation
of the driver APIs under test.
"""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DriverSharedBoundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("g++") or shutil.which("clang++")
        if not compiler:
            raise unittest.SkipTest("native C++11 compiler required for driver boundary tests")
        cls.directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        cls.executable = Path(cls.directory.name) / ("driver.exe" if os.name == "nt" else "driver")
        command = [compiler, "-std=c++11", "-Wall", "-Wextra", "-Werror", "-pedantic",
                   "-I" + str(ROOT / "tests/driver_fakes"),
                   "-I" + str(ROOT / "lib/MAX86141/src"),
                   str(ROOT / "tests/driver_shared_boundary.cpp"),
                   str(ROOT / "lib/MAX86141/src/MAX86141.cpp"),
                   "-o", str(cls.executable)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=45)
        if result.returncode:
            raise AssertionError(" ".join(command) + "\n" + result.stdout + result.stderr)

    def run_case(self, name, *arguments):
        result = subprocess.run([str(self.executable), name, *map(str, arguments)],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS " + name, result.stdout)

    def test_shared_begin_does_not_begin_end_or_rebind_bus_or_pin_modes(self):
        self.run_case("shared_begin")

    def test_shared_begin_defaults_to_verified_bounded_reset(self):
        self.run_case("shared_reset")

    def test_legacy_begin_keeps_cs_initialization_and_spi_begin(self):
        self.run_case("legacy_begin")
        self.run_case("legacy_reset")

    def test_shared_begin_rejects_wrong_part_before_reset(self):
        for part in (0x24, 0x00, 0xFF):
            with self.subTest(part=part):
                self.run_case("wrong_id", part)

    def test_failed_shared_reprobe_revokes_previous_initialization(self):
        self.run_case("shared_reprobe")

    def test_invalid_clock_has_no_gpio_or_spi_side_effects(self):
        for clock in (0, 4_000_001):
            with self.subTest(clock=clock):
                self.run_case("bad_clock", clock)

    def test_shared_reset_timeout_does_not_leave_device_initialized(self):
        self.run_case("reset_timeout")

    def test_fifo_requires_initialization_and_clears_stale_result(self):
        self.run_case("not_initialized")

    def test_limited_fifo_capacity_and_backlog_matrix(self):
        for capacity in (1, 12, 128):
            for available in (0, 1, 11, 12, 13, 127, 128):
                with self.subTest(capacity=capacity, available=available):
                    self.run_case("limited", available, capacity)

    def test_limited_fifo_rejects_zero_oversized_and_null_destinations_before_spi(self):
        # Case 2 requests SIZE_MAX, independent of the integer argument.
        for kind, capacity in ((0, 0), (0, 129), (2, 0),
                               (1, 0), (1, 1), (1, 128), (3, 12)):
            with self.subTest(kind=kind, capacity=capacity):
                self.run_case("invalid_argument", kind, capacity)

    def test_overflow_is_reported_without_consuming_even_when_count_is_invalid(self):
        for overflow in (1, 127, 255):
            with self.subTest(overflow=overflow):
                self.run_case("overflow", overflow)

    def test_invalid_data_counts_are_rejected_without_fifo_burst(self):
        for count in (129, 255):
            with self.subTest(count=count):
                self.run_case("invalid_count", count)

    def test_reserved_overflow_bit_is_masked_like_legacy_api(self):
        self.run_case("overflow_reserved_bit")

    def test_limited_batches_and_legacy_tail_preserve_fifo_order_and_remaining_data(self):
        self.run_case("resume")

    def test_legacy_fifo_remains_all_or_nothing_including_empty_null_behavior(self):
        # Negative capacities encode a null pointer with capacity=-argument-1.
        for available, capacity in ((0, 0), (0, -1), (0, 129),
                                    (2, 0), (2, 1), (2, -3), (2, 2),
                                    (128, 127), (128, 128), (128, 129)):
            with self.subTest(available=available, capacity=capacity):
                self.run_case("legacy_fifo", available, capacity)


if __name__ == "__main__":
    unittest.main()
