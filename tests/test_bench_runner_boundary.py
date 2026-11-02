"""Real runner and vendor SPI boundary, without devices or serial ports."""

from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class BenchRunnerBoundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("g++") or shutil.which("clang++")
        if not compiler:
            raise unittest.SkipTest("native C++ compiler required")
        cls.directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        cls.executable = Path(cls.directory.name) / ("bench.exe" if os.name == "nt" else "bench")
        command = [compiler, "-std=c++11", "-I" + str(ROOT / "tests/dark_fakes"),
                   "-I" + str(ROOT / "include"), "-I" + str(ROOT / "lib/MAX86141/src"),
                   str(ROOT / "tests/bench_runner_boundary.cpp"),
                   str(ROOT / "src/max86141_runner.cpp"), str(ROOT / "src/test_logic.cpp"),
                   str(ROOT / "lib/MAX86141/src/MAX86141.cpp"), "-o", str(cls.executable)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=40)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

    def run_case(self, name, *arguments):
        result = subprocess.run([str(self.executable), name, *map(str, arguments)],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_profiles_have_actual_critical_register_evidence_before_csv(self):
        for profile in range(3):
            with self.subTest(profile=profile):
                self.run_case("config", profile)

    def test_snapshot_readback_mismatch_is_rejected_before_csv(self):
        for register in (0x02, 0x03, 0x09, 0x0A, 0x0D, 0x10, 0x11, 0x12,
                         0x13, 0x15, *range(0x20, 0x2C)):
            with self.subTest(register=register):
                self.run_case("corrupt_config", register)
        self.run_case("late_corruption")

    def test_read_to_clear_alarms_latch_baseline_and_poll_and_final(self):
        for flag in (0x20, 0x08, 0x02, 0x2A):
            for phase in ("baseline", "poll", "finish"):
                with self.subTest(flag=flag, phase=phase):
                    self.run_case(phase, flag)

    def test_quiet_status_is_cached_after_shutdown_without_csv_poll_text(self):
        self.run_case("quiet")
        self.run_case("informational")
        self.run_case("unfinalized")

    def test_profile_state_never_leaks_to_legacy_modes(self):
        for mode in range(5):
            with self.subTest(mode=mode):
                self.run_case("legacy", mode)
                self.run_case("legacy_fault", mode)

    def test_gates_stop_deadline_and_output_guard_remain_effective(self):
        for case in ("invalid_profile", "probe_gate", "duration", "stop", "deadline", "output",
                     "metadata_output", "metadata_short_write", "line_bounds", "safety"):
            with self.subTest(case=case):
                self.run_case(case)

    def test_compliance_detection_is_enabled_and_repeated_alarms_are_counted(self):
        self.run_case("enabled_compliance")
        self.run_case("repeat_alarm")


if __name__ == "__main__":
    unittest.main()
