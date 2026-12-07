#ifndef MAX86141_DRIVER_FAKE_SPI_H
#define MAX86141_DRIVER_FAKE_SPI_H

#include "Arduino.h"
#include <stdexcept>
#include <vector>

#define MSBFIRST 1
#define SPI_MODE0 0

class SPISettings {
 public:
  SPISettings(uint32_t clock, uint8_t order, uint8_t mode)
      : clockHz(clock), bitOrder(order), dataMode(mode) {}
  uint32_t clockHz;
  uint8_t bitOrder;
  uint8_t dataMode;
};

namespace driver_fake {
static const uint8_t MAX_CS = 17;
static const uint8_t OTHER_CS = 10;
struct Transaction {
  uint32_t clockHz;
  uint8_t bitOrder;
  uint8_t dataMode;
  std::vector<uint8_t> transmitted;
  std::vector<uint8_t> received;
};
struct Chip {
  uint8_t registers[256] = {};
  std::vector<uint32_t> fifo;
  size_t fifoBytePosition = 0;
  bool countOverrideEnabled = false;
  uint8_t countOverride = 0;
  bool resetStuck = false;
};
extern Chip chip;
}

class SPIClass {
 public:
  void begin(int8_t sclk = -1, int8_t miso = -1, int8_t mosi = -1, int8_t cs = -1) {
    ++beginCalls;
    // Keep the binding observable even if a no-argument begin would be a no-op
    // in one particular Arduino release. Shared initialization must not call it.
    lastBeginSclk = sclk;
    lastBeginMiso = miso;
    lastBeginMosi = mosi;
    lastBeginCs = cs;
    begun = true;
  }
  void end() { ++endCalls; begun = false; }
  void beginTransaction(const SPISettings &settings) {
    require(begun && !active_, "transaction needs a caller-initialized, idle bus");
    require(driver_fake::pinLevels[driver_fake::MAX_CS] == HIGH &&
            driver_fake::pinLevels[driver_fake::OTHER_CS] == HIGH,
            "both CS lines must be inactive before a MAX transaction");
    active_ = true;
    phase_ = 0;
    transactions.push_back(driver_fake::Transaction{
        settings.clockHz, settings.bitOrder, settings.dataMode, {}, {}});
  }
  void endTransaction() {
    require(active_, "transaction end without start");
    require(driver_fake::pinLevels[driver_fake::MAX_CS] == HIGH &&
            driver_fake::pinLevels[driver_fake::OTHER_CS] == HIGH,
            "MAX must release CS before releasing the bus");
    active_ = false;
  }
  uint8_t transfer(uint8_t value) {
    require(active_, "transfer outside transaction");
    require(driver_fake::pinModes[driver_fake::MAX_CS] == OUTPUT &&
            driver_fake::pinLevels[driver_fake::MAX_CS] == LOW &&
            driver_fake::pinLevels[driver_fake::OTHER_CS] == HIGH,
            "only the configured MAX CS may be active during a transfer");
    transactions.back().transmitted.push_back(value);
    uint8_t received = 0;
    if (phase_ == 0) address_ = value;
    else if (phase_ == 1) command_ = value;
    else if (command_ == 0xFF) received = readByte();
    else if (command_ == 0x00) writeByte(value);
    else throw std::runtime_error("unexpected SPI command");
    ++phase_;
    transactions.back().received.push_back(received);
    return received;
  }

  bool begun = false;
  unsigned beginCalls = 0;
  unsigned endCalls = 0;
  int8_t lastBeginSclk = -1;
  int8_t lastBeginMiso = -1;
  int8_t lastBeginMosi = -1;
  int8_t lastBeginCs = -1;
  std::vector<driver_fake::Transaction> transactions;

 private:
  static void require(bool condition, const char *message) {
    if (!condition) throw std::runtime_error(message);
  }
  uint8_t readByte() {
    driver_fake::Chip &chip = driver_fake::chip;
    if (address_ == 0x07) {
      return chip.countOverrideEnabled ? chip.countOverride :
          static_cast<uint8_t>(chip.fifo.size() - chip.fifoBytePosition / 3);
    }
    if (address_ == 0x08) {
      require(chip.fifoBytePosition < chip.fifo.size() * 3,
              "driver read beyond the available FIFO bytes");
      const uint32_t word = chip.fifo[chip.fifoBytePosition / 3];
      const uint8_t shift = static_cast<uint8_t>(16 - (chip.fifoBytePosition % 3) * 8);
      ++chip.fifoBytePosition;
      return static_cast<uint8_t>(word >> shift);
    }
    if (address_ == 0x0D && !chip.resetStuck) chip.registers[address_] &= ~uint8_t(1);
    const uint8_t result = chip.registers[address_];
    if (address_ <= 0x01) chip.registers[address_] = 0;
    return result;
  }
  void writeByte(uint8_t value) {
    driver_fake::chip.registers[address_] = value;
  }
  bool active_ = false;
  size_t phase_ = 0;
  uint8_t address_ = 0;
  uint8_t command_ = 0;
};

extern SPIClass SPI;
#endif
