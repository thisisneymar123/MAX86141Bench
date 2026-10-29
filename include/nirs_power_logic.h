#ifndef MAX86141_NIRS_POWER_LOGIC_H
#define MAX86141_NIRS_POWER_LOGIC_H

#include <stdint.h>

constexpr uint8_t TCA9555_FIRST_ADDRESS = 0x20;
constexpr uint8_t TCA9555_LAST_ADDRESS = 0x27;
constexpr uint8_t TCA9555_EXPECTED_ADDRESS = 0x20;
constexpr uint16_t NIRS_5V_EN_MASK = 1U << 2;
constexpr uint16_t NIRS_3V3D_EN_MASK = 1U << 3;
constexpr uint16_t NIRS_FAULT_MASK = 1U << 11;

struct TcaAddressSelection {
    uint8_t count;
    uint8_t address;
    bool unique() const;
    bool usable() const;
};

TcaAddressSelection selectTca9555Address(const bool acknowledgements[8]);
uint16_t nirsDisabledLatch(uint16_t latch);
uint16_t nirsSetRail(uint16_t latch, uint16_t mask, bool enabled);
uint16_t nirsPowerDirection(uint16_t direction);
uint16_t nirsFaultPolarity(uint16_t polarity);
bool nirsFaultAsserted(uint16_t inputs);
uint16_t packTcaPorts(uint8_t port0, uint8_t port1);
uint8_t tcaPort0(uint16_t value);
uint8_t tcaPort1(uint16_t value);

#endif
