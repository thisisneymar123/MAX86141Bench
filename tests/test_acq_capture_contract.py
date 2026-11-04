"""Configurable command integration retains shared firmware shutdown guards."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class AcquisitionCaptureContract(unittest.TestCase):
    def test_help_names_the_atomic_capture_contract(self):
        main = (ROOT / "src/main.cpp").read_text(encoding="utf-8")
        help_body = main.split("void help()", 1)[1].split("void summary()", 1)[0]
        self.assertIn("acq MODE SECONDS RANGE PA1 PA2 PA3 ADC1 ADC2 TINT OFFSET", help_body)

    def test_custom_start_uses_same_idle_fresh_probe_and_power_gates(self):
        main = (ROOT / "src/main.cpp").read_text(encoding="utf-8")
        execute = main.split("void executeCommand()", 1)[1].split("void serviceSerial()", 1)[0]
        self.assertLess(execute.index("parseCommand(commandBuffer)"), execute.index("streamUsb.commandAllowed"))
        self.assertLess(execute.index("streamUsb.commandAllowed"), execute.index("switch (command.type)"))
        busy = execute.split("const bool busy", 1)[1].split("switch (command.type)", 1)[0]
        for token in ("testActive", "runner.streaming()", "railMeasurement.active()", "CommandType::ACQ", "cancel("):
            self.assertIn(token, busy)
        custom = execute.split("case CommandType::ACQ:", 1)[1].split("default:", 1)[0]
        for token in ('diagnosticCommand = "acq"', "!runner.ready()", "!powerSafetyCheck(&console)",
                      "!runner.startAcquisition(command.led, command.seconds, command.acquisition, console)"):
            self.assertIn(token, custom)
        self.assertNotIn("enableLed", custom)
        self.assertNotIn("enableDigital", custom)

    def test_no_capture_added_to_setup_or_deadline_polling(self):
        main = (ROOT / "src/main.cpp").read_text(encoding="utf-8")
        setup = main.split("void setup()", 1)[1].split("void loop()", 1)[0]
        self.assertNotIn("startAcquisition", setup)
        loop = main.split("void loop()", 1)[1]
        self.assertIn("streamUsb.mustStopAtDeadline(runner.streamDeadlineReached(millis()))", loop)
        self.assertIn("powerOff(nullptr)", loop)
        self.assertIn("if (console.failed())", loop)
        self.assertIn("outputFailure()", loop)


if __name__ == "__main__":
    unittest.main()
