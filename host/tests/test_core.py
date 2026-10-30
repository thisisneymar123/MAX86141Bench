import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest

from host.core import (CaptureSession, EvidenceWriter, LineDecoder, Settings,
                       WEAR_METADATA, select_target, require_status, require_probe)


OFF = "power tca=0x20 ready=yes 3V3D=OFF 5V=OFF off_verified=yes fault_latched=no"
ON = "power tca=0x20 ready=yes 3V3D=ON 5V=ON off_verified=no fault_latched=no"
HEADER = "elapsed_ms,led,wavelength_nm,tag,ppg,value"


def fixture(frames=25, seconds=1):
    lines = ["status=PASS passive identity/reset/configuration workflow=idle", ON,
             "DIAGv1 run=7 failure=none terminal=none"]
    lines += list(WEAR_METADATA) + ["WEAR_SYNC discarded=0", HEADER]
    for index in range(frames):
        for led, channel, tag in ((1, 1, 1), (1, 2, 7), (2, 1, 2),
                                  (2, 2, 8), (3, 1, 3), (3, 2, 9)):
            lines.append(f"{index * 39}, {led}, {dict(enumerate((0,660,770,850)))[led]},"
                         f"0x{tag:02X},{channel},{1000+index}".replace(" ", ""))
    lines += [f"PASS capture count1={frames*3} count2={frames*3} issues=0x0000",
              "status=power removed workflow=idle", OFF, "DIAGv1 run=7 failure=none terminal=stream_complete",
              f"DIAG capture led=4 duration_ms={seconds*1000} elapsed_ms={seconds*1000+3} "
              f"count1={frames*3} count2={frames*3} tx_accepted={frames*6}"]
    return lines


def parse(lines, seconds=1):
    session = CaptureSession(Settings("wear", seconds))
    for line in lines:
        session.consume(line)
    return session


class CoreTests(unittest.TestCase):
    def test_settings_are_bounded_and_do_not_allow_arbitrary_commands(self):
        self.assertEqual(Settings("wear", 60).command, "wear 60")
        self.assertEqual(Settings("dark", 2).command, "dark 2")
        self.assertEqual(Settings("led2", 2).command, "stream 2 2")
        for mode, seconds in (("test", 1), ("wear", 0), ("wear", 61), ("wear", True)):
            with self.assertRaises(ValueError): Settings(mode, seconds)

    def test_decoder_preserves_fragmented_lines_and_repeated_elapsed(self):
        decoder = LineDecoder()
        self.assertEqual(decoder.feed(b"one\r"), [])
        self.assertEqual(decoder.feed(b"\ntwo\npar"), ["one", "two"])
        self.assertEqual(decoder.tail, b"par")
        with self.assertRaises(ValueError): decoder.feed(b"\xff\n")

    def test_decoder_rejects_unbounded_line(self):
        with self.assertRaises(ValueError): LineDecoder().feed(b"x" * 4097)

    def test_only_exact_c8_identity_can_be_opened(self):
        def port(sn, vid=0x303A, pid=0x1001):
            return SimpleNamespace(serial_number=sn, vid=vid, pid=pid, device="COM5")
        self.assertEqual(select_target([port("80:45:6B:2C:1B:C8")]).device, "COM5")
        self.assertEqual(select_target([port("80456b2c1bc8")]).device, "COM5")
        for ports in ([], [port("80:45:6B:2C:1B:80")],
                      [port("80456b2c1bc8"), port("80456b2c1bc8")],
                      [port("80456b2c1bc8", vid=0)]):
            with self.assertRaises(ValueError): select_target(ports)

    def test_off_gate_requires_fresh_idle_off_without_fault(self):
        require_status(["status=power removed workflow=idle", OFF], False)
        for lines in ([OFF], ["status=busy workflow=stream", OFF],
                      ["status=idle workflow=idle", ON],
                      ["status=idle workflow=idle", OFF.replace("fault_latched=no", "fault_latched=yes")]):
            with self.assertRaises(ValueError): require_status(lines, False)

    def test_probe_gate_requires_three_ids_and_literal_success(self):
        lines = [f"PART_ID[{i}]=0x25" for i in range(1, 4)] + ["PASS passive identity/reset/configuration"]
        require_probe(lines)
        for bad in (lines[:-1], lines + ["FAIL safety"], [s.replace("25", "00") for s in lines]):
            with self.assertRaises(ValueError): require_probe(bad)

    def test_complete_session_closes_all_six_channels_and_keeps_read_time(self):
        session = parse(fixture())
        report = session.validate(tail=b"", off_verified=True)
        self.assertEqual(report["frames"], 25)
        self.assertEqual(len(session.samples), 150)
        self.assertTrue(report["sample_count_acceptance_pass"])
        self.assertEqual(session.samples[5].frame_index, 0)
        self.assertEqual(session.samples[6].frame_index, 1)
        self.assertEqual(session.samples[0].elapsed_ms, session.samples[5].elapsed_ms)

    def test_one_frame_boundary_allowed_but_two_not_accepted(self):
        for count in (24, 25, 26):
            report = parse(fixture(count)).validate(tail=b"", off_verified=True)
            self.assertTrue(report["sample_count_acceptance_pass"])
        report = parse(fixture(23)).validate(tail=b"", off_verified=True)
        self.assertFalse(report["sample_count_acceptance_pass"])

    def test_wrong_order_tag_led_range_and_malformed_row_fail(self):
        for row in ("0,1,660,0x07,1,9", "0,2,770,0x01,1,9", "0,1,660,0x01,1,524288", "nonsense"):
            lines = fixture(); lines[lines.index(HEADER) + 1] = row
            with self.assertRaises(ValueError): parse(lines)

    def test_partial_cycle_and_decreasing_time_fail(self):
        lines = fixture(); lines.pop(lines.index(HEADER) + 2)
        with self.assertRaises(ValueError): parse(lines)
        lines = fixture(); lines[lines.index(HEADER) + 8] = "0,1,660,0x07,2,1001"
        with self.assertRaises(ValueError): parse(lines)

    def test_metadata_cannot_be_missing_changed_or_from_previous_run(self):
        for mode in ("missing", "changed", "stale"):
            lines = fixture()
            if mode == "missing": lines.remove(WEAR_METADATA[0])
            if mode == "changed": lines[lines.index(WEAR_METADATA[0])] += " wrong=yes"
            if mode == "stale":
                lines.remove(WEAR_METADATA[0]); lines.insert(0, WEAR_METADATA[0])
            with self.assertRaises(ValueError): parse(lines).validate(tail=b"", off_verified=True)

    def test_sync_marker_is_required_and_bounded_before_header(self):
        for replacement in (None, "WEAR_SYNC discarded=6", "WEAR_SYNC discarded=-1"):
            lines = fixture()
            if replacement is None: lines.remove("WEAR_SYNC discarded=0")
            else: lines[lines.index("WEAR_SYNC discarded=0")] = replacement
            with self.assertRaises(ValueError): parse(lines).validate(tail=b"", off_verified=True)

    def test_done_counts_diag_run_and_terminal_cannot_be_faked(self):
        for old, new in (("count1=75 count2=75 issues", "count1=74 count2=75 issues"),
                         ("tx_accepted=150", "tx_accepted=149"),
                         ("run=7 failure=none terminal=stream_complete", "run=8 failure=none terminal=stream_complete"),
                         ("failure=none terminal=stream_complete", "failure=usb_disconnect_confirmed terminal=silent_cleanup")):
            lines = [line.replace(old, new) for line in fixture()]
            with self.assertRaises(ValueError): parse(lines).validate(tail=b"", off_verified=True)

    def test_no_complete_session_without_done_off_or_zero_tail(self):
        lines = fixture(); lines = [s for s in lines if not s.startswith("PASS capture")]
        with self.assertRaises(ValueError): parse(lines).validate(tail=b"", off_verified=True)
        for tail, off in ((b"\r", True), (b"", False)):
            with self.assertRaises(ValueError): parse(fixture()).validate(tail=tail, off_verified=off)

    def test_post_completion_csv_or_duplicate_completion_is_rejected(self):
        for extra in ("999,1,660,0x01,1,1000", "PASS capture count1=75 count2=75 issues=0x0000"):
            with self.assertRaises(ValueError): parse(fixture() + [extra])

    def test_cleanup_appended_lines_are_validated_too(self):
        for extra in ("999,1,660,0x01,1,1000", HEADER, "PASS capture count1=75 count2=75 issues=0x0000"):
            session = parse(fixture()); session.lines.append(extra)
            with self.assertRaises(ValueError): session.validate(tail=b"", off_verified=True)

    def test_evidence_keeps_raw_bytes_and_exclusive_output(self):
        with tempfile.TemporaryDirectory() as folder:
            writer = EvidenceWriter(Path(folder), Settings("wear", 1), simulated=True)
            prefix = writer.prefix
            writer.raw(b"line\r\n"); writer.line("line"); writer.finish({"complete": False})
            self.assertEqual(prefix.with_suffix(".raw.bin").read_bytes(), b"line\r\n")
            self.assertEqual(prefix.with_suffix(".device.log").read_text(), "line\n")
            self.assertIn('"simulated": true', prefix.with_suffix(".json").read_text())

    def test_persisted_raw_mismatch_cannot_leave_complete_in_memory(self):
        with tempfile.TemporaryDirectory() as folder:
            writer = EvidenceWriter(Path(folder), Settings("wear", 1))
            writer.raw(b"one\n"); writer.line("two")
            report = writer.finish({"complete": True})
            self.assertFalse(report["complete"])
            self.assertFalse(report["raw_log_match"])

    def test_dark_export_has_no_led_excitation_and_keeps_offset_metadata(self):
        with tempfile.TemporaryDirectory() as folder:
            writer = EvidenceWriter(Path(folder), Settings("dark", 1))
            report = writer.finish({"complete": False})
            self.assertEqual(report["led_current"], "PA0 / pilot0; LED-off")
            self.assertEqual(report["offset_counts"], 8192)


if __name__ == "__main__": unittest.main()
