"""Strict bench protocol fixtures. Never imports serial or touches hardware."""

import importlib.util
from pathlib import Path
import unittest


MODULE = Path(__file__).resolve().parents[1] / "tools/bench_capture_validation.py"
bench = None
if MODULE.is_file():
    spec = importlib.util.spec_from_file_location("bench_capture_validation", MODULE)
    bench = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bench)

HEADER = "elapsed_ms,led,wavelength_nm,tag,ppg,value"
OFF = "power tca=0x20 ready=yes 3V3D=OFF 5V=OFF off_verified=yes fault_latched=no"
REGISTERS = {0x02: 0x2A, 0x03: 0, 0x09: 0x10, 0x0A: 0, 0x0D: 4, 0x10: 0,
             0x11: 0x2B, 0x12: 0, 0x13: 0xC0, 0x15: 0x11, 0x20: 0x21, 0x21: 3,
             0x22: 0, 0x23: 8, 0x24: 8, 0x25: 8, 0x26: 0, 0x27: 0,
             0x28: 0, 0x29: 0, 0x2A: 0x15, 0x2B: 0}
CYCLE = ((1, 660, 1, 1), (1, 660, 7, 2), (2, 770, 2, 1),
         (2, 770, 8, 2), (3, 850, 3, 1), (3, 850, 9, 2))


def fixture(profile="base", seconds=2, frames=None, value=12000):
    frames = seconds * 25 if frames is None else frames
    offset = 0 if profile == "base" else 8192
    pd2 = 4096 if profile == "pd2low" else 16384
    registers = dict(REGISTERS)
    registers[0x11] = {"base": 0x2B, "offset": 0x6B, "pd2low": 0x4B}[profile]
    lines = [OFF, "DIAGv1 run=0 failure=none terminal=none",
             "DIAGv1 run=5 failure=none terminal=none",
             f"BENCH_CONFIG protocol=1 run=2 profile={profile} leds=1,2,3 pa=8 range_mA=62",
             f"BENCH_CONFIG pd1_range_nA=16384 pd2_range_nA={pd2} offset_counts={offset} alc=on",
             "BENCH_CONFIG sps=25 ppg=2 slots=3 tint_us=117.3 tags=01,07,02,08,03,09"]
    lines += [f"BENCH_REG addr=0x{addr:02X} value=0x{val:02X}" for addr, val in registers.items()]
    lines += ["WEAR_SYNC discarded=0", HEADER]
    for frame in range(frames):
        elapsed = int((frame + 1) * seconds * 1000 / frames)
        lines += [f"{elapsed},{led},{nm},0x{tag:02X},{pd},{value + frame}"
                  for led, nm, tag, pd in CYCLE]
    lines += [f"PASS capture count1={frames * 3} count2={frames * 3} issues=0x0000",
              "status=PASS capture workflow=idle", OFF,
              "AFE_STATUS run=2 final=1 polls=400 status1_or=0x00 status2_or=0x00 alarm_mask=0x00",
              "AFE_STATUS run=2 alc_ovf=0 led_comp=0 vdd_oor=0",
              "DIAGv1 run=5 failure=none terminal=stream_complete",
              "DIAG source kind=stream_complete site=pollStream cmd=bench at_ms=10000",
              f"DIAG capture led=4 duration_ms={seconds * 1000} elapsed_ms={seconds * 1000 + 3} "
              f"count1={frames * 3} count2={frames * 3} tx_accepted={frames * 6}"]
    return lines


class BenchCaptureValidation(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(bench, "Strict bench validator is not implemented")

    def validate(self, lines, profile="base", seconds=2, **kwargs):
        return bench.validate_bench_capture(lines, profile, seconds,
                                            tail=kwargs.pop("tail", b""),
                                            off_verified=kwargs.pop("off_verified", True), **kwargs)

    def test_profiles_validate_original_six_word_rows(self):
        for profile in ("base", "offset", "pd2low"):
            with self.subTest(profile=profile):
                report = self.validate(fixture(profile), profile)
                self.assertEqual((report["frames"], report["csv_rows"]), (50, 300))
                self.assertEqual((report["run_id"], report["afe_run_id"]), (5, 2))
                self.assertTrue(report["sample_count_acceptance_pass"])
                self.assertTrue(report["progression_allowed"])

    def test_only_two_and_sixty_seconds_are_allowed(self):
        for seconds in (True, 1, 10, 61, "2"):
            with self.subTest(seconds=seconds), self.assertRaises(ValueError):
                self.validate(fixture(), seconds=seconds)
        with self.assertRaises(ValueError): self.validate(fixture(), profile="wear")

    def test_plus_minus_one_whole_frame_is_accepted_not_two(self):
        for frames in (49, 50, 51):
            self.assertEqual(self.validate(fixture(frames=frames))["frames"], frames)
        for frames in (48, 52):
            with self.assertRaises(ValueError): self.validate(fixture(frames=frames))

    def test_sixty_second_count_policy_is_frames_not_all_pd_words(self):
        report = self.validate(fixture(seconds=60), seconds=60)
        self.assertEqual(report["frames"], 1500)
        self.assertEqual(report["actual_count1"], 4500)

    def test_metadata_cannot_be_missing_duplicate_stale_or_legacy(self):
        for mutation in ("missing", "duplicate", "stale", "legacy", "wrongprofile", "wrongrange"):
            lines = fixture()
            index = next(i for i, line in enumerate(lines) if line.startswith("BENCH_CONFIG "))
            if mutation == "missing": lines.pop(index)
            if mutation == "duplicate": lines.insert(index, lines[index])
            if mutation == "stale": lines.insert(1, lines.pop(index))
            if mutation == "legacy": lines[index] = "WEAR_CONFIG protocol=1 sps=25 ppg=2 slots=3 offset_counts=0"
            if mutation == "wrongprofile": lines[index] = lines[index].replace("profile=base", "profile=offset")
            if mutation == "wrongrange": lines[index] = lines[index].replace("range_mA=62", "range_mA=31")
            with self.subTest(mutation=mutation), self.assertRaises(ValueError): self.validate(lines)

    def test_actual_readbacks_must_be_complete_unique_fresh_and_exact(self):
        for mutation in ("missing", "duplicate", "wrong", "stale", "malformed", "extra"):
            lines = fixture()
            index = next(i for i, line in enumerate(lines) if line.startswith("BENCH_REG "))
            if mutation == "missing": lines.pop(index)
            if mutation == "duplicate": lines.insert(index, lines[index])
            if mutation == "wrong": lines[index] = "BENCH_REG addr=0x02 value=0x01"
            if mutation == "stale": lines.insert(1, lines.pop(index))
            if mutation == "malformed": lines[index] += " value=0x00"
            if mutation == "extra": lines.insert(index, "BENCH_REG addr=0xFF value=0x00")
            with self.subTest(mutation=mutation), self.assertRaises(ValueError): self.validate(lines)

    def test_sync_is_bounded_and_fresh(self):
        for sync in (None, "WEAR_SYNC discarded=6", "WEAR_SYNC discarded=-1"):
            lines = fixture()
            index = lines.index("WEAR_SYNC discarded=0")
            if sync is None: lines.pop(index)
            else: lines[index] = sync
            with self.subTest(sync=sync), self.assertRaises(ValueError): self.validate(lines)

    def test_disabled_analog_interrupts_do_not_prove_compliance_monitoring(self):
        lines = [line.replace("BENCH_REG addr=0x02 value=0x2A", "BENCH_REG addr=0x02 value=0x00")
                 for line in fixture()]
        with self.assertRaises(ValueError): self.validate(lines)

    def test_csv_rows_cannot_be_filtered_reordered_or_truncated(self):
        for mutation in ("bad", "swap", "missing", "outside", "duplicateheader", "time", "range"):
            lines = fixture()
            start = lines.index(HEADER) + 1
            if mutation == "bad": lines.insert(start, "broken,csv")
            if mutation == "swap": lines[start], lines[start + 1] = lines[start + 1], lines[start]
            if mutation == "missing": lines.pop(start)
            if mutation == "outside": lines.append(lines[start])
            if mutation == "duplicateheader": lines.insert(start, HEADER)
            if mutation == "time": lines[start + 6] = lines[start + 6].replace("80,", "0,", 1)
            if mutation == "range": lines[start] = lines[start].rsplit(",", 1)[0] + ",524288"
            with self.subTest(mutation=mutation), self.assertRaises(ValueError): self.validate(lines)

    def test_fresh_final_diag_counts_deadline_and_power_are_mandatory(self):
        for old, new in (("run=5 failure=none terminal=stream_complete", "run=6 failure=none terminal=stream_complete"),
                         ("terminal=stream_complete", "terminal=none"),
                         ("count1=150 count2=150 tx_accepted=300", "count1=150 count2=150 tx_accepted=299"),
                         ("elapsed_ms=2003", "elapsed_ms=1999"),
                         ("elapsed_ms=2003", "elapsed_ms=9000"),
                         ("off_verified=yes", "off_verified=no"),
                         ("fault_latched=no", "fault_latched=yes")):
            lines = [line.replace(old, new) for line in fixture()]
            with self.subTest(old=old, new=new), self.assertRaises(ValueError): self.validate(lines)
        with self.assertRaises(ValueError): self.validate(fixture(), tail=b"partial")
        with self.assertRaises(ValueError): self.validate(fixture(), off_verified=False)

    def test_missing_stale_nonfinal_or_alarm_afe_is_rejected(self):
        for old, new in (("AFE_STATUS run=2", "AFE_STATUS run=1"),
                         ("final=1", "final=0"), ("polls=400", "polls=0"),
                         ("status1_or=0x00", "status1_or=0x20"),
                         ("alarm_mask=0x00", "alarm_mask=0x02"),
                         ("alc_ovf=0", "alc_ovf=1"), ("led_comp=0", "led_comp=1"),
                         ("vdd_oor=0", "vdd_oor=1")):
            lines = [line.replace(old, new) for line in fixture()]
            with self.subTest(old=old), self.assertRaises(ValueError): self.validate(lines)
        lines = [line for line in fixture() if not line.startswith("AFE_STATUS ")]
        with self.assertRaises(ValueError): self.validate(lines)

    def test_later_cleanup_cannot_hide_an_earlier_latched_analog_alarm(self):
        lines = [line.replace("alc_ovf=0", "alc_ovf=1") for line in fixture()]
        clean = fixture()
        lines.extend(clean[clean.index("status=PASS capture workflow=idle"):])
        with self.assertRaises(ValueError): self.validate(lines)

    def test_actual_afe_before_diag_order_and_frozen_stop_cleanup_snapshot(self):
        lines = fixture()
        lines.append("CANCEL stop command")
        clean = fixture()
        lines.extend(clean[clean.index("status=PASS capture workflow=idle"):])
        self.assertTrue(self.validate(lines)["progression_allowed"])

    def test_later_cleanup_cannot_hide_earlier_diagnostic_failure(self):
        lines = [line.replace("run=5 failure=none terminal=stream_complete",
                              "run=5 failure=checked_output terminal=silent_cleanup") for line in fixture()]
        clean = fixture()
        lines.extend(clean[clean.index("status=PASS capture workflow=idle"):])
        with self.assertRaises(ValueError): self.validate(lines)

    def test_postsuccess_cancel_is_not_a_successful_frozen_terminal(self):
        lines = fixture()
        lines.append("CANCEL stop command")
        clean = fixture()
        lines.extend(line.replace("terminal=stream_complete", "terminal=cancel")
                     .replace("kind=stream_complete site=pollStream cmd=bench", "kind=cancel site=cancel cmd=stop")
                     for line in clean[clean.index("status=PASS capture workflow=idle"):])
        with self.assertRaises(ValueError): self.validate(lines)

    def test_count_match_does_not_replace_actual_window_timestamp_evidence(self):
        lines = fixture()
        start = lines.index(HEADER) + 1
        for i in range(start, start + 300):
            lines[i] = "0," + lines[i].split(",", 1)[1]
        with self.assertRaises(ValueError): self.validate(lines)

    def test_signed_offset_and_per_pd_equivalent_current_are_analysis_only(self):
        report = self.validate(fixture("pd2low", value=100), "pd2low")
        one = report["channels"]["led1_pd1"]
        two = report["channels"]["led1_pd2"]
        self.assertEqual(one["raw_mean"], 124.5)
        self.assertEqual(one["corrected_mean_counts"], 124.5 - 8192)
        self.assertEqual(one["corrected_min_counts"], 100 - 8192)
        self.assertEqual(one["pA_per_code"], 31.25)
        self.assertEqual(two["pA_per_code"], 7.8125)
        self.assertEqual(two["equivalent_corrected_mean_pA"], (124.5 - 8192) * 7.8125)
        self.assertFalse(report["physical_current_measured"])

    def test_full_scale_or_nonbase_zero_stops_progression(self):
        for profile, value in (("base", 524287), ("offset", 0), ("pd2low", 0)):
            lines = fixture(profile)
            start = lines.index(HEADER) + 1
            lines[start] = lines[start].rsplit(",", 1)[0] + f",{value}"
            report = self.validate(lines, profile)
            self.assertTrue(report["clipping_detected"])
            self.assertFalse(report["progression_allowed"])
            self.assertEqual(report["channels"]["led1_pd1"]["zero" if value == 0 else "full"], 1)

    def test_base_zero_is_unqualified_diagnostic_baseline_for_fixed_offset_comparison(self):
        lines = fixture()
        start = lines.index(HEADER) + 1
        lines[start] = lines[start].rsplit(",", 1)[0] + ",0"
        report = self.validate(lines)
        self.assertTrue(report["clipping_detected"])
        self.assertTrue(report["progression_allowed"])
        self.assertTrue(report["baseline_zero_diagnostic_warning"])
        self.assertFalse(report["quality_qualified"])
        self.assertEqual(report["progression_scope"], "fixed_current_offset_comparison_only")

    def test_base_zero_exception_never_accepts_firmware_rail_warning(self):
        lines = fixture()
        start = lines.index(HEADER) + 1
        for i in range(start, start + 300):
            lines[i] = lines[i].rsplit(",", 1)[0] + ",0"
        lines[start + 300] = "WARN capture rails count1=150 count2=150 issues=0x0060"
        with self.assertRaises(ValueError): self.validate(lines)


if __name__ == "__main__":
    unittest.main()
