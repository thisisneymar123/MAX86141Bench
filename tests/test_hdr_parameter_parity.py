"""Firmware and host must agree on each HDR payload byte and applied register."""
import itertools
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from host.hdr import HdrParameters, HdrSettings

ROOT = Path(__file__).resolve().parents[1]


class HdrParameterParity(unittest.TestCase):
    def test_each_byte_and_range_adc_combinations_match_cpp(self):
        compiler = shutil.which("g++") or shutil.which("clang++")
        if not compiler:
            self.skipTest("native C++ compiler required")
        baseline = bytes.fromhex(HdrParameters().to_hex())
        requests = []
        for index, value in itertools.product(range(10), range(256)):
            data = bytearray(baseline)
            data[index] = value
            requests.append((1 + value % 60, data.hex()))
        for low, high, adc1, adc2 in itertools.product(range(4), repeat=4):
            data = bytes((low, high, 0, 3, 12, 0, 12, 255, adc1, adc2))
            requests.append((60, data.hex()))
        for seconds in range(1, 61):
            requests.append((seconds, baseline.hex()))
        expected = []
        for seconds, hex_data in requests:
            try:
                settings = HdrSettings(seconds, HdrParameters.from_hex(hex_data))
            except ValueError:
                expected.append("0")
                continue
            fields = ("1", settings.parameters.to_hex(), *settings.sample_count_bounds,
                      *settings.expected_registers.values())
            expected.append(" ".join(map(str, fields)))
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / ("bridge.exe" if os.name == "nt" else "bridge")
            result = subprocess.run([compiler, "-std=c++11", "-I" + str(ROOT / "include"),
                                     str(ROOT / "tests/hdr_parameters_bridge.cpp"), "-o", str(exe)],
                                    capture_output=True, text=True, timeout=40)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = subprocess.run([str(exe)], input="".join(f"{s} {h}\n" for s, h in requests),
                                    capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), expected)


if __name__ == "__main__":
    unittest.main()
