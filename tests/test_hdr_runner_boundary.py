"""HDR runner/driver integration with native fake SPI and bounded USB output."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class HdrRunnerBoundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("g++") or shutil.which("clang++")
        if not compiler:
            raise unittest.SkipTest("native C++ compiler required")
        cls.directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        cls.executable = Path(cls.directory.name) / ("hdr.exe" if os.name == "nt" else "hdr")
        command = [compiler, "-std=c++11", "-I" + str(ROOT / "tests/dark_fakes"),
                   "-I" + str(ROOT / "include"), "-I" + str(ROOT / "lib/MAX86141/src"),
                   str(ROOT / "tests/hdr_runner_boundary.cpp"),
                   str(ROOT / "src/max86141_runner.cpp"), str(ROOT / "src/test_logic.cpp"),
                   str(ROOT / "lib/MAX86141/src/MAX86141.cpp"), "-o", str(cls.executable)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=40)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

    def run_case(self, name, *arguments):
        result = subprocess.run([str(self.executable), name, *map(str, arguments)],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_parameter_wire_format_validation_and_clock_count_limits(self):
        self.run_case("parameters")

    def test_invalid_requests_are_rejected_before_hardware_writes(self):
        for case in range(9):
            self.run_case("invalid", case)

    def test_all_22_registers_and_fresh_readbacks_precede_header(self):
        for case in range(16):
            self.run_case("config", case)
        for address in (2,3,9,10,13,16,17,18,19,21,*range(32,44)):
            for phase in ("corrupt", "late_corrupt"):
                with self.subTest(address=address, phase=phase):
                    self.run_case(phase, address)

    def test_prefix_is_bounded_to_eleven_rows_and_bad_sync_times_out(self):
        for prefix in range(12):
            self.run_case("prefix", prefix)
        for case in ("timeout", "sync_order", "restart"):
            self.run_case(case)

    def test_guards_output_failures_stop_and_legacy_restore(self):
        for case in ("probe", "busy", "safety_start", "safety", "metadata_capacity", "metadata_short",
                     "sync_output", "header_capacity", "output", "short", "order", "tag", "overflow", "stop", "legacy"):
            with self.subTest(case=case):
                self.run_case(case)

    def test_analog_alarm_is_latched_at_baseline_poll_and_shutdown(self):
        for flag in (0x20,0x08,0x02,0x2A):
            for phase in ("baseline", "poll", "final"):
                self.run_case(phase, flag)

    def test_all_twelve_rows_counts_zero_current_and_no_acquisition_spi_writes(self):
        for case in ("quiet", "zero", "too_few", "too_many", "split", "split_order"):
            self.run_case(case)

    def test_deadline_rejects_new_frames_but_allows_existing_tail_at_most_60ms(self):
        for case in ("end_new", "end_pending", "end_timeout", "overflow_final", "safety_final"):
            self.run_case(case)

    def test_real_runner_transcript_closes_with_host_and_all_raw_words(self):
        from host.hdr import HdrEvidenceWriter, HdrSession, HdrSettings, HEADER
        from host.tests.test_hdr import wire
        result = subprocess.run([str(self.executable), "dump"], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        actual = result.stdout.splitlines()
        self.assertEqual(actual[-1], "PASS capture count1=300 count2=300 issues=0x0000")
        fixture = wire(50)
        before = fixture[:fixture.index("HDR_CONFIG protocol=1 sps=25 slots=6")]
        before = [line.replace("AFE_STATUS run=2", "AFE_STATUS run=0") for line in before]
        completion = fixture.index("PASS capture count1=300 count2=300 issues=0x0000")
        after = [line.replace("AFE_STATUS run=3", "AFE_STATUS run=1")
                 .replace("duration_ms=1000 elapsed_ms=1003", "duration_ms=2000 elapsed_ms=2000")
                 for line in fixture[completion + 1:]]
        settings = HdrSettings(2)
        session = HdrSession(settings)
        with tempfile.TemporaryDirectory() as folder:
            writer = HdrEvidenceWriter(folder, settings)
            for line in before + actual + after:
                writer.raw((line + "\r\n").encode("ascii"))
                writer.line(line)
                sample = session.consume(line)
                if sample is not None:
                    writer.sample(sample)
            validation = session.validate(tail=b"", off_verified=True)
            report = writer.finish({"complete": True, "validation": validation})
        self.assertTrue(report["complete"])
        self.assertTrue(report["raw_log_match"])
        self.assertTrue(report["csv_log_match"])
        self.assertEqual(len(session.samples), 600)
        self.assertEqual({(s.phase, s.ppg) for s in session.samples},
                         {("low", 1), ("low", 2), ("high", 1), ("high", 2)})
        self.assertIn(HEADER, actual)


if __name__ == "__main__":
    unittest.main()
