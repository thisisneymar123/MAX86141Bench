"""Exercise real wear runner/vendor code without opening a serial port."""

from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class WearRunnerBoundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("g++") or shutil.which("clang++")
        if not compiler:
            raise unittest.SkipTest("native C++ compiler required")
        cls.directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        cls.executable = Path(cls.directory.name) / ("wear.exe" if os.name == "nt" else "wear")
        command = [compiler, "-std=c++11", "-I" + str(ROOT / "tests/dark_fakes"),
                   "-I" + str(ROOT / "include"), "-I" + str(ROOT / "lib/MAX86141/src"),
                   str(ROOT / "tests/wear_runner_boundary.cpp"),
                   str(ROOT / "src/max86141_runner.cpp"), str(ROOT / "src/test_logic.cpp"),
                   str(ROOT / "lib/MAX86141/src/MAX86141.cpp"), "-o", str(cls.executable)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=40)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

    def run_case(self, name, *arguments):
        result = subprocess.run([str(self.executable), name, *map(str, arguments)],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_verified_three_slot_configuration(self):
        self.run_case("config")

    def test_fifo_chunks_preserve_six_channel_identity_and_raw_values(self):
        self.run_case("csv")

    def test_tag_order_and_partial_final_frame_are_rejected(self):
        self.run_case("wrong_tag")
        self.run_case("half_frame")

    def test_safety_output_overflow_and_deadline_are_retained(self):
        for case in ("safety", "output", "overflow", "deadline"):
            with self.subTest(case=case):
                self.run_case(case)

    def test_probe_duration_and_legacy_physical_led_gates(self):
        for case in ("probe_gate", "duration", "single_led_4"):
            with self.subTest(case=case):
                self.run_case(case)

    def test_corrupt_slot_or_current_register_is_rejected_before_wake(self):
        for register in list(range(0x20, 0x23)) + list(range(0x23, 0x2A)):
            with self.subTest(register=register):
                self.run_case("corrupt_config", register)

    def test_settling_and_pre_acquisition_sync_do_not_assume_fifo_flush_resets_sequence(self):
        self.run_case("synchronize")

    def test_pre_acquisition_sync_has_a_deadline_and_rejects_bad_order(self):
        self.run_case("sync_timeout")
        self.run_case("sync_order")


if __name__ == "__main__":
    unittest.main()
