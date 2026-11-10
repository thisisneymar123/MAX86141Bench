"""Independent six-exposure HDR contract cases; no hardware is opened."""

import csv
from dataclasses import FrozenInstanceError
import importlib
import importlib.util
import json
from pathlib import Path
import queue
import tempfile
import unittest
from unittest.mock import patch

from host.tests.test_acquisition import OFF, ON
from host.worker import DemoWorker, SerialWorker


HEADER = "elapsed_ms,slot,phase,led,wavelength_nm,tag,ppg,value"
PAYLOAD = "01010404040808080302"
REGISTERS = {0x02: 0x2A, 0x03: 0, 0x09: 0x10, 0x0A: 0, 0x0D: 4, 0x10: 0,
             0x11: 0x2F, 0x12: 0, 0x13: 0xC0, 0x15: 0x11, 0x20: 0x21, 0x21: 0xA3,
             0x22: 0xCB, 0x23: 4, 0x24: 4, 0x25: 4, 0x26: 8, 0x27: 8,
             0x28: 8, 0x29: 0, 0x2A: 0x15, 0x2B: 0x15}
CYCLE = ((1, "low", 1, 660, 1, 1), (1, "low", 1, 660, 7, 2),
         (2, "low", 2, 770, 2, 1), (2, "low", 2, 770, 8, 2),
         (3, "low", 3, 850, 3, 1), (3, "low", 3, 850, 9, 2),
         (4, "high", 1, 660, 4, 1), (4, "high", 1, 660, 10, 2),
         (5, "high", 2, 770, 5, 1), (5, "high", 2, 770, 11, 2),
         (6, "high", 3, 850, 6, 1), (6, "high", 3, 850, 12, 2))


def wire(frames=25):
    lines = ["status=PASS passive identity/reset/configuration workflow=idle", ON,
             "CAPABILITIES hdr=1",
             "AFE_STATUS run=2 final=0 polls=0 status1_or=0x00 status2_or=0x00 alarm_mask=0x00",
             "AFE_STATUS run=2 alc_ovf=0 led_comp=0 vdd_oor=0",
             "DIAGv1 run=7 failure=none terminal=none",
             "HDR_CONFIG protocol=1 sps=25 slots=6", "HDR_CONFIG data=" + PAYLOAD,
             "HDR_CONFIG verified=yes"]
    lines += [f"HDR_REG addr=0x{addr:02X} value=0x{value:02X}" for addr, value in REGISTERS.items()]
    lines += ["HDR_SYNC discarded=0", HEADER]
    for frame in range(frames):
        for index, (slot, phase, led, nm, tag, pd) in enumerate(CYCLE):
            value = 524287 if frame == 0 and index == 1 else frame * 12 + index
            lines.append(f"{int(frame * 1000 / frames)},{slot},{phase},{led},{nm},0x{tag:02X},{pd},{value}")
    count = frames * 6
    lines += [f"PASS capture count1={count} count2={count} issues=0x0000",
              "status=PASS capture workflow=idle", OFF,
              "AFE_STATUS run=3 final=1 polls=400 status1_or=0x41 status2_or=0x01 alarm_mask=0x00",
              "AFE_STATUS run=3 alc_ovf=0 led_comp=0 vdd_oor=0",
              "DIAGv1 run=7 failure=none terminal=stream_complete",
              "DIAG safety digital=1 led=1 fault=0 overflow=0 invalid=0 acquisition_error=0",
              "DIAG source kind=stream_complete site=pollStream cmd=hdr at_ms=10000",
              f"DIAG capture led=5 duration_ms=1000 elapsed_ms=1003 count1={count} count2={count} tx_accepted={frames * 12}"]
    return lines


class HdrTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec("host.hdr"), "Independent HDR model/session/writer missing")
        self.hdr = importlib.import_module("host.hdr")
        self.settings = self.hdr.HdrSettings(1)

    def session(self, lines=None):
        result = self.hdr.HdrSession(self.settings)
        for line in wire() if lines is None else lines: result.consume(line)
        return result

    def test_immutable_payload_ranges_and_low_not_above_high(self):
        p = self.hdr.HdrParameters()
        self.assertEqual(p.to_hex(), PAYLOAD)
        self.assertEqual(self.hdr.HdrParameters.from_hex(PAYLOAD), p)
        for payload in (PAYLOAD[:-1], PAYLOAD + "00", "Z" * 20, PAYLOAD[:2] + "04" + PAYLOAD[4:]):
            with self.assertRaises(ValueError): self.hdr.HdrParameters.from_hex(payload)
        self.assertEqual(self.settings.command, "hdr 1 " + PAYLOAD)
        self.assertEqual(self.settings.expected_registers, REGISTERS)
        self.assertEqual(self.settings.expected_metadata, tuple(wire()[6:9]))
        with self.assertRaises(FrozenInstanceError): p.low_pa = (0, 0, 0)
        for values in (dict(low_range_ma=32), dict(high_range_ma=True), dict(low_pa=[1, 2, 3]),
                       dict(low_pa=(256, 0, 0)), dict(high_pa=(0, False, 0)), dict(adc1=4),
                       dict(adc2=True), dict(low_pa=(9, 4, 4)),
                       dict(low_range_ma=124, low_pa=(5, 5, 5), high_range_ma=31)):
            with self.subTest(values=values), self.assertRaises(ValueError): self.hdr.HdrParameters(**values)
        self.hdr.HdrParameters(low_range_ma=124, low_pa=(2, 2, 2), high_range_ma=31)
        for seconds in (0, 61, True):
            with self.assertRaises(ValueError): self.hdr.HdrSettings(seconds)

    def test_twelve_words_close_and_only_low_pd1_high_pd2_are_displayed(self):
        session = self.session()
        result = session.validate(tail=b"", off_verified=True)
        self.assertEqual((result["frames"], result["csv_rows"], result["actual_count1"]), (25, 300, 150))
        self.assertEqual(result["sample_count_bounds"], [23, 27])
        first = session.samples[:12]
        self.assertEqual([(s.slot, s.phase, s.led, s.wavelength_nm, s.tag, s.ppg) for s in first], list(CYCLE))
        displayed = [s for s in first if self.hdr.is_display_sample(s)]
        self.assertEqual([(s.slot, s.ppg) for s in displayed], [(1, 1), (2, 1), (3, 1), (4, 2), (5, 2), (6, 2)])
        self.assertTrue(first[1].saturated)
        self.assertEqual(first[0].pd_range_na, 32768)
        self.assertEqual(first[1].pd_range_na, 16384)
        self.assertEqual((first[0].led_range_ma, first[0].pa, first[6].pa), (62, 4, 8))

    def test_rejects_wrong_phase_slot_tag_incomplete_frames_and_optional_temperature(self):
        for action in ("phase", "slot", "tag", "missing", "temperature", "after", "count", "old_header"):
            lines = wire(); first = lines.index(HEADER) + 1
            if action == "phase": lines[first] = lines[first].replace(",low,", ",high,")
            if action == "slot": lines[first] = lines[first].replace(",1,low,", ",4,low,")
            if action == "tag": lines[first] = lines[first].replace("0x01", "0x04")
            if action == "missing": lines.pop(first + 11)
            if action == "temperature": lines.insert(first, "DIE_TEMP elapsed_ms=0 c16=500")
            if action == "after": lines.append(lines[first])
            if action == "count": lines = [line.replace("count1=150", "count1=75") for line in lines]
            if action == "old_header": lines[first - 1] = "elapsed_ms,led,wavelength_nm,tag,ppg,value"
            with self.subTest(action=action), self.assertRaises(ValueError):
                self.session(lines).validate(tail=b"", off_verified=True)

    def test_requires_fresh_exact_config_registers_sync_source_afe_and_off(self):
        for old, new in ((PAYLOAD, "01010404040808080202"), ("addr=0x2B value=0x15", "addr=0x2B value=0x00"),
                         ("HDR_SYNC discarded=0", "HDR_SYNC discarded=12"), ("cmd=hdr", "cmd=acq2"),
                         ("run=3 final=1", "run=2 final=1"), ("polls=400", "polls=0"),
                         ("vdd_oor=0", "vdd_oor=1"), ("off_verified=yes", "off_verified=no"),
                         ("tx_accepted=300", "tx_accepted=150"), ("elapsed_ms=1003", "elapsed_ms=1161")):
            with self.subTest(new=new), self.assertRaises(ValueError):
                self.session([line.replace(old, new) for line in wire()]).validate(tail=b"", off_verified=True)
        lines = wire(); lines.insert(7, "FULL_CONFIG verified=yes")
        with self.assertRaises(ValueError): self.session(lines).validate(tail=b"", off_verified=True)
        for tail, off in ((b"x", True), (b"", False)):
            with self.assertRaises(ValueError): self.session().validate(tail=tail, off_verified=off)

    def test_deadline_and_bounded_tail_keep_actual_fifo_read_times(self):
        lines = wire(); stop = next(i for i, s in enumerate(lines) if s.startswith("PASS capture"))
        for i in range(stop - 12, stop): lines[i] = f"{999 if i == stop - 12 else 1060}," + lines[i].split(",", 1)[1]
        lines = [line.replace("elapsed_ms=1003", "elapsed_ms=1063") for line in lines]
        self.assertEqual(self.session(lines).validate(tail=b"", off_verified=True)["frames"], 25)
        for index, elapsed in ((stop - 12, 1000), (stop - 1, 1061)):
            bad = list(lines); bad[index] = str(elapsed) + "," + bad[index].split(",", 1)[1]
            with self.assertRaises(ValueError): self.session(bad)

    def test_every_final_safety_snapshot_is_mandatory_boolean_and_zero_loss(self):
        expected = "DIAG safety digital=1 led=1 fault=0 overflow=0 invalid=0 acquisition_error=0"
        for bad in (None, expected + " fault=0", expected.replace("digital=1", "digital=2"),
                    expected.replace("led=1", "led=x"), expected.replace("fault=0", "fault=1"),
                    expected.replace("overflow=0", "overflow=1"), expected.replace("invalid=0", "invalid=1"),
                    expected.replace("acquisition_error=0", "acquisition_error=1")):
            lines = wire()
            if bad is None: lines.remove(expected)
            else: lines[lines.index(expected)] = bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.session(lines).validate(tail=b"", off_verified=True)
        lines = [s.replace("digital=1 led=1", "digital=0 led=0") for s in wire()]
        self.assertEqual(self.session(lines).validate(tail=b"", off_verified=True)["frames"], 25)

    def test_writer_keeps_all_raw_words_and_phase_current_range_provenance(self):
        session = self.session()
        with tempfile.TemporaryDirectory() as folder:
            writer = self.hdr.HdrEvidenceWriter(folder, self.settings)
            for line in wire(): writer.raw((line + "\r\n").encode("ascii")); writer.line(line)
            for sample in session.samples: writer.sample(sample)
            report = writer.finish({"complete": True, "validation": session.validate(tail=b"", off_verified=True)})
            self.assertTrue(report["complete"] and report["raw_log_match"] and report["csv_log_match"])
            with writer.prefix.with_suffix(".csv").open(newline="") as stream: rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 300)
            self.assertEqual([r["phase"] for r in rows[:12]], ["low"] * 6 + ["high"] * 6)
            self.assertEqual((rows[0]["led_range_ma"], rows[0]["pa"], rows[6]["pa"]), ("62", "4", "8"))
            self.assertEqual(rows[0]["configuration_basis"], "requested_snapshot")
            self.assertEqual((rows[0]["pd_range_na"], rows[1]["pd_range_na"], rows[1]["saturated"]), ("32768", "16384", "1"))
            self.assertEqual(int(rows[1]["raw_word"], 16), (7 << 19) | 524287)
            self.assertFalse(report["physical_led_current_measured"])
            self.assertEqual(report["temperature_enabled"], False)
            self.assertIn("verified_configuration", report["csv_configuration_semantics"])

    def test_worker_demands_fresh_exact_hdr_capability_never_requests_temperature(self):
        for capability, complete in (("CAPABILITIES hdr=1", True), ("CAPABILITIES hdr=10", False), (None, False)):
            lines = wire(); end = lines.index("status=PASS capture workflow=idle")
            settings = self.settings
            class Port:
                is_open = True
                def __init__(self): self.buffer = b""; self.sent = []; self.statuses = 0
                @property
                def in_waiting(self): return len(self.buffer)
                def write(self, data):
                    command = data.decode("ascii").strip(); self.sent.append(command)
                    if command == "status":
                        self.statuses += 1
                        reply = (["status=idle workflow=idle", OFF, "CAPABILITIES hdr=1"] if self.statuses == 1 else
                                 [*lines[:2], *([capability] if capability else []), *lines[3:6], "CAPABILITIES die_temp=1"]
                                 if self.statuses == 2 else lines[end:]) + ["SUMMARY LED3 unused"]
                    elif command == "probe": reply = [f"PART_ID[{i}]=0x25" for i in (1, 2, 3)] + ["PASS passive identity/reset/configuration"]
                    elif command == settings.command: reply = lines[6:end]
                    elif command == "stop": reply = ["CANCEL stop command"]
                    else: raise AssertionError(command)
                    self.buffer += ("\r\n".join(reply) + "\r\n").encode("ascii"); return len(data)
                def read(self, size):
                    size = min(size, 47); data, self.buffer = self.buffer[:size], self.buffer[size:]; return data
            events = queue.Queue(); worker = SerialWorker(events); worker.port = Port()
            with self.subTest(capability=capability), tempfile.TemporaryDirectory() as folder:
                worker._capture(settings, folder)
                result = next(data for kind, data in events.queue if kind == "result")
                self.assertEqual(result["complete"], complete, result)
                self.assertTrue(result["off_verified"])
                self.assertEqual(settings.command in worker.port.sent, complete)
                self.assertFalse(any(" temp" in command for command in worker.port.sent))
                self.assertFalse(any(kind.startswith("temperature") for kind, _ in events.queue))

    def test_demo_saves_twelve_words_without_hardware_or_temperature_claims(self):
        events = queue.Queue()
        with tempfile.TemporaryDirectory() as folder, patch("host.worker.time.sleep"):
            DemoWorker(events)._capture(self.settings, folder)
            report = json.loads(next(Path(folder).glob("*.json")).read_text())
            self.assertEqual(report["sample_rows"], 300)
            self.assertFalse(report["complete"] or report["off_verified"])
            self.assertIsNone(report["applied_parameters"])
            self.assertNotIn("DIE_TEMP", next(Path(folder).glob("*.device.log")).read_text())
            self.assertIn("DIAG safety digital=1 led=1 fault=0 overflow=0 invalid=0 acquisition_error=0",
                          next(Path(folder).glob("*.device.log")).read_text())
        self.assertEqual(sum(kind == "sample" for kind, _ in events.queue), 300)


if __name__ == "__main__": unittest.main()
