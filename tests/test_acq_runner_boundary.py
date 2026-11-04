"""Real configurable acquisition runner with fake SPI, without serial devices."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class AcquisitionRunnerBoundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("g++") or shutil.which("clang++")
        if not compiler:
            raise unittest.SkipTest("native C++ compiler required")
        cls.directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        cls.executable = Path(cls.directory.name) / ("acq.exe" if os.name == "nt" else "acq")
        command = [compiler, "-std=c++11", "-I" + str(ROOT / "tests/dark_fakes"),
                   "-I" + str(ROOT / "include"), "-I" + str(ROOT / "lib/MAX86141/src"),
                   str(ROOT / "tests/acq_runner_boundary.cpp"),
                   str(ROOT / "src/max86141_runner.cpp"), str(ROOT / "src/test_logic.cpp"),
                   str(ROOT / "lib/MAX86141/src/MAX86141.cpp"), "-o", str(cls.executable)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=40)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

    def run_case(self, name, *arguments):
        result = subprocess.run([str(self.executable), name, *map(str, arguments)],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_actual_bounded_applied_metadata_for_every_mode_range_offset(self):
        for case in range(20):
            with self.subTest(case=case):
                self.run_case("config", case)

    def test_invalid_parameters_rejected_without_hardware_changes(self):
        for case in range(11):
            with self.subTest(case=case):
                self.run_case("invalid", case)

    def test_all_22_snapshots_are_compared_before_evidence_and_csv(self):
        for register in (2, 3, 9, 10, 13, 16, 17, 18, 19, 21, *range(32, 44)):
            for phase in ("corrupt", "late_corrupt"):
                with self.subTest(register=register, phase=phase):
                    self.run_case(phase, register)

    def test_custom_values_do_not_leak_into_legacy_commands(self):
        for mode in range(5):
            self.run_case("legacy", mode)
        self.run_case("bench")

    def test_startup_stop_output_and_deadline_guards(self):
        for case in ("probe", "busy", "safety_start", "metadata_capacity", "metadata_short",
                     "stop", "output", "deadline", "safety"):
            with self.subTest(case=case):
                self.run_case(case)

    def test_afe_alarms_at_baseline_poll_and_shutdown_are_latched(self):
        for flag in (0x20, 0x08, 0x02, 0x2A):
            for phase in ("baseline", "poll", "final"):
                with self.subTest(flag=flag, phase=phase):
                    self.run_case(phase, flag)

    def test_all_modes_complete_with_original_pass_and_cached_final_afe(self):
        for mode in range(5):
            self.run_case("quiet", mode)


if __name__ == "__main__":
    unittest.main()
