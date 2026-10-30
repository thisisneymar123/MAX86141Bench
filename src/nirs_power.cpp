#include "nirs_power.h"

#include <Wire.h>
#include "board_pins.h"
#include "nirs_power_logic.h"

namespace {
constexpr uint8_t REG_INPUT = 0x00;
constexpr uint8_t REG_OUTPUT = 0x02;
constexpr uint8_t REG_POLARITY = 0x04;
constexpr uint8_t REG_CONFIG = 0x06;
constexpr uint16_t NIRS_ENABLE_MASK = NIRS_5V_EN_MASK | NIRS_3V3D_EN_MASK;
}

void NirsPower::notifyFailure(const char *message) const {
    if (failureObserver_) failureObserver_(message);
}

void NirsPower::printFailure(Print *out, const char *message) const {
    notifyFailure(message);
    if (out) {
        out->print("FAIL ");
        out->println(message);
    }
}

bool NirsPower::readPair(uint8_t reg, uint16_t &value) {
    if (!address_) return false;
    Wire.beginTransmission(address_);
    const bool registerWritten = Wire.write(reg) == 1;
    // A STOP keeps every failure path bounded; the TCA9555 retains its register
    // pointer for the following independent read transaction.
    const uint8_t transmission = Wire.endTransmission(true);
    if (!registerWritten || transmission != 0) return false;
    const size_t received = Wire.requestFrom(address_, static_cast<size_t>(2), true);
    if (received != 2 || Wire.available() < 2) {
        while (Wire.available()) Wire.read();
        return false;
    }
    const uint8_t port0 = static_cast<uint8_t>(Wire.read());
    const uint8_t port1 = static_cast<uint8_t>(Wire.read());
    value = packTcaPorts(port0, port1);
    return true;
}

bool NirsPower::writePair(uint8_t reg, uint16_t value) {
    if (!address_) return false;
    Wire.beginTransmission(address_);
    const bool complete = Wire.write(reg) == 1 && Wire.write(tcaPort0(value)) == 1 &&
                          Wire.write(tcaPort1(value)) == 1;
    const uint8_t transmission = Wire.endTransmission(true);
    return complete && transmission == 0;
}

bool NirsPower::scan(Print *out) {
    bool acknowledgements[8] = {};
    bool busError = false;
    for (uint8_t address = TCA9555_FIRST_ADDRESS; address <= TCA9555_LAST_ADDRESS; ++address) {
        Wire.beginTransmission(address);
        const uint8_t result = Wire.endTransmission(true);
        if (result == 0) {
            acknowledgements[address - TCA9555_FIRST_ADDRESS] = true;
            if (out) out->printf("TCA9555 address-range candidate ACK=0x%02X\n", address);
        } else if (result != 2 && result != 3) {
            busError = true;
            notifyFailure("I2C scan transaction failed");
            if (out) out->printf("FAIL I2C scan error address=0x%02X code=%u\n", address, result);
        }
    }
    if (busError) {
        return false;
    }
    const TcaAddressSelection selection = selectTca9555Address(acknowledgements);
    if (!selection.unique()) {
        notifyFailure("TCA9555 scan requires one candidate");
        if (out) out->printf("FAIL TCA9555 scan requires one candidate; found=%u\n", selection.count);
        return false;
    }
    if (!selection.usable()) {
        notifyFailure("TCA9555 address does not match netlist straps");
        if (out) out->printf("FAIL unique I2C candidate=0x%02X but netlist straps require 0x%02X\n",
                             selection.address, TCA9555_EXPECTED_ADDRESS);
        return false;
    }
    address_ = selection.address;
    if (out) out->printf("PASS TCA9555 candidate=0x%02X matches A0/A1/A2=GND netlist\n", address_);
    return true;
}

bool NirsPower::configureSafeOff(Print *out) {
    uint16_t latch = 0, direction = 0, polarity = 0;
    if (!readPair(REG_OUTPUT, latch) || !readPair(REG_CONFIG, direction) ||
        !readPair(REG_POLARITY, polarity)) {
        printFailure(out, "TCA9555 register read before safe configuration");
        return false;
    }

    latch = nirsSetRail(latch, NIRS_5V_EN_MASK, false);
    if (!writePair(REG_OUTPUT, latch)) {
        printFailure(out, "TCA9555 5V output latch OFF write");
        return false;
    }
    uint16_t verify = 0;
    if (!readPair(REG_OUTPUT, verify) || verify != latch) {
        printFailure(out, "TCA9555 5V output latch OFF readback");
        return false;
    }
    delay(RAIL_OFF_SETTLE_MS);

    latch = nirsSetRail(verify, NIRS_3V3D_EN_MASK, false);
    if (!writePair(REG_OUTPUT, latch)) {
        printFailure(out, "TCA9555 3V3D output latch OFF write");
        return false;
    }
    if (!readPair(REG_OUTPUT, verify) || verify != latch) {
        printFailure(out, "TCA9555 power output latch OFF readback");
        return false;
    }

    polarity = nirsFaultPolarity(polarity);
    if (!writePair(REG_POLARITY, polarity)) {
        printFailure(out, "TCA9555 P13 polarity write");
        return false;
    }
    direction = nirsPowerDirection(direction);
    if (!writePair(REG_CONFIG, direction)) {
        printFailure(out, "TCA9555 power direction write");
        return false;
    }

    uint16_t verifyDirection = 0, verifyPolarity = 0;
    if (!readPair(REG_OUTPUT, verify) || !readPair(REG_CONFIG, verifyDirection) ||
        !readPair(REG_POLARITY, verifyPolarity)) {
        printFailure(out, "TCA9555 safe configuration readback");
        return false;
    }
    if (verify != latch || verifyDirection != direction || verifyPolarity != polarity ||
        (verify & NIRS_ENABLE_MASK) != 0 || (verifyDirection & NIRS_ENABLE_MASK) != 0 ||
        (verifyDirection & NIRS_FAULT_MASK) == 0 || (verifyPolarity & NIRS_FAULT_MASK) != 0) {
        printFailure(out, "TCA9555 safe configuration mismatch");
        return false;
    }

    latch_ = verify;
    digitalEnabled_ = false;
    ledEnabled_ = false;
    offVerified_ = false;
    digitalPinKnown_ = false;
    delay(RAIL_OFF_SETTLE_MS);
    uint16_t inputs = 0;
    if (!readPair(REG_INPUT, inputs) || (inputs & NIRS_ENABLE_MASK) != 0) {
        printFailure(out, "NIRS enable pins did not read low while disabled");
        return false;
    }
    digitalPinKnown_ = true;
    digitalPinHigh_ = false;
    if (nirsFaultAsserted(inputs)) {
        faultLatched_ = true;
        printFailure(out, "NIRS_FAULT asserted while both rails disabled");
        return false;
    }
    offVerified_ = true;
    if (out) out->println("PASS NIRS power safe-off P02=0 P03=0 P13=FAULT# input");
    return true;
}

bool NirsPower::begin(Print *out) {
    if (!wireStarted_) {
        if (!Wire.begin(I2C_SDA, I2C_SCL, I2C_HZ)) {
            printFailure(out, "I2C start SDA=8 SCL=9");
            return false;
        }
        Wire.setTimeOut(I2C_TIMEOUT_MS);
        wireStarted_ = true;
    }
    ready_ = false;
    offVerified_ = false;
    digitalPinKnown_ = false;
    if (!scan(out)) return false;
    if (!configureSafeOff(out)) {
        disable(out);
        return false;
    }
    faultLatched_ = false;
    ready_ = true;
    return true;
}

bool NirsPower::verifyRailPin(uint16_t mask, bool enabled, const char *name, Print *out) {
    uint16_t inputs = 0;
    if (!readPair(REG_INPUT, inputs)) {
        notifyFailure("NIRS rail input readback failed");
        if (out) out->printf("FAIL %s input readback failed\n", name);
        return false;
    }
    const bool actual = (inputs & mask) != 0;
    if (actual != enabled) {
        notifyFailure("NIRS rail input value mismatch");
        if (out) out->printf("FAIL %s pin expected=%u actual=%u\n", name, enabled, actual);
        return false;
    }
    return true;
}

bool NirsPower::setRail(uint16_t mask, bool enabled, const char *name, Print *out) {
    uint16_t current = 0, direction = 0;
    if (!readPair(REG_OUTPUT, current) || !readPair(REG_CONFIG, direction)) {
        notifyFailure("NIRS TCA9555 pre-write read failed");
        if (out) out->printf("FAIL %s TCA9555 pre-write read\n", name);
        return false;
    }
    if ((direction & mask) != 0) {
        notifyFailure("NIRS rail pin is not configured output");
        if (out) out->printf("FAIL %s TCA9555 pin is not configured output\n", name);
        return false;
    }
    const uint16_t desired = nirsSetRail(current, mask, enabled);
    if (!writePair(REG_OUTPUT, desired)) {
        notifyFailure("NIRS rail output write failed");
        if (out) out->printf("FAIL %s output write\n", name);
        return false;
    }
    uint16_t verify = 0;
    if (!readPair(REG_OUTPUT, verify) || verify != desired) {
        notifyFailure("NIRS rail latch readback failed");
        if (out) out->printf("FAIL %s output latch readback\n", name);
        return false;
    }
    latch_ = verify;
    return verifyRailPin(mask, enabled, name, out);
}

bool NirsPower::checkFault(Print *out) {
    if (!ready_ || !address_) {
        printFailure(out, "NIRS power controller not ready");
        return false;
    }
    uint16_t inputs = 0, outputs = 0, direction = 0, polarity = 0;
    const bool inputRead = readPair(REG_INPUT, inputs);
    if (inputRead) {
        digitalPinKnown_ = true;
        digitalPinHigh_ = (inputs & NIRS_3V3D_EN_MASK) != 0;
    } else {
        digitalPinKnown_ = false;
    }
    if (!inputRead || !readPair(REG_OUTPUT, outputs) || !readPair(REG_CONFIG, direction) ||
        !readPair(REG_POLARITY, polarity)) {
        faultLatched_ = true;
        ready_ = false;
        offVerified_ = false;
        printFailure(out, "NIRS power-state read failed; power state unsafe");
        return false;
    }
    const uint16_t expectedEnable = (digitalEnabled_ ? NIRS_3V3D_EN_MASK : 0) |
                                    (ledEnabled_ ? NIRS_5V_EN_MASK : 0);
    if ((outputs & NIRS_ENABLE_MASK) != expectedEnable ||
        (inputs & NIRS_ENABLE_MASK) != expectedEnable ||
        (direction & NIRS_ENABLE_MASK) != 0 || (direction & NIRS_FAULT_MASK) == 0 ||
        (polarity & NIRS_FAULT_MASK) != 0) {
        faultLatched_ = true;
        ready_ = false;
        offVerified_ = false;
        printFailure(out, "NIRS TCA9555 power configuration changed unexpectedly");
        return false;
    }
    if (nirsFaultAsserted(inputs)) {
        faultLatched_ = true;
        ready_ = false;
        offVerified_ = false;
        printFailure(out, "NIRS_FAULT asserted (shared 3V3D/5V)");
        return false;
    }
    return true;
}

bool NirsPower::enableDigital(Print *out) {
    if (!ready_ || faultLatched_ || ledEnabled_) {
        printFailure(out, "NIRS 3V3D enable refused by controller state");
        return false;
    }
    if (!checkFault(out)) return false;
    digitalEnabled_ = true;
    offVerified_ = false;
    if (!setRail(NIRS_3V3D_EN_MASK, true, "NIRS_3V3D_EN", out)) {
        digitalPinKnown_ = false;
        disableDigital(out);
        return false;
    }
    digitalPinKnown_ = true;
    digitalPinHigh_ = true;
    delay(RAIL_SETTLE_MS);
    if (!checkFault(out)) {
        disableDigital(out);
        return false;
    }
    if (out) out->println("PASS NIRS_3V3D enabled; FAULT# clear");
    return true;
}

bool NirsPower::enableLed(Print *out) {
    if (!ready_ || !digitalEnabled_ || faultLatched_) {
        printFailure(out, "NIRS 5V enable refused before healthy 3V3D");
        return false;
    }
    if (!checkFault(out)) return false;
    ledEnabled_ = true;
    offVerified_ = false;
    if (!setRail(NIRS_5V_EN_MASK, true, "NIRS_5V_EN", out)) {
        return false;
    }
    delay(RAIL_SETTLE_MS);
    if (!checkFault(out)) {
        return false;
    }
    if (out) out->println("PASS NIRS_5V enabled; FAULT# clear");
    return true;
}

bool NirsPower::disableLed(Print *out) {
    if (!address_) {
        digitalPinKnown_ = false;
        printFailure(out, "NIRS 5V OFF unconfirmed; TCA9555 address unavailable");
        return false;
    }
    bool ok = false;
    for (uint8_t attempt = 0; attempt < OFF_RETRIES && !ok; ++attempt) {
        ok = setRail(NIRS_5V_EN_MASK, false, "NIRS_5V_EN", out);
        if (!ok) delay(RAIL_OFF_SETTLE_MS);
    }
    if (ok) {
        ledEnabled_ = false;
        offVerified_ = !digitalEnabled_;
        delay(RAIL_OFF_SETTLE_MS);
    } else {
        faultLatched_ = true;
        ready_ = false;
        offVerified_ = false;
        printFailure(out, "NIRS 5V OFF unconfirmed; disconnect power");
    }
    return ok;
}

bool NirsPower::disableDigital(Print *out) {
    if (!address_) {
        digitalPinKnown_ = false;
        printFailure(out, "NIRS 3V3D OFF unconfirmed; TCA9555 address unavailable");
        return false;
    }
    if (!verifyRailPin(NIRS_5V_EN_MASK, false, "NIRS_5V_EN", out)) {
        faultLatched_ = true;
        ready_ = false;
        offVerified_ = false;
        printFailure(out, "NIRS 3V3D OFF refused until 5V OFF is confirmed");
        return false;
    }
    bool ok = false;
    for (uint8_t attempt = 0; attempt < OFF_RETRIES && !ok; ++attempt) {
        ok = setRail(NIRS_3V3D_EN_MASK, false, "NIRS_3V3D_EN", out);
        if (!ok) delay(RAIL_OFF_SETTLE_MS);
    }
    if (ok) {
        digitalEnabled_ = false;
        offVerified_ = true;
        digitalPinKnown_ = true;
        digitalPinHigh_ = false;
        delay(RAIL_OFF_SETTLE_MS);
    } else {
        faultLatched_ = true;
        ready_ = false;
        offVerified_ = false;
        digitalPinKnown_ = false;
        printFailure(out, "NIRS 3V3D OFF unconfirmed; disconnect power");
    }
    return ok;
}

bool NirsPower::disable(Print *out) {
    const bool ledOff = disableLed(out);
    const bool digitalOff = ledOff && disableDigital(out);
    if (!ledOff && out) out->println("FAIL NIRS 3V3D kept ON because 5V OFF is unconfirmed");
    if (ledOff && digitalOff && out) out->println("PASS NIRS rails OFF (5V then 3V3D)");
    return ledOff && digitalOff;
}

bool NirsPower::snapshot(Print &out, const char *phase) {
    if (!checkFault(&out)) return false;
    uint16_t inputs = 0, outputs = 0, direction = 0, polarity = 0;
    if (!readPair(REG_INPUT, inputs) || !readPair(REG_OUTPUT, outputs) ||
        !readPair(REG_CONFIG, direction) || !readPair(REG_POLARITY, polarity)) {
        digitalPinKnown_ = false;
        ready_ = false;
        offVerified_ = false;
        printFailure(&out, "TCA9555 diagnostic snapshot read failed");
        return false;
    }
    out.printf("TCA_RAW phase=%s in=0x%04X out=0x%04X config=0x%04X polarity=0x%04X\n",
               phase, inputs, outputs, direction, polarity);
    return true;
}

void NirsPower::printStatus(Print &out) const {
    out.printf("power tca=0x%02X ready=%s 3V3D=%s 5V=%s off_verified=%s fault_latched=%s\n", address_,
               ready_ ? "yes" : "no", digitalEnabled_ ? "ON" : "OFF",
               ledEnabled_ ? "ON" : "OFF", offVerified_ ? "yes" : "no",
               faultLatched_ ? "yes" : "no");
}
