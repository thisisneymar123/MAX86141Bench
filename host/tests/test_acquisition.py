"""Bounded custom capture protocol, using no serial ports or hardware."""

from dataclasses import FrozenInstanceError
import json
from pathlib import Path
import queue
import tempfile
import unittest
from unittest.mock import patch

from host import core
from host.worker import DemoWorker, SerialWorker


OFF = "power tca=0x20 ready=yes 3V3D=OFF 5V=OFF off_verified=yes fault_latched=no"
ON = "power tca=0x20 ready=yes 3V3D=ON 5V=ON off_verified=no fault_latched=no"
REGISTERS = {0x02: 0x2A, 0x03: 0, 0x09: 0x10, 0x0A: 0, 0x0D: 4, 0x10: 0,
             0x11: 0x2B, 0x12: 0, 0x13: 0xC0, 0x15: 0x11, 0x20: 0x21, 0x21: 3,
             0x22: 0, 0x23: 8, 0x24: 8, 0x25: 8, 0x26: 0, 0x27: 0,
             0x28: 0, 0x29: 0, 0x2A: 0x15, 0x2B: 0}


def fixture(mode="wear", frames=25, parameters=None):
    """Independent wire fixture, not generated from production expectations."""
    requested = dict(led_range_ma=62, pa=(8, 8, 8), adc1=2, adc2=2, tint=3, add_offset=False)
    requested.update(parameters or {})
    led = 4 if mode == "wear" else 0 if mode == "dark" else int(mode[-1])
    pa = tuple(value if led == 4 or led == index else 0
               for index, value in enumerate(requested["pa"], 1))
    offset = mode == "dark" or requested["add_offset"]
    registers = dict(REGISTERS)
    registers[0x11] = (0x40 if offset else 0) | requested["adc2"] << 4 | requested["adc1"] << 2 | requested["tint"]
    registers[0x20], registers[0x21] = (0x21, 3) if led == 4 else (led or 1, 0)
    for index, value in enumerate(pa): registers[0x23 + index] = value
    registers[0x2A] = 0x15 if requested["led_range_ma"] == 62 else 0
    lines = ["status=PASS passive identity/reset/configuration workflow=idle", ON,
             "AFE_STATUS run=2 final=0 polls=0 status1_or=0x00 status2_or=0x00 alarm_mask=0x00",
             "AFE_STATUS run=2 alc_ovf=0 led_comp=0 vdd_oor=0",
             "DIAGv1 run=7 failure=none terminal=none",
             f"ACQ_CONFIG protocol=1 mode={led} sps=25 avg=1 slots={3 if led == 4 else 1}",
             f"ACQ_CONFIG range_mA={requested['led_range_ma']} pa={','.join(map(str, pa))} "
             f"adc={requested['adc1']},{requested['adc2']} tint={requested['tint']}",
             f"ACQ_CONFIG alc=on offset_counts={8192 if offset else 0} verified=yes"]
    lines += [f"ACQ_REG addr=0x{addr:02X} value=0x{value:02X}" for addr, value in registers.items()]
    if led == 4: lines += ["WEAR_SYNC discarded=0"]
    lines += [core.HEADER]
    cycle = core.CYCLE if led == 4 else ((led, 1, 1), (led, 2, 7))
    for index in range(frames):
        for row_led, channel, tag in cycle:
            lines += [f"{int(index * 1000 / frames)},{row_led},{core.WAVELENGTHS[row_led]},0x{tag:02X},{channel},{index + 1000}"]
    count = frames * (3 if led == 4 else 1)
    lines += [f"PASS capture count1={count} count2={count} issues=0x0000",
              "status=PASS capture workflow=idle", OFF,
              "AFE_STATUS run=3 final=1 polls=400 status1_or=0x41 status2_or=0x01 alarm_mask=0x00",
              "AFE_STATUS run=3 alc_ovf=0 led_comp=0 vdd_oor=0",
              "DIAGv1 run=7 failure=none terminal=stream_complete",
              "DIAG source kind=stream_complete site=pollStream cmd=acq at_ms=10000",
              f"DIAG capture led={led} duration_ms=1000 elapsed_ms=1003 "
              f"count1={count} count2={count} tx_accepted={frames * len(cycle)}"]
    return lines


class AcquisitionTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(hasattr(core, "AcquisitionParameters"), "Bounded acquisition parameters missing")
        self.Parameters = getattr(core, "AcquisitionParameters", None)

    def settings(self, mode="wear", **parameters):
        return core.Settings(mode, 1, self.Parameters(**parameters))

    def validate(self, lines, settings=None):
        session = core.CaptureSession(settings or self.settings())
        for line in lines: session.consume(line)
        return session.validate(tail=b"", off_verified=True)

    def test_parameters_are_strict_bounded_and_immutable(self):
        parameters = self.Parameters()
        self.assertEqual(parameters.pa, (8, 8, 8))
        with self.assertRaises(FrozenInstanceError): parameters.tint = 0
        invalid = (dict(led_range_ma=93), dict(led_range_ma=True), dict(led_range_ma=62.0),
                   dict(pa=[8, 8, 8]), dict(pa=(8, 8)), dict(pa=(8, 8, 9)), dict(pa=(True, 0, 0)),
                   dict(adc1=4), dict(adc2=-1), dict(adc1=True), dict(tint="3"),
                   dict(tint=4), dict(add_offset=1))
        for kwargs in invalid:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError): self.Parameters(**kwargs)
        with self.assertRaises(ValueError): core.Settings("wear", 1, {})

    def test_atomic_command_retains_requested_values_and_legacy_commands(self):
        self.assertEqual(self.settings().command, "acq 4 1 62 8 8 8 2 2 3 0")
        settings = self.settings("dark", led_range_ma=31, pa=(1, 2, 3), adc1=0, adc2=1, tint=2)
        self.assertEqual(settings.command, "acq 0 1 31 1 2 3 0 1 2 0")
        self.assertLessEqual(len(settings.command.encode("ascii")) + 1, 63)
        self.assertEqual(core.Settings("wear", 1).command, "wear 1")

    def test_applied_parameters_mask_dark_and_inactive_leds(self):
        dark = self.settings("dark", pa=(1, 2, 3))
        self.assertEqual(dark.parameters.pa, (1, 2, 3))
        self.assertEqual(dark.applied_parameters.pa, (0, 0, 0))
        self.assertTrue(dark.applied_parameters.add_offset)
        for led in range(1, 4):
            single = self.settings(f"led{led}", pa=(1, 2, 3))
            self.assertEqual(single.applied_parameters.pa, tuple(i if i == led else 0 for i in (1, 2, 3)))
        self.assertEqual(self.Parameters(adc1=0, adc2=3, tint=0).adc_ranges_na, (4096, 32768))
        self.assertEqual(self.Parameters(tint=0).integration_time_us, 14.8)
        self.assertAlmostEqual(self.Parameters().nominal_led_currents_ma[0], 62 * 8 / 255)

    def test_expected_register_and_metadata_helpers_match_frozen_wire_contract(self):
        settings = self.settings()
        self.assertEqual(settings.expected_registers, REGISTERS)
        self.assertEqual(settings.expected_metadata, tuple(fixture()[5:8]))
        mutated = settings.expected_registers
        mutated[0x23] = 0
        self.assertEqual(settings.expected_registers[0x23], 8)
        dark = self.settings("dark", led_range_ma=31, adc1=0, adc2=1, tint=2)
        self.assertEqual(dark.expected_registers[0x11], 0x52)
        self.assertEqual(dark.expected_registers[0x20], 1)
        self.assertEqual(dark.expected_registers[0x21], 0)
        self.assertEqual(dark.expected_registers[0x2A], 0)

    def test_all_modes_validate_exact_actual_applied_configuration(self):
        for mode in ("wear", "dark", "led1", "led2", "led3"):
            params = dict(led_range_ma=31, pa=(1, 2, 3), adc1=0, adc2=3, tint=1, add_offset=True)
            result = self.validate(fixture(mode, parameters=params), self.settings(mode, **params))
            self.assertEqual(result["frames"], 25)
            self.assertTrue(result["sample_count_acceptance_pass"])
            self.assertEqual(result["verified_configuration"]["registers"]["0x11"], "0x71")
            self.assertEqual(result["afe_run_id"], 3)

    def test_missing_changed_duplicate_stale_or_reordered_metadata_rejects(self):
        for action in ("missing", "changed", "duplicate", "stale", "reordered", "legacy"):
            lines = fixture()
            if action == "missing": lines.pop(5)
            if action == "changed": lines[6] = lines[6].replace("range_mA=62", "range_mA=31")
            if action == "duplicate": lines.insert(5, lines[5])
            if action == "stale": lines.insert(0, lines.pop(5))
            if action == "reordered": lines[5], lines[6] = lines[6], lines[5]
            if action == "legacy": lines.insert(5, core.WEAR_METADATA[0])
            with self.subTest(action=action), self.assertRaises(ValueError): self.validate(lines)

    def test_registers_must_be_complete_fresh_exact_and_in_address_order(self):
        for action in ("missing", "changed", "duplicate", "stale", "late", "reordered", "extra", "malformed"):
            lines = fixture()
            if action == "missing": lines.pop(8)
            if action == "changed": lines[8] = "ACQ_REG addr=0x02 value=0x00"
            if action == "duplicate": lines.insert(8, lines[8])
            if action == "stale": lines.insert(0, lines.pop(8))
            if action == "late": lines.append(lines.pop(8))
            if action == "reordered": lines[8], lines[9] = lines[9], lines[8]
            if action == "extra": lines.insert(8, "ACQ_REG addr=0x01 value=0x00")
            if action == "malformed": lines[8] += " extra=yes"
            with self.subTest(action=action), self.assertRaises(ValueError): self.validate(lines)

    def test_wear_sync_required_bounded_and_not_allowed_in_single_or_dark(self):
        for marker in (None, "WEAR_SYNC discarded=6", "WEAR_SYNC discarded=-1"):
            lines = fixture()
            index = lines.index("WEAR_SYNC discarded=0")
            if marker is None: lines.pop(index)
            else: lines[index] = marker
            with self.assertRaises(ValueError): self.validate(lines)
        for mode in ("dark", "led1"):
            lines = fixture(mode)
            lines.insert(lines.index(core.HEADER), "WEAR_SYNC discarded=0")
            with self.assertRaises(ValueError): self.validate(lines, self.settings(mode))

    def test_afe_must_be_fresh_final_same_cached_run_and_alarm_free(self):
        alterations = (("run=3 final=1", "run=2 final=1"), ("run=3 final=1", "run=3 final=0"),
                       ("polls=400", "polls=0"), ("alarm_mask=0x00", "alarm_mask=0x02"),
                       ("alc_ovf=0", "alc_ovf=1"), ("led_comp=0", "led_comp=1"),
                       ("vdd_oor=0", "vdd_oor=1"), ("status1_or=0x41", "status1_or=0x43"))
        for old, new in alterations:
            lines = [s.replace(old, new) for s in fixture()]
            with self.subTest(new=new), self.assertRaises(ValueError): self.validate(lines)
        for prefix in ("AFE_STATUS run=3 final", "AFE_STATUS run=3 alc", "AFE_STATUS run=2"):
            with self.assertRaises(ValueError): self.validate([s for s in fixture() if not s.startswith(prefix)])
        lines = fixture()
        lines += lines[lines.index("status=PASS capture workflow=idle"):]
        self.validate(lines)
        alarm = max(i for i, line in enumerate(lines) if line.startswith("AFE_STATUS run=3 alc"))
        lines[alarm] = lines[alarm].replace("alc_ovf=0", "alc_ovf=1")
        with self.assertRaises(ValueError): self.validate(lines)

    def test_afe_baseline_cannot_be_borrowed_from_an_older_status(self):
        lines = fixture()
        lines[0:0] = ["status=old workflow=idle", OFF, lines.pop(2), lines.pop(2)]
        with self.assertRaises(ValueError): self.validate(lines)

    def test_afe_baseline_pair_must_be_unique_within_fresh_powered_status(self):
        lines = fixture()
        lines[2:2] = lines[2:4]
        with self.assertRaises(ValueError): self.validate(lines)

    def test_custom_closure_duration_counts_diag_and_off_cannot_be_faked(self):
        alterations = (("count1=75 count2=75 issues", "count1=74 count2=75 issues"),
                       ("tx_accepted=150", "tx_accepted=149"), ("duration_ms=1000", "duration_ms=999"),
                       ("elapsed_ms=1003", "elapsed_ms=999"),
                       ("run=7 failure=none terminal=stream_complete", "run=8 failure=none terminal=stream_complete"),
                       ("terminal=stream_complete", "terminal=none"), ("off_verified=yes", "off_verified=no"))
        for old, new in alterations:
            with self.subTest(new=new), self.assertRaises(ValueError):
                self.validate([s.replace(old, new) for s in fixture()])
        for extra in (core.HEADER, "1000,1,660,0x01,1,9", "PASS capture count1=75 count2=75 issues=0x0000"):
            with self.assertRaises(ValueError): self.validate(fixture() + [extra])

    def test_custom_rows_tail_and_off_are_not_relaxed(self):
        for mode in ("wear", "dark", "led2"):
            for action in ("tag", "value", "time", "partial"):
                lines = fixture(mode)
                index = lines.index(core.HEADER) + 1
                if action == "tag": lines[index] = lines[index].replace("0x01", "0x07")
                if action == "value": lines[index] = lines[index].rsplit(",", 1)[0] + ",524288"
                if action == "time": lines[index] = "1000," + lines[index].split(",", 1)[1]
                if action == "partial": lines.pop(index)
                with self.subTest(mode=mode, action=action), self.assertRaises(ValueError):
                    self.validate(lines, self.settings(mode))
            session = core.CaptureSession(self.settings(mode))
            for line in fixture(mode): session.consume(line)
            for tail, off in ((b"\r", True), (b"", False)):
                with self.assertRaises(ValueError): session.validate(tail=tail, off_verified=off)

    def test_worker_complete_capture_uses_real_decoder_and_closes_all_evidence(self):
        settings = self.settings()
        lines = fixture()
        final_status = lines[lines.index("status=PASS capture workflow=idle"):]
        class ScriptedPort:
            is_open = True
            def __init__(self): self.buffer = b""; self.sent = []; self.statuses = 0
            @property
            def in_waiting(self): return len(self.buffer)
            def write(self, data):
                command = data.decode("ascii").strip()
                self.sent.append(command)
                if command == "status":
                    self.statuses += 1
                    reply = (["status=idle workflow=idle", OFF] if self.statuses == 1 else
                             lines[:5] if self.statuses == 2 else final_status)
                elif command == "probe":
                    reply = [f"PART_ID[{i}]=0x25" for i in (1, 2, 3)] + ["PASS passive identity/reset/configuration"]
                elif command == settings.command: reply = lines[5:]
                elif command == "stop": reply = ["CANCEL stop command"]
                else: raise AssertionError(command)
                if command == "status": reply = reply + ["SUMMARY LED3 unused"]
                self.buffer += ("\r\n".join(reply) + "\r\n").encode("ascii")
                return len(data)
            def read(self, size):
                data, self.buffer = self.buffer[:size], self.buffer[size:]
                return data
        events = queue.Queue()
        worker = SerialWorker(events)
        worker.port = ScriptedPort()
        with tempfile.TemporaryDirectory() as folder:
            worker._capture(settings, folder)
            result = next(data for kind, data in list(events.queue) if kind == "result")
            self.assertTrue(result["complete"], result)
            self.assertTrue(result["raw_log_match"])
            self.assertEqual(result["sample_rows"], 150)
            self.assertEqual(result["validation"]["afe_run_id"], 3)
            self.assertTrue(result["csv_log_match"])
        self.assertEqual(worker.port.sent, ["status", "probe", "status", settings.command, "stop", "status"])

    def test_persisted_custom_csv_must_close_with_original_rows(self):
        lines = fixture()
        with tempfile.TemporaryDirectory() as folder:
            writer = core.EvidenceWriter(folder, self.settings())
            writer.raw(("\n".join(lines) + "\n").encode("ascii"))
            for line in lines: writer.line(line)
            report = writer.finish(dict(complete=True, validation=self.validate(lines)))
            self.assertFalse(report["complete"])
            self.assertFalse(report["csv_log_match"])

    def test_one_whole_frame_endpoint_tolerance_applies_to_every_custom_mode(self):
        for mode in ("wear", "dark", "led2"):
            for frames in (24, 25, 26):
                self.assertTrue(self.validate(fixture(mode, frames), self.settings(mode))["sample_count_acceptance_pass"])
            for frames in (23, 27):
                self.assertFalse(self.validate(fixture(mode, frames), self.settings(mode))["sample_count_acceptance_pass"])

    def test_export_preserves_requested_applied_actual_and_raw_without_hardcoded_currents(self):
        settings = self.settings("dark", pa=(1, 2, 3), adc1=0)
        lines = fixture("dark", parameters=dict(pa=(1, 2, 3), adc1=0))
        validation = self.validate(lines, settings)
        with tempfile.TemporaryDirectory() as folder:
            writer = core.EvidenceWriter(folder, settings)
            raw = ("\r\n".join(lines) + "\r\n").encode("ascii")
            writer.raw(raw)
            for line in lines: writer.line(line)
            report = writer.finish(dict(complete=True, validation=validation))
            self.assertEqual(report["requested_parameters"]["pa"], [1, 2, 3])
            self.assertEqual(report["applied_parameters"]["pa"], [0, 0, 0])
            self.assertEqual(report["offset_counts"], 8192)
            self.assertEqual(report["nominal_led_currents_ma"], [0.0, 0.0, 0.0])
            self.assertEqual(report["pd_ranges_nA"], [4096, 16384])
            self.assertEqual(report["verified_configuration"], validation["verified_configuration"])
            self.assertEqual(writer.prefix.with_suffix(".raw.bin").read_bytes(), raw)
            self.assertEqual(json.loads(writer.prefix.with_suffix(".json").read_text())["requested_parameters"], report["requested_parameters"])

    def test_demo_emits_custom_not_legacy_metadata_and_never_qualifies_hardware(self):
        with tempfile.TemporaryDirectory() as folder, patch("host.worker.time.sleep"):
            events = queue.Queue()
            worker = DemoWorker(events)
            worker._capture(self.settings("dark", adc1=0, add_offset=False), folder)
            report = json.loads(next(Path(folder).glob("*.json")).read_text())
            log = next(Path(folder).glob("*.device.log")).read_text()
            self.assertIn("ACQ_CONFIG protocol=1 mode=0", log)
            self.assertEqual(log.count("ACQ_REG addr="), 22)
            self.assertNotIn("DARK_CONFIG", log)
            self.assertFalse(report["complete"])
            self.assertFalse(report["hardware_validated"])
            self.assertTrue(report["simulated"])
            self.assertIn("expected_applied_parameters", report)
            self.assertEqual(report["expected_applied_parameters"]["pa"], [0, 0, 0])
            self.assertIsNone(report["applied_parameters"])
            self.assertIsNone(report["verified_configuration"])
            self.assertIsNone(report["offset_counts"])

    def test_empty_or_early_aborted_export_never_claims_parameters_were_applied(self):
        settings = self.settings("dark", pa=(1, 2, 3), adc1=0)
        for lines in ([], fixture("dark")[:5]):
            with self.subTest(lines=lines), tempfile.TemporaryDirectory() as folder:
                writer = core.EvidenceWriter(folder, settings)
                for line in lines:
                    writer.raw((line + "\r\n").encode("ascii"))
                    writer.line(line)
                report = writer.finish(dict(complete=False, error="Stopped by user"))
                self.assertEqual(report["requested_parameters"]["pa"], [1, 2, 3])
                self.assertIsNone(report["applied_parameters"])
                self.assertEqual(report["expected_applied_parameters"]["pa"], [0, 0, 0])
                self.assertEqual(report["expected_offset_counts"], 8192)
                self.assertEqual(report["expected_nominal_led_currents_ma"], [0.0, 0.0, 0.0])
                self.assertEqual(report["expected_pd_ranges_nA"], [4096, 16384])
                self.assertEqual(report["expected_tint_us"], 117.3)
                for key in ("applied_parameters", "nominal_led_currents_ma", "pd_ranges_nA",
                            "tint_us", "offset_counts", "verified_configuration"):
                    self.assertIsNone(report[key], key)

    def test_simulated_export_cannot_claim_hardware_applied_even_with_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            writer = core.EvidenceWriter(folder, self.settings(), simulated=True)
            report = writer.finish(dict(complete=False, validation=self.validate(fixture())))
            self.assertIsNone(report["applied_parameters"])
            self.assertEqual(report["expected_applied_parameters"]["pa"], [8, 8, 8])
            for key in ("applied_parameters", "nominal_led_currents_ma", "pd_ranges_nA",
                        "tint_us", "offset_counts", "verified_configuration"):
                self.assertIsNone(report[key], key)

    def test_stop_or_close_during_powered_status_never_sends_a_capture_command(self):
        for settings in (self.settings(), core.Settings("wear", 1)):
            for event_name in ("stop_requested", "close_requested"):
                with self.subTest(command=settings.command, event=event_name), tempfile.TemporaryDirectory() as folder:
                    events = queue.Queue()
                    worker = SerialWorker(events)
                    worker.port = object()
                    sent, shutdowns = [], []
                    worker._send = sent.append
                    statuses = 0
                    def status():
                        nonlocal statuses
                        statuses += 1
                        if statuses == 1: return ["status=idle workflow=idle", OFF]
                        getattr(worker, event_name).set()
                        return ["status=idle workflow=idle", ON, "DIAGv1 run=7 failure=none terminal=none"]
                    worker._status = status
                    worker._query = lambda *args, **kwargs: [f"PART_ID[{i}]=0x25" for i in (1, 2, 3)] + ["PASS passive identity/reset/configuration"]
                    worker._pump = lambda: ["FAIL unexpected capture after cancellation"]
                    def safe_off():
                        shutdowns.append(True)
                        worker.off_verified = True
                        return True
                    worker._safe_off = safe_off
                    worker._capture(settings, folder)
                    self.assertEqual(sent, [])
                    self.assertEqual(shutdowns, [True])
                    records = list(events.queue)
                    self.assertNotIn(("state", "ACQUIRING"), records)
                    result = next(data for kind, data in records if kind == "result")
                    self.assertFalse(result["complete"])
                    self.assertTrue(result["off_verified"])

    def test_old_firmware_rejection_still_stops_and_never_sends_legacy_fallback(self):
        events = queue.Queue()
        worker = SerialWorker(events)
        worker.port = object()
        sent = []
        worker._send = sent.append
        worker._status = lambda: (["status=idle workflow=idle", OFF] if not sent else [])
        queries = []
        def query(command, *args, **kwargs):
            queries.append(command)
            return [f"PART_ID[{i}]=0x25" for i in (1, 2, 3)] + ["PASS passive identity/reset/configuration"]
        worker._query = query
        statuses = iter((["status=idle workflow=idle", OFF],
                         ["status=idle workflow=idle", ON, "DIAGv1 run=7 failure=none terminal=none"]))
        worker._status = lambda: next(statuses)
        worker._pump = lambda: ["FAIL unknown command"]
        stopped = []
        def safe_off():
            stopped.append(True)
            worker.off_verified = True
            return True
        worker._safe_off = safe_off
        with tempfile.TemporaryDirectory() as folder: worker._capture(self.settings(), folder)
        self.assertEqual(sent, ["acq 4 1 62 8 8 8 2 2 3 0"])
        self.assertEqual(stopped, [True])
        result = next(data for kind, data in list(events.queue) if kind == "result")
        self.assertFalse(result["complete"])


if __name__ == "__main__": unittest.main()
