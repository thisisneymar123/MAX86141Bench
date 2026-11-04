"""Optional die temperature is separate from the PPG capture contract."""

import csv
from pathlib import Path
import queue
import tempfile
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from host import core
from host.tests.test_full_acquisition import wire
from host.worker import DemoWorker, SerialWorker


class TemperatureTests(unittest.TestCase):
    def setUp(self):
        self.settings = core.Settings("wear", 1, core.FullAcquisitionParameters())

    def test_accepts_only_bounded_integer_temperature_protocol(self):
        parse = getattr(core, "parse_die_temperature", None)
        self.assertIsNotNone(parse, "temperature protocol parser missing")
        for elapsed, c16 in ((0, -2048), (27, -1), (600, 0), (1000, 2047)):
            self.assertEqual(parse(f"DIE_TEMP elapsed_ms={elapsed} c16={c16}", 1000), c16)
        invalid = ("elapsed_ms=0 status=unavailable", "elapsed_ms=+1 c16=12",
                   "elapsed_ms=1001 c16=1", "elapsed_ms=0 c16=-2049", "elapsed_ms=0 c16=2048",
                   "elapsed_ms=0 c16=1.5", "elapsed_ms=0 c16=1 c16=2", "elapsed_ms=0 c16=1 ",
                   "elapsed_ms=0 c16=1 status=unavailable", "c16=1 elapsed_ms=0", "elapsed_ms=0 c16=\u00b2",
                   "elapsed_ms=0 c16=", "elapsed_ms=0 c16=" + "9" * 5000)
        for payload in invalid:
            with self.subTest(payload=payload[:100]):
                self.assertIsNone(parse("DIE_TEMP " + payload, 1000))

    def test_interleaved_optional_lines_do_not_weaken_sample_validation(self):
        lines = wire()
        header = lines.index(core.HEADER)
        optional = ["DIE_TEMP elapsed_ms=5 c16=-1", "DIE_TEMP elapsed_ms=20 status=unavailable",
                    "DIE_TEMP wrong,value", "DIE_TEMP", "DIE_TEMP\telapsed_ms=3 c16=10"]
        session = core.CaptureSession(self.settings)
        lines[header + 2:header + 2] = optional
        for line in lines:
            session.consume(line)
        self.assertEqual(session.validate(tail=b"", off_verified=True)["csv_rows"], 150)
        invalid = core.CaptureSession(self.settings)
        for line in lines[:header + 2]:
            invalid.consume(line)
        with self.assertRaisesRegex(ValueError, "Malformed original CSV row"):
            invalid.consume("DIE_TEMP_BAD unrelated garbage")

    def test_full_worker_uses_only_exact_fresh_capability_and_keeps_evidence(self):
        settings = self.settings
        original = wire()
        start = original.index(core.HEADER)
        status = original.index("status=PASS capture workflow=idle")
        telemetry = ["DIE_TEMP elapsed_ms=200 c16=-19", "DIE_TEMP elapsed_ms=600 status=unavailable",
                     "DIE_TEMP elapsed_ms=900 c16=broken", "DIE_TEMP elapsed_ms=901 c16=\udcff"]
        for capability, enabled in (("CAPABILITIES die_temp=1", True),
                                    ("CAPABILITIES die_temp=10", False), (None, False)):
            with self.subTest(capability=capability), tempfile.TemporaryDirectory() as folder:
                expected_command = settings.command + (" temp" if enabled else "")
                capture = original[5:status]
                if enabled:
                    capture[start - 3:start - 3] = telemetry
                    # Telemetry outside the header/completion window never reaches the GUI.
                    capture = ["DIE_TEMP elapsed_ms=0 c16=50", *capture, "DIE_TEMP elapsed_ms=999 c16=50"]

                class Port:
                    is_open = True

                    def __init__(self):
                        self.buffer = b""
                        self.sent = []
                        self.statuses = 0

                    @property
                    def in_waiting(self): return len(self.buffer)

                    def write(self, data):
                        command = data.decode("ascii").strip()
                        self.sent.append(command)
                        if command == "status":
                            self.statuses += 1
                            reply = (["status=idle workflow=idle", original[status + 1], "CAPABILITIES die_temp=1"]
                                     if self.statuses == 1 else original[:5] + ([capability] if capability else [])
                                     if self.statuses == 2 else original[status:]) + ["SUMMARY LED3 unused"]
                        elif command == "probe":
                            reply = [f"PART_ID[{i}]=0x25" for i in (1, 2, 3)] + ["PASS passive identity/reset/configuration"]
                        elif command == expected_command: reply = capture
                        elif command == "stop": reply = ["CANCEL stop command"]
                        else: raise AssertionError(command)
                        self.buffer += ("\r\n".join(reply) + "\r\n").encode("ascii", errors="surrogateescape")
                        return len(data)

                    def read(self, size):
                        size = min(size, 37)
                        data, self.buffer = self.buffer[:size], self.buffer[size:]
                        return data

                events = queue.Queue()
                worker = SerialWorker(events)
                worker.port = Port()
                worker._capture(settings, folder)
                records = list(events.queue)
                self.assertEqual(worker.port.sent, ["status", "probe", "status", expected_command, "stop", "status"])
                self.assertEqual([data for kind, data in records if kind == "temperature"],
                                 [-19, None, None, None] if enabled else [])
                result = next(data for kind, data in records if kind == "result")
                self.assertTrue(result["complete"], result)
                self.assertTrue(result["off_verified"] and result["raw_log_match"] and result["csv_log_match"])
                with next(Path(folder).glob("*.csv")).open(newline="") as output:
                    rows = list(csv.reader(output))
                self.assertEqual(rows[0], ["frame_index", "elapsed_ms", "led", "wavelength_nm", "tag", "ppg", "value"])
                self.assertEqual(len(rows), 151)
                if enabled:
                    raw = next(Path(folder).glob("*.raw.bin")).read_bytes()
                    log = next(Path(folder).glob("*.device.log")).read_bytes()
                    for line in telemetry:
                        encoded = line.encode("ascii", errors="surrogateescape")
                        self.assertIn(encoded + b"\r\n", raw)
                        self.assertIn(encoded + b"\n", log)

    def test_demo_emits_temperature_without_hardware(self):
        events = queue.Queue()
        with tempfile.TemporaryDirectory() as folder, patch("host.worker.time.sleep"):
            DemoWorker(events)._capture(self.settings, folder)
            self.assertTrue("DIE_TEMP " in next(Path(folder).glob("*.device.log")).read_text())
        self.assertTrue(any(kind == "temperature" and isinstance(data, int) for kind, data in events.queue))

    def test_demo_temperature_refreshes_even_when_ppg_frames_are_slow(self):
        events = queue.Queue()
        settings = core.Settings("dark", 4, core.FullAcquisitionParameters(sample_rate_code=10, average_code=7))
        with tempfile.TemporaryDirectory() as folder, patch("host.worker.time.sleep"):
            DemoWorker(events)._capture(settings, folder)
            lines = next(Path(folder).glob("*.device.log")).read_text().splitlines()
        self.assertEqual([line.split()[1] for line in lines if line.startswith("DIE_TEMP ")],
                         ["elapsed_ms=0", "elapsed_ms=1000", "elapsed_ms=2000", "elapsed_ms=3000"])
        self.assertEqual(sum(kind == "sample" for kind, _ in events.queue), 2)

    def test_temperature_label_starts_waiting_expires_recovers_and_clears(self):
        from host.app import Application

        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        root.withdraw()
        args = SimpleNamespace(demo=True, seconds=1, auto_start=False, screenshot=None, quit_after=None)
        with patch.object(DemoWorker, "start_thread"):
            app = Application(root, args)
        self.assertTrue(hasattr(app, "temperature"), "temperature display missing")
        def apply(now, *events):
            for event in events:
                app.events.put(event)
            with patch("host.app.time.monotonic", return_value=now):
                app.poll()
            return app.temperature.get()

        self.assertEqual(apply(0), "--")
        self.assertEqual(apply(1, ("temperature_monitoring", None)), "--")
        self.assertEqual(apply(5), "\u4e0d\u53ef\u7528")
        self.assertEqual(apply(5, ("temperature", -20)), "-1.25 \u00b0C\uff08\u6a21\u62df\uff09")
        self.assertEqual(apply(6, ("temperature", None)), "\u4e0d\u53ef\u7528")
        self.assertEqual(apply(7, ("temperature", 524)), "32.75 \u00b0C\uff08\u6a21\u62df\uff09")
        self.assertEqual(apply(8, ("state", "STOPPING")), "--")
        self.assertEqual(apply(9, ("temperature_monitoring", None), ("temperature", 560),
                               ("disconnected", False)), "--")
