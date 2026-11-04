"""Actual full runner/driver against the existing fake SPI and bounded output."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class FullRunnerBoundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("g++") or shutil.which("clang++")
        if not compiler:
            raise unittest.SkipTest("native C++ compiler required")
        cls.directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        cls.executable = Path(cls.directory.name) / ("full.exe" if os.name == "nt" else "full")
        command = [compiler, "-std=c++11", "-I" + str(ROOT / "tests/dark_fakes"),
                   "-I" + str(ROOT / "include"), "-I" + str(ROOT / "lib/MAX86141/src"),
                   str(ROOT / "tests/full_runner_boundary.cpp"),
                   str(ROOT / "src/max86141_runner.cpp"), str(ROOT / "src/test_logic.cpp"),
                   str(ROOT / "lib/MAX86141/src/MAX86141.cpp"), "-o", str(cls.executable)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=40)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

    def run_case(self, name, *arguments):
        result = subprocess.run([str(self.executable), name, *map(str, arguments)],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_full_actual_registers_masks_metadata_and_all_mode_sync(self):
        for i in range(20):
            with self.subTest(i=i):
                self.run_case("config", i)

    def test_invalid_full_requests_never_write_hardware(self):
        for i in range(8):
            self.run_case("invalid", i)

    def test_all_22_full_snapshots_precede_verified_evidence(self):
        for register in (2,3,9,10,13,16,17,18,19,21,*range(32,44)):
            for phase in ("corrupt", "late_corrupt"):
                with self.subTest(register=register, phase=phase):
                    self.run_case(phase, register)

    def test_original_guards_and_legacy_restore(self):
        for case in ("probe", "busy", "safety_start", "metadata_capacity", "metadata_short",
                     "stop", "output", "partial", "too_many", "legacy", "restart"):
            with self.subTest(case=case):
                self.run_case(case)

    def test_full_afe_alarm_baseline_poll_and_shutdown(self):
        for flag in (0x20,0x08,0x02,0x2A):
            for phase in ("baseline", "poll", "final"):
                self.run_case(phase, flag)

    def test_all_modes_complete_and_allow_bounded_prefix(self):
        for mode in range(5):
            self.run_case("quiet", mode)
            self.run_case("prefix", mode)

    def test_average_dual_burst_and_minimum_rate_startup(self):
        for case in ("average", "dual", "burst", "slow", "timeout"):
            with self.subTest(case=case):
                self.run_case(case)

    def test_endpoint_never_starts_new_frame_but_bounds_pending_frame_tail(self):
        for case in ("end_new", "end_pending", "end_timeout"):
            with self.subTest(case=case):
                self.run_case(case)

    def test_temperature_is_opt_in_nonblocking_and_preserves_safety(self):
        for case in range(6):
            with self.subTest(case=case):
                self.run_case("temperature", case)


if __name__ == "__main__":
    unittest.main()
