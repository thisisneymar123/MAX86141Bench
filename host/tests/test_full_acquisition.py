"""Independent full-parameter wire cases; never opens a serial port."""

from dataclasses import FrozenInstanceError, replace
import json
from pathlib import Path
import queue
import tempfile
import unittest
from unittest.mock import patch

from host import core
from host.worker import DemoWorker, SerialWorker
from host.tests.test_acquisition import fixture as old_fixture


DEFAULT = "01010108080802020300000301010800"


def wire(mode="wear", frames=25):
    lines = old_fixture(mode, frames)
    first, stop = lines.index(next(s for s in lines if s.startswith("ACQ_CONFIG"))), lines.index(core.HEADER)
    data = DEFAULT if mode == "wear" else ("01010100000002020300000301010A00" if mode == "dark" else
            {"led1": "01010108000002020300000301010800", "led2": "01010100080002020300000301010800",
             "led3": "01010100000802020300000301010800"}[mode])
    led = 4 if mode == "wear" else 0 if mode == "dark" else int(mode[-1])
    regs = [s.replace("ACQ_REG", "FULL_REG") for s in lines[first:stop] if s.startswith("ACQ_REG")]
    lines[first:stop] = [f"FULL_CONFIG protocol=2 mode={led}", f"FULL_CONFIG data={data}",
                         "FULL_CONFIG rate_num=24995 rate_den=1000 offset=" + ("8192" if mode == "dark" else "0"),
                         "FULL_CONFIG verified=yes", *regs, "FULL_SYNC discarded=0"]
    return lines


class FullTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(hasattr(core, "FullAcquisitionParameters"), "Full parameter type missing")
        self.P = getattr(core, "FullAcquisitionParameters", None)

    def settings(self, mode="wear", **kwargs): return core.Settings(mode, 1, self.P(**kwargs))

    def validate(self, lines, settings=None):
        session = core.CaptureSession(settings or self.settings())
        for line in lines: session.consume(line)
        return session.validate(tail=b"", off_verified=True)

    def test_immutable_payload_and_all_scalar_bounds(self):
        p = self.P()
        self.assertEqual(p.to_hex(), DEFAULT)
        self.assertEqual(self.settings().command, "acq2 4 1 " + DEFAULT)
        self.assertLessEqual(len(self.settings().command) + 1, 63)
        with self.assertRaises(FrozenInstanceError): p.pa = (0, 0, 0)
        invalid = (dict(led_ranges_ma=[31, 62, 93]), dict(led_ranges_ma=(31, 62, 94)),
                   dict(pa=(0, 0, 256)), dict(pa=(0, False, 0)), dict(adc1=True), dict(adc2=4),
                   dict(tint=-1), dict(sample_rate_code=20), dict(average_code=8), dict(settle_code=4),
                   dict(pd1_bias=0), dict(pd2_bias=2), dict(alc_disabled=1), dict(add_offset=1),
                   dict(filter_fdm=1), dict(low_power=0), dict(burst_enabled=0), dict(burst_rate_code=4))
        for kw in invalid:
            with self.subTest(kw=kw), self.assertRaises(ValueError): self.P(**kw)
        p = self.P(led_ranges_ma=(31, 93, 124), pa=(0, 127, 255), pd1_bias=7, pd2_bias=6)
        self.assertEqual(p.nominal_led_currents_ma, (0, 93 * 127 / 255, 124))
        self.assertEqual(p.to_hex()[:12], "000203007FFF")

    def test_actual_rates_offsets_masks_and_register_pack(self):
        p = self.P(sample_rate_code=6, average_code=3, add_offset=True)
        self.assertEqual(p.output_rate_ratio, (24995, 8000))
        self.assertEqual(p.offset_counts, 4096)
        self.assertEqual(self.P(add_offset=True).offset_counts, 8192)
        self.assertEqual(self.P(burst_enabled=True, average_code=1).output_rate_ratio, (8, 1))
        self.assertEqual(self.settings().expected_metadata, tuple(wire()[5:9]))
        for mode in ("dark", "led1", "led2", "led3", "wear"):
            s = self.settings(mode)
            self.assertEqual(s.expected_metadata, tuple(wire(mode)[5:9]))
            self.assertEqual(s.expected_registers[0x11], 0x6B if mode == "dark" else 0x2B)
        p = self.P(led_ranges_ma=(31, 93, 124), pa=(255, 2, 3), adc1=0, adc2=3, tint=1,
                   pd1_bias=7, pd2_bias=6, alc_disabled=True, filter_fdm=True, low_power=False,
                   settle_code=2, sample_rate_code=4, average_code=2)
        regs = core.Settings("led2", 1, p).expected_registers
        self.assertEqual((regs[0x0D], regs[0x11], regs[0x12], regs[0x13], regs[0x15], regs[0x2A]),
                         (0, 0xB1, 0x22, 0xA0, 0x67, 0x38))
        self.assertEqual((regs[0x23], regs[0x24], regs[0x25]), (0, 2, 0))

    def test_timing_lp_burst_and_transport_reject_explicitly(self):
        invalid = (dict(sample_rate_code=19, low_power=False), dict(sample_rate_code=5),
                   dict(sample_rate_code=8), dict(sample_rate_code=10, burst_enabled=True),
                   dict(burst_enabled=True, average_code=2), dict(burst_enabled=True, burst_rate_code=1))
        for kw in invalid:
            with self.subTest(kw=kw), self.assertRaises(ValueError): self.settings(**kw)
        core.Settings("led1", 1, self.P(sample_rate_code=19, low_power=False, tint=0, average_code=2))
        core.Settings("wear", 1, self.P(sample_rate_code=17, low_power=False, tint=0, average_code=2))
        self.assertEqual(self.settings(sample_rate_code=10, average_code=7).sync_timeout_ms, 32100)

    def test_full_all_modes_validate_and_count_policy_is_rate_aware(self):
        for mode in ("wear", "dark", "led1", "led2", "led3"):
            result = self.validate(wire(mode), self.settings(mode))
            self.assertTrue(result["sample_count_acceptance_pass"])
            self.assertEqual(result["sample_count_bounds"], [23, 27])
            self.assertEqual(result["output_rate_ratio"], [24995, 1000])
            self.assertEqual(result["verified_configuration"]["registers"]["0x12"], "0x00")
        for frames in (23, 27): self.assertTrue(self.validate(wire(frames=frames))["sample_count_acceptance_pass"])
        for frames in (22, 28): self.assertFalse(self.validate(wire(frames=frames))["sample_count_acceptance_pass"])

    def test_full_evidence_is_exact_fresh_and_cannot_mix_protocols(self):
        for action in ("metadata", "register", "sync", "legacy", "dup", "late", "stale", "order"):
            lines = wire()
            if action == "metadata": lines[6] = lines[6].replace("080808", "000000")
            if action == "register": lines[9] = "FULL_REG addr=0x02 value=0x00"
            if action == "sync": lines[lines.index("FULL_SYNC discarded=0")] = "FULL_SYNC discarded=6"
            if action == "legacy": lines.insert(6, "ACQ_CONFIG protocol=1")
            if action == "dup": lines.insert(9, lines[9])
            if action == "late": lines.append(lines.pop(9))
            if action == "stale": lines.insert(0, lines.pop(5))
            if action == "order": lines[9], lines[10] = lines[10], lines[9]
            with self.subTest(action=action), self.assertRaises(ValueError): self.validate(lines)
        lines = wire("dark")
        lines[lines.index("FULL_SYNC discarded=0")] = "FULL_SYNC discarded=2"
        with self.assertRaises(ValueError): self.validate(lines, self.settings("dark"))

    def test_demo_rate_and_full_evidence_do_not_claim_hardware(self):
        with tempfile.TemporaryDirectory() as folder, patch("host.worker.time.sleep"):
            worker = DemoWorker(queue.Queue())
            worker._capture(self.settings("dark", sample_rate_code=10, average_code=2), folder)
            report = json.loads(next(Path(folder).glob("*.json")).read_text())
            log = next(Path(folder).glob("*.device.log")).read_text()
            self.assertEqual(report["sample_rows"], 4)
            self.assertIn("FULL_CONFIG rate_num=8000 rate_den=4000 offset=8192", log)
            self.assertEqual(log.count("FULL_REG addr="), 22)
            self.assertIn("FULL_SYNC discarded=0", log)
            self.assertFalse(report["complete"])
            self.assertIsNone(report["applied_parameters"])
            self.assertEqual(report["expected_output_rate_ratio"], [8000, 4000])
            self.assertIsNone(report["output_rate_ratio"])

    def test_low_rate_demo_can_be_stopped_without_a_long_sleep(self):
        events = queue.Queue()
        worker = DemoWorker(events)
        sleeps = []
        def sleeping(seconds):
            sleeps.append(seconds)
            worker.stop()
        with tempfile.TemporaryDirectory() as folder, patch("host.worker.time.sleep", side_effect=sleeping):
            worker._capture(core.Settings("dark", 60, self.P(sample_rate_code=10, average_code=7)), folder)
        self.assertTrue(sleeps)
        self.assertLessEqual(max(sleeps), 0.05)
        self.assertFalse(next(data for kind, data in list(events.queue) if kind == "result")["demo_complete"])

    def test_independent_non25_averaged_dualpulse_and_burst_wire_cases(self):
        # Independent payload, register, rate and offset values, not helper-generated expectations.
        cases = ((dict(sample_rate_code=10, average_code=2), "0101010000000202030A020301010A00",
                  0x52, 0xC0, 8192, 8000, 4000, 2),
                 (dict(sample_rate_code=6, average_code=3), "01010100000002020306030301010A00",
                  0x33, 0xC0, 4096, 24995, 8000, 4),
                 (dict(burst_enabled=True, average_code=1), "01010100000002020300010301011A00",
                  0x01, 0xC1, 8192, 8, 1, 8),
                 (dict(sample_rate_code=10, average_code=7), "0101010000000202030A070301010A00",
                  0x57, 0xC0, 8192, 8000, 128000, 1))
        for kwargs, payload, r12, r13, offset, num, den, frames in cases:
            lines = wire("dark", frames)
            lines = [line.replace("data=01010100000002020300000301010A00", "data=" + payload)
                     .replace("rate_num=24995 rate_den=1000 offset=8192", f"rate_num={num} rate_den={den} offset={offset}")
                     .replace("FULL_REG addr=0x12 value=0x00", f"FULL_REG addr=0x12 value=0x{r12:02X}")
                     .replace("FULL_REG addr=0x13 value=0xC0", f"FULL_REG addr=0x13 value=0x{r13:02X}") for line in lines]
            result = self.validate(lines, self.settings("dark", **kwargs))
            self.assertTrue(result["sample_count_acceptance_pass"], kwargs)
            self.assertEqual(result["frames"], frames)
            self.assertEqual(result["output_rate_ratio"], [num, den])
            self.assertEqual(self.settings("dark", **kwargs).applied_parameters.offset_counts, offset)

    def test_full_fresh_afe_duration_counts_off_and_tail_are_mandatory(self):
        alterations = (("run=3 final=1", "run=2 final=1"), ("polls=400", "polls=0"),
                       ("status1_or=0x41", "status1_or=0x43"), ("vdd_oor=0", "vdd_oor=1"),
                       ("elapsed_ms=1003", "elapsed_ms=999"), ("count1=75 count2=75", "count1=74 count2=75"),
                       ("tx_accepted=150", "tx_accepted=149"), ("off_verified=yes", "off_verified=no"))
        for old, new in alterations:
            with self.subTest(new=new), self.assertRaises(ValueError):
                self.validate([line.replace(old, new) for line in wire()])
        session = core.CaptureSession(self.settings())
        for line in wire(): session.consume(line)
        for tail, off in ((b"x", True), (b"", False)):
            with self.assertRaises(ValueError): session.validate(tail=tail, off_verified=off)

    def test_full_worker_decoder_evidence_export_and_stop_gate(self):
        settings = self.settings()
        lines = wire()
        final_status = lines[lines.index("status=PASS capture workflow=idle"):]
        class Port:
            is_open = True
            def __init__(self): self.buffer = b""; self.sent = []; self.statuses = 0
            @property
            def in_waiting(self): return len(self.buffer)
            def write(self, data):
                command = data.decode("ascii").strip(); self.sent.append(command)
                if command == "status":
                    self.statuses += 1
                    reply = (["status=idle workflow=idle", lines[lines.index("status=PASS capture workflow=idle") + 1]]
                             if self.statuses == 1 else lines[:5] if self.statuses == 2 else final_status)
                    reply = reply + ["SUMMARY LED3 unused"]
                elif command == "probe":
                    reply = [f"PART_ID[{i}]=0x25" for i in (1, 2, 3)] + ["PASS passive identity/reset/configuration"]
                elif command == settings.command: reply = lines[5:]
                elif command == "stop": reply = ["CANCEL stop command"]
                else: raise AssertionError(command)
                self.buffer += ("\r\n".join(reply) + "\r\n").encode("ascii")
                return len(data)
            def read(self, size):
                # Split real evidence across transport reads.
                size = min(size, 61)
                data, self.buffer = self.buffer[:size], self.buffer[size:]
                return data
        events = queue.Queue(); worker = SerialWorker(events); worker.port = Port()
        with tempfile.TemporaryDirectory() as folder:
            worker._capture(settings, folder)
            result = next(data for kind, data in list(events.queue) if kind == "result")
            self.assertTrue(result["complete"], result)
            self.assertEqual(result["applied_parameters"]["led_ranges_ma"], [62, 62, 62])
            self.assertEqual(result["output_rate_ratio"], [24995, 1000])
            self.assertTrue(result["csv_log_match"])
            self.assertTrue(result["off_verified"])
        self.assertEqual(worker.port.sent, ["status", "probe", "status", settings.command, "stop", "status"])

    def test_full_raw_frame_rows_keep_different_fifo_read_timestamps(self):
        lines = wire()
        first = lines.index(core.HEADER) + 1
        lines[first + 1] = "1," + lines[first + 1].split(",", 1)[1]
        for index in range(first + 2, first + 6):
            lines[index] = "2," + lines[index].split(",", 1)[1]
        result = self.validate(lines)
        self.assertTrue(result["sample_count_acceptance_pass"])
        session = core.CaptureSession(self.settings())
        for line in lines: session.consume(line)
        self.assertEqual([s.elapsed_ms for s in session.samples[:6]], [0, 1, 2, 2, 2, 2])

    def test_device_failures_during_csv_keep_original_failure_and_prior_rows(self):
        for failure in ("FAIL full acquisition frame count outside clock tolerance", "CANCEL power fault"):
            session = core.CaptureSession(self.settings())
            lines = wire()
            for line in lines[:lines.index(core.HEADER) + 7]: session.consume(line)
            self.assertEqual(len(session.samples), 6)
            with self.assertRaises(ValueError) as caught: session.consume(failure)
            self.assertEqual(str(caught.exception), "Device aborted capture: " + failure)
            self.assertEqual(getattr(caught.exception, "device_line", None), failure)
            self.assertEqual(len(session.samples), 6)
            self.assertEqual(session.lines[-1], failure)
            self.assertIsNone(session.done)

    def test_worker_failure_report_keeps_device_reason_and_complete_original_log(self):
        settings = self.settings()
        failure = "FAIL full acquisition frame count outside clock tolerance"
        lines = [failure if s.startswith("PASS capture count1=") else s for s in wire()]
        class Port:
            is_open = True
            def __init__(self): self.buffer = b""
            @property
            def in_waiting(self): return len(self.buffer)
            def write(self, data):
                self.buffer += ("\r\n".join(lines) + "\r\n").encode("ascii")
                return len(data)
            def read(self, size):
                data, self.buffer = self.buffer[:size], self.buffer[size:]
                return data
        events = queue.Queue(); worker = SerialWorker(events); worker.port = Port()
        statuses = iter((["status=idle workflow=idle", lines[lines.index("status=PASS capture workflow=idle") + 1]],
                         lines[:5]))
        worker._status = lambda: next(statuses)
        worker._query = lambda *a, **k: [f"PART_ID[{i}]=0x25" for i in (1, 2, 3)] + ["PASS passive identity/reset/configuration"]
        def safe_off():
            while worker.port.in_waiting: worker._pump()
            worker.off_verified = True
            return True
        worker._safe_off = safe_off
        with tempfile.TemporaryDirectory() as folder:
            worker._capture(settings, folder)
            result = next(data for kind, data in list(events.queue) if kind == "result")
            self.assertFalse(result["complete"])
            self.assertEqual(result["error"], "Device aborted capture: " + failure)
            self.assertEqual(result["device_failure"], {"kind": "FAIL", "line": failure})
            self.assertEqual(result["sample_rows"], 150)
            self.assertTrue(result["raw_log_match"])
            self.assertIsNone(result["applied_parameters"])
            self.assertEqual(next(Path(folder).glob("*.device.log")).read_text().splitlines(), lines)

    def test_full_endpoint_finishes_only_predeadline_frame_with_bounded_tail(self):
        self.assertEqual(getattr(self.settings(), "endpoint_completion_grace_ms", None), 60)
        self.assertEqual(self.settings(sample_rate_code=10, average_code=7).endpoint_completion_grace_ms, 145)
        for mode in ("wear", "dark", "led1", "led2", "led3"):
            cycle = 6 if mode == "wear" else 2
            lines = wire(mode)
            stop = next(i for i, s in enumerate(lines) if s.startswith("PASS capture count1="))
            first = stop - cycle
            lines[first] = "999," + lines[first].split(",", 1)[1]
            for i in range(first + 1, stop): lines[i] = "1060," + lines[i].split(",", 1)[1]
            lines = [s.replace("elapsed_ms=1003", "elapsed_ms=1063") for s in lines]
            result = self.validate(lines, self.settings(mode))
            self.assertEqual(result["endpoint_completion_grace_ms"], 60)
            self.assertEqual(result["terminal_diagnostic_allowance_ms"], 100)
            self.assertEqual(result["endpoint_policy"], "no_new_frame_at_deadline_finish_existing_frame_with_bounded_tail")
            for action in ("new_frame", "late_tail", "late_diagnostic"):
                bad = list(lines)
                if action == "new_frame": bad[first] = "1000," + bad[first].split(",", 1)[1]
                if action == "late_tail": bad[stop - 1] = "1061," + bad[stop - 1].split(",", 1)[1]
                if action == "late_diagnostic": bad = [s.replace("elapsed_ms=1063", "elapsed_ms=1161") for s in bad]
                with self.subTest(mode=mode, action=action), self.assertRaises(ValueError):
                    self.validate(bad, self.settings(mode))


if __name__ == "__main__": unittest.main()
