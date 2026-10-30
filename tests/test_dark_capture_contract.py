"""Integration contracts for the distinct, protected LED-off command."""

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DarkCaptureContract(unittest.TestCase):
    def test_dark_has_fresh_probe_busy_and_power_gates(self):
        main = (ROOT / "src/main.cpp").read_text()
        dispatch = main.split("void executeCommand()", 1)[1].split("void serviceSerial()", 1)[0]
        busy = dispatch.split("if (busy &&", 1)[1].split("switch (command.type)", 1)[0]
        self.assertIn("CommandType::DARK", busy)
        dark = dispatch.split("case CommandType::DARK:", 1)[1].split("break;", 1)[0]
        self.assertIn("runner.ready()", dark)
        self.assertIn("powerSafetyCheck(&console)", dark)
        self.assertIn("runner.startDarkStream(command.seconds, console)", dark)
        self.assertNotIn("fifoPerformed", dark)
        self.assertNotIn("wavelengthPerformed", dark)
        self.assertIn("streamUsb.commandAllowed(command.type)", dispatch)

    def test_dark_configuration_preserves_timing_and_zeroes_all_emitters(self):
        runner = (ROOT / "src/max86141_runner.cpp").read_text()
        configure = runner.split("bool Max86141Runner::configureLed", 1)[1].split(
            "bool Max86141Runner::printHeader", 1)[0]
        self.assertIn("const bool dark = led == 0", configure)
        self.assertIn("config.addOffset = dark", configure)
        self.assertIn("config.alcDisabled = false", configure)
        self.assertIn("config.ppg1Range = config.ppg2Range = AdcRange::Microamps16", configure)
        self.assertIn("config.pilotCurrent = 0", configure)
        self.assertIn("config.ledCurrent[i] = 0", configure)
        self.assertIn("if (!dark) config.ledCurrent[led - 1] = LED_PA", configure)
        self.assertIn("dark ? LedSequence::Led1", configure)
        self.assertIn("device_.configure(config, true)", configure)

    def test_dark_is_explicitly_labelled_without_changing_raw_csv(self):
        runner = (ROOT / "src/max86141_runner.cpp").read_text()
        self.assertIn("bool Max86141Runner::startDarkStream", runner)
        dark = runner.split("bool Max86141Runner::startDarkStream", 1)[1].split(
            "void Max86141Runner::pollStream", 1)[0]
        self.assertIn("startStream(0, seconds, out)", dark)
        self.assertIn("DARK_CONFIG mode=led_off alc=on offset_counts=8192", runner)
        self.assertIn("activeLed_ = led", runner)
        self.assertIn("static_cast<unsigned long>(items_[i].value)", runner)
        self.assertIn("wavelength(activeLed_)", runner)


if __name__ == "__main__":
    unittest.main()
