"""LED-off validation must not weaken ordinary LED-stream validation."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import stream_capture_validation as validation
from test_stream_capture_validation import window_session


METADATA = (
    "DARK_CONFIG mode=led_off alc=on offset_counts=8192",
    "DARK_CONFIG led1_6_pa=0 pilot_pa=0 verified=yes",
    "DARK_CONFIG range_nA=16384 sps=25 tint_us=117.3",
)


def dark_session():
    lines = [line.replace(",3,850,", ",0,0,").replace("led=3", "led=0")
             for line in window_session(50, 2)]
    start = lines.index(validation.HEADER)
    lines[start:start] = METADATA
    return lines


class DarkCaptureValidation(unittest.TestCase):
    def validate(self, lines):
        self.assertTrue(hasattr(validation, "validate_dark_capture"),
                        "A distinct LED-off validator is required")
        return validation.validate_dark_capture(lines, 2)

    def test_explicit_led_off_session_retains_count_and_terminal_checks(self):
        result = self.validate(dark_session())
        self.assertEqual(result["actual_count1"], 50)
        self.assertTrue(result["sample_count_acceptance_pass"])

    def test_each_verified_setting_is_required(self):
        for metadata in METADATA:
            lines = dark_session()
            lines.remove(metadata)
            with self.assertRaises(ValueError):
                self.validate(lines)

    def test_led_on_rows_cannot_be_called_dark(self):
        lines = [line.replace(",0,0,", ",1,660,") for line in dark_session()]
        with self.assertRaises(ValueError):
            self.validate(lines)

    def test_ordinary_validator_still_rejects_led_zero(self):
        with self.assertRaises(ValueError):
            validation.validate_capture(dark_session(), 0, 2)


if __name__ == "__main__":
    unittest.main()
