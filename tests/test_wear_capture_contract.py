"""Static dispatch checks supplement real runner/vendor boundary tests."""

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class WearCaptureContract(unittest.TestCase):
    def test_wear_requires_fresh_probe_and_power_and_is_busy_gated(self):
        main = (ROOT / "src/main.cpp").read_text()
        dispatch = main.split("void executeCommand()", 1)[1].split("void serviceSerial()", 1)[0]
        busy = dispatch.split("if (busy &&", 1)[1].split("switch (command.type)", 1)[0]
        self.assertIn("CommandType::WEAR", busy)
        wear = dispatch.split("case CommandType::WEAR:", 1)[1].split("break;", 1)[0]
        self.assertIn("runner.ready()", wear)
        self.assertIn("powerSafetyCheck(&console)", wear)
        self.assertIn("runner.startWearStream(command.seconds, console)", wear)
        self.assertIn("streamUsb.commandAllowed(command.type)", dispatch)
        self.assertNotIn("fifoPerformed", wear)

    def test_wear_has_diagnostic_name_and_never_starts_at_boot(self):
        main = (ROOT / "src/main.cpp").read_text()
        names = main.split("const char *diagnosticCommandName", 1)[1].split("void executeCommand", 1)[0]
        self.assertIn('case CommandType::WEAR: return "wear"', names)
        setup = main.split("void setup()", 1)[1].split("void loop()", 1)[0]
        self.assertNotIn("startWearStream", setup)


if __name__ == "__main__":
    unittest.main()
