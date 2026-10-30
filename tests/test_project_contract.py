"""Portable configuration and real PowerShell safety-contract tests."""

import configparser
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
COMMIT = "20dae5f36ca0be785b5f72fd16540e117f8d9378"
VENDOR_FILES = (
    "src/MAX86141.cpp", "src/MAX86141.h", "src/MAX86141Registers.h",
    "library.properties", "LICENSE",
)


class ProjectContract(unittest.TestCase):
    def config(self):
        self.assertTrue((ROOT / "platformio.ini").is_file(), "Missing platformio.ini")
        parser = configparser.ConfigParser(interpolation=None)
        parser.read(ROOT / "platformio.ini", encoding="utf-8")
        return parser

    def test_board_configuration(self):
        env = self.config()["env:max86141_test"]
        expected = {
            "platform": "platformio/espressif32@6.13.0",
            "board": "esp32-s3-devkitc-1", "framework": "arduino",
            "board_upload.flash_size": "16MB",
            "board_build.flash_mode": "qio", "board_build.f_flash": "80000000L",
            "board_build.arduino.memory_type": "qio_opi",
            "board_build.psram_type": "opi",
            "board_build.partitions": "default_16MB.csv",
            "upload_protocol": "esptool", "upload_speed": "460800",
            "monitor_speed": "115200", "monitor_filters": "esp32_exception_decoder",
        }
        for key, value in expected.items():
            with self.subTest(key=key):
                self.assertEqual(env.get(key), value)
        flags = env.get("build_flags", "").split()
        for flag in ("-DARDUINO_USB_MODE=1", "-DARDUINO_USB_CDC_ON_BOOT=1", "-DBOARD_HAS_PSRAM"):
            self.assertIn(flag, flags)
        for section in self.config().values():
            self.assertNotIn("upload_port", section)

    def test_native_is_hardware_free(self):
        env = self.config()["env:native"]
        self.assertEqual(env.get("platform"), "native")
        self.assertEqual(env.get("test_framework"), "unity")
        self.assertEqual(env.get("test_build_src"), "yes")
        self.assertIn("-std=c++11", env.get("build_flags", "").split())
        self.assertEqual(env.get("build_src_filter", "").split(),
                         ["-<*>", "+<test_logic.cpp>", "+<command_parser.cpp>",
                          "+<nirs_power_logic.cpp>"])

    def test_vendor_and_provenance(self):
        for name in VENDOR_FILES:
            with self.subTest(name=name):
                self.assertTrue((ROOT / "lib/MAX86141" / name).is_file(), name)
        license_path = ROOT / "lib/MAX86141/LICENSE"
        self.assertTrue(license_path.is_file(), "Missing MIT license")
        self.assertIn("MIT License", license_path.read_text(encoding="utf-8"))
        versions = ROOT / "SOURCE_VERSIONS.md"
        self.assertTrue(versions.is_file(), "Missing SOURCE_VERSIONS.md")
        text = versions.read_text(encoding="utf-8")
        for value in (COMMIT, "https://github.com/", "MIT", "6.13.0", "2.0.17"):
            self.assertIn(value, text)

    def test_generated_files_ignored(self):
        path = ROOT / ".gitignore"
        self.assertTrue(path.is_file(), "Missing .gitignore")
        self.assertIn(".pio/", path.read_text(encoding="utf-8"))
        self.assertIn("__pycache__/", path.read_text(encoding="utf-8"))


class FirmwareSafetyContract(unittest.TestCase):
    def source(self, name):
        path = ROOT / name
        self.assertTrue(path.is_file(), "Missing " + name)
        return path.read_text(encoding="utf-8")

    def test_pin_contract(self):
        pins = self.source("include/board_pins.h")
        for name, value in {"PPG_CS": 10, "SENSOR_MOSI": 11, "SENSOR_SCLK": 12,
                            "SENSOR_MISO": 13, "PPG_INT": 14, "ECG_CS": 15,
                            "NIRS_CS": 17, "NIRS_DRDY": 18,
                            "I2C_SDA": 8, "I2C_SCL": 9}.items():
            self.assertRegex(pins, rf"\b{name}\s*=\s*{value}\s*;")
        runner = self.source("src/max86141_runner.cpp")
        for name in ("PPG_CS", "ECG_CS", "NIRS_CS"):
            self.assertIn(f"digitalWrite({name}, HIGH)", runner)
        self.assertIn("device_(NIRS_CS, spi_, SPI_CLOCK_HZ)", runner)
        self.assertIn("pinMode(NIRS_DRDY, INPUT)", runner)
        self.assertNotIn("INPUT_PULLUP", runner)
        self.assertIn("spi_(FSPI)", runner)
        self.assertIn("spi_.begin(SENSOR_SCLK, SENSOR_MISO, SENSOR_MOSI, NIRS_CS)", runner)
        raw = runner.split("MAX86141Status status = device_.setShutdown(true)", 1)[1].split("bool Max86141Runner::fail", 1)[0]
        self.assertIn("digitalWrite(NIRS_CS, LOW)", raw)
        self.assertIn("digitalWrite(NIRS_CS, HIGH)", raw)
        self.assertNotIn("digitalWrite(PPG_CS, LOW)", raw)
        self.assertLess(runner.index("spi_.begin(SENSOR_SCLK"), runner.index("device_.begin(false)"))
        for source in (pins, runner, self.source("src/main.cpp"), self.source("src/nirs_power.cpp")):
            self.assertNotRegex(source, r"\b(?:GPIO42|LDO_EN)\b|(?:pinMode|digitalWrite)\(\s*42\b")

    def test_nirs_cs_stuck_low_aborts_before_spi(self):
        runner = self.source("src/max86141_runner.cpp")
        begin = runner.split("bool Max86141Runner::beginTransport", 1)[1].split(
            "void Max86141Runner::endTransport", 1)[0]
        pre_guard = "if (csAfterRewrite != HIGH)"
        post_guard = "if (csAfterSpiBegin != HIGH)"
        spi_begin = "spi_.begin(SENSOR_SCLK, SENSOR_MISO, SENSOR_MOSI, NIRS_CS)"
        self.assertIn(pre_guard, begin)
        self.assertIn(post_guard, begin)
        self.assertIn("NIRS_CS GPIO17 cannot be driven HIGH", begin)
        self.assertLess(begin.index(pre_guard), begin.index(spi_begin))
        pre_body = begin.split(pre_guard, 1)[1].split(spi_begin, 1)[0]
        self.assertLess(pre_body.index("pinMode(NIRS_CS, INPUT)"),
                        pre_body.index("out.printf(\"SPI_CS_FAULT"))
        post_body = begin.split(post_guard, 1)[1].split("transportStarted_ = true", 1)[0]
        self.assertIn("spi_.end()", post_body)
        self.assertIn("endTransport()", post_body)
        self.assertLess(begin.index(post_guard), begin.index("transportStarted_ = true"))

    def test_gpio_drive_diagnostic_precedes_spi_and_never_drives_miso(self):
        runner = self.source("src/max86141_runner.cpp")
        begin = runner.split("bool Max86141Runner::beginTransport", 1)[1].split(
            "void Max86141Runner::endTransport", 1)[0]
        self.assertIn("const uint8_t drivenPins[] = {SENSOR_SCLK, SENSOR_MOSI}", begin)
        self.assertIn("const uint8_t levels[] = {LOW, HIGH, LOW}", begin)
        self.assertIn("GPIO_DRIVE", begin)
        self.assertLess(begin.index("drivenPins"), begin.index("spi_.begin(SENSOR_SCLK"))
        self.assertNotIn("pinMode(SENSOR_MISO, OUTPUT)", runner)
        self.assertNotIn("digitalWrite(SENSOR_MISO", runner)

    def test_pre_power_shutdown_is_request_only_after_prior_identification(self):
        header = self.source("include/max86141_runner.h")
        runner = self.source("src/max86141_runner.cpp")
        self.assertIn("enum class ShutdownVerification", header)
        self.assertIn("RequestOnly", header)
        begin = runner.split("bool Max86141Runner::beginTransport", 1)[1].split(
            "void Max86141Runner::endTransport", 1)[0]
        request = "finishShutdown(out, ShutdownVerification::RequestOnly)"
        self.assertEqual(begin.count(request), 2)
        self.assertEqual(runner.count(request), 2)
        shutdown = runner.split("bool Max86141Runner::finishShutdown", 1)[1].split(
            "void Max86141Runner::requestShutdown", 1)[0]
        guard = "if (verification == ShutdownVerification::RequestOnly)"
        verified_call = "MAX86141Status status = device_.setShutdown(true)"
        self.assertLess(shutdown.index(guard), shutdown.index(verified_call))
        raw_branch = shutdown.split(guard, 1)[1].split(verified_call, 1)[0]
        self.assertIn("requestShutdown()", raw_branch)
        self.assertIn("return true", raw_branch)
        self.assertIn("unverified", raw_branch)
        self.assertNotIn("device_.", raw_branch)

    def test_powered_shutdown_keeps_readback_verification_as_default(self):
        header = self.source("include/max86141_runner.h")
        runner = self.source("src/max86141_runner.cpp")
        self.assertRegex(header, r"ShutdownVerification\s+verification\s*=\s*"
                                r"ShutdownVerification::VerifyReadback")
        shutdown = runner.split("bool Max86141Runner::finishShutdown", 1)[1].split(
            "void Max86141Runner::requestShutdown", 1)[0]
        self.assertIn("device_.setShutdown(true)", shutdown)
        self.assertIn("device_.readRegister(REG_SYSTEM_CONTROL, actual)", shutdown)
        self.assertIn("!(actual & SYSTEM_SHUTDOWN)", shutdown)
        self.assertIn("FAIL shutdown readback", shutdown)
        raw = runner.split("void Max86141Runner::requestShutdown", 1)[1].split(
            "bool Max86141Runner::safetyOk", 1)[0]
        for token in ("digitalWrite(NIRS_CS, LOW)", "digitalWrite(NIRS_CS, HIGH)",
                      "spi_.transfer(REG_SYSTEM_CONTROL)",
                      "spi_.transfer(SPI_WRITE_COMMAND)",
                      "spi_.transfer(SYSTEM_SHUTDOWN)"):
            self.assertIn(token, raw)
        self.assertNotIn("device_.", raw)
        self.assertNotIn("readRegister", raw)
        probe = runner.split("bool Max86141Runner::probe", 1)[1].split(
            "bool Max86141Runner::configureLed", 1)[0]
        self.assertIn("finishShutdown(out)", probe)
        self.assertNotIn("ShutdownVerification::RequestOnly", probe)
        stop = runner.split("bool Max86141Runner::stop", 1)[1]
        self.assertIn("finishShutdown(out)", stop)
        self.assertNotIn("ShutdownVerification::RequestOnly", stop)

    def test_miso_bias_diagnostic_is_input_only_and_restores_before_output(self):
        runner = self.source("src/max86141_runner.cpp")
        main = self.source("src/main.cpp")
        self.assertIn("bool Max86141Runner::diagnoseMiso", runner)
        diagnostic = runner.split("bool Max86141Runner::diagnoseMiso", 1)[1].split(
            "bool Max86141Runner::fail", 1)[0]
        for token in ("GPIO_PULLUP_ONLY", "GPIO_PULLDOWN_ONLY", "GPIO_FLOATING",
                      "gpio_set_pull_mode", "MISO_BIAS", "delay(1)"):
            self.assertIn(token, diagnostic)
        self.assertNotIn("pinMode", diagnostic)
        self.assertNotIn("spi_.transfer", diagnostic)
        self.assertLess(diagnostic.index("GPIO_FLOATING"), diagnostic.index("out.printf"))
        probe = main.split("bool probeWithPower()", 1)[1].split("void help()", 1)[0]
        before = 'runner.diagnoseMiso(console, "3V3D_only")'
        after = 'runner.diagnoseMiso(console, "both_rails")'
        self.assertIn(before, probe)
        self.assertIn(after, probe)
        self.assertLess(probe.index(before), probe.index("nirsPower.enableLed"))
        self.assertLess(probe.index("nirsPower.enableLed"), probe.index(after))
        self.assertLess(probe.index(after), probe.index("runner.probe"))

    def test_passive_rail_diagnostic_does_not_backfeed_cs(self):
        runner = self.source("src/max86141_runner.cpp")
        self.assertIn("bool Max86141Runner::diagnosePassivePins", runner)
        passive = runner.split("bool Max86141Runner::diagnosePassivePins", 1)[1].split(
            "bool Max86141Runner::fail", 1)[0]
        self.assertIn("transportStarted_ || streaming_", passive)
        self.assertIn("holdDownMs > 5000", passive)
        self.assertIn("health(&out)", passive)
        self.assertIn("gpio_set_pull_mode(csPin, GPIO_PULLDOWN_ONLY)", passive)
        self.assertNotIn("gpio_set_pull_mode(csPin, GPIO_PULLUP_ONLY)", passive)
        self.assertNotIn("digitalWrite", passive)
        self.assertNotIn("spi_.transfer", passive)
        self.assertIn("pinMode(NIRS_CS, INPUT)", passive)
        self.assertIn("pinMode(SENSOR_MISO, INPUT)", passive)
        self.assertLess(passive.index("gpio_set_pull_mode(csPin, GPIO_FLOATING)"),
                        passive.index("out.printf"))
        self.assertLess(passive.index("gpio_set_pull_mode(misoPin, GPIO_FLOATING)"),
                        passive.index("out.printf"))
        self.assertIn("inference_only", passive)
        main = self.source("src/main.cpp")
        probe = main.split("bool probeWithPower()", 1)[1].split("void help()", 1)[0]
        off = 'runner.diagnosePassivePins(console, "en_low", 5000, passiveRailHealth)'
        on = 'runner.diagnosePassivePins(console, "P03_high", 0, passiveRailHealth)'
        self.assertIn(off, probe)
        self.assertIn(on, probe)
        self.assertLess(probe.index(off), probe.index("nirsPower.enableDigital"))
        self.assertLess(probe.index("nirsPower.enableDigital"), probe.index(on))
        self.assertLess(probe.index(on), probe.index("runner.beginTransport"))

    def test_tca_snapshot_is_read_only_and_includes_real_registers(self):
        power = self.source("src/nirs_power.cpp")
        self.assertIn("bool NirsPower::snapshot", power)
        snapshot = power.split("bool NirsPower::snapshot", 1)[1].split(
            "void NirsPower::printStatus", 1)[0]
        for reg in ("REG_INPUT", "REG_OUTPUT", "REG_CONFIG", "REG_POLARITY"):
            self.assertIn("readPair(" + reg, snapshot)
        self.assertNotIn("writePair", snapshot)
        self.assertIn("checkFault", snapshot)
        self.assertIn("TCA_RAW", snapshot)

    def test_failed_identity_compares_spi_read_under_weak_miso_bias(self):
        runner = self.source("src/max86141_runner.cpp")
        self.assertIn("bool Max86141Runner::diagnosticBiasedRead", runner)
        biased = runner.split("bool Max86141Runner::diagnosticBiasedRead", 1)[1].split(
            "bool Max86141Runner::diagnosePassivePins", 1)[0]
        for token in ("GPIO_PULLUP_ONLY", "GPIO_PULLDOWN_ONLY", "GPIO_FLOATING",
                      "diagnosticPartRead(100000UL, SPI_READ_COMMAND)", "SPI_BIAS"):
            self.assertIn(token, biased)
        self.assertNotIn("pinMode", biased)
        self.assertNotIn("digitalWrite(SENSOR_MISO", biased)
        self.assertLess(biased.index("GPIO_FLOATING"), biased.index("out.printf"))
        probe = runner.split("bool Max86141Runner::probe", 1)[1].split(
            "bool Max86141Runner::configureLed", 1)[0]
        failure = probe.split("if (!identityOk)", 1)[1].split("identityPassed_ = true", 1)[0]
        self.assertIn("diagnosticBiasedRead(out)", failure)

    def test_cable_loopback_keeps_rails_off_and_all_signal_pins_input(self):
        runner = self.source("src/max86141_runner.cpp")
        main = self.source("src/main.cpp")
        self.assertIn("bool Max86141Runner::cableLoopback", runner)
        cable = runner.split("bool Max86141Runner::cableLoopback", 1)[1].split(
            "bool Max86141Runner::diagnosePassivePins", 1)[0]
        self.assertNotIn("OUTPUT", cable)
        self.assertNotIn("digitalWrite", cable)
        self.assertNotIn("spi_.transfer", cable)
        for pin in ("SENSOR_MOSI", "SENSOR_MISO", "NIRS_CS"):
            self.assertIn("pinMode(" + pin + ", INPUT)", cable)
        self.assertIn("GPIO_PULLUP_ONLY", cable)
        self.assertIn("GPIO_PULLDOWN_ONLY", cable)
        self.assertIn("0x59", cable)
        self.assertIn("oppositeMode", cable)
        self.assertIn("gpio_set_pull_mode(misoPin, oppositeMode)", cable)
        self.assertLess(cable.index("gpio_set_pull_mode(mosiPin, GPIO_FLOATING)"),
                        cable.index("out.printf"))
        run = main.split("bool runCableTest()", 1)[1].split("bool probeWithPower()", 1)[0]
        self.assertIn("if (!powerOff(&console)) return false", run)
        self.assertNotIn("enableDigital", run)
        self.assertNotIn("enableLed", run)
        self.assertLess(run.index("powerOff(&console)"), run.index("runner.cableLoopback"))
        self.assertIn("case CommandType::CABLE", main)
        setup = main.split("void setup()", 1)[1].split("void loop()", 1)[0]
        self.assertNotIn("probeWithPower()", setup)
        self.assertIn("nirsPower.begin(nullptr)", setup)

    def test_tca9555_power_contract(self):
        logic = self.source("include/nirs_power_logic.h")
        power = self.source("src/nirs_power.cpp")
        header = self.source("include/nirs_power.h")
        main = self.source("src/main.cpp")
        for token in ("TCA9555_FIRST_ADDRESS", "0x20", "TCA9555_LAST_ADDRESS", "0x27",
                      "TCA9555_EXPECTED_ADDRESS", "0x20",
                      "NIRS_5V_EN_MASK", "1U << 2", "NIRS_3V3D_EN_MASK", "1U << 3",
                      "NIRS_FAULT_MASK", "1U << 11"):
            self.assertIn(token, logic)
        self.assertIn("Wire.begin(I2C_SDA, I2C_SCL, I2C_HZ)", power)
        self.assertIn("Wire.setTimeOut(I2C_TIMEOUT_MS)", power)
        self.assertIn("selectTca9555Address", power)
        read_pair = power.split("bool NirsPower::readPair", 1)[1].split(
            "bool NirsPower::writePair", 1)[0]
        self.assertIn("Wire.endTransmission(true)", read_pair)
        self.assertNotIn("Wire.endTransmission(false)", read_pair)
        for register in ("REG_INPUT = 0x00", "REG_OUTPUT = 0x02",
                         "REG_POLARITY = 0x04", "REG_CONFIG = 0x06"):
            self.assertIn(register, power)
        safe = power.split("bool NirsPower::configureSafeOff", 1)[1].split("bool NirsPower::begin", 1)[0]
        self.assertLess(safe.index("writePair(REG_OUTPUT"), safe.index("writePair(REG_CONFIG"))
        self.assertIn("writePair(REG_POLARITY", safe)
        self.assertIn("readPair(REG_INPUT", safe)
        enable_digital = power.split("bool NirsPower::enableDigital", 1)[1].split("bool NirsPower::enableLed", 1)[0]
        enable_led = power.split("bool NirsPower::enableLed", 1)[1].split("bool NirsPower::disableLed", 1)[0]
        self.assertIn("NIRS_3V3D_EN_MASK", enable_digital)
        self.assertIn("checkFault", enable_digital)
        self.assertIn("NIRS_5V_EN_MASK", enable_led)
        self.assertIn("checkFault", enable_led)
        self.assertNotIn("disable(out)", enable_led)
        disable_led = power.split("bool NirsPower::disableLed", 1)[1].split("bool NirsPower::disableDigital", 1)[0]
        disable_digital = power.split("bool NirsPower::disableDigital", 1)[1].split("bool NirsPower::disable", 1)[0]
        self.assertIn("NIRS_5V_EN_MASK", disable_led)
        self.assertIn("NIRS_3V3D_EN_MASK", disable_digital)
        self.assertIn("bool checkFault(Print *out)", header)
        self.assertIn("nirsPower.enableDigital", main)
        self.assertIn("nirsPower.enableLed", main)
        self.assertIn("nirsPower.disable", main)
        self.assertIn("runner.invalidateProbe()", main)
        self.assertIn("FAIL NIRS_FAULT asserted", main)
        probe = main.split("bool probeWithPower()", 1)[1].split("void help()", 1)[0]
        self.assertIn("if (!powerOff(&console)) return false", probe)
        self.assertLess(probe.index("nirsPower.enableDigital"), probe.index("runner.beginTransport"))
        self.assertLess(probe.index("runner.beginTransport"), probe.index("nirsPower.enableLed"))
        self.assertLess(probe.index("nirsPower.enableLed"), probe.index("runner.probe"))
        next_stage = main.split("void nextStage()", 1)[1].split("void executeCommand()", 1)[0]
        first_fault = next_stage.index("nirsPower.checkFault")
        capture = next_stage.index("runner.captureLed")
        second_fault = next_stage.index("nirsPower.checkFault", first_fault + 1)
        self.assertLess(first_fault, capture)
        self.assertLess(capture, second_fault)

    def test_power_failure_never_uses_spi_without_confirmed_digital_supply(self):
        main = self.source("src/main.cpp")
        runner = self.source("src/max86141_runner.cpp")
        header = self.source("include/nirs_power.h")
        self.assertIn("digitalSupplyConfirmedOn()", header)
        output_failure = main.split("void outputFailure() {", 1)[1].split("bool powerSafetyCheck", 1)[0]
        power_off = main.split("bool powerOff(Print *out", 1)[1].split("bool probeWithPower", 1)[0]
        for body in (output_failure, power_off):
            self.assertIn("nirsPower.digitalSupplyConfirmedOn()", body)
            self.assertLess(body.index("digitalSupplyConfirmedOn"), body.index("runner.abortOutput")
                            if "runner.abortOutput" in body else body.index("runner.stop"))
        safety = runner.split("bool Max86141Runner::safetyOk", 1)[1].split(
            "bool Max86141Runner::fail", 1)[0]
        self.assertNotIn("finishShutdown", safety)

    def test_acquisition_constants_and_shutdown(self):
        header = self.source("include/max86141_runner.h")
        runner = self.source("src/max86141_runner.cpp")
        for name, value in {"SPI_CLOCK_HZ": "1000000", "CAPTURE_MS": "2000",
                            "POLL_MS": "10", "SETTLE_MS": "250",
                            "RESET_TIMEOUT_MS": "20", "TEMPERATURE_TIMEOUT_MS": "100",
                            "LED_PA": "0x08"}.items():
            self.assertRegex(header, rf"\b{name}\s*=\s*{value}(?:UL|U)?\s*;")
        for value in ("SampleRate::Sps25", "IntegrationTime::Us117_3", "LedSettling::Us12",
                      "LedRange::Milliamp31", "DigitalFilter::CDM", "expectedTag(1)",
                      "expectedTag(2)", "device_.configure(config, true)", "assessCapture(stats)",
                      "device_.setShutdown(true)", "finishShutdown(out)", "device_.softReset(RESET_TIMEOUT_MS)",
                      "device_.measureTemperature(temperature, TEMPERATURE_TIMEOUT_MS)"):
            self.assertIn(value, runner)
        self.assertRegex(header, r"MAX86141FifoItem\s+items_\[128\]")
        self.assertIn("config.sequence[0]", runner)
        self.assertIn("config.ledCurrent[led - 1] = LED_PA", runner)
        self.assertIn("elapsed_ms,led,wavelength_nm,tag,ppg,value", runner)
        self.assertIn("REG_FIFO_CONFIG_1", runner)
        self.assertIn("REG_LED_RANGE_2", runner)
        self.assertIn("{REG_PPG_CONFIG_1, 0xFF, 0x03}", runner)
        for value in ("{REG_FIFO_CONFIG_1, 0x7F, 0x3F}",
                      "{REG_PPG_CONFIG_2, 0xFF, 0x88}",
                      "{REG_PPG_CONFIG_3, 0xE7, 0x40}",
                      "{REG_SYSTEM_CONTROL, 0x0F, 0x00}",
                      "{REG_INTERRUPT_ENABLE_1, 0xFE, 0x00}",
                      "{REG_INTERRUPT_ENABLE_2, 0x01, 0x00}",
                      "{REG_PHOTODIODE_BIAS, 0x77, 0x00}"):
            self.assertIn(value, runner)
        poll = runner.split("void Max86141Runner::pollStream", 1)[1]
        self.assertIn("now - acquisitionStart_ >= streamDuration_", poll)
        self.assertNotIn("delay(", poll)
        probe = runner.split("bool Max86141Runner::probe", 1)[1].split("bool Max86141Runner::configureLed", 1)[0]
        wake = probe.index("device_.setShutdown(false)")
        self.assertLess(probe.index('if (!resetOk)'), wake)
        self.assertLess(wake, probe.index("device_.measureTemperature"))

    def test_serial_workflow_is_bounded_and_passive(self):
        main = self.source("src/main.cpp")
        self.assertRegex(main, r"PROMPT_TIMEOUT_MS\s*=\s*30000(?:UL)?\s*;")
        self.assertRegex(main, r"char\s+commandBuffer\[64\]")
        self.assertNotRegex(main, r"\bString\b")
        self.assertIn("Serial.begin(115200)", main)
        self.assertIn("runner.pollStream(console)", main)
        self.assertIn("assessOptical(", main)
        self.assertIn("runner.stop(console)", main)
        self.assertIn("parseCommand(commandBuffer)", main)
        self.assertIn("hostWasConnected", main)
        self.assertIn("if (connected) serviceSerial()", main)
        setup = main.split("void setup()", 1)[1].split("void loop()", 1)[0]
        self.assertNotIn("probeWithPower()", setup)
        self.assertNotIn("captureLed(", setup)
        self.assertNotIn("startStream(", setup)

    def test_prompt_aborts_if_shutdown_readback_fails_and_summary_is_separate(self):
        main = self.source("src/main.cpp")
        prompt = main.split("void prompt()", 1)[1].split("void printStats", 1)[0]
        self.assertIn("if (!runner.ready())", prompt)
        self.assertIn("testActive = false", prompt)
        self.assertIn("reset_configuration=%s", main)
        self.assertIn("runner.resetConfigurationPassed()", main)

    def test_active_stream_help_status_use_checked_output_and_silent_abort(self):
        main = self.source("src/main.cpp")
        runner = self.source("src/max86141_runner.cpp")
        self.assertIn("class CheckedSerialOutput : public Print", main)
        self.assertIn("char buffer[256]", main)
        self.assertIn("vsnprintf(buffer, sizeof(buffer)", main)
        self.assertNotRegex(main, r"Serial\.(?:print|println|printf|write)\(")
        self.assertIn("Serial.setTxTimeoutMs(1)", main)
        self.assertNotIn("Serial.setTxTimeoutMs(0)", main)
        writer = main.split("size_t write(const uint8_t *buffer, size_t size)", 1)[1].split("size_t printf", 1)[0]
        self.assertIn("if (failed_) return 0", writer)
        self.assertLess(writer.index("target_.availableForWrite()"), writer.index("target_.write(buffer, size)"))
        self.assertEqual(writer.count("target_.availableForWrite()"), 1)
        self.assertIn("const int available = target_.availableForWrite()", writer)
        self.assertIn("available < static_cast<int>(size)", writer)
        self.assertIn("written != size", writer)
        reject = main.split("size_t reject()", 1)[1].split("Print &target_", 1)[0]
        self.assertNotIn("outputFailure()", reject)
        abort = main.split("void outputFailure() {", 1)[1].split("const char *resultName", 1)[0]
        self.assertIn("testActive = false", abort)
        self.assertIn("runner.abortOutput()", abort)
        self.assertNotRegex(abort, r"(?:Serial|console)\.(?:print|println|printf|write)")
        silent = runner.split("void Max86141Runner::abortOutput()", 1)[1].split("bool Max86141Runner::check", 1)[0]
        self.assertIn("finishShutdown(sink)", silent)
        self.assertIn("streamStats_.acquisitionError = true", silent)
        help_body = main.split("void help()", 1)[1].split("void summary()", 1)[0]
        self.assertIn("console.println(", help_body)
        command_body = main.split("void executeCommand()", 1)[1]
        status_body = command_body.split("case CommandType::STATUS:", 1)[1].split("case CommandType::STOP:", 1)[0]
        self.assertIn("console.printf(", status_body)
        self.assertIn("summary()", status_body)
        probe = main.split("bool probeWithPower()", 1)[1].split("void help()", 1)[0]
        self.assertGreaterEqual(probe.count("console.failed()"), 5)
        loop = main.split("void loop()", 1)[1]
        failed_to_input = loop.split("if (console.failed())", 1)[1].split(
            "if (connected) serviceSerial()", 1)[0]
        self.assertNotIn("return;", failed_to_input)


class ToolSafetyContract(unittest.TestCase):
    def setUp(self):
        self.script = ROOT / "tools/platformio.ps1"
        self.assertTrue(self.script.is_file(), "Missing tools/platformio.ps1")
        self.shell = shutil.which("pwsh") or shutil.which("powershell")
        self.assertIsNotNone(self.shell, "PowerShell required for helper integration tests")
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.log = self.directory / "calls.jsonl"
        # Only the external PlatformIO process is replaced; the helper runs unchanged.
        (self.directory / "pio.cmd").write_text(
            '@echo off\n"' + sys.executable + '" "' + str(self.directory / "fake_pio.py") + '" %*\n',
            encoding="utf-8")
        (self.directory / "fake_pio.py").write_text(
            "import json, os, sys\n"
            "with open(os.environ['PIO_CALL_LOG'], 'a') as f: f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
            "if sys.argv[1:4] == ['device', 'list', '--json-output']:\n"
            "    print(os.environ['PIO_DEVICES'])\n"
            "elif sys.argv[1:3] == ['run', '-e'] and '--target' not in sys.argv:\n"
            "    sys.exit(int(os.environ.get('PIO_BUILD_EXIT', '0')))\n",
            encoding="utf-8")

    def invoke(self, task, port=None, devices=None, build_exit=0):
        env = os.environ.copy()
        env.update(PATH=str(self.directory) + os.pathsep + env.get("PATH", ""),
                   PIO_CALL_LOG=str(self.log), PIO_DEVICES=json.dumps(devices or []),
                   PIO_BUILD_EXIT=str(build_exit))
        command = [self.shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                   str(self.script), "-Task", task]
        if port is not None:
            command.extend(["-Port", port])
        result = subprocess.run(command, capture_output=True, text=True, env=env, timeout=30)
        calls = [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []
        return result, calls

    @staticmethod
    def device(port="COM7", description="USB Serial Device", hwid="USB VID:PID=303A:1001"):
        return {"port": port, "description": description, "hwid": hwid}

    def test_devices_reports_bluetooth_as_unsafe(self):
        result, calls = self.invoke("Devices", devices=[self.device("COM3", "Bluetooth", "BTHENUM\\DEV")])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("unsafe", result.stdout.lower())
        self.assertIn(["device", "list", "--json-output"], calls)

    def test_upload_and_monitor_reject_missing_unknown_bluetooth_and_non_usb(self):
        cases = [(None, []), ("COM8", [self.device()]),
                 ("COM7", [self.device(description="Bluetooth USB", hwid="BTHENUM\\DEV")]),
                 ("COM7", [self.device(description="Serial Port", hwid="ACPI\\PNP0501")]),
                 ("COM", [self.device()])]
        for task in ("Upload", "Monitor"):
            for port, devices in cases:
                with self.subTest(task=task, port=port, devices=devices):
                    if self.log.exists():
                        self.log.unlink()
                    result, calls = self.invoke(task, port, devices)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(any("--target" in call or "monitor" in call for call in calls))

    def test_upload_builds_successfully_before_target(self):
        result, calls = self.invoke("Upload", "COM7", [self.device()])
        self.assertEqual(result.returncode, 0, result.stderr)
        build = ["run", "-e", "max86141_test"]
        upload = ["run", "-e", "max86141_test", "--target", "upload", "--upload-port", "COM7"]
        self.assertIn(build, calls)
        self.assertIn(upload, calls)
        self.assertLess(calls.index(build), calls.index(upload))

    def test_failed_build_never_uploads(self):
        result, calls = self.invoke("Upload", "COM7", [self.device()], build_exit=9)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(["run", "-e", "max86141_test"], calls)
        self.assertFalse(any("--target" in call for call in calls))

    def test_monitor_passes_only_validated_port(self):
        result, calls = self.invoke("Monitor", "COM7", [self.device()])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(["device", "monitor", "-e", "max86141_test", "--port", "COM7"], calls)
        self.assertFalse(any("run" in call for call in calls))

    def test_build_does_not_enumerate_or_select_a_port(self):
        result, calls = self.invoke("Build")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, [["run", "-e", "max86141_test"]])


if __name__ == "__main__":
    unittest.main()
