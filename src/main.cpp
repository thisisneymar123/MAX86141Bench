#include <Arduino.h>
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include "command_parser.h"
#include "max86141_runner.h"
#include "nirs_power.h"
#include "rail_measurement.h"
#include "measurement_usb_guard.h"

namespace {
void outputFailure();

class CheckedSerialOutput : public Print {
 public:
    explicit CheckedSerialOutput(Print &target) : target_(target) {}
    size_t write(uint8_t value) override { return write(&value, 1); }
    size_t write(const uint8_t *buffer, size_t size) override {
        if (failed_) return 0;
        if (target_.availableForWrite() < static_cast<int>(size)) {
            failureKind_ = "capacity";
            failureRequested_ = size;
            failureWritten_ = 0;
            return reject();
        }
        const size_t written = target_.write(buffer, size);
        if (written != size) {
            failureKind_ = "short_write";
            failureRequested_ = size;
            failureWritten_ = written;
            return reject();
        }
        return written;
    }
    size_t printf(const char *format, ...) {
        if (failed_) return 0;
        char buffer[256];
        va_list arguments;
        va_start(arguments, format);
        const int length = vsnprintf(buffer, sizeof(buffer), format, arguments);
        va_end(arguments);
        if (length < 0 || length >= static_cast<int>(sizeof(buffer))) {
            failureKind_ = "format";
            failureRequested_ = length > 0 ? static_cast<size_t>(length) : 0;
            failureWritten_ = 0;
            return reject();
        }
        return write(reinterpret_cast<const uint8_t *>(buffer), static_cast<size_t>(length));
    }
    int availableForWrite() override { return failed_ ? 0 : target_.availableForWrite(); }
    bool failed() const { return failed_; }
    const char *failureKind() const { return failureKind_; }
    size_t failureRequested() const { return failureRequested_; }
    size_t failureWritten() const { return failureWritten_; }
    void resume() {
        failed_ = false;
        failureKind_ = "none";
        failureRequested_ = failureWritten_ = 0;
    }

 private:
    size_t reject() {
        // Cleanup is deliberately deferred until the active sensor/I2C call
        // returns, so power cannot disappear halfway through that call.
        failed_ = true;
        return 0;
    }
    Print &target_;
    bool failed_ = false;
    const char *failureKind_ = "none";
    size_t failureRequested_ = 0;
    size_t failureWritten_ = 0;
};

constexpr uint32_t PROMPT_TIMEOUT_MS = 30000UL;
Max86141Runner runner;
NirsPower nirsPower;
RailMeasurementWindow railMeasurement;
MeasurementUsbGuard measurementUsb;
CheckedSerialOutput console(Serial);
char commandBuffer[64];
size_t commandLength = 0;
bool discardLine = false;
bool previousWasCR = false;
bool hostWasConnected = false;
bool testActive = false;
uint8_t testLed = 1;
uint8_t testStage = 0;
uint32_t promptStart = 0;
CaptureStats stages[3];
AssessmentResult wavelengthResults[3];
bool wavelengthPerformed[3] = {false, false, false};
bool fifoPerformed = false;
bool fifoPassed = true;
bool shuttingDown = false;
bool outputFailureHandled = false;
uint32_t lastFaultPoll = 0;
uint32_t lastMeasurementReport = 0;
const char *measurementOutputFailure = "none";
size_t measurementWriteRequested = 0;
size_t measurementWriteCompleted = 0;

void recordMeasurementEnd(RailMeasurementEnd reason) {
    if (!railMeasurement.active()) return;
    if (reason == RailMeasurementEnd::OUTPUT_BACKPRESSURE) {
        measurementOutputFailure = console.failureKind();
        measurementWriteRequested = console.failureRequested();
        measurementWriteCompleted = console.failureWritten();
    }
    // This is the shutdown-request time, before OFF writes and settling.
    railMeasurement.stop(millis(), reason);
}

void outputFailure() {
    if (shuttingDown || outputFailureHandled) return;
    outputFailureHandled = true;
    shuttingDown = true;
    testActive = false;
    recordMeasurementEnd(console.failed() ? RailMeasurementEnd::OUTPUT_BACKPRESSURE :
                                           RailMeasurementEnd::USB_DISCONNECT);
    if (nirsPower.digitalSupplyConfirmedOn()) runner.abortOutput();
    else runner.endTransport();
    nirsPower.disableLed(nullptr);
    runner.endTransport();
    nirsPower.disableDigital(nullptr);
    runner.invalidateProbe();
    shuttingDown = false;
}

bool powerSafetyCheck(Print *out) {
    if (!nirsPower.powered()) {
        if (out) out->println("FAIL NIRS power rails are not enabled");
        return false;
    }
    if (!nirsPower.checkFault(out)) {
        if (out) out->println("FAIL NIRS_FAULT asserted or unreadable; shutting down");
        return false;
    }
    return true;
}

bool powerOff(Print *out, RailMeasurementEnd reason = RailMeasurementEnd::COMMAND_ABORT) {
    if (shuttingDown) return false;
    shuttingDown = true;
    testActive = false;
    recordMeasurementEnd(reason);
    if (runner.transportStarted()) {
        if (nirsPower.digitalSupplyConfirmedOn()) {
            if (out) runner.stop(*out);
            else runner.abortOutput();
        } else {
            runner.endTransport();
        }
    }
    const bool ledOff = nirsPower.disableLed(out);
    runner.endTransport();
    const bool digitalOff = nirsPower.disableDigital(out);
    runner.invalidateProbe();
    if (out && (!ledOff || !digitalOff))
        out->println("FAIL POWER OFF UNCONFIRMED; disconnect power");
    shuttingDown = false;
    return ledOff && digitalOff;
}

bool passiveRailHealth(Print *out) {
    return static_cast<bool>(Serial) && !console.failed() && nirsPower.checkFault(out);
}

bool runCableTest() {
    if (!powerOff(&console)) return false;
    if (console.failed()) { outputFailure(); return false; }
    if (!nirsPower.begin(&console)) {
        powerOff(&console);
        return false;
    }
    if (console.failed()) { outputFailure(); return false; }
    const bool matched = runner.cableLoopback(console, passiveRailHealth);
    const bool disabled = powerOff(&console);
    return matched && disabled;
}

bool probeWithPower() {
    if (runner.transportStarted() || nirsPower.digitalEnabled() || nirsPower.ledEnabled()) {
        if (!powerOff(&console)) return false;
    }
    if (!nirsPower.begin(&console)) {
        if (console.failed()) outputFailure();
        else nirsPower.disable(&console);
        runner.invalidateProbe();
        return false;
    }
    if (console.failed()) { outputFailure(); return false; }
    if (!nirsPower.snapshot(console, "en_low") ||
        !runner.diagnosePassivePins(console, "en_low", 5000, passiveRailHealth)) {
        powerOff(&console);
        return false;
    }
    if (console.failed()) { outputFailure(); return false; }
    if (!nirsPower.enableDigital(&console)) {
        if (console.failed()) outputFailure();
        else nirsPower.disable(&console);
        runner.invalidateProbe();
        return false;
    }
    if (console.failed()) { outputFailure(); return false; }
    if (!nirsPower.snapshot(console, "P03_high") ||
        !runner.diagnosePassivePins(console, "P03_high", 0, passiveRailHealth)) {
        powerOff(&console);
        return false;
    }
    if (console.failed()) { outputFailure(); return false; }
    if (!runner.beginTransport(console)) {
        powerOff(&console);
        return false;
    }
    if (console.failed()) { outputFailure(); return false; }
    if (!nirsPower.checkFault(&console) || !nirsPower.digitalSupplyConfirmedOn() ||
        !runner.diagnoseMiso(console, "3V3D_only") || !nirsPower.checkFault(&console)) {
        powerOff(&console);
        return false;
    }
    if (console.failed()) { outputFailure(); return false; }
    if (!nirsPower.enableLed(&console)) {
        powerOff(&console);
        return false;
    }
    if (console.failed()) { outputFailure(); return false; }
    if (!nirsPower.snapshot(console, "P02_P03_high") ||
        !runner.diagnoseMiso(console, "both_rails") || !nirsPower.checkFault(&console)) {
        powerOff(&console);
        return false;
    }
    if (console.failed()) { outputFailure(); return false; }
    if (!runner.probe(console)) {
        powerOff(&console);
        return false;
    }
    if (console.failed()) { outputFailure(); return false; }
    if (!nirsPower.checkFault(&console)) {
        powerOff(&console);
        return false;
    }
    return true;
}

const char *resultName(AssessmentResult result) {
    return result == AssessmentResult::PASS ? "PASS" : result == AssessmentResult::WARN ? "WARN" : "FAIL";
}

void help() {
    console.println("Commands: probe | idcheck | test | next | stream <1|2|3> [seconds] | cable | rails [seconds] | stop | status | help");
    console.println("stream defaults to 10 seconds; maximum 60 seconds.");
    console.println("rails defaults to 30 seconds; maximum 60 seconds; power measurement only, no SPI/LED configuration.");
}

void summary() {
    delay(2);
    console.printf("SUMMARY digital=%s reset_configuration=%s FIFO=%s\n", runner.digitalPassed() ? "PASS" : "FAIL/NOT_VERIFIED",
                  runner.resetConfigurationPassed() ? "PASS" : "FAIL/NOT_VERIFIED",
                  !fifoPerformed ? "NOT_PERFORMED" : fifoPassed ? "PASS" : "FAIL");
    for (uint8_t i = 0; i < 3; ++i) {
        delay(2);
        console.printf("SUMMARY LED%u %u nm optical=%s\n", i + 1, Max86141Runner::wavelength(i + 1),
                      wavelengthPerformed[i] ? resultName(wavelengthResults[i]) : "USER_CHECK/NOT_PERFORMED");
    }
}

void cancel(const char *reason, RailMeasurementEnd end = RailMeasurementEnd::COMMAND_ABORT) {
    testActive = false;
    console.print("CANCEL ");
    console.println(reason);
    powerOff(&console, end);
}

bool reportRailMeasurement() {
    if (!railMeasurement.active()) return false;
    // The meter-only loop confirms a sustained USB loss before cutting power.
    // Do not write while the raw HWCDC status is temporarily false.
    if (!static_cast<bool>(Serial)) return true;
    if (console.failed()) { outputFailure(); return false; }
    if (!nirsPower.checkFault(&console)) {
        powerOff(&console, RailMeasurementEnd::POWER_FAULT);
        return false;
    }
    if (!static_cast<bool>(Serial)) return true;
    const uint32_t now = millis();
    console.printf("MEASURE rails ON elapsed_ms=%lu remaining_ms=%lu en3=%u en5=%u voltage_unmeasured=1\n",
                   static_cast<unsigned long>(railMeasurement.elapsedMs(now)),
                   static_cast<unsigned long>(railMeasurement.remainingMs(now)),
                   static_cast<unsigned>(nirsPower.digitalEnabled()),
                   static_cast<unsigned>(nirsPower.ledEnabled()));
    lastMeasurementReport = now;
    return !console.failed();
}

void reportMeasurementEnd() {
    if (railMeasurement.endReason() == RailMeasurementEnd::NONE) return;
    console.printf("MEASURE ended reason=%s elapsed_ms=%lu requested_ms=%lu out_error=%s req=%u wrote=%u usb_short=%lu usb_gap_ms=%lu\n",
                   railMeasurementEndName(railMeasurement.endReason()),
                   static_cast<unsigned long>(railMeasurement.elapsedMs(millis())),
                   static_cast<unsigned long>(railMeasurement.requestedMs()),
                   measurementOutputFailure, static_cast<unsigned>(measurementWriteRequested),
                   static_cast<unsigned>(measurementWriteCompleted),
                   static_cast<unsigned long>(measurementUsb.shortLossCount()),
                   static_cast<unsigned long>(measurementUsb.longestLossMs()));
}

bool startRailMeasurement(uint8_t seconds) {
    if (!powerOff(&console)) return false;
    if (console.failed()) { outputFailure(); return false; }
    if (!nirsPower.begin(&console) || !passiveRailHealth(&console)) {
        powerOff(&console);
        return false;
    }
    // Start the deadline before enabling either rail; no SPI is initialized.
    if (!railMeasurement.start(millis(), seconds)) return false;
    measurementUsb.reset();
    lastMeasurementReport = millis() - 5000UL;
    measurementOutputFailure = "none";
    measurementWriteRequested = measurementWriteCompleted = 0;
    if (railMeasurement.expired(millis()) ||
        !nirsPower.enableDigital(&console) || !passiveRailHealth(&console) ||
        railMeasurement.expired(millis()) ||
        !nirsPower.enableLed(&console) || !passiveRailHealth(&console) ||
        railMeasurement.expired(millis()) ||
        !nirsPower.snapshot(console, "meter_window") || railMeasurement.expired(millis())) {
        const RailMeasurementEnd reason = (nirsPower.faultLatched() || !nirsPower.ready()) ?
            RailMeasurementEnd::POWER_FAULT : console.failed() ? RailMeasurementEnd::OUTPUT_BACKPRESSURE :
            !static_cast<bool>(Serial) ? RailMeasurementEnd::USB_DISCONNECT : RailMeasurementEnd::START_FAILED;
        powerOff(&console, reason);
        return false;
    }
    // Keep each reporting phase below the USB TX ring capacity.
    delay(2);
    if (!reportRailMeasurement()) {
        if (console.failed()) outputFailure();
        return false;
    }
    if (console.failed()) { outputFailure(); return false; }
    return true;
}

bool idCheckHealth(Print *out) {
    return !railMeasurement.expired(millis()) && static_cast<bool>(Serial) &&
           !console.failed() && powerSafetyCheck(out);
}

bool runReadOnlyIdCheck() {
    if (runner.transportStarted() || nirsPower.digitalEnabled() || nirsPower.ledEnabled()) {
        console.println("IDCHECK refused: rails/transport active; use stop, then retry from power OFF");
        return false;
    }
    console.println("IDCHECK GPIO-only FF:FF:00 reads; no SPIClass, register writes or LED configuration");
    if (console.failed()) { outputFailure(); return false; }
    // Let the bounded USB transmit buffer drain between diagnostic phases.
    delay(2);
    if (!startRailMeasurement(5)) return false;
    delay(2);
    const bool readable = !console.failed() && runner.diagnoseGpioId(console, idCheckHealth);
    const RailMeasurementEnd end = (nirsPower.faultLatched() || !nirsPower.ready()) ?
        RailMeasurementEnd::POWER_FAULT : console.failed() ? RailMeasurementEnd::OUTPUT_BACKPRESSURE :
        !static_cast<bool>(Serial) ? RailMeasurementEnd::USB_DISCONNECT : RailMeasurementEnd::DIAGNOSTIC_COMPLETE;
    const bool disabled = powerOff(&console, end);
    return readable && disabled;
}

void prompt() {
    // Every interactive wait begins only after the explicit shutdown request.
    if (!powerSafetyCheck(&console) || !runner.stop(console)) {
        testActive = false;
        powerOff(&console);
        console.println("CANCEL shutdown or power verification failed; repeat probe before test");
        return;
    }
    if (!runner.ready()) {
        testActive = false;
        powerOff(&console);
        console.println("CANCEL shutdown verification failed; repeat probe before test");
        return;
    }
    console.printf("LED%u %u nm %s: ", testLed, Max86141Runner::wavelength(testLed),
                  testStage == 0 ? "D1" : testStage == 1 ? "R" : "D2");
    console.println(testStage == 1 ? "matte white paper 10 mm (+/-2 mm); enter next within 30 s" :
                                  "opaque cover; enter next within 30 s");
    promptStart = millis();
}

void printStats(const char *stage, uint8_t channel, const SampleStats &stats) {
    console.printf("%s PPG%u n=%lu min=%lu max=%lu mean=%.3f span=%lu sd=%.3f zero=%lu full=%lu\n",
        stage, channel, static_cast<unsigned long>(stats.count), static_cast<unsigned long>(stats.min),
        static_cast<unsigned long>(stats.max), stats.mean, static_cast<unsigned long>(stats.max - stats.min),
        stats.standardDeviation(), static_cast<unsigned long>(stats.zeroCount), static_cast<unsigned long>(stats.fullScaleCount));
}

void printChannel(uint8_t channel, const ChannelOpticalAssessment &assessment,
                  const SampleStats &dark1, const SampleStats &dark2) {
    console.printf("PPG%u %s dark=%.3f reflected=%.3f delta=%.3f threshold=%.3f D1_D2=%.3f dark_noise=%.3f\n",
        channel, assessment.response == OpticalResponse::RESPONSE_DETECTED ? "RESPONSE_DETECTED" : "USER_CHECK",
        assessment.darkMean, assessment.reflectedMean, assessment.difference, assessment.threshold,
        fabs(dark1.mean - dark2.mean), fmax(dark1.standardDeviation(), dark2.standardDeviation()));
}

void nextStage() {
    if (!testActive) { cancel("next requires an active test"); return; }
    if (!nirsPower.checkFault(&console)) {
        fifoPassed = false;
        cancel("NIRS power fault before capture");
        summary();
        return;
    }
    fifoPerformed = true;
    if (!runner.captureLed(testLed, stages[testStage], console)) {
        fifoPassed = false;
        cancel("capture failed");
        summary();
        return;
    }
    if (!nirsPower.checkFault(&console)) {
        fifoPassed = false;
        cancel("NIRS power fault after capture");
        summary();
        return;
    }
    const char *name = testStage == 0 ? "D1" : testStage == 1 ? "R" : "D2";
    printStats(name, 1, stages[testStage].ppg1);
    printStats(name, 2, stages[testStage].ppg2);
    if (testStage < 2) {
        ++testStage;
        prompt();
        return;
    }
    const OpticalAssessment optical = assessOptical(stages[0], stages[1], stages[2]);
    wavelengthPerformed[testLed - 1] = true;
    wavelengthResults[testLed - 1] = optical.result;
    printChannel(1, optical.ppg1, stages[0].ppg1, stages[2].ppg1);
    printChannel(2, optical.ppg2, stages[0].ppg2, stages[2].ppg2);
    console.printf("%s LED%u %u nm\n", resultName(optical.result), testLed, Max86141Runner::wavelength(testLed));
    if (optical.reflected.issues & (CAPTURE_RAIL_PPG1 | CAPTURE_RAIL_PPG2))
        console.println("WARN zero/full scale >=95%; check optical placement, supply, ADC range and LED routing");
    if (optical.result != AssessmentResult::PASS)
        console.println("USER_CHECK repeat optical placement; no response alone does not prove a board fault");
    if (testLed < 3) {
        ++testLed;
        testStage = 0;
        prompt();
        return;
    }
    testActive = false;
    summary();
    powerOff(&console);
}

void executeCommand() {
    console.resume();
    outputFailureHandled = false;
    const ParsedCommand command = parseCommand(commandBuffer);
    if (command.error != ParseError::NONE) {
        cancel("malformed command");
        return;
    }
    const bool busy = testActive || runner.streaming() || railMeasurement.active();
    if (busy && (command.type == CommandType::PROBE || command.type == CommandType::TEST ||
                 command.type == CommandType::STREAM || command.type == CommandType::CABLE ||
                 command.type == CommandType::RAILS || command.type == CommandType::IDCHECK)) {
        cancel("busy; issue a new command after shutdown");
        return;
    }
    switch (command.type) {
        case CommandType::HELP: help(); break;
        case CommandType::STATUS:
            if (railMeasurement.active()) {
                reportRailMeasurement();
                break;
            }
            reportMeasurementEnd();
            delay(2);
            console.printf("status=%s workflow=%s LED=%u stage=%u\n", runner.lastStatus(),
                          railMeasurement.active() ? "rails" : testActive ? "waiting" :
                          runner.streaming() ? "stream" : "idle", testLed, testStage);
            delay(2);
            nirsPower.printStatus(console);
            summary();
            break;
        case CommandType::STOP: cancel("stop command", RailMeasurementEnd::STOP_REQUESTED); break;
        case CommandType::PROBE: probeWithPower(); break;
        case CommandType::CABLE: runCableTest(); break;
        case CommandType::RAILS: startRailMeasurement(command.seconds); break;
        case CommandType::IDCHECK: runReadOnlyIdCheck(); break;
        case CommandType::TEST:
            if (!runner.ready() || !powerSafetyCheck(&console)) {
                cancel("successful healthy probe required before test");
                break;
            }
            testActive = true;
            testLed = 1;
            testStage = 0;
            fifoPerformed = false;
            fifoPassed = true;
            for (uint8_t i = 0; i < 3; ++i) wavelengthPerformed[i] = false;
            prompt();
            break;
        case CommandType::NEXT: nextStage(); break;
        case CommandType::STREAM:
            if (!runner.ready() || !powerSafetyCheck(&console) ||
                !runner.startStream(command.led, command.seconds, console))
                cancel("stream start failed");
            break;
        default: cancel("invalid command"); break;
    }
    if (console.failed()) outputFailure();
}

void serviceSerial() {
    // Bound input work so a continuous incoming stream cannot starve FIFO polls.
    for (uint8_t budget = 0; budget < 64 && Serial.available(); ++budget) {
        const char character = static_cast<char>(Serial.read());
        if (character == '\n' && previousWasCR) { previousWasCR = false; continue; }
        previousWasCR = character == '\r';
        if (character == '\r' || character == '\n') {
            if (!discardLine) {
                commandBuffer[commandLength] = '\0';
                executeCommand();
            }
            commandLength = 0;
            discardLine = false;
        } else if (!discardLine) {
            if ((character < 0x20 && character != '\t') || character > 0x7E ||
                commandLength >= sizeof(commandBuffer) - 1) {
                discardLine = true;
                commandLength = 0;
                cancel("command buffer overflow/invalid byte");
            } else {
                commandBuffer[commandLength++] = character;
            }
        }
    }
}

void pollStreamAndPower() {
    const bool wasStreaming = runner.streaming();
    runner.pollStream(console);
    if (wasStreaming && !runner.streaming()) powerOff(&console);
}

void pollIdlePowerFault() {
    if (!nirsPower.powered() || millis() - lastFaultPoll < Max86141Runner::POLL_MS) return;
    lastFaultPoll = millis();
    if (!nirsPower.checkFault(&console)) {
        console.println("FAIL NIRS_FAULT asserted or unreadable; shutting down");
        powerOff(&console, RailMeasurementEnd::POWER_FAULT);
    }
}

void pollRailMeasurement() {
    if (!railMeasurement.active()) return;
    const uint32_t now = millis();
    if (railMeasurement.expired(now)) {
        powerOff(&console, RailMeasurementEnd::TIMEOUT);
        reportMeasurementEnd();
    } else if (now - lastMeasurementReport >= 5000UL) {
        reportRailMeasurement();
    }
}
} // namespace

void setup() {
    Serial.begin(115200);
    // A positive bounded fallback also avoids HWCDC's zero-timeout tries--
    // underflow if another writer unexpectedly races the capacity check.
    Serial.setTxTimeoutMs(1);
    runner.setSafetyCheck(powerSafetyCheck);
    // Force both TPS2553 enable outputs low before waiting for a USB host. No
    // SPI traffic is allowed until the 3V3D rail has been deliberately enabled.
    runner.endTransport();
    nirsPower.begin(nullptr);
    const uint32_t start = millis();
    while (!Serial && millis() - start < 1500) delay(1);
    hostWasConnected = static_cast<bool>(Serial);
    console.println("SAFETY: confirm cable and rails before test: VDD_ANA/VDD_DIG 1.7-2.0 V; VLED 3.1-5.5 V.");
    console.println("No LED auto-start. NIRS_DRDY GPIO18 is diagnostic only. Confirm 660/770/850 nm routing physically.");
    help();
    console.println("Automatic probe disabled; no sensor power-on is requested at boot.");
    if (console.failed()) outputFailure();
}

void loop() {
    const bool connected = static_cast<bool>(Serial);
    const bool meterOnly = railMeasurement.active() && !runner.transportStarted() &&
                           !runner.streaming() && !testActive;
    const bool disconnected = meterOnly ? !measurementUsb.observe(connected, millis()) :
                                         hostWasConnected && !connected;
    if (disconnected) {
        outputFailure();
        commandLength = 0;
        discardLine = previousWasCR = false;
    }
    hostWasConnected = connected;
    pollRailMeasurement();
    if (testActive && millis() - promptStart >= PROMPT_TIMEOUT_MS) {
        cancel("30 second prompt timeout");
        summary();
    }
    pollStreamAndPower();
    if (console.failed()) {
        outputFailure();
    }
    if (connected) serviceSerial();
    pollRailMeasurement();
    pollStreamAndPower();
    pollIdlePowerFault();
    if (console.failed()) outputFailure();
    delay(1);
}
