#ifndef DARK_FAKE_SPI_H
#define DARK_FAKE_SPI_H
#include <stdint.h>
#include <stddef.h>
#include <vector>
#define FSPI 0
#define MSBFIRST 1
#define SPI_MODE0 0
struct FakeSpiWrite { uint8_t address; uint8_t value; };
struct FakeSpiState {
    uint8_t registers[256] = {};
    unsigned reads[256] = {};
    int corruptZeroRegister = -1;
    int corruptRegister = -1;
    uint8_t corruptMask = 1;
    unsigned corruptAfterReads = 0;
    bool clearInterruptStatus = false;
    std::vector<FakeSpiWrite> writes;
    std::vector<uint8_t> fifo;
    unsigned temperatureBursts = 0;
    size_t fifoPosition = 0;
};
extern FakeSpiState fakeSpi;
class SPISettings {
 public:
    SPISettings(uint32_t, uint8_t, uint8_t) {}
};
class SPIClass {
 public:
    explicit SPIClass(int = 0) {}
    void begin(int = -1, int = -1, int = -1, int = -1) {}
    void end() {}
    void beginTransaction(const SPISettings &) { phase_ = 0; }
    void endTransaction() {}
    uint8_t transfer(uint8_t value) {
        if (phase_++ == 0) { address_ = value; return 0; }
        if (phase_ == 2) { command_ = value; return 0; }
        if (command_ == 0xFF) {
            if (address_ == 0x41 && phase_ == 4) {
                ++fakeSpi.temperatureBursts;
                ++fakeSpi.reads[0x42];
                return fakeSpi.registers[0x42];
            }
            ++fakeSpi.reads[address_];
            if (address_ == 0x08)
                return fakeSpi.fifoPosition < fakeSpi.fifo.size() ? fakeSpi.fifo[fakeSpi.fifoPosition++] : 0;
            if (address_ == fakeSpi.corruptZeroRegister && fakeSpi.registers[address_] == 0) return 1;
            if (address_ == fakeSpi.corruptRegister &&
                fakeSpi.reads[address_] > fakeSpi.corruptAfterReads)
                return fakeSpi.registers[address_] ^ fakeSpi.corruptMask;
            const uint8_t result = fakeSpi.registers[address_];
            if (fakeSpi.clearInterruptStatus && address_ <= 0x01)
                fakeSpi.registers[address_] = 0;
            return result;
        }
        fakeSpi.writes.push_back(FakeSpiWrite{address_, value});
        fakeSpi.registers[address_] = value;
        if (address_ == 0x0A && (value & 0x10)) {
            fakeSpi.registers[address_] &= ~0x10;
            fakeSpi.fifo.clear();
            fakeSpi.fifoPosition = 0;
            fakeSpi.registers[0x07] = 0;
        }
        return 0;
    }
 private:
    unsigned phase_ = 0;
    uint8_t address_ = 0;
    uint8_t command_ = 0;
};
extern SPIClass SPI;
#endif
