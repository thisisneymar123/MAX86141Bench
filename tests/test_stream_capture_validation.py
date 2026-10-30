"""Offline capture-integrity tests; no serial, filesystem, or hardware fixtures."""

import importlib.util
from pathlib import Path
import unittest


MODULE = Path(__file__).resolve().parents[1] / "tools/stream_capture_validation.py"
validate_capture = None
if MODULE.is_file():
    spec = importlib.util.spec_from_file_location("stream_capture_validation", MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    validate_capture = module.validate_capture


HEADER = "elapsed_ms,led,wavelength_nm,tag,ppg,value"
PASS = "PASS capture count1=2 count2=2 issues=0x0000"
OFF = "power tca=0x20 ready=yes 3V3D=OFF 5V=OFF off_verified=yes fault_latched=no"
COMPLETE = "DIAGv1 run=1 failure=none terminal=stream_complete"
CAPTURE = ("DIAG capture led=3 duration_ms=2000 elapsed_ms=2003 "
           "count1=2 count2=2 tx_accepted=4")


def session():
    return [
        OFF,
        "DIAGv1 run=0 failure=checked_output terminal=silent_cleanup",
        "DIAG source kind=checked_output site=checked_serial cmd=boot at_ms=153",
        "DIAG capture led=0 duration_ms=0 elapsed_ms=0 count1=0 count2=0 tx_accepted=0",
        "PASS passive identity/reset/configuration",
        "power tca=0x20 ready=yes 3V3D=ON 5V=ON off_verified=no fault_latched=no",
        "DIAGv1 run=1 failure=none terminal=none",
        "DIAG capture led=0 duration_ms=0 elapsed_ms=0 count1=0 count2=0 tx_accepted=0",
        HEADER,
        "33,3,850,0x01,1,0",
        "33,3,850,0x07,2,524287",
        "33,3,850,0x01,1,9",
        "33,3,850,0x07,2,8",
        PASS,
        "stopped; shutdown requested",
        OFF,
        COMPLETE,
        CAPTURE,
        "CANCEL stop command",
        OFF,
        COMPLETE,
        CAPTURE,
    ]


def window_session(per_channel, seconds):
    lines = session()
    header = lines.index(HEADER)
    completion = lines.index(PASS)
    rows = []
    for i in range(per_channel):
        elapsed = 20 + i * (39 if per_channel > seconds * 25 else 40)
        rows.extend((f"{elapsed},3,850,0x01,1,{i}",
                     f"{elapsed},3,850,0x07,2,{i}"))
    lines[header + 1:completion] = rows
    lines = [line.replace(PASS, f"PASS capture count1={per_channel} "
                          f"count2={per_channel} issues=0x0000")
             .replace("duration_ms=2000 elapsed_ms=2003 count1=2 count2=2 tx_accepted=4",
                      f"duration_ms={seconds * 1000} elapsed_ms={seconds * 1000 + 3} "
                      f"count1={per_channel} count2={per_channel} "
                      f"tx_accepted={per_channel * 2}") for line in lines]
    return lines


def replace_last(lines, prefix, replacement):
    index = next(i for i in range(len(lines) - 1, -1, -1)
                 if lines[i].startswith(prefix))
    lines[index] = replacement
    return lines


class StreamCaptureValidation(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(validate_capture, "Offline validator is not implemented")

    def test_batch_elapsed_is_not_deduplicated_or_forced_to_nominal_count(self):
        result = validate_capture(session(), 3, 2)
        self.assertEqual(result["actual_count1"], 2)
        self.assertEqual(result["actual_count2"], 2)
        self.assertEqual(result["nominal_per_channel"], 50)
        self.assertFalse(result["nominal_count_match"])
        self.assertEqual(result["delta1"], -48)
        self.assertEqual(result["delta2"], -48)

    def test_complete_sixty_second_fixture_reports_non1500_counts(self):
        lines = [line.replace("duration_ms=2000 elapsed_ms=2003",
                              "duration_ms=60000 elapsed_ms=60003")
                 for line in session()]
        result = validate_capture(lines, 3, 60)
        self.assertEqual(result["nominal_per_channel"], 1500)
        self.assertEqual(result["actual_count1"], 2)
        self.assertFalse(result["nominal_count_match"])
        self.assertEqual(result["delta1"], -1498)

    def test_sixty_second_window_accepts_one_count_boundary_difference(self):
        for count in (1499, 1500, 1501):
            with self.subTest(count=count):
                result = validate_capture(window_session(count, 60), 3, 60)
                self.assertEqual(result["actual_count1"], count)
                self.assertEqual(result["actual_count2"], count)
                self.assertEqual(result["nominal_count_match"], count == 1500)
                self.assertTrue(result["sample_count_acceptance_pass"])

    def test_sixty_second_window_rejects_two_count_boundary_difference(self):
        for count in (1498, 1502):
            with self.subTest(count=count):
                result = validate_capture(window_session(count, 60), 3, 60)
                self.assertFalse(result["sample_count_acceptance_pass"])

    def test_one_missing_csv_row_is_rejected(self):
        lines = session()
        lines.remove("33,3,850,0x07,2,8")
        with self.assertRaises(ValueError):
            validate_capture(lines, 3, 2)

    def test_malformed_original_row_cannot_be_filtered_out(self):
        for row in ("broken,3,850,0x01,1,9", "33,3,850,0x01,1,nope",
                    "33,3,850,0x01,1,9,extra", "33,3,850,0x01,1,-1"):
            with self.subTest(row=row):
                lines = session()
                lines.insert(lines.index(PASS), row)
                with self.assertRaises(ValueError):
                    validate_capture(lines, 3, 2)

    def test_missing_pass_is_rejected(self):
        lines = session()
        lines.remove(PASS)
        with self.assertRaises(ValueError):
            validate_capture(lines, 3, 2)

    def test_warn_or_nonzero_issues_is_not_pass(self):
        for completion in (PASS.replace("0x0000", "0x0004"),
                           PASS.replace("PASS", "WARN"),
                           PASS.replace("count2=2", "count2=3")):
            with self.subTest(completion=completion):
                lines = session()
                lines[lines.index(PASS)] = completion
                with self.assertRaises(ValueError):
                    validate_capture(lines, 3, 2)

    def test_second_header_or_completion_is_rejected(self):
        for extra in (HEADER, PASS):
            with self.subTest(extra=extra):
                lines = session()
                lines.insert(lines.index(PASS), extra)
                with self.assertRaises(ValueError):
                    validate_capture(lines, 3, 2)

    def test_csv_outside_capture_cannot_be_ignored(self):
        lines = session() + ["2100,3,850,0x01,1,9"]
        with self.assertRaises(ValueError):
            validate_capture(lines, 3, 2)

    def test_led_wavelength_tag_channel_and_range_are_checked(self):
        for bad_row in ("33,2,850,0x01,1,0", "33,3,770,0x01,1,0",
                        "33,3,850,0x07,1,0", "33,3,850,0x01,2,0",
                        "33,3,850,0x01,1,524288"):
            with self.subTest(row=bad_row):
                lines = session()
                lines[lines.index(HEADER) + 1] = bad_row
                with self.assertRaises(ValueError):
                    validate_capture(lines, 3, 2)

    def test_valid_tags_must_still_alternate(self):
        lines = session()
        lines[lines.index(HEADER) + 2] = "33,3,850,0x01,1,10"
        with self.assertRaises(ValueError):
            validate_capture(lines, 3, 2)

    def test_elapsed_may_not_decrease(self):
        lines = session()
        lines[lines.index(HEADER) + 3] = "32,3,850,0x01,1,9"
        with self.assertRaises(ValueError):
            validate_capture(lines, 3, 2)

    def test_final_usb_failure_overrides_earlier_success_snapshot(self):
        lines = replace_last(session(), "DIAGv1 ",
                             "DIAGv1 run=1 failure=usb_observed_false terminal=silent_cleanup")
        with self.assertRaises(ValueError):
            validate_capture(lines, 3, 2)

    def test_final_diag_must_match_capture_run_and_complete(self):
        for marker in ("DIAGv1 run=2 failure=none terminal=stream_complete",
                       "DIAGv1 run=1 failure=none terminal=none"):
            with self.subTest(marker=marker):
                with self.assertRaises(ValueError):
                    validate_capture(replace_last(session(), "DIAGv1 ", marker), 3, 2)

    def test_final_diag_counts_and_configuration_must_close(self):
        for old, new in (("led=3", "led=2"), ("duration_ms=2000", "duration_ms=1999"),
                         ("elapsed_ms=2003", "elapsed_ms=1999"),
                         ("count1=2", "count1=3"), ("count2=2", "count2=1"),
                         ("tx_accepted=4", "tx_accepted=3")):
            with self.subTest(field=old):
                lines = replace_last(session(), "DIAG capture ", CAPTURE.replace(old, new))
                with self.assertRaises(ValueError):
                    validate_capture(lines, 3, 2)

    def test_missing_final_diag_capture_is_rejected(self):
        lines = session()
        lines.pop()
        with self.assertRaises(ValueError):
            validate_capture(lines, 3, 2)

    def test_latest_power_must_be_verified_off_without_fault(self):
        for state in (OFF.replace("5V=OFF", "5V=ON"),
                      OFF.replace("off_verified=yes", "off_verified=no"),
                      OFF.replace("fault_latched=no", "fault_latched=yes")):
            with self.subTest(state=state):
                with self.assertRaises(ValueError):
                    validate_capture(replace_last(session(), "power ", state), 3, 2)

    def test_initial_off_does_not_substitute_for_final_off(self):
        lines = session()
        lines = [line for i, line in enumerate(lines) if line != OFF or i == 0]
        with self.assertRaises(ValueError):
            validate_capture(lines, 3, 2)

    def test_invalid_arguments_or_non_string_lines_are_rejected(self):
        for lines, led, seconds in ((session(), 0, 2), (session(), 3, 0),
                                    (session(), 3, 61), (session(), True, 2),
                                    ([None], 3, 2), ("not a line iterable", 3, 2)):
            with self.subTest(led=led, seconds=seconds):
                with self.assertRaises(ValueError):
                    validate_capture(lines, led, seconds)


if __name__ == "__main__":
    unittest.main()
