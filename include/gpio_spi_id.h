#pragma once

#include <stdint.h>

namespace maxdiag {

struct IdRead {
    uint8_t addressRx = 0;
    uint8_t commandRx = 0;
    uint8_t part = 0;
};

template <typename Port>
IdRead readPartId(Port &port, uint16_t halfPeriodUs, bool mode3 = false) {
    const uint8_t tx[3] = {0xFF, 0xFF, 0x00};
    uint8_t rx[3] = {0, 0, 0};
    port.cs(true);
    port.clock(mode3);
    port.mosi(false);
    port.cs(false);
    port.waitUs(20);
    for (uint8_t byte = 0; byte < 3; ++byte) {
        for (uint8_t mask = 0x80; mask != 0; mask >>= 1) {
            if (mode3) port.clock(false);
            port.mosi((tx[byte] & mask) != 0);
            port.waitUs(halfPeriodUs);
            port.clock(true);
            rx[byte] = static_cast<uint8_t>((rx[byte] << 1) | port.miso());
            port.waitUs(halfPeriodUs);
            if (!mode3) port.clock(false);
        }
    }
    port.waitUs(20);
    port.cs(true);
    port.mosi(false);
    IdRead result;
    result.addressRx = rx[0];
    result.commandRx = rx[1];
    result.part = rx[2];
    return result;
}

}  // namespace maxdiag
