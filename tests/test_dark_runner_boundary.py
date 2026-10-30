"""Exercise the real runner/vendor configuration against hardware boundary fakes."""

from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DarkRunnerBoundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("g++") or shutil.which("clang++")
        if not compiler:
            raise unittest.SkipTest("native C++ compiler required for runner boundary tests")
        cls.directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        cls.executable = Path(cls.directory.name) / ("dark_runner.exe" if os.name == "nt" else "dark_runner")
        command = [compiler, "-std=c++11", "-I" + str(ROOT / "tests/dark_fakes"),
                   "-I" + str(ROOT / "include"), "-I" + str(ROOT / "lib/MAX86141/src"),
                   str(ROOT / "tests/dark_fakes/runner_boundary.cpp"),
                   str(ROOT / "src/max86141_runner.cpp"),
                   str(ROOT / "src/test_logic.cpp"),
                   str(ROOT / "lib/MAX86141/src/MAX86141.cpp"),
                   "-o", str(cls.executable)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

    def run_case(self, name, *arguments):
        result = subprocess.run([str(self.executable), name, *map(str, arguments)],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_dark_configures_verified_zero_currents_offset_and_dual_ppg(self):
        self.run_case("dark_config")

    def test_dark_preserves_raw_fifo_values_tags_and_led_off_identity(self):
        self.run_case("dark_csv")

    def test_corrupt_zero_current_readback_rejects_dark_before_wake(self):
        for register in range(0x23, 0x2A):
            with self.subTest(register=hex(register)):
                self.run_case("corrupt_current", register)

    def test_existing_led_streams_keep_pa08_and_no_dark_offset(self):
        for led in (1, 2, 3):
            with self.subTest(led=led):
                self.run_case("led_stream", led)

    def test_dark_still_requires_a_successful_probe(self):
        self.run_case("probe_gate")


if __name__ == "__main__":
    unittest.main()
