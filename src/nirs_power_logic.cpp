#include "nirs_power_logic.h"

namespace {
constexpr uint16_t NIRS_ENABLE_MASK = NIRS_5V_EN_MASK | NIRS_3V3D_EN_MASK;
}

bool TcaAddressSelection::unique() const { return count == 1; }

bool TcaAddressSelection::usable() const {
    return unique() && address == TCA9555_EXPECTED_ADDRESS;
}

TcaAddressSelection selectTca9555Address(const bool acknowledgements[8]) {
    TcaAddressSelection selection{0, 0};
    for (uint8_t index = 0; index < 8; ++index) {
        if (!acknowledgements[index]) continue;
        ++selection.count;
        selection.address = static_cast<uint8_t>(TCA9555_FIRST_ADDRESS + index);
    }
    if (!selection.unique()) selection.address = 0;
    return selection;
}

uint16_t nirsDisabledLatch(uint16_t latch) {
    return static_cast<uint16_t>(latch & ~NIRS_ENABLE_MASK);
}

uint16_t nirsSetRail(uint16_t latch, uint16_t mask, bool enabled) {
    return enabled ? static_cast<uint16_t>(latch | mask)
                   : static_cast<uint16_t>(latch & ~mask);
}

uint16_t nirsPowerDirection(uint16_t direction) {
    direction = static_cast<uint16_t>(direction & ~NIRS_ENABLE_MASK);
    return static_cast<uint16_t>(direction | NIRS_FAULT_MASK);
}

uint16_t nirsFaultPolarity(uint16_t polarity) {
    return static_cast<uint16_t>(polarity & ~NIRS_FAULT_MASK);
}

bool nirsFaultAsserted(uint16_t inputs) {
    return (inputs & NIRS_FAULT_MASK) == 0;
}

uint16_t packTcaPorts(uint8_t port0, uint8_t port1) {
    return static_cast<uint16_t>(port0) | (static_cast<uint16_t>(port1) << 8);
}

uint8_t tcaPort0(uint16_t value) { return static_cast<uint8_t>(value); }
uint8_t tcaPort1(uint16_t value) { return static_cast<uint8_t>(value >> 8); }
