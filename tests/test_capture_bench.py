"""C8 capture orchestration with injected serial, ownership and clock fakes."""

import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

from test_bench_capture_validation import fixture, OFF


TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
MODULE = TOOLS / "capture_bench.py"
capture = None
if MODULE.is_file():
    spec = importlib.util.spec_from_file_location("capture_bench", MODULE)
    capture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(capture)


class FakeClock:
    def __init__(self): self.now = 0
    def __call__(self):
        self.now += 0.02
        return self.now


class FakeSerial:
    def __init__(self, *, fail_capture=False, cleanup_tail=b"", alarm=False,
                 final_stop_short_write=False, bad_id=False, sample_zero=False, **kwargs):
        self.kwargs = kwargs
        self.buffer = b""
        self.is_open = False
        self.in_waiting = 0
        self.commands = []
        self.complete = False
        self.probed = False
        self.fail_capture = fail_capture
        self.cleanup_tail = cleanup_tail
        self.alarm = alarm
        self.final_stop_short_write = final_stop_short_write
        self.bad_id = bad_id
        self.sample_zero = sample_zero
        self.profile = "base"
        self.seconds = 2
        self.raw_read = bytearray()

    def open(self): self.is_open = True
    def close(self): self.is_open = False
    def flush(self): pass

    def read(self, size):
        data, self.buffer = self.buffer[:size], self.buffer[size:]
        self.in_waiting = len(self.buffer)
        self.raw_read.extend(data)
        return data

    def emit(self, lines):
        self.buffer += ("\r\n".join(lines) + "\r\n").encode("ascii")
        self.in_waiting = len(self.buffer)

    def write(self, data):
        command = data.decode("ascii").strip()
        self.commands.append(command)
        if command == "probe":
            self.probed = True
            self.emit([f"PART_ID[{i}]=0x25" for i in (1, 2, 3)] +
                      ["PASS passive identity/reset/configuration"])
            if self.bad_id: self.buffer = self.buffer.replace(b"PART_ID[3]=0x25", b"PART_ID[3]=0x00")
        elif command.startswith("bench "):
            profile, seconds = command.split()[1:]
            self.profile, self.seconds = profile, int(seconds)
            lines = fixture(profile, int(seconds))[3:]
            status = next(i for i, line in enumerate(lines) if line.startswith("status="))
            stream = lines[:status]
            if self.sample_zero:
                first = stream.index("elapsed_ms,led,wavelength_nm,tag,ppg,value") + 1
                stream[first] = stream[first].rsplit(",", 1)[0] + ",0"
            if self.fail_capture: stream = stream[:-1]
            self.emit(stream)
            self.complete = not self.fail_capture
        elif command == "status":
            if self.complete:
                source = fixture(self.profile, self.seconds)
                lines = source[source.index("status=PASS capture workflow=idle"):]
                if self.alarm: lines = [line.replace("alc_ovf=0", "alc_ovf=1") for line in lines]
                self.emit(lines)
            elif self.probed:
                self.emit(["status=ready workflow=idle",
                           "power tca=0x20 ready=yes 3V3D=ON 5V=ON off_verified=no fault_latched=no",
                           "DIAGv1 run=5 failure=none terminal=none"])
            else:
                self.emit(["status=stopped workflow=idle", OFF,
                           "DIAGv1 run=5 failure=none terminal=none"])
            if self.commands[-2:-1] == ["stop"] and any(c.startswith("bench ") for c in self.commands):
                self.buffer += self.cleanup_tail
                self.in_waiting = len(self.buffer)
        elif command == "stop":
            if self.fail_capture: self.probed = False
            self.emit(["CANCEL stop command", "stopped; shutdown requested"])
            if self.final_stop_short_write and any(c.startswith("bench ") for c in self.commands):
                return 0
        return len(data)


def target(serial="80:45:6B:2C:1B:C8", device="/dev/FAKE-C8"):
    return SimpleNamespace(vid=0x303A, pid=0x1001, serial_number=serial, device=device)


class CaptureBench(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(capture, "Bench CLI is not implemented")
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.prefix = Path(self.folder.name) / "window"
        self.serials = []
        self.owners = []

    def run_capture(self, *, ports=None, owners=None, profile="base", seconds=2, **serial_options):
        owners = iter(owners or [SimpleNamespace(stdout="", returncode=1)] * 2)
        def owner_query(device):
            self.owners.append(device)
            return next(owners)
        def serial_factory(**kwargs):
            port = FakeSerial(**serial_options, **kwargs)
            self.serials.append(port)
            return port
        return capture.capture(profile, seconds, self.prefix,
                               serial_factory=serial_factory,
                               enumerate_ports=lambda: ports if ports is not None else [target()],
                               owner_query=owner_query, clock=FakeClock(), printer=lambda *a, **kw: None)

    def report(self): return json.loads(Path(str(self.prefix) + ".json").read_text())

    def test_happy_path_records_all_evidence_and_poststatus_before_final_stop(self):
        self.assertEqual(self.run_capture(), 0)
        port = self.serials[0]
        self.assertTrue(port.kwargs["exclusive"])
        self.assertFalse(port.is_open)
        self.assertEqual(port.commands[:4], ["stop", "status", "probe", "status"])
        self.assertEqual(port.commands[-4:], ["bench base 2", "status", "stop", "status"])
        self.assertEqual(len(self.owners), 2)
        report = self.report()
        self.assertTrue(report["complete"])
        self.assertTrue(report["raw_log_match"])
        self.assertTrue(report["progression_allowed"])
        self.assertEqual(Path(str(self.prefix) + ".raw.bin").read_bytes(), bytes(port.raw_read))
        self.assertEqual(len(Path(str(self.prefix) + ".csv").read_text().splitlines()), 301)

    def test_duplicate_wrong_identity_and_owner_race_never_open_port(self):
        for ports in ([target(), target(device="other")], [target(serial="ECG")]):
            with self.subTest(ports=ports):
                self.prefix = self.prefix.with_name(self.prefix.name + "x")
                self.assertEqual(self.run_capture(ports=ports), 1)
                self.assertFalse(self.report()["complete"])
        self.prefix = self.prefix.with_name("owner")
        owners = [SimpleNamespace(stdout="", returncode=1), SimpleNamespace(stdout="999\n", returncode=0)]
        self.assertEqual(self.run_capture(owners=owners), 1)
        self.assertFalse(self.serials[-1].is_open)
        self.assertFalse(self.serials[-1].commands)

    def test_existing_evidence_is_never_overwritten_or_port_opened(self):
        path = Path(str(self.prefix) + ".json")
        path.write_text("existing")
        with self.assertRaises(FileExistsError): self.run_capture()
        self.assertEqual(path.read_text(), "existing")
        self.assertFalse(self.serials)

    def test_lsof_stderr_fails_closed_even_with_no_stdout_and_exit_one(self):
        owners = [SimpleNamespace(stdout="", stderr="lsof: permission denied", returncode=1)]
        self.assertEqual(self.run_capture(owners=owners), 1)
        self.assertFalse(self.serials)
        self.assertIn("ownership", self.report()["error"])

    def test_tty_alias_ownership_is_checked_before_cu_port_open(self):
        owners = [SimpleNamespace(stdout="", stderr="", returncode=1),
                  SimpleNamespace(stdout="900\n", stderr="", returncode=0)]
        self.assertEqual(self.run_capture(ports=[target(device="/dev/cu.usbmodemFAKE")], owners=owners), 1)
        self.assertEqual(self.owners, ["/dev/cu.usbmodemFAKE", "/dev/tty.usbmodemFAKE"])
        self.assertFalse(self.serials)

    def test_missing_completion_and_cleanup_tail_preserve_raw_but_never_pass(self):
        for options in ({"fail_capture": True}, {"cleanup_tail": b"late partial"}):
            self.prefix = self.prefix.with_name(self.prefix.name + "x")
            with self.subTest(options=options):
                self.assertEqual(self.run_capture(**options), 1)
                report = self.report()
                self.assertFalse(report["complete"])
                self.assertFalse(report["progression_allowed"])
                self.assertFalse(self.serials[-1].is_open)
                self.assertEqual(Path(str(self.prefix) + ".raw.bin").read_bytes(), bytes(self.serials[-1].raw_read))
                self.assertEqual(self.serials[-1].commands[-2:], ["stop", "status"])
                self.assertIn("bench base 2", self.serials[-1].commands)

    def test_each_profile_and_long_window_preserve_exact_original_csv(self):
        for profile, seconds in (("offset", 2), ("pd2low", 60)):
            self.prefix = self.prefix.with_name(profile)
            self.assertEqual(self.run_capture(profile=profile, seconds=seconds), 0)
            source = fixture(profile, seconds)
            start = source.index("elapsed_ms,led,wavelength_nm,tag,ppg,value")
            expected = source[start:start + seconds * 25 * 6 + 1]
            self.assertEqual(Path(str(self.prefix) + ".csv").read_text().splitlines(), expected)

    def test_wrong_probe_stops_before_bench_and_closes_port(self):
        self.assertEqual(self.run_capture(bad_id=True), 1)
        self.assertNotIn("bench base 2", self.serials[-1].commands)
        self.assertEqual(self.serials[-1].commands[-2:], ["stop", "status"])

    def test_cleanup_short_write_still_drains_and_requests_status(self):
        self.assertEqual(self.run_capture(final_stop_short_write=True), 1)
        self.assertEqual(self.serials[-1].commands[-2:], ["stop", "status"])
        raw = Path(str(self.prefix) + ".raw.bin").read_bytes()
        self.assertEqual(raw, bytes(self.serials[-1].raw_read))
        self.assertIn(b"tx_accepted=300\r\n", raw)

    def test_non_ascii_cleanup_bytes_cannot_hide_or_prevent_close(self):
        self.assertEqual(self.run_capture(cleanup_tail=b"bad\xff\r\n"), 1)
        report = self.report()
        self.assertFalse(report["complete"])
        self.assertFalse(report["raw_log_match"])
        self.assertFalse(self.serials[-1].is_open)
        self.assertIn(b"bad\xff\r\n", Path(str(self.prefix) + ".raw.bin").read_bytes())

    def test_same_run_analog_alarm_fails_and_still_verifies_off(self):
        self.assertEqual(self.run_capture(alarm=True), 1)
        self.assertFalse(self.report()["complete"])
        self.assertTrue(self.report()["off_verified"])
        self.assertIn("AFE", self.report()["error"])
        self.assertIn("channels", self.report(), "Rejected analog evidence still needs raw statistics")
        self.assertEqual(self.report()["channels"]["led1_pd1"]["count"], 50)
        self.assertFalse(self.report()["analysis_qualified"])
        self.assertIn("not measured", self.report().get("analysis_units", ""))

    def test_base_zero_exit_allows_only_warned_unqualified_offset_diagnosis(self):
        self.assertEqual(self.run_capture(sample_zero=True), 0)
        report = self.report()
        self.assertTrue(report["complete"])
        self.assertTrue(report["baseline_zero_diagnostic_warning"])
        self.assertFalse(report["analysis_qualified"])
        self.assertEqual(report["progression_scope"], "fixed_current_offset_comparison_only")


if __name__ == "__main__":
    unittest.main()
