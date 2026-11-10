#include "max86141_runner.h"
#include "board_pins.h"
#include "gpio_spi_id.h"
#include "driver/gpio.h"
#include "soc/gpio_reg.h"
#include "soc/io_mux_reg.h"
#include "soc/soc.h"
#include <stdio.h>
#include <stdarg.h>
#include <string.h>

using namespace max86141;

namespace {
class DiscardOutput : public Print {
 public:
    size_t write(uint8_t) override { return 1; }
    size_t write(const uint8_t *, size_t size) override { return size; }
};

class GpioIdPort {
 public:
    void cs(bool high) { drive(NIRS_CS, high); }
    void clock(bool high) { drive(SENSOR_SCLK, high); }
    void mosi(bool high) { drive(SENSOR_MOSI, high); }
    void waitUs(uint16_t duration) { delayMicroseconds(duration); }
    bool miso() { return digitalRead(SENSOR_MISO) == HIGH; }
    void resetCheck() { valid_ = true; }
    bool valid() const { return valid_; }

 private:
    void drive(uint8_t pin, bool high) {
        digitalWrite(pin, high ? HIGH : LOW);
        if ((digitalRead(pin) == HIGH) != high) valid_ = false;
    }
    bool valid_ = true;
};
}

Max86141Runner::Max86141Runner() : spi_(FSPI), device_(NIRS_CS, spi_, SPI_CLOCK_HZ) {}

void Max86141Runner::notifyFailure(const char *kind, const char *site, const char *detail,
                                  int available, size_t requested, size_t written) {
    if (failureObserver_) failureObserver_(kind, site, detail, available, requested, written);
}

void Max86141Runner::resetDiagnosticCounters() {
    streamStats_ = CaptureStats{};
    txAcceptedRows_ = 0;
    diagnosticLed_ = 0;
    diagnosticAcquisitionStarted_ = false;
    streamDuration_ = 0;
}

StreamDiagnosticSnapshot Max86141Runner::diagnosticSnapshot(uint32_t now) const {
    StreamDiagnosticSnapshot event;
    event.atMs = now;
    event.detail = lastStatus_;
    event.ready = probePassed_;
    event.transport = transportStarted_;
    event.streaming = streaming_;
    event.settling = streaming_ && streamSettling_;
    event.led = diagnosticLed_;
    event.elapsedMs = diagnosticAcquisitionStarted_ ? now - acquisitionStart_ : 0;
    event.durationMs = streamDuration_;
    event.count1 = streamStats_.ppg1.count;
    event.count2 = streamStats_.ppg2.count;
    event.txAcceptedRows = txAcceptedRows_;
    event.overflow = streamStats_.fifoOverflowCount;
    event.invalidTags = streamStats_.invalidTagCount;
    event.acquisitionError = streamStats_.acquisitionError;
    return event;
}

uint16_t Max86141Runner::wavelength(uint8_t led) {
    static const uint16_t wavelengths[] = {0, 660, 770, 850};
    return led <= 3 ? wavelengths[led] : 0;
}

void Max86141Runner::resetAnalogStatus() {
    ++analogRun_;
    analogPolls_ = analogAlcOverflow_ = analogLedCompliance_ = analogVddOutOfRange_ = 0;
    analogStatus1_ = analogStatus2_ = analogAlarmMask_ = 0;
    analogMonitoring_ = true;
    analogFinal_ = analogReadFailed_ = false;
}

bool Max86141Runner::cacheAnalogStatus() {
    if (!transportStarted_ || !device_.initialized()) {
        analogReadFailed_ = true;
        return false;
    }
    uint8_t first = 0, second = 0;
    const Status firstResult = device_.readRegister(REG_INTERRUPT_STATUS_1, first);
    const Status secondResult = device_.readRegister(REG_INTERRUPT_STATUS_2, second);
    ++analogPolls_;
    // Both status registers clear on read. Preserve even the baseline and the
    // final pre-shutdown read; never replace this latch with a diagnostic read.
    analogStatus1_ |= first;
    analogStatus2_ |= second;
    analogAlarmMask_ |= first & (INT_ALC_OVERFLOW | INT_LED_COMPLIANCE | INT_VDD_OUT_OF_RANGE);
    if (first & INT_ALC_OVERFLOW) ++analogAlcOverflow_;
    if (first & INT_LED_COMPLIANCE) ++analogLedCompliance_;
    if (first & INT_VDD_OUT_OF_RANGE) ++analogVddOutOfRange_;
    if (firstResult != Status::Ok || secondResult != Status::Ok) analogReadFailed_ = true;
    return !analogReadFailed_ && analogAlarmMask_ == 0;
}

bool Max86141Runner::pollAnalogStatus(Print &out) {
    if (!analogMonitoring_) return true;
    if (cacheAnalogStatus()) return true;
    streamStats_.acquisitionError = true;
    return fail(analogReadFailed_ ? "AFE status read failed" : "AFE analog alarm", out);
}

void Max86141Runner::printAnalogStatus(Print &out) const {
    out.printf("AFE_STATUS run=%lu final=%u polls=%lu status1_or=0x%02X status2_or=0x%02X alarm_mask=0x%02X\n",
               static_cast<unsigned long>(analogRun_), analogFinal_,
               static_cast<unsigned long>(analogPolls_), analogStatus1_, analogStatus2_, analogAlarmMask_);
    delay(2);
    out.printf("AFE_STATUS run=%lu alc_ovf=%lu led_comp=%lu vdd_oor=%lu\n",
               static_cast<unsigned long>(analogRun_), static_cast<unsigned long>(analogAlcOverflow_),
               static_cast<unsigned long>(analogLedCompliance_), static_cast<unsigned long>(analogVddOutOfRange_));
}

bool Max86141Runner::finishShutdown(Print &out, ShutdownVerification verification) {
    temperatureEnabled_ = temperaturePending_ = false;
    if (analogMonitoring_) {
        analogMonitoring_ = false;
        analogFinal_ = true;
        if (!cacheAnalogStatus()) {
            notifyFailure("runner_failure", "afe_shutdown", analogReadFailed_ ?
                          "AFE status read failed" : "AFE analog alarm");
            streamStats_.acquisitionError = true;
            lastSucceeded_ = probePassed_ = false;
            lastStatus_ = analogReadFailed_ ? "AFE status read failed" : "AFE analog alarm";
        }
    }
    streaming_ = false;
    wearSyncPending_ = false;
    fullSync_ = FullFrameSync{};
    fullSyncStart_ = 0;
    activeLed_ = 0;
    if (!transportStarted_) return true;
    if (verification == ShutdownVerification::RequestOnly) {
        requestShutdown();
        out.println("SHUTDOWN request only; unverified before sensor 1V8");
        return true;
    }
    // setShutdown requires successful identification. Still request shutdown on
    // a wrong/absent part with a raw transaction, without trusting its identity.
    MAX86141Status status = device_.setShutdown(true);
    if (transportStarted_ && status == Status::NotInitialized) {
        requestShutdown();
        return true; // Request only: communication cannot be confirmed here.
    }
    if (status != Status::Ok) {
        notifyFailure("shutdown_failure", "shutdown_write", MAX86141::statusString(status));
        lastSucceeded_ = false;
        probePassed_ = false;
        lastStatus_ = "shutdown request failed";
        out.println("FAIL shutdown request; power off and inspect wiring");
        return false;
    }
    uint8_t actual = 0;
    status = device_.readRegister(REG_SYSTEM_CONTROL, actual);
    if (status != Status::Ok || !(actual & SYSTEM_SHUTDOWN)) {
        notifyFailure("shutdown_failure", "shutdown_readback", "shutdown readback failed");
        lastSucceeded_ = false;
        probePassed_ = false;
        lastStatus_ = "shutdown readback failed";
        out.println("FAIL shutdown readback; power off and inspect wiring");
        return false;
    }
    return true;
}

void Max86141Runner::requestShutdown() {
    spi_.beginTransaction(SPISettings(SPI_CLOCK_HZ, MSBFIRST, SPI_MODE0));
    digitalWrite(NIRS_CS, LOW);
    spi_.transfer(REG_SYSTEM_CONTROL);
    spi_.transfer(SPI_WRITE_COMMAND);
    spi_.transfer(SYSTEM_SHUTDOWN);
    digitalWrite(NIRS_CS, HIGH);
    spi_.endTransaction();
}

bool Max86141Runner::safetyOk(Print &out) {
    if (!safetyCheck_ || safetyCheck_(&out)) return true;
    notifyFailure("power_safety", "runner_safety", "NIRS power safety check failed");
    lastStatus_ = "NIRS power safety check failed";
    lastSucceeded_ = false;
    probePassed_ = false;
    streaming_ = false;
    return false;
}

uint8_t Max86141Runner::diagnosticPartRead(uint32_t clockHz, uint8_t command) {
    spi_.beginTransaction(SPISettings(clockHz, MSBFIRST, SPI_MODE0));
    digitalWrite(NIRS_CS, LOW);
    spi_.transfer(REG_PART_ID);
    spi_.transfer(command);
    const uint8_t part = spi_.transfer(0x00);
    digitalWrite(NIRS_CS, HIGH);
    spi_.endTransaction();
    return part;
}

bool Max86141Runner::diagnoseGpioId(Print &out, SafetyCheck health) {
    if (transportStarted_ || streaming_ || !health || !health(&out)) return false;
    digitalWrite(PPG_CS, HIGH);
    digitalWrite(ECG_CS, HIGH);
    pinMode(PPG_CS, OUTPUT);
    pinMode(ECG_CS, OUTPUT);
    digitalWrite(NIRS_CS, HIGH);
    pinMode(NIRS_CS, OUTPUT);
    digitalWrite(SENSOR_SCLK, LOW);
    digitalWrite(SENSOR_MOSI, LOW);
    pinMode(SENSOR_SCLK, OUTPUT);
    pinMode(SENSOR_MOSI, OUTPUT);
    pinMode(SENSOR_MISO, INPUT);
    if (digitalRead(NIRS_CS) != HIGH) {
        endTransport();
        return fail("IDCHECK CS cannot be driven HIGH", out);
    }
    const gpio_num_t misoPin = static_cast<gpio_num_t>(SENSOR_MISO);
    const gpio_pull_mode_t pulls[] = {GPIO_FLOATING, GPIO_PULLUP_ONLY, GPIO_PULLDOWN_ONLY};
    const char *biasNames[] = {"none", "up", "down"};
    const uint16_t halfPeriods[] = {10, 100};
    GpioIdPort port;
    bool healthy = true;
    uint8_t readableGroups = 0;
    for (uint8_t mode = 0; mode < 2 && healthy; ++mode) {
        for (const uint16_t halfPeriod : halfPeriods) {
            if (!healthy) break;
            for (uint8_t bias = 0; bias < 3 && healthy; ++bias) {
                uint8_t matches = 0;
                for (uint8_t trial = 1; trial <= 3 && healthy; ++trial) {
                    healthy = health(&out) && gpio_set_pull_mode(misoPin, pulls[bias]) == ESP_OK;
                    if (!healthy) break;
                    delayMicroseconds(50);
                    port.resetCheck();
                    const maxdiag::IdRead read = maxdiag::readPartId(port, halfPeriod, mode != 0);
                    healthy = port.valid() && digitalRead(NIRS_CS) == HIGH && health(&out);
                    if (!healthy) break;
                    if (read.part == PART_ID_MAX86141) ++matches;
                    out.printf("IDCHECK gpio mode=%u half_us=%u bias=%s trial=%u rx=%02X,%02X,%02X part=0x%02X\n",
                               mode ? 3 : 0, halfPeriod, biasNames[bias], trial,
                               read.addressRx, read.commandRx, read.part, read.part);
                }
                if (healthy && matches == 3) ++readableGroups;
            }
        }
    }
    const bool restored = gpio_set_pull_mode(misoPin, GPIO_FLOATING) == ESP_OK;
    endTransport();
    if (!healthy || !restored || !health(&out))
        return fail("IDCHECK GPIO/output/power safety check failed", out);
    out.printf("IDCHECK readable_groups=%u/12; diagnostic_only; successful full probe still required\n",
               readableGroups);
    return readableGroups != 0;
}

bool Max86141Runner::cableLoopback(Print &out, SafetyCheck health) {
    if (transportStarted_ || streaming_ || !health) return false;
    pinMode(SENSOR_SCLK, INPUT);
    pinMode(NIRS_CS, INPUT);
    pinMode(SENSOR_MOSI, INPUT);
    pinMode(SENSOR_MISO, INPUT);
    const gpio_num_t mosiPin = static_cast<gpio_num_t>(SENSOR_MOSI);
    const gpio_num_t misoPin = static_cast<gpio_num_t>(SENSOR_MISO);
    const bool misoFloating = gpio_set_pull_mode(misoPin, GPIO_FLOATING) == ESP_OK;
    uint8_t mosiObserved = 0, misoObserved = 0;
    bool healthy = misoFloating;
    const uint8_t pattern = 0x59;
    for (int8_t bit = 7; bit >= 0 && healthy; --bit) {
        const gpio_pull_mode_t mode = (pattern & (1U << bit)) ?
            GPIO_PULLUP_ONLY : GPIO_PULLDOWN_ONLY;
        const gpio_pull_mode_t oppositeMode = (pattern & (1U << bit)) ?
            GPIO_PULLDOWN_ONLY : GPIO_PULLUP_ONLY;
        healthy = gpio_set_pull_mode(mosiPin, mode) == ESP_OK;
        delay(5);
        // Precharge opposite to the steady sender to reject capacitive pickup.
        healthy = healthy && gpio_set_pull_mode(misoPin, oppositeMode) == ESP_OK;
        delay(1);
        const bool floating = gpio_set_pull_mode(misoPin, GPIO_FLOATING) == ESP_OK;
        healthy = healthy && floating;
        delay(5);
        mosiObserved = (mosiObserved << 1) | (digitalRead(SENSOR_MOSI) == HIGH);
        misoObserved = (misoObserved << 1) | (digitalRead(SENSOR_MISO) == HIGH);
        healthy = healthy && health(nullptr);
    }
    const bool mosiRestored = gpio_set_pull_mode(mosiPin, GPIO_FLOATING) == ESP_OK;
    const bool misoRestored = gpio_set_pull_mode(misoPin, GPIO_FLOATING) == ESP_OK;
    if (!healthy || !mosiRestored || !misoRestored || !health(&out)) {
        endTransport();
        return fail("cable input-bias diagnostic API/safety error", out);
    }
    const bool matched = mosiObserved == pattern && misoObserved == pattern;
    out.printf("CABLE expected=0x%02X MOSI=0x%02X MISO=0x%02X %s; signal_loopback_only\n",
               pattern, mosiObserved, misoObserved, matched ? "PASS" : "FAIL");
    return matched;
}

bool Max86141Runner::diagnosticBiasedRead(Print &out) {
    if (!transportStarted_ || streaming_ || !safetyOk(out)) return false;
    const gpio_num_t pin = static_cast<gpio_num_t>(SENSOR_MISO);
    const esp_err_t upResult = gpio_set_pull_mode(pin, GPIO_PULLUP_ONLY);
    delay(1);
    const int upPin = digitalRead(SENSOR_MISO);
    const bool upReady = upResult == ESP_OK && digitalRead(NIRS_CS) == HIGH;
    const uint8_t upRead = upReady ? diagnosticPartRead(100000UL, SPI_READ_COMMAND) : 0;
    const esp_err_t downResult = gpio_set_pull_mode(pin, GPIO_PULLDOWN_ONLY);
    delay(1);
    const int downPin = digitalRead(SENSOR_MISO);
    const bool downReady = downResult == ESP_OK && digitalRead(NIRS_CS) == HIGH;
    const uint8_t downRead = downReady ? diagnosticPartRead(100000UL, SPI_READ_COMMAND) : 0;
    const esp_err_t restoreResult = gpio_set_pull_mode(pin, GPIO_FLOATING);
    if (!upReady || !downReady || restoreResult != ESP_OK || digitalRead(NIRS_CS) != HIGH) {
        endTransport();
        return fail("biased SPI diagnostic API/CS error", out);
    }
    if (!safetyOk(out)) return false;
    out.printf("SPI_BIAS up_pin=%d up_read=0x%02X down_pin=%d down_read=0x%02X; inference_only\n",
               upPin, upRead, downPin, downRead);
    return true;
}

bool Max86141Runner::diagnosePassivePins(Print &out, const char *phase,
                                       uint16_t holdDownMs, SafetyCheck health) {
    if (transportStarted_ || streaming_ || holdDownMs > 5000 || !health) return false;
    pinMode(SENSOR_SCLK, INPUT);
    pinMode(SENSOR_MOSI, INPUT);
    pinMode(NIRS_CS, INPUT);
    pinMode(SENSOR_MISO, INPUT);
    const gpio_num_t csPin = static_cast<gpio_num_t>(NIRS_CS);
    const gpio_num_t misoPin = static_cast<gpio_num_t>(SENSOR_MISO);
    const int csBefore = digitalRead(NIRS_CS);
    // R1 connects CS to sensor 3V3. Only sink weakly here, never pull CS up
    // into a potentially unpowered rail. This is not a voltage measurement.
    const esp_err_t csDownResult = gpio_set_pull_mode(csPin, GPIO_PULLDOWN_ONLY);
    delay(1);
    bool healthy = csDownResult == ESP_OK;
    const uint32_t start = millis();
    while (healthy && millis() - start < holdDownMs) {
        healthy = health(nullptr);
        if (healthy) delay(10);
    }
    const int csDown = digitalRead(NIRS_CS);
    const esp_err_t csRestoreResult = gpio_set_pull_mode(csPin, GPIO_FLOATING);
    delay(5);
    const int csFloating = digitalRead(NIRS_CS);
    const esp_err_t misoUpResult = gpio_set_pull_mode(misoPin, GPIO_PULLUP_ONLY);
    delay(1);
    const int misoUp = digitalRead(SENSOR_MISO);
    const esp_err_t misoDownResult = gpio_set_pull_mode(misoPin, GPIO_PULLDOWN_ONLY);
    delay(1);
    const int misoDown = digitalRead(SENSOR_MISO);
    const esp_err_t misoRestoreResult = gpio_set_pull_mode(misoPin, GPIO_FLOATING);
    if (!healthy || csRestoreResult != ESP_OK || misoUpResult != ESP_OK ||
        misoDownResult != ESP_OK || misoRestoreResult != ESP_OK || !health(&out)) {
        endTransport();
        return fail("passive rail diagnostic API/safety error", out);
    }
    out.printf("PASSIVE phase=%s hold_ms=%u CS_before=%d CS_down=%d CS_float=%d MISO_up=%d MISO_down=%d; inference_only\n",
               phase, holdDownMs, csBefore, csDown, csFloating, misoUp, misoDown);
    return true;
}

bool Max86141Runner::diagnoseMiso(Print &out, const char *phase) {
    if (!transportStarted_ || streaming_) return false;
    const bool csBefore = digitalRead(NIRS_CS) == HIGH;
    const gpio_num_t pin = static_cast<gpio_num_t>(SENSOR_MISO);
    const esp_err_t upResult = gpio_set_pull_mode(pin, GPIO_PULLUP_ONLY);
    delay(1);
    const int up = digitalRead(SENSOR_MISO);
    const esp_err_t downResult = gpio_set_pull_mode(pin, GPIO_PULLDOWN_ONLY);
    delay(1);
    const int down = digitalRead(SENSOR_MISO);
    const esp_err_t restoreResult = gpio_set_pull_mode(pin, GPIO_FLOATING);
    const bool csAfter = digitalRead(NIRS_CS) == HIGH;
    if (upResult != ESP_OK || downResult != ESP_OK || restoreResult != ESP_OK ||
        !csBefore || !csAfter) {
        endTransport();
        return fail("MISO input-bias diagnostic API/CS error", out);
    }
    out.printf("MISO_BIAS phase=%s pullup=%d pulldown=%d restored=input_no_pull; inference_only\n",
               phase, up, down);
    return true;
}

bool Max86141Runner::fail(const char *reason, Print &out) {
    notifyFailure("runner_failure", "runner_fail", reason);
    lastStatus_ = reason;
    lastSucceeded_ = false;
    probePassed_ = false;
    finishShutdown(out);
    out.print("FAIL ");
    out.println(reason);
    return false;
}

void Max86141Runner::abortOutput() {
    DiscardOutput sink;
    streamStats_.acquisitionError = true;
    probePassed_ = lastSucceeded_ = false;
    if (finishShutdown(sink)) lastStatus_ = "serial output backpressure; shutdown requested";
}

bool Max86141Runner::check(MAX86141Status status, Print &out) {
    return status == Status::Ok || fail(MAX86141::statusString(status), out);
}

bool Max86141Runner::beginTransport(Print &out) {
    if (transportStarted_) return finishShutdown(out, ShutdownVerification::RequestOnly);
    digitalWrite(PPG_CS, HIGH);
    digitalWrite(ECG_CS, HIGH);
    digitalWrite(NIRS_CS, HIGH);
    const int csBeforeOutput = digitalRead(NIRS_CS);
    pinMode(PPG_CS, OUTPUT);
    pinMode(ECG_CS, OUTPUT);
    pinMode(NIRS_CS, OUTPUT);
    const int csAfterOutput = digitalRead(NIRS_CS);
    digitalWrite(NIRS_CS, HIGH);
    const int csAfterRewrite = digitalRead(NIRS_CS);
    const int csOutputLatch = (REG_READ(GPIO_OUT_REG) >> NIRS_CS) & 1U;
    const int csOutputEnable = (REG_READ(GPIO_ENABLE_REG) >> NIRS_CS) & 1U;
    const int csOutputSignal = REG_GET_FIELD(GPIO_FUNC17_OUT_SEL_CFG_REG, GPIO_FUNC17_OUT_SEL);
    const int csOutputEnableSelect = REG_GET_FIELD(GPIO_FUNC17_OUT_SEL_CFG_REG, GPIO_FUNC17_OEN_SEL);
    const int csOutputEnableInvert = REG_GET_FIELD(GPIO_FUNC17_OUT_SEL_CFG_REG, GPIO_FUNC17_OEN_INV_SEL);
    const int csMuxFunction = REG_GET_FIELD(IO_MUX_GPIO17_REG, MCU_SEL);
    const int csInputEnabled = REG_GET_FIELD(IO_MUX_GPIO17_REG, FUN_IE);
    const int ppgCsAfterOutput = digitalRead(PPG_CS);
    const int ecgCsAfterOutput = digitalRead(ECG_CS);
    pinMode(NIRS_DRDY, INPUT);
    if (csAfterRewrite != HIGH) {
        pinMode(NIRS_CS, INPUT);
        out.printf("SPI_CS_FAULT input=%d output=%d rewrite=%d latch=%d oe=%d oen_sel=%d oen_inv=%d signal=%d mux=%d ie=%d\n",
                   csBeforeOutput, csAfterOutput, csAfterRewrite, csOutputLatch,
                   csOutputEnable, csOutputEnableSelect, csOutputEnableInvert,
                   csOutputSignal, csMuxFunction, csInputEnabled);
        out.printf("SPI_CS_CONTROL ppg_gpio10=%d ecg_gpio15=%d\n",
                   ppgCsAfterOutput, ecgCsAfterOutput);
        return fail("NIRS_CS GPIO17 cannot be driven HIGH", out);
    }
    // Exercise only host outputs, with CS inactive, before SPI owns the pins.
    const uint8_t drivenPins[] = {SENSOR_SCLK, SENSOR_MOSI};
    const uint8_t levels[] = {LOW, HIGH, LOW};
    uint8_t observed[2] = {};
    for (uint8_t i = 0; i < 2; ++i) {
        digitalWrite(drivenPins[i], LOW);
        pinMode(drivenPins[i], OUTPUT);
        for (const uint8_t level : levels) {
            digitalWrite(drivenPins[i], level);
            delayMicroseconds(2);
            observed[i] = (observed[i] << 1) | (digitalRead(drivenPins[i]) == HIGH);
            if (digitalRead(NIRS_CS) != HIGH) {
                endTransport();
                return fail("CS fell LOW during host GPIO diagnostic", out);
            }
        }
        if (observed[i] != 0x02) {
            endTransport();
            out.printf("GPIO_DRIVE FAIL gpio=%u pattern=0x%02X expected=0x02\n",
                       drivenPins[i], observed[i]);
            return fail("SCLK/MOSI host pin cannot follow output pattern", out);
        }
    }
    // Pinned Arduino 2.0.17 SPIClass::begin returns immediately if already
    // initialized, so the driver's later no-argument begin preserves these pins.
    spi_.begin(SENSOR_SCLK, SENSOR_MISO, SENSOR_MOSI, NIRS_CS);
    digitalWrite(NIRS_CS, HIGH);
    const int csAfterSpiBegin = digitalRead(NIRS_CS);
    if (csAfterSpiBegin != HIGH) {
        spi_.end();
        endTransport();
        return fail("NIRS_CS GPIO17 cannot be driven HIGH after SPI setup", out);
    }
    out.println("GPIO_DRIVE SCLK=010 MOSI=010 CS=HIGH (host side only)");
    out.printf("SPI_CS_STAGE input=%d output=%d rewrite=%d latch=%d oe=%d oen_sel=%d oen_inv=%d signal=%d mux=%d ie=%d spi=%d\n",
               csBeforeOutput, csAfterOutput, csAfterRewrite, csOutputLatch,
               csOutputEnable, csOutputEnableSelect, csOutputEnableInvert,
               csOutputSignal, csMuxFunction, csInputEnabled, csAfterSpiBegin);
    out.printf("SPI_CS_CONTROL ppg_gpio10=%d ecg_gpio15=%d\n",
               ppgCsAfterOutput, ecgCsAfterOutput);
    transportStarted_ = true;
    const bool shutdownOk = finishShutdown(out, ShutdownVerification::RequestOnly);
    out.printf("SPI_CS_STAGE shutdown=%d\n", digitalRead(NIRS_CS));
    return shutdownOk;
}

void Max86141Runner::endTransport() {
    // Without confirmed rails/transport a final status read is unsafe. Leave
    // final=0 rather than manufacture a complete analog evidence record.
    analogMonitoring_ = false;
    temperatureEnabled_ = temperaturePending_ = false;
    streaming_ = false;
    activeLed_ = 0;
    if (transportStarted_) spi_.end();
    transportStarted_ = false;
    pinMode(NIRS_CS, INPUT);
    pinMode(NIRS_DRDY, INPUT);
    pinMode(SENSOR_SCLK, INPUT);
    pinMode(SENSOR_MOSI, INPUT);
    pinMode(SENSOR_MISO, INPUT);
}

void Max86141Runner::invalidateProbe() {
    temperatureEnabled_ = temperaturePending_ = false;
    streaming_ = false;
    probePassed_ = false;
    lastSucceeded_ = false;
    lastStatus_ = "power removed; probe required";
}

bool Max86141Runner::probe(Print &out) {
    probePassed_ = false;
    identityPassed_ = false;
    resetConfigurationPassed_ = false;
    lastSucceeded_ = false;
    if (!transportStarted_) return fail("transport not started", out);
    if (!safetyOk(out)) return false;
    if (!finishShutdown(out)) return false;
    bool identityOk = true;
    for (uint8_t i = 0; i < 3; ++i) {
        uint8_t part = 0;
        const Status status = device_.identify(part);
        out.printf("PART_ID[%u]=0x%02X\n", i + 1, part);
        if (status != Status::Ok || part != PART_ID_MAX86141) identityOk = false;
        if (part == PART_ID_MAX86140) out.println("FAIL MAX86140 detected, not MAX86141");
        if (part == 0x00 || part == 0xFF)
            out.println("FAIL likely power/wiring/CS/MISO fault; cause not confirmed");
    }
    if (!identityOk) {
        const uint8_t slowFf = diagnosticPartRead(100000UL, SPI_READ_COMMAND);
        const uint8_t slow80 = diagnosticPartRead(100000UL, 0x80);
        out.printf("SPI_DIAG mode0_100k cmdFF=0x%02X cmd80=0x%02X CS=%d MISO=%d DRDY=%d\n",
                   slowFf, slow80, digitalRead(NIRS_CS), digitalRead(SENSOR_MISO),
                   digitalRead(NIRS_DRDY));
        if (!diagnosticBiasedRead(out)) return false;
        return fail("PART_ID requires three 0x25 readings", out);
    }
    identityPassed_ = true;
    if (!check(device_.begin(false), out)) return false;
    if (!finishShutdown(out)) return false;
    if (!check(device_.softReset(RESET_TIMEOUT_MS), out)) return false;

    // Hardware reset values, not Configuration constructor defaults (Rev 5).
    const struct { uint8_t reg, mask, reset; } resets[] = {
        {REG_INTERRUPT_ENABLE_1, 0xFE, 0x00}, {REG_INTERRUPT_ENABLE_2, 0x01, 0x00},
        {REG_FIFO_CONFIG_1, 0x7F, 0x3F}, {REG_FIFO_CONFIG_2, 0x1E, 0x00},
        {REG_SYSTEM_CONTROL, 0x0F, 0x00},
        {REG_PPG_SYNC_CONTROL, 0x9F, 0x00},
        {REG_PPG_CONFIG_1, 0xFF, 0x03}, {REG_PPG_CONFIG_2, 0xFF, 0x88},
        {REG_PPG_CONFIG_3, 0xE7, 0x40},
        {REG_PHOTODIODE_BIAS, 0x77, 0x00},
        {REG_LED_SEQUENCE_1, 0xFF, 0x00}, {REG_LED_SEQUENCE_2, 0xFF, 0x00},
        {REG_LED_SEQUENCE_3, 0xFF, 0x00},
        {REG_LED1_PA, 0xFF, 0x00}, {REG_LED2_PA, 0xFF, 0x00},
        {REG_LED3_PA, 0xFF, 0x00}, {REG_LED4_PA, 0xFF, 0x00},
        {REG_LED5_PA, 0xFF, 0x00}, {REG_LED6_PA, 0xFF, 0x00},
        {REG_LED_PILOT_PA, 0xFF, 0x00},
        {REG_LED_RANGE_1, 0x3F, 0x00}, {REG_LED_RANGE_2, 0x3F, 0x00}
    };
    bool resetOk = true;
    for (const auto &entry : resets) {
        uint8_t value = 0;
        if (!check(device_.readRegister(entry.reg, value), out)) return false;
        if ((value & entry.mask) != entry.reset) {
            resetOk = false;
            out.printf("FAIL reset reg=0x%02X mask=0x%02X expected=0x%02X actual=0x%02X\n",
                       entry.reg, entry.mask, entry.reset, value);
        }
    }
    if (!resetOk) return fail("reset register mismatch", out);
    resetConfigurationPassed_ = true;
    if (!finishShutdown(out)) return false;
    // SHDN stops the oscillator needed by the temperature conversion. All LED
    // sequences/currents were just verified zero, so this wake cannot light one.
    if (!check(device_.setShutdown(false), out)) return false;
    float temperature = 0;
    if (!check(device_.measureTemperature(temperature, TEMPERATURE_TIMEOUT_MS), out)) return false;
    out.printf("%s die temperature=%.4f C\n", temperature < -40 || temperature > 125 ? "WARN" : "PASS", temperature);
    out.printf("DIAGNOSTIC NIRS_DRDY GPIO18=%d (excluded from PASS)\n", digitalRead(NIRS_DRDY));
    if (!finishShutdown(out)) return false;
    probePassed_ = lastSucceeded_ = true;
    lastStatus_ = "PASS passive identity/reset/configuration";
    out.println(lastStatus_);
    return true;
}

bool Max86141Runner::configureLed(uint8_t led, Print &out, int8_t benchProfile,
                                const AcquisitionParameters *parameters,
                                const FullAcquisitionParameters *full,
                                const HdrParameters *hdr) {
    if (full && !full->valid(led)) return fail(full->validationError(led), out);
    if (hdr && !hdr->valid()) return fail("invalid HDR parameters", out);
    if (!safetyOk(out)) return false;
    if (!finishShutdown(out)) return false;
    if (!probePassed_) return fail("successful probe required", out);
    if (led > 4 && !(led == 5 && hdr)) return fail("invalid acquisition mode", out);
    activeBenchProfile_ = benchProfile;
    fullMode_ = full != nullptr;
    hdrMode_ = hdr != nullptr;
    if (full) fullParameters_ = full->applied(led);
    if (hdr) hdrParameters_ = *hdr;
    resetAnalogStatus();
    if (!pollAnalogStatus(out)) return false;
    const bool dark = led == 0;
    const bool wear = led == 4;
    const bool bench = benchProfile >= 0;
    Configuration config;
    config.singlePpg = false;
    config.lowPower = true;
    config.alcDisabled = false;
    config.addOffset = dark || (bench && benchProfile != static_cast<int8_t>(BenchProfile::Base));
    config.ppg1Range = config.ppg2Range = AdcRange::Microamps16;
    if (bench && benchProfile == static_cast<int8_t>(BenchProfile::Pd2Low))
        config.ppg2Range = AdcRange::Microamps4;
    config.sampleRate = SampleRate::Sps25;
    config.integrationTime = IntegrationTime::Us117_3;
    config.ledSettling = LedSettling::Us12;
    config.digitalFilter = DigitalFilter::CDM;
    config.burstEnabled = false;
    config.timestampEnabled = false;
    config.fifoRollover = false;
    // Rev5 LED_COMP status only asserts when LED_COMPB_EN is enabled, even
    // though this runner polls the latched status without using the INT pin.
    config.interruptEnable1 = INT_ALC_OVERFLOW | INT_LED_COMPLIANCE | INT_VDD_OUT_OF_RANGE;
    config.interruptEnable2 = 0;
    config.pilotCurrent = 0;
    for (uint8_t i = 0; i < 6; ++i) {
        config.sequence[i] = LedSequence::None;
        config.ledCurrent[i] = 0;
        config.ledRange[i] = LedRange::Milliamp31;
    }
    // Keep one exposure for dual-PD FIFO timing even when every emitter is off.
    if (wear) {
        for (uint8_t i = 0; i < 3; ++i) {
            config.sequence[i] = static_cast<LedSequence>(i + 1);
            config.ledCurrent[i] = LED_PA;
            if (bench) config.ledRange[i] = LedRange::Milliamp62;
        }
    } else {
        config.sequence[0] = dark ? LedSequence::Led1 : static_cast<LedSequence>(led);
        if (!dark) config.ledCurrent[led - 1] = LED_PA;
    }
    if (parameters) {
        const AcquisitionParameters applied = parameters->applied(led);
        config.addOffset = applied.addOffset != 0;
        config.ppg1Range = static_cast<AdcRange>(applied.adc1);
        config.ppg2Range = static_cast<AdcRange>(applied.adc2);
        config.integrationTime = static_cast<IntegrationTime>(applied.tint);
        for (uint8_t i = 0; i < 3; ++i) {
            config.ledCurrent[i] = applied.pa[i];
            config.ledRange[i] = applied.ledRangeMa == 62 ? LedRange::Milliamp62 : LedRange::Milliamp31;
        }
    }
    if (full) {
        const FullAcquisitionParameters &p = fullParameters_;
        config.lowPower = p.lowPower();
        config.alcDisabled = p.alcDisabled();
        config.addOffset = p.addOffset();
        config.ppg1Range = static_cast<AdcRange>(p.data[6]);
        config.ppg2Range = static_cast<AdcRange>(p.data[7]);
        config.integrationTime = static_cast<IntegrationTime>(p.data[8]);
        config.sampleRate = static_cast<SampleRate>(p.data[9]);
        config.averaging = static_cast<SampleAverage>(p.data[10]);
        config.ledSettling = static_cast<LedSettling>(p.data[11]);
        config.pd1Bias = static_cast<PhotodiodeBias>(p.data[12]);
        config.pd2Bias = static_cast<PhotodiodeBias>(p.data[13]);
        config.digitalFilter = p.filterFdm() ? DigitalFilter::FDM : DigitalFilter::CDM;
        config.burstEnabled = p.burstEnabled();
        config.burstRate = static_cast<BurstRate>(p.data[15]);
        for (uint8_t i=0; i<3; ++i) {
            config.ledCurrent[i] = p.data[3+i];
            config.ledRange[i] = static_cast<LedRange>(p.data[i]);
        }
    }
    if (hdr) {
        config.addOffset = false;
        config.ppg1Range = static_cast<AdcRange>(hdr->data[8]);
        config.ppg2Range = static_cast<AdcRange>(hdr->data[9]);
        config.averaging = SampleAverage::Avg1;
        // Rev5 Fig9: LED4..6 select the second PA/range bank for the same
        // physical LED1..3 drivers. No external mux or per-frame writes.
        for (uint8_t i=0;i<3;++i) {
            config.sequence[i] = static_cast<LedSequence>(i+1);
            config.sequence[i+3] = static_cast<LedSequence>(i+0xA);
            config.ledCurrent[i] = hdr->data[2+i];
            config.ledCurrent[i+3] = hdr->data[5+i];
            config.ledRange[i] = static_cast<LedRange>(hdr->data[0]);
            config.ledRange[i+3] = static_cast<LedRange>(hdr->data[1]);
        }
    }
    if (!check(device_.configure(config, true), out)) {
        resetConfigurationPassed_ = false;
        return false;
    }
    if (!check(device_.flushFifo(), out)) return false;
    if (!pollAnalogStatus(out)) return false;
    activeLed_ = led;
    nextChannel_ = 1;
    nextWearWord_ = wear ? 6 : 0;
    return true;
}

bool Max86141Runner::printBenchLine(Print &out, const char *format, ...) {
    if (!safetyOk(out)) return false;
    char line[128];
    va_list args;
    va_start(args, format);
    const int length = vsnprintf(line, sizeof(line), format, args);
    va_end(args);
    if (length <= 0 || length >= static_cast<int>(sizeof(line))) {
        notifyFailure("runner_output_format", "bench_metadata", "invalid bench metadata length");
        return fail("serial output backpressure", out);
    }
    const int available = out.availableForWrite();
    if (available < length) {
        notifyFailure("runner_output_capacity", "bench_metadata", "serial output backpressure",
                      available, static_cast<size_t>(length), 0);
        return fail("serial output backpressure", out);
    }
    const size_t written = out.write(reinterpret_cast<const uint8_t *>(line), length);
    if (written != static_cast<size_t>(length)) {
        notifyFailure("runner_output_write", "bench_metadata", "serial output backpressure",
                      available, static_cast<size_t>(length), written);
        return fail("serial output backpressure", out);
    }
    delay(2);
    return true;
}

bool Max86141Runner::printBenchConfiguration(Print &out) {
    static const char *profiles[] = {"base", "offset", "pd2low"};
    const uint8_t ppg1 = activeBenchProfile_ == 0 ? 0x2B : activeBenchProfile_ == 1 ? 0x6B : 0x4B;
    const struct { uint8_t address, expected, mask; } critical[] = {
        {REG_INTERRUPT_ENABLE_1, 0x2A, 0xFE}, {REG_INTERRUPT_ENABLE_2, 0x00, 0x01},
        {REG_FIFO_CONFIG_1, 0x10, 0x7F}, {REG_FIFO_CONFIG_2, 0x00, 0x1E},
        {REG_SYSTEM_CONTROL, 0x04, 0x0F}, {REG_PPG_SYNC_CONTROL, 0x00, 0x9F},
        {REG_PPG_CONFIG_1, ppg1, 0xFF}, {REG_PPG_CONFIG_2, 0x00, 0xFF},
        {REG_PPG_CONFIG_3, 0xC0, 0xE7}, {REG_PHOTODIODE_BIAS, 0x11, 0x77},
        {REG_LED_SEQUENCE_1, 0x21, 0xFF}, {REG_LED_SEQUENCE_2, 0x03, 0xFF},
        {REG_LED_SEQUENCE_3, 0x00, 0xFF},
        {REG_LED1_PA, LED_PA, 0xFF}, {REG_LED2_PA, LED_PA, 0xFF}, {REG_LED3_PA, LED_PA, 0xFF},
        {REG_LED4_PA, 0x00, 0xFF}, {REG_LED5_PA, 0x00, 0xFF}, {REG_LED6_PA, 0x00, 0xFF},
        {REG_LED_PILOT_PA, 0x00, 0xFF}, {REG_LED_RANGE_1, 0x15, 0x3F}, {REG_LED_RANGE_2, 0x00, 0x3F}
    };
    uint8_t actual[sizeof(critical) / sizeof(critical[0])] = {};
    for (size_t i = 0; i < sizeof(critical) / sizeof(critical[0]); ++i) {
        if (!safetyOk(out) || !check(device_.readRegister(critical[i].address, actual[i]), out)) return false;
        if ((actual[i] & critical[i].mask) != critical[i].expected)
            return fail("bench critical register mismatch", out);
    }
    if (!printBenchLine(out, "BENCH_CONFIG protocol=1 run=%lu profile=%s leds=1,2,3 pa=8 range_mA=62\n",
                        static_cast<unsigned long>(analogRun_), profiles[activeBenchProfile_])) return false;
    if (!printBenchLine(out, "BENCH_CONFIG pd1_range_nA=16384 pd2_range_nA=%u offset_counts=%u alc=on\n",
                        activeBenchProfile_ == 2 ? 4096 : 16384, activeBenchProfile_ == 0 ? 0 : 8192)) return false;
    if (!printBenchLine(out, "BENCH_CONFIG sps=25 ppg=2 slots=3 tint_us=117.3 tags=01,07,02,08,03,09\n")) return false;
    for (size_t i = 0; i < sizeof(critical) / sizeof(critical[0]); ++i) {
        if (!printBenchLine(out, "BENCH_REG addr=0x%02X value=0x%02X\n", critical[i].address, actual[i])) return false;
    }
    return pollAnalogStatus(out);
}

bool Max86141Runner::printAcquisitionLine(Print &out, const char *format, ...) {
    if (!safetyOk(out)) return false;
    char line[64];
    va_list args;
    va_start(args, format);
    const int length = vsnprintf(line, sizeof(line), format, args);
    va_end(args);
    if (length <= 0 || length >= static_cast<int>(sizeof(line)))
        return fail("invalid acquisition metadata length", out);
    const int available = out.availableForWrite();
    if (available < length) {
        notifyFailure("runner_output_capacity", "acq_metadata", "serial output backpressure",
                      available, static_cast<size_t>(length), 0);
        return fail("serial output backpressure", out);
    }
    const size_t written = out.write(reinterpret_cast<const uint8_t *>(line), length);
    if (written != static_cast<size_t>(length)) {
        notifyFailure("runner_output_write", "acq_metadata", "serial output backpressure",
                      available, static_cast<size_t>(length), written);
        return fail("serial output backpressure", out);
    }
    delay(2);
    return true;
}

bool Max86141Runner::printAcquisitionConfiguration(uint8_t mode, const AcquisitionParameters &parameters,
                                                  Print &out) {
    const AcquisitionParameters applied = parameters.applied(mode);
    const uint8_t ppg1 = (applied.addOffset ? 0x40 : 0) |
                         applied.adc2 << 4 | applied.adc1 << 2 | applied.tint;
    const struct { uint8_t address, expected; } critical[] = {
        {REG_INTERRUPT_ENABLE_1, 0x2A}, {REG_INTERRUPT_ENABLE_2, 0x00},
        {REG_FIFO_CONFIG_1, 0x10}, {REG_FIFO_CONFIG_2, 0x00},
        {REG_SYSTEM_CONTROL, 0x04}, {REG_PPG_SYNC_CONTROL, 0x00},
        {REG_PPG_CONFIG_1, ppg1}, {REG_PPG_CONFIG_2, 0x00},
        {REG_PPG_CONFIG_3, 0xC0}, {REG_PHOTODIODE_BIAS, 0x11},
        {REG_LED_SEQUENCE_1, static_cast<uint8_t>(mode == 4 ? 0x21 : mode == 0 ? 1 : mode)},
        {REG_LED_SEQUENCE_2, static_cast<uint8_t>(mode == 4 ? 3 : 0)},
        {REG_LED_SEQUENCE_3, 0x00},
        {REG_LED1_PA, applied.pa[0]}, {REG_LED2_PA, applied.pa[1]}, {REG_LED3_PA, applied.pa[2]},
        {REG_LED4_PA, 0x00}, {REG_LED5_PA, 0x00}, {REG_LED6_PA, 0x00},
        {REG_LED_PILOT_PA, 0x00},
        {REG_LED_RANGE_1, static_cast<uint8_t>(applied.ledRangeMa == 62 ? 0x15 : 0)},
        {REG_LED_RANGE_2, 0x00}
    };
    uint8_t actual[sizeof(critical) / sizeof(critical[0])] = {};
    // Capture every fresh readback before claiming a verified applied profile.
    for (size_t i = 0; i < sizeof(critical) / sizeof(critical[0]); ++i) {
        if (!safetyOk(out) || !check(device_.readRegister(critical[i].address, actual[i]), out)) return false;
        if (actual[i] != critical[i].expected) return fail("acquisition critical register mismatch", out);
    }
    if (!printAcquisitionLine(out, "ACQ_CONFIG protocol=1 mode=%u sps=25 avg=1 slots=%u\n",
                              mode, mode == 4 ? 3 : 1) ||
        !printAcquisitionLine(out, "ACQ_CONFIG range_mA=%u pa=%u,%u,%u adc=%u,%u tint=%u\n",
                              applied.ledRangeMa, applied.pa[0], applied.pa[1], applied.pa[2],
                              applied.adc1, applied.adc2, applied.tint) ||
        !printAcquisitionLine(out, "ACQ_CONFIG alc=on offset_counts=%u verified=yes\n",
                              applied.addOffset ? 8192 : 0)) return false;
    for (size_t i = 0; i < sizeof(critical) / sizeof(critical[0]); ++i)
        if (!printAcquisitionLine(out, "ACQ_REG addr=0x%02X value=0x%02X\n", critical[i].address, actual[i]))
            return false;
    return pollAnalogStatus(out);
}

bool Max86141Runner::printFullConfiguration(uint8_t mode, const FullAcquisitionParameters &parameters,
                                           Print &out) {
    const FullAcquisitionParameters applied = parameters.applied(mode);
    static const uint8_t addresses[] = {0x02,0x03,0x09,0x0A,0x0D,0x10,0x11,0x12,0x13,
        0x15,0x20,0x21,0x22,0x23,0x24,0x25,0x26,0x27,0x28,0x29,0x2A,0x2B};
    uint8_t actual[sizeof(addresses)] = {};
    for (uint8_t i=0; i<sizeof(addresses); ++i) {
        if (!safetyOk(out) || !check(device_.readRegister(addresses[i],actual[i]),out)) return false;
        if (actual[i] != applied.expectedRegister(addresses[i],mode))
            return fail("full acquisition critical register mismatch",out);
    }
    char hex[33]; applied.toHex(hex);
    if (!printAcquisitionLine(out,"FULL_CONFIG protocol=2 mode=%u\n",mode) ||
        !printAcquisitionLine(out,"FULL_CONFIG data=%s\n",hex) ||
        !printAcquisitionLine(out,"FULL_CONFIG rate_num=%lu rate_den=%lu offset=%u\n",
            static_cast<unsigned long>(applied.rateNumerator()),
            static_cast<unsigned long>(applied.rateDenominator()),applied.offsetCounts()) ||
        !printAcquisitionLine(out,"FULL_CONFIG verified=yes\n")) return false;
    for (uint8_t i=0; i<sizeof(addresses); ++i)
        if (!printAcquisitionLine(out,"FULL_REG addr=0x%02X value=0x%02X\n",addresses[i],actual[i])) return false;
    return pollAnalogStatus(out);
}

bool Max86141Runner::printHdrConfiguration(const HdrParameters &parameters, Print &out) {
    static const uint8_t addresses[] = {0x02,0x03,0x09,0x0A,0x0D,0x10,0x11,0x12,0x13,
        0x15,0x20,0x21,0x22,0x23,0x24,0x25,0x26,0x27,0x28,0x29,0x2A,0x2B};
    uint8_t actual[sizeof(addresses)] = {};
    for (uint8_t i=0;i<sizeof(addresses);++i) {
        if (!safetyOk(out) || !check(device_.readRegister(addresses[i],actual[i]),out)) return false;
        if (actual[i]!=parameters.expectedRegister(addresses[i]))
            return fail("HDR acquisition critical register mismatch",out);
    }
    char hex[21];parameters.toHex(hex);
    if (!printAcquisitionLine(out,"HDR_CONFIG protocol=1 sps=25 slots=6\n") ||
        !printAcquisitionLine(out,"HDR_CONFIG data=%s\n",hex) ||
        !printAcquisitionLine(out,"HDR_CONFIG verified=yes\n")) return false;
    for (uint8_t i=0;i<sizeof(addresses);++i)
        if (!printAcquisitionLine(out,"HDR_REG addr=0x%02X value=0x%02X\n",addresses[i],actual[i])) return false;
    return pollAnalogStatus(out);
}

bool Max86141Runner::printHeader(Print &out) {
    const char *header = hdrMode_ ? "elapsed_ms,slot,phase,led,wavelength_nm,tag,ppg,value\n" :
                                  "elapsed_ms,led,wavelength_nm,tag,ppg,value\n";
    const size_t length = strlen(header);
    const int available = out.availableForWrite();
    if (available < static_cast<int>(length)) {
        notifyFailure("runner_output_capacity", "csv_header", "serial output backpressure",
                      available, length, 0);
        return fail("serial output backpressure", out);
    }
    const size_t written = out.write(reinterpret_cast<const uint8_t *>(header), length);
    if (written != length) {
        notifyFailure("runner_output_write", "csv_header", "serial output backpressure",
                      available, length, written);
        return fail("serial output backpressure", out);
    }
    return true;
}

bool Max86141Runner::readSamples(CaptureStats &stats, Print &out, bool emit) {
    if (!safetyOk(out)) {
        stats.acquisitionError = true;
        return false;
    }
    if (!pollAnalogStatus(out)) { stats.acquisitionError = true; return false; }
    FifoReadResult result{};
    const Status status = device_.readFIFO(items_, 128, result);
    stats.fifoOverflowCount += result.overflowCount;
    if (status != Status::Ok) {
        stats.acquisitionError = true;
        return fail(MAX86141::statusString(status), out);
    }
    for (uint16_t i = 0; i < result.read; ++i) {
        if ((fullMode_ || hdrMode_) && emit && diagnosticAcquisitionStarted_) {
            const uint32_t elapsed = millis() - acquisitionStart_;
            // The requested window controls frame starts. Only a frame already
            // started before its endpoint may finish within the bounded tail.
            if (atFrameBoundary() && elapsed >= streamDuration_) break;
            if (elapsed > streamDuration_ + (hdrMode_ ? hdrParameters_.endpointGraceMs() : fullParameters_.endpointGraceMs())) {
                ++stats.invalidTagCount;
                stats.acquisitionError = true;
                return fail(hdrMode_ ? "HDR frame endpoint timeout" : "full frame endpoint timeout",out);
            }
        }
        const uint8_t tag = static_cast<uint8_t>(items_[i].tag);
        const bool wear = activeLed_ == 4;
        const bool multipleSlots = wear || hdrMode_;
        // Rev5 Tables3/5: two simultaneous PPG results per sequential exposure.
        static const uint8_t wearTags[] = {0x01, 0x07, 0x02, 0x08, 0x03, 0x09};
        static const uint8_t hdrTags[] = {1,7,2,8,3,9,4,10,5,11,6,12};
        const uint8_t *slotTags = hdrMode_ ? hdrTags : wearTags;
        const uint8_t words = hdrMode_ ? 12 : wear ? 6 : 2;
        uint8_t wearIndex = 6;
        if (fullMode_ || hdrMode_) {
            uint8_t index = words;
            if (multipleSlots) {
                for (uint8_t j=0;j<words;++j) if (tag==slotTags[j]) index=j;
            } else index = tag == expectedTag(1) ? 0 : tag == expectedTag(2) ? 1 : words;
            if (index == words) {
                ++stats.invalidTagCount;
                return fail(hdrMode_ ? "unexpected HDR FIFO tag" : "unexpected full FIFO tag",out);
            }
            // Settling rows are not evidence and may start anywhere in a cycle.
            // A fresh post-flush synchronizer below bounds prefix loss to <1 frame.
            if (!emit) continue;
            if (fullSync_.pending()) {
                const FullFrameSync::Result sync = fullSync_.consume(index);
                if (sync == FullFrameSync::Error) {
                    ++stats.invalidTagCount;
                    return fail(hdrMode_ ? "unexpected HDR synchronization order" : "unexpected full synchronization order",out);
                }
                if (sync == FullFrameSync::Discard) continue;
                nextWearWord_=0; nextChannel_=1;
                acquisitionStart_=millis(); diagnosticAcquisitionStarted_=true;
                lastStatus_="stream acquiring";
                if (!printAcquisitionLine(out,hdrMode_ ? "HDR_SYNC discarded=%u\n" : "FULL_SYNC discarded=%u\n",fullSync_.discarded()) ||
                    !printHeader(out)) { stats.acquisitionError=true; return false; }
            }
        } else if (wear) {
            for (uint8_t index = 0; index < 6; ++index)
                if (tag == wearTags[index]) wearIndex = index;
            if (wearIndex == 6) {
                ++stats.invalidTagCount;
                return fail("unexpected wear FIFO tag", out);
            }
            if (emit && wearSyncPending_) {
                if (wearSyncExpected_ < 6 && wearIndex != wearSyncExpected_) {
                    ++stats.invalidTagCount;
                    return fail("unexpected wear synchronization order", out);
                }
                if (wearIndex != 0) {
                    if (++wearSyncDiscarded_ > 5) {
                        ++stats.invalidTagCount;
                        return fail("wear synchronization exceeded one frame", out);
                    }
                    wearSyncExpected_ = (wearIndex + 1) % 6;
                    continue;
                }
                wearSyncPending_ = false;
                nextWearWord_ = 0;
                nextChannel_ = 1;
                acquisitionStart_ = millis();
                diagnosticAcquisitionStarted_ = true;
                lastStatus_ = "stream acquiring";
                out.printf("WEAR_SYNC discarded=%u\n", wearSyncDiscarded_);
                delay(2);
                if (!printHeader(out)) { stats.acquisitionError = true; return false; }
            } else if (!emit && nextWearWord_ == 6) {
                // Settling may begin mid-frame; validate cyclic order from its first word.
                nextWearWord_ = wearIndex;
                nextChannel_ = wearIndex % 2 + 1;
            }
        }
        const uint8_t slot = multipleSlots ? nextWearWord_ / 2 + 1 : 1;
        const uint8_t rowLed = hdrMode_ ? (slot-1)%3+1 : wear ? slot : activeLed_;
        const uint8_t channel = multipleSlots ? (tag == slotTags[nextWearWord_] ? nextWearWord_ % 2 + 1 : 0) :
            tag == expectedTag(1) ? 1 : tag == expectedTag(2) ? 2 : 0;
        if (!channel || channel != nextChannel_) {
            ++stats.invalidTagCount;
            return fail("unexpected FIFO tag/order", out);
        }
        nextChannel_ = channel == 1 ? 2 : 1;
        if (multipleSlots) nextWearWord_ = (nextWearWord_ + 1) % words;
        if (!emit) continue;
        (channel == 1 ? stats.ppg1 : stats.ppg2).add(items_[i].value);
        char row[80];
        const int length = hdrMode_ ?
            snprintf(row,sizeof(row),"%lu,%u,%s,%u,%u,0x%02X,%u,%lu\n",
                static_cast<unsigned long>(millis()-acquisitionStart_),slot,slot<=3?"low":"high",rowLed,
                wavelength(rowLed),tag,channel,static_cast<unsigned long>(items_[i].value)) :
            snprintf(row, sizeof(row), "%lu,%u,%u,0x%02X,%u,%lu\n",
                static_cast<unsigned long>(millis() - acquisitionStart_), rowLed,
                wear ? wavelength(rowLed) : wavelength(activeLed_), tag, channel,
                static_cast<unsigned long>(items_[i].value));
        if (length <= 0 || length >= static_cast<int>(sizeof(row))) {
            notifyFailure("runner_output_format", "csv_row", "invalid CSV row length");
            stats.acquisitionError = true;
            return fail("serial output backpressure", out);
        }
        const int available = out.availableForWrite();
        if (available < length) {
            notifyFailure("runner_output_capacity", "csv_row", "serial output backpressure",
                          available, static_cast<size_t>(length), 0);
            stats.acquisitionError = true;
            return fail("serial output backpressure", out);
        }
        const size_t written = out.write(reinterpret_cast<const uint8_t *>(row), length);
        if (written != static_cast<size_t>(length)) {
            notifyFailure("runner_output_write", "csv_row", "serial output backpressure",
                          available, static_cast<size_t>(length), written);
            stats.acquisitionError = true;
            return fail("serial output backpressure", out);
        }
        ++txAcceptedRows_;
    }
    if (!pollAnalogStatus(out)) { stats.acquisitionError = true; return false; }
    return true;
}

bool Max86141Runner::finishAcquisition(CaptureStats &stats, Print &out) {
    const uint8_t mode = activeLed_;
    if (nextChannel_ != 1) ++stats.invalidTagCount;
    if ((activeLed_ == 4 || hdrMode_) && nextWearWord_ != 0) ++stats.invalidTagCount;
    if (hdrMode_) {
        // A clean frame boundary may skip the final FIFO drain; don't skip loss evidence.
        if (!safetyOk(out)) {
            stats.acquisitionError = true;
            return false;
        }
        uint8_t lost = 0;
        if (!check(device_.readRegister(REG_FIFO_OVERFLOW_COUNTER, lost), out)) {
            stats.acquisitionError = true;
            return false;
        }
        stats.fifoOverflowCount += lost & 0x7F;
        if (lost & 0x7F) stats.acquisitionError = true;
    }
    const bool shutdownOk = finishShutdown(out);
    if (!shutdownOk) return false;
    if (analogReadFailed_ || analogAlarmMask_) {
        stats.acquisitionError = true;
        return fail(analogReadFailed_ ? "AFE status read failed" : "AFE analog alarm", out);
    }
    if (fullMode_) {
        const uint16_t seconds = streamDuration_ / 1000;
        if (!fullParameters_.frameCountValid(mode,seconds,stats.ppg1.count,stats.ppg2.count)) {
            stats.acquisitionError = true;
            return fail("full acquisition frame count outside clock tolerance",out);
        }
    }
    if (hdrMode_ && !hdrParameters_.frameCountValid(streamDuration_/1000,stats.ppg1.count,stats.ppg2.count)) {
        stats.acquisitionError=true;
        return fail("HDR acquisition frame count outside clock tolerance",out);
    }
    const CaptureAssessment assessment = fullMode_ || hdrMode_ ? assessCapture(stats,1) : assessCapture(stats);
    if (assessment.result == AssessmentResult::FAIL) return fail("FIFO/capture assessment", out);
    lastSucceeded_ = true;
    lastStatus_ = assessment.result == AssessmentResult::WARN ? "WARN capture rails" : "PASS capture";
    out.printf("%s count1=%lu count2=%lu issues=0x%04X\n", lastStatus_,
               static_cast<unsigned long>(stats.ppg1.count), static_cast<unsigned long>(stats.ppg2.count), assessment.issues);
    return true;
}

bool Max86141Runner::captureLed(uint8_t led, CaptureStats &stats, Print &out) {
    stats = CaptureStats{};
    lastSucceeded_ = false;
    if (!configureLed(led, out)) { stats.acquisitionError = true; return false; }
    const uint32_t settleStart = millis();
    while (millis() - settleStart < SETTLE_MS) {
        if (!readSamples(stats, out, false)) { stats.acquisitionError = true; return false; }
        delay(1);
    }
    if (!check(device_.flushFifo(), out)) { stats.acquisitionError = true; return false; }
    nextChannel_ = 1;
    acquisitionStart_ = millis();
    if (!printHeader(out)) { stats.acquisitionError = true; return false; }
    lastPoll_ = acquisitionStart_;
    while (millis() - acquisitionStart_ < CAPTURE_MS) {
        if (millis() - lastPoll_ >= POLL_MS) {
            lastPoll_ = millis();
            if (!readSamples(stats, out, true)) return false;
        }
        delay(1);
    }
    if (!readSamples(stats, out, true)) return false;
    return finishAcquisition(stats, out);
}

bool Max86141Runner::startStream(uint8_t led, uint16_t seconds, Print &out) {
    if (led > 3) return fail("invalid physical LED", out);
    return startConfiguredStream(led, seconds, out);
}

bool Max86141Runner::startConfiguredStream(uint8_t led, uint16_t seconds, Print &out, int8_t benchProfile,
                                         const AcquisitionParameters *parameters,
                                         const FullAcquisitionParameters *full,
                                         const HdrParameters *hdr) {
    lastSucceeded_ = false;
    if (seconds < 1 || seconds > 60) return fail("stream duration must be 1..60 seconds", out);
    fullSync_ = FullFrameSync{};
    fullSyncStart_ = 0;
    resetDiagnosticCounters();
    diagnosticLed_ = led;
    streamDuration_ = static_cast<uint32_t>(seconds) * 1000;
    if (!configureLed(led, out, benchProfile, parameters, full, hdr)) return false;
    if (benchProfile >= 0 && !printBenchConfiguration(out)) return false;
    if (parameters && !printAcquisitionConfiguration(led, *parameters, out)) return false;
    if (full && !printFullConfiguration(led, *full, out)) return false;
    if (hdr && !printHdrConfiguration(*hdr,out)) return false;
    if (led == 0 && !parameters && !full && !hdr) {
        out.println("DARK_CONFIG mode=led_off alc=on offset_counts=8192");
        delay(2);
        out.println("DARK_CONFIG led1_6_pa=0 pilot_pa=0 verified=yes");
        delay(2);
        out.println("DARK_CONFIG range_nA=16384 sps=25 tint_us=117.3");
        delay(2);
    }
    if (led == 4 && benchProfile < 0 && !parameters && !full && !hdr) {
        out.println("WEAR_CONFIG protocol=1 sps=25 ppg=2 slots=3 offset_counts=0");
        delay(2);
        out.println("WEAR_CONFIG leds=1,2,3 pa=8 range_mA=31 verified=yes");
        delay(2);
        out.println("WEAR_CONFIG tags=01,07,02,08,03,09");
        delay(2);
    }
    streamStats_ = CaptureStats{};
    streamStart_ = lastPoll_ = millis();
    streamSettling_ = true;
    streaming_ = true;
    lastStatus_ = "stream settling";
    if (led != 4 && !full && !hdr && !printHeader(out)) return false;
    return true;
}

bool Max86141Runner::startDarkStream(uint16_t seconds, Print &out) {
    return startStream(0, seconds, out);
}

bool Max86141Runner::startWearStream(uint16_t seconds, Print &out) {
    return startConfiguredStream(4, seconds, out);
}

bool Max86141Runner::startBenchStream(BenchProfile profile, uint16_t seconds, Print &out) {
    if (static_cast<uint8_t>(profile) > static_cast<uint8_t>(BenchProfile::Pd2Low))
        return fail("invalid bench profile", out);
    return startConfiguredStream(4, seconds, out, static_cast<int8_t>(profile));
}

bool Max86141Runner::startAcquisition(uint8_t mode, uint16_t seconds,
                                    const AcquisitionParameters &parameters, Print &out) {
    if (streaming_ || mode > 4 || seconds < 1 || seconds > 60 || !parameters.valid()) {
        lastSucceeded_ = false;
        lastStatus_ = "invalid or busy acquisition request";
        out.println("FAIL invalid or busy acquisition request");
        return false;
    }
    return startConfiguredStream(mode, seconds, out, -1, &parameters);
}

bool Max86141Runner::startFullAcquisition(uint8_t mode, uint16_t seconds,
                                        const FullAcquisitionParameters &parameters, Print &out,
                                        bool dieTemperature) {
    if (streaming_ || mode > 4 || seconds < 1 || seconds > 60 || !parameters.valid(mode)) {
        lastSucceeded_=false;
        lastStatus_="invalid or busy full acquisition request";
        out.println("FAIL invalid or busy full acquisition request");
        return false;
    }
    if (!startConfiguredStream(mode, seconds, out, -1, nullptr, &parameters)) return false;
    temperatureEnabled_ = dieTemperature;
    temperaturePending_ = false;
    nextTemperatureElapsed_ = 0;
    return true;
}

bool Max86141Runner::startHdrAcquisition(uint16_t seconds, const HdrParameters &parameters, Print &out) {
    if (streaming_ || seconds<1 || seconds>60 || !parameters.valid()) {
        lastSucceeded_=false;
        lastStatus_="invalid or busy HDR acquisition request";
        out.println("FAIL invalid or busy HDR acquisition request");
        return false;
    }
    return startConfiguredStream(5,seconds,out,-1,nullptr,nullptr,&parameters);
}

void Max86141Runner::pollTemperature(Print &out) {
    if (hdrMode_ || !temperatureEnabled_ || !diagnosticAcquisitionStarted_) return;
    const uint32_t elapsed = millis() - acquisitionStart_;
    if (elapsed >= streamDuration_) return;
    const auto elapsedMs = static_cast<unsigned long>(elapsed);
    char line[48];
    int length = 0;
    if (temperaturePending_) {
        bool ready = false;
        // Read TEMP_EN instead of consuming the clear-on-read AFE status.
        const Status status = device_.temperatureReady(ready);
        if (status == Status::Ok && !ready && elapsed - temperatureStartElapsed_ < TEMPERATURE_TIMEOUT_MS)
            return;
        temperaturePending_ = false;
        float degrees = 0.0f;
        if (status == Status::Ok && ready && device_.readTemperature(degrees) == Status::Ok) {
            length = snprintf(line, sizeof(line), "DIE_TEMP elapsed_ms=%lu c16=%d\n",
                              elapsedMs, static_cast<int>(degrees * 16.0f));
        }
    } else {
        if (elapsed < nextTemperatureElapsed_) return;
        nextTemperatureElapsed_ = elapsed + 1000;
        temperatureStartElapsed_ = elapsed;
        bool alreadyClear = true;
        // Confirm the one-shot armed; a bus stuck low also looks like TEMP_EN=0.
        if (device_.startTemperatureMeasurement() == Status::Ok &&
            device_.temperatureReady(alreadyClear) == Status::Ok && !alreadyClear) {
            temperaturePending_ = true;
            return;
        }
    }
    if (!length)
        length = snprintf(line, sizeof(line), "DIE_TEMP elapsed_ms=%lu status=unavailable\n", elapsedMs);
    // Preserve room for mandatory output; a genuine transport failure still fails closed.
    constexpr int MANDATORY_TX_RESERVE = 64;
    if (length > 0 && length < static_cast<int>(sizeof(line)) &&
        out.availableForWrite() >= length + MANDATORY_TX_RESERVE)
        out.write(reinterpret_cast<const uint8_t *>(line), static_cast<size_t>(length));
}

void Max86141Runner::pollStream(Print &out) {
    if (!streaming_) return;
    const uint32_t now = millis();
    if (streamSettling_ && now - streamStart_ >= SETTLE_MS) {
        if (!check(device_.flushFifo(), out)) return;
        nextChannel_ = 1;
        nextWearWord_ = 0;
        streamSettling_ = false;
        lastPoll_ = now;
        if (fullMode_ || hdrMode_) {
            fullSync_.reset(hdrMode_ ? 12 : activeLed_ == 4 ? 6 : 2);
            fullSyncStart_=now;
            wearSyncPending_=false;
            lastStatus_=hdrMode_ ? "HDR synchronizing" : "full synchronizing";
        } else if (activeLed_ == 4) {
            // FLUSH_FIFO resets pointers, not necessarily the active LED exposure.
            wearSyncPending_ = true;
            wearSyncExpected_ = 6;
            wearSyncDiscarded_ = 0;
            wearSyncStart_ = now;
            lastStatus_ = "wear synchronizing";
        } else {
            acquisitionStart_ = now;
            diagnosticAcquisitionStarted_ = true;
            lastStatus_ = "stream acquiring";
        }
    }
    if (!streamSettling_ && (((fullMode_ || hdrMode_) && fullSync_.pending()) || wearSyncPending_)) {
        const uint32_t timeout = hdrMode_ ? hdrParameters_.syncTimeoutMs() : fullMode_ ? fullParameters_.syncTimeoutMs() : 100;
        const uint32_t start = fullMode_ || hdrMode_ ? fullSyncStart_ : wearSyncStart_;
        if (now - start >= timeout) {
            fail(hdrMode_ ? "HDR frame synchronization timeout" : fullMode_ ? "full frame synchronization timeout" : "wear frame synchronization timeout", out);
            return;
        }
        if (now - lastPoll_ >= POLL_MS) {
            lastPoll_ = now;
            readSamples(streamStats_, out, true);
        }
        return;
    }
    if (!streamSettling_ && now - acquisitionStart_ >= streamDuration_) {
        if (fullMode_ || hdrMode_) {
            if (atFrameBoundary()) {
                finishAcquisition(streamStats_,out);
            } else if (now - acquisitionStart_ > streamDuration_ + (hdrMode_ ? hdrParameters_.endpointGraceMs() : fullParameters_.endpointGraceMs())) {
                ++streamStats_.invalidTagCount;
                streamStats_.acquisitionError=true;
                fail(hdrMode_ ? "HDR frame endpoint timeout" : "full frame endpoint timeout",out);
            } else if (now - lastPoll_ >= POLL_MS) {
                lastPoll_=now;
                if (!readSamples(streamStats_,out,true)) return;
                if (atFrameBoundary()) finishAcquisition(streamStats_,out);
            }
            return;
        }
        if (!readSamples(streamStats_, out, true)) return;
        finishAcquisition(streamStats_, out);
        return;
    }
    if (now - lastPoll_ >= POLL_MS) {
        lastPoll_ = now;
        if (readSamples(streamStats_, out, !streamSettling_) && !streamSettling_)
            pollTemperature(out);
    }
}

bool Max86141Runner::stop(Print &out) {
    if (finishShutdown(out)) {
        lastStatus_ = "stopped; shutdown requested";
        lastSucceeded_ = false;
        out.println(lastStatus_);
        return true;
    }
    return false;
}
