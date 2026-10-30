"""Mode selection must not confuse LED-on counts with offset dark counts."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import capture_dark


class LedHostSettings(unittest.TestCase):
    def settings(self, led, seconds):
        self.assertTrue(hasattr(capture_dark, "capture_settings"), "Explicit capture-mode settings required")
        return capture_dark.capture_settings(led, seconds)

    def test_dark_keeps_command_and_8192_offset(self):
        settings = self.settings(0, 2)
        self.assertEqual(settings["command"], "dark 2")
        self.assertEqual(settings["offset_counts"], 8192)
        self.assertEqual(settings["led_pa"], 0)

    def test_each_led_uses_existing_stream_with_no_dark_offset(self):
        for led, wavelength in ((1, 660), (2, 770), (3, 850)):
            with self.subTest(led=led):
                settings = self.settings(led, 60)
                self.assertEqual(settings["command"], f"stream {led} 60")
                self.assertEqual(settings["offset_counts"], 0)
                self.assertEqual(settings["led_pa"], 8)
                self.assertEqual(settings["wavelength_nm"], wavelength)
                self.assertIn("not dark current", settings["mode"])

    def test_invalid_mode_and_duration_are_rejected_before_any_serial_access(self):
        for led, seconds in ((-1, 2), (4, 2), (True, 2), ("1", 2), (1, 1),
                             (1, 61), (1, True), (1, "60")):
            with self.subTest(led=led, seconds=seconds):
                with self.assertRaises(ValueError):
                    self.settings(led, seconds)


if __name__ == "__main__":
    unittest.main()
