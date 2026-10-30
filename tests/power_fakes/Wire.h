#ifndef DIAGNOSTIC_TEST_WIRE_H
#define DIAGNOSTIC_TEST_WIRE_H
#include <stddef.h>
#include <stdint.h>
class FakeWire {
 public:
    bool begin(int, int, uint32_t) { return false; }
    void setTimeOut(uint16_t) {}
    void beginTransmission(uint8_t) {}
    size_t write(uint8_t) { return 1; }
    uint8_t endTransmission(bool = true) { return 2; }
    size_t requestFrom(uint8_t, size_t, bool) { return 0; }
    int available() { return 0; }
    int read() { return 0; }
};
extern FakeWire Wire;
#endif
