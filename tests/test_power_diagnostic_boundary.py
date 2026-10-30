"""Exercise the real power controller against only Arduino/Wire boundary fakes."""

from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class PowerDiagnosticBoundary(unittest.TestCase):
    def test_power_fault_precedes_output_failure_and_preserves_terminal(self):
        compiler = shutil.which("g++")
        bundled = Path.home() / ".platformio/packages/toolchain-gccmingw32/bin/g++.exe"
        if not compiler and bundled.is_file():
            compiler = str(bundled)
        if not compiler:
            self.skipTest("native C++ compiler required for power observer integration test")
        with tempfile.TemporaryDirectory() as directory:
            executable = Path(directory) / ("power_boundary.exe" if os.name == "nt" else "power_boundary")
            command = [compiler, "-std=c++11", "-I" + str(ROOT / "tests/power_fakes"),
                       "-I" + str(ROOT / "include"),
                       str(ROOT / "tests/power_fakes/observer_boundary.cpp"),
                       str(ROOT / "src/nirs_power.cpp"), str(ROOT / "src/nirs_power_logic.cpp"),
                       "-o", str(executable)]
            environment = os.environ.copy()
            environment["PATH"] = str(Path(compiler).parent) + os.pathsep + environment.get("PATH", "")
            compiled = subprocess.run(command, capture_output=True, text=True, env=environment, timeout=30)
            self.assertEqual(compiled.returncode, 0, compiled.stdout + compiled.stderr)
            result = subprocess.run([str(executable)], capture_output=True, text=True,
                                    env=environment, timeout=10)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
