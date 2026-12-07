#include "MAX86141.h"
#include <algorithm>
#include <cstdlib>
#include <iostream>
#include <stdexcept>
#include <string>

namespace driver_fake {
unsigned long nowMs = 0;
uint8_t pinLevels[64] = {};
uint8_t pinModes[64] = {};
std::vector<GpioEvent> gpioEvents;
Chip chip;
}
SPIClass SPI;

namespace {
using namespace max86141;
using namespace driver_fake;

void expect(bool condition, const char *message) {
  if (!condition) throw std::runtime_error(message);
}
void resetFake() {
  chip = Chip{};
  chip.registers[REG_PART_ID] = PART_ID_MAX86141;
  nowMs = 0;
  std::fill(pinLevels, pinLevels + 64, HIGH);
  std::fill(pinModes, pinModes + 64, INPUT);
  gpioEvents.clear();
}
void prepareCaller(SPIClass &bus) {
  pinMode(MAX_CS, OUTPUT);
  digitalWrite(MAX_CS, HIGH);
  pinMode(OTHER_CS, OUTPUT);
  digitalWrite(OTHER_CS, HIGH);
  bus.begin(12, 13, 11, -1);
  gpioEvents.clear();
}
void clearTraffic(SPIClass &bus) {
  bus.transactions.clear();
  gpioEvents.clear();
}
void expectCallerBinding(const SPIClass &bus) {
  expect(bus.beginCalls == 1 && bus.endCalls == 0 && bus.begun,
         "shared API changed the SPI lifecycle");
  expect(bus.lastBeginSclk == 12 && bus.lastBeginMiso == 13 &&
         bus.lastBeginMosi == 11 && bus.lastBeginCs == -1,
         "shared API rebound caller SPI pins");
}
void expectTransactions(const SPIClass &bus) {
  expect(gpioEvents.size() == bus.transactions.size() * 2,
         "unexpected GPIO or pinMode side effects");
  for (size_t i = 0; i < bus.transactions.size(); ++i) {
    const Transaction &transaction = bus.transactions[i];
    expect(transaction.clockHz == 1000000 && transaction.bitOrder == MSBFIRST &&
           transaction.dataMode == SPI_MODE0, "incorrect MAX SPI settings");
    expect(transaction.transmitted.size() == transaction.received.size(),
           "incomplete transaction log");
    const GpioEvent &select = gpioEvents[2 * i];
    const GpioEvent &release = gpioEvents[2 * i + 1];
    expect(!select.modeChange && !release.modeChange &&
           select.pin == MAX_CS && release.pin == MAX_CS &&
           select.value == LOW && release.value == HIGH,
           "a transaction changed another device CS or GPIO configuration");
  }
  expect(pinLevels[MAX_CS] == HIGH && pinLevels[OTHER_CS] == HIGH,
         "a chip select remained active");
}
void expectRegisterRead(const SPIClass &bus, size_t index, uint8_t address) {
  expect(index < bus.transactions.size(), "missing register read transaction");
  const std::vector<uint8_t> &tx = bus.transactions[index].transmitted;
  expect(tx.size() == 3 && tx[0] == address && tx[1] == SPI_READ_COMMAND && tx[2] == 0,
         "incorrect register read wire bytes");
}
void expectFifoTraffic(const SPIClass &bus, uint16_t words) {
  expectTransactions(bus);
  expectCallerBinding(bus);
  expect(bus.transactions.size() == (words ? 3U : 2U),
         "FIFO read did not use one counter snapshot and at most one burst");
  expectRegisterRead(bus, 0, REG_FIFO_OVERFLOW_COUNTER);
  expectRegisterRead(bus, 1, REG_FIFO_DATA_COUNTER);
  if (words) {
    const std::vector<uint8_t> &tx = bus.transactions[2].transmitted;
    expect(tx.size() == 2U + 3U * words && tx[0] == REG_FIFO_DATA &&
           tx[1] == SPI_READ_COMMAND, "incorrect limited FIFO burst length/header");
    for (size_t i = 2; i < tx.size(); ++i)
      expect(tx[i] == 0, "FIFO dummy byte is not zero");
  }
}
uint32_t packedWord(size_t index) {
  static const uint8_t tags[] = {1, 7, 2, 8, 3, 9, 31, 30};
  static const uint32_t values[] = {0, 0x7FFFF, 0x40000, 0x12345, 0x7FF, 1, 0x55555, 0x2AAAA};
  return (static_cast<uint32_t>(tags[index % 8]) << 19) | values[index % 8];
}
void loadWords(size_t count) {
  chip.fifo.clear();
  chip.fifoBytePosition = 0;
  chip.countOverrideEnabled = false;
  for (size_t i = 0; i < count; ++i) chip.fifo.push_back(packedWord(i));
}
struct Destination {
  uint32_t before = 0x13579BDF;
  FifoItem items[128];
  uint32_t after = 0x2468ACE0;
  Destination() {
    for (size_t i = 0; i < 128; ++i) {
      items[i].tag = FifoTag::InvalidData;
      items[i].value = 0xDEADBEEF;
    }
  }
  void verify(size_t read, size_t offset = 0) const {
    expect(before == 0x13579BDF && after == 0x2468ACE0, "FIFO destination guard overwritten");
    for (size_t i = 0; i < 128; ++i) {
      if (i < read) {
        const uint32_t expected = packedWord(offset + i);
        expect(static_cast<uint8_t>(items[i].tag) == ((expected >> 19) & 0x1F) &&
               items[i].value == (expected & 0x7FFFF), "FIFO tag/value decode mismatch");
      } else {
        expect(items[i].tag == FifoTag::InvalidData && items[i].value == 0xDEADBEEF,
               "FIFO read exceeded its reported length or capacity");
      }
    }
  }
};
FifoReadResult staleResult() { return FifoReadResult{777, 888, 99}; }
void expectResult(const FifoReadResult &result, uint16_t available, uint16_t read,
                  uint8_t overflow = 0) {
  expect(result.available == available && result.read == read &&
         result.overflowCount == overflow, "incorrect FIFO result metadata");
}
void initializeShared(MAX86141 &device, SPIClass &bus) {
  prepareCaller(bus);
  expect(device.beginOnSharedBus(false) == Status::Ok, "shared identity initialization failed");
  expectCallerBinding(bus);
  clearTraffic(bus);
}

void run(const std::string &name, int value, int capacity) {
  SPIClass bus;
  MAX86141 device(MAX_CS, bus, 1000000);
  if (name == "shared_begin" || name == "shared_reset") {
    prepareCaller(bus);
    chip.registers[REG_INTERRUPT_STATUS_1] = 0xAA;
    chip.registers[REG_INTERRUPT_STATUS_2] = 0x01;
    const bool reset = name == "shared_reset";
    const Status status = reset ? device.beginOnSharedBus() : device.beginOnSharedBus(false);
    expect(status == Status::Ok && device.initialized(), "shared initialization failed");
    expectCallerBinding(bus);
    expectTransactions(bus);
    expectRegisterRead(bus, 0, REG_PART_ID);
    expect(bus.transactions.size() == (reset ? 5U : 1U), "unexpected shared initialization work");
    if (reset) {
      const std::vector<uint8_t> &write = bus.transactions[1].transmitted;
      expect(write.size() == 3 && write[0] == REG_SYSTEM_CONTROL &&
             write[1] == SPI_WRITE_COMMAND && write[2] == SYSTEM_RESET,
             "shared reset request was not preserved");
      expectRegisterRead(bus, 2, REG_SYSTEM_CONTROL);
      expectRegisterRead(bus, 3, REG_INTERRUPT_STATUS_1);
      expectRegisterRead(bus, 4, REG_INTERRUPT_STATUS_2);
      expect(nowMs == 1 && chip.registers[REG_INTERRUPT_STATUS_1] == 0 &&
             chip.registers[REG_INTERRUPT_STATUS_2] == 0, "reset completion/status clearing changed");
    }
    return;
  }
  if (name == "legacy_begin" || name == "legacy_reset") {
    const bool reset = name == "legacy_reset";
    const Status status = reset ? device.begin() : device.begin(false);
    expect(status == Status::Ok && device.initialized(), "legacy initialization failed");
    expect(bus.beginCalls == 1 && bus.endCalls == 0 && bus.lastBeginSclk == -1 &&
           bus.lastBeginMiso == -1 && bus.lastBeginMosi == -1 && bus.lastBeginCs == -1,
           "legacy begin must keep its no-argument SPI.begin");
    expect(gpioEvents.size() >= 2 && gpioEvents[0].modeChange &&
           gpioEvents[0].pin == MAX_CS && gpioEvents[0].value == OUTPUT &&
           !gpioEvents[1].modeChange && gpioEvents[1].pin == MAX_CS &&
           gpioEvents[1].value == HIGH, "legacy CS initialization changed");
    gpioEvents.erase(gpioEvents.begin(), gpioEvents.begin() + 2);
    expectTransactions(bus);
    expect(bus.transactions.size() == (reset ? 5U : 1U), "legacy reset option changed");
    return;
  }
  if (name == "shared_reprobe") {
    initializeShared(device, bus);
    chip.registers[REG_PART_ID] = 0;
    expect(device.beginOnSharedBus(false) == Status::WrongPart && !device.initialized(),
           "a failed shared re-probe retained an earlier initialization");
    uint8_t ignored = 0;
    expect(device.readRegister(REG_PART_ID, ignored) == Status::NotInitialized,
           "failed re-probe still allowed register operations");
    expectCallerBinding(bus);
    expectTransactions(bus);
    expect(bus.transactions.size() == 1, "failed re-probe performed extra SPI work");
    expectRegisterRead(bus, 0, REG_PART_ID);
    return;
  }
  if (name == "wrong_id") {
    prepareCaller(bus);
    chip.registers[REG_PART_ID] = static_cast<uint8_t>(value);
    const Status expected = value == PART_ID_MAX86140 ? Status::WrongPartMax86140 : Status::WrongPart;
    expect(device.beginOnSharedBus() == expected && !device.initialized(),
           "shared initialization accepted a wrong part");
    expectCallerBinding(bus);
    expectTransactions(bus);
    expect(bus.transactions.size() == 1, "wrong identity must not reset/configure the part");
    expectRegisterRead(bus, 0, REG_PART_ID);
    return;
  }
  if (name == "bad_clock") {
    MAX86141 invalid(MAX_CS, bus, static_cast<uint32_t>(value));
    expect(invalid.beginOnSharedBus() == Status::SpiClockTooHigh &&
           invalid.begin() == Status::SpiClockTooHigh && !invalid.initialized(),
           "invalid SPI clock was not rejected");
    expect(bus.beginCalls == 0 && bus.endCalls == 0 && bus.transactions.empty() &&
           gpioEvents.empty(), "invalid clock changed hardware state");
    return;
  }
  if (name == "reset_timeout") {
    prepareCaller(bus);
    chip.resetStuck = true;
    expect(device.beginOnSharedBus() == Status::ResetTimeout && !device.initialized(),
           "shared initialization did not propagate reset timeout");
    expect(nowMs == 10, "default reset timeout changed");
    expectCallerBinding(bus);
    expectTransactions(bus);
    return;
  }
  Destination output;
  FifoReadResult result = staleResult();
  if (name == "not_initialized") {
    expect(device.readFIFOLimited(output.items, 12, result) == Status::NotInitialized,
           "limited FIFO did not require initialization");
    expectResult(result, 0, 0);
    result = staleResult();
    expect(device.readFIFO(output.items, 12, result) == Status::NotInitialized,
           "legacy FIFO initialization check changed");
    expectResult(result, 0, 0);
    expect(bus.transactions.empty() && bus.beginCalls == 0 && bus.endCalls == 0 &&
           gpioEvents.empty(), "uninitialized FIFO access touched hardware");
    output.verify(0);
    return;
  }
  initializeShared(device, bus);
  if (name == "invalid_argument") {
    loadWords(value == 3 ? 0 : 12);
    FifoItem *items = value == 1 || value == 3 ? nullptr : output.items;
    const size_t limit = value == 2 ? static_cast<size_t>(-1) : static_cast<size_t>(capacity);
    expect(device.readFIFOLimited(items, limit, result) == Status::InvalidArgument,
           "invalid limited FIFO destination/capacity was not rejected");
    expectResult(result, 0, 0);
    expect(bus.transactions.empty() && gpioEvents.empty() && chip.fifoBytePosition == 0,
           "invalid arguments consumed data or touched SPI/GPIO");
    expectCallerBinding(bus);
    output.verify(0);
    return;
  }
  if (name == "limited") {
    loadWords(static_cast<size_t>(value));
    expect(device.readFIFOLimited(output.items, static_cast<size_t>(capacity), result) == Status::Ok,
           "valid limited FIFO call failed (backlog is not BufferTooSmall)");
    const uint16_t read = static_cast<uint16_t>(std::min(value, capacity));
    expectResult(result, static_cast<uint16_t>(value), read);
    expectFifoTraffic(bus, read);
    expect(chip.fifoBytePosition == 3U * read, "limited FIFO did not leave the remaining backlog");
    output.verify(read);
    return;
  }
  if (name == "overflow") {
    loadWords(128);
    chip.registers[REG_FIFO_OVERFLOW_COUNTER] = static_cast<uint8_t>(value);
    // An overflow makes the data counter unreliable, just as in the legacy API.
    chip.countOverrideEnabled = true;
    chip.countOverride = 255;
    expect(device.readFIFOLimited(output.items, 12, result) == Status::FifoOverflow,
           "limited FIFO did not reject overflow");
    expectResult(result, FIFO_DEPTH, 0, static_cast<uint8_t>(value & 0x7F));
    expectFifoTraffic(bus, 0);
    expect(chip.fifoBytePosition == 0, "overflow consumed FIFO data");
    output.verify(0);
    clearTraffic(bus);
    expect(device.readFIFO(output.items, 128, result) == Status::FifoOverflow,
           "legacy overflow behavior changed");
    expectResult(result, FIFO_DEPTH, 0, static_cast<uint8_t>(value & 0x7F));
    expectFifoTraffic(bus, 0);
    return;
  }
  if (name == "invalid_count") {
    loadWords(0);
    chip.countOverrideEnabled = true;
    chip.countOverride = static_cast<uint8_t>(value);
    expect(device.readFIFOLimited(output.items, 12, result) == Status::FifoCountInvalid,
           "limited FIFO accepted a count greater than 128");
    expectResult(result, 0, 0);
    expectFifoTraffic(bus, 0);
    output.verify(0);
    clearTraffic(bus);
    expect(device.readFIFO(output.items, 128, result) == Status::FifoCountInvalid,
           "legacy invalid count behavior changed");
    expectResult(result, 0, 0);
    expectFifoTraffic(bus, 0);
    return;
  }
  if (name == "overflow_reserved_bit") {
    loadWords(1);
    chip.registers[REG_FIFO_OVERFLOW_COUNTER] = 0x80;
    expect(device.readFIFOLimited(output.items, 1, result) == Status::Ok,
           "reserved overflow-counter bit was treated as data loss");
    expectResult(result, 1, 1);
    expectFifoTraffic(bus, 1);
    output.verify(1);
    return;
  }
  if (name == "resume") {
    loadWords(29);
    expect(device.readFIFOLimited(output.items, 12, result) == Status::Ok, "first limited batch failed");
    expectResult(result, 29, 12);
    expectFifoTraffic(bus, 12);
    output.verify(12);
    clearTraffic(bus);
    Destination second;
    expect(device.readFIFOLimited(second.items, 12, result) == Status::Ok, "second limited batch failed");
    expectResult(result, 17, 12);
    expectFifoTraffic(bus, 12);
    second.verify(12, 12);
    clearTraffic(bus);
    Destination tail;
    expect(device.readFIFO(tail.items, 128, result) == Status::Ok, "legacy tail read failed");
    expectResult(result, 5, 5);
    expectFifoTraffic(bus, 5);
    tail.verify(5, 24);
    clearTraffic(bus);
    Destination empty;
    expect(device.readFIFOLimited(empty.items, 12, result) == Status::Ok, "empty tail read failed");
    expectResult(result, 0, 0);
    expectFifoTraffic(bus, 0);
    empty.verify(0);
    return;
  }
  if (name == "legacy_fifo") {
    loadWords(static_cast<size_t>(value));
    FifoItem *items = capacity < 0 ? nullptr : output.items;
    const size_t limit = static_cast<size_t>(capacity < 0 ? -capacity - 1 : capacity);
    const bool tooSmall = static_cast<size_t>(value) > limit || (value != 0 && !items);
    expect(device.readFIFO(items, limit, result) == (tooSmall ? Status::BufferTooSmall : Status::Ok),
           "legacy all-or-nothing/capacity/null behavior changed");
    const uint16_t read = tooSmall ? 0 : static_cast<uint16_t>(value);
    expectResult(result, static_cast<uint16_t>(value), read);
    expectFifoTraffic(bus, read);
    output.verify(read);
    return;
  }
  throw std::runtime_error("unknown test case");
}
}  // namespace

int main(int argc, char **argv) {
  try {
    expect(argc >= 2, "test case argument required");
    resetFake();
    run(argv[1], argc > 2 ? std::atoi(argv[2]) : 0, argc > 3 ? std::atoi(argv[3]) : 0);
    std::cout << "PASS " << argv[1] << '\n';
    return 0;
  } catch (const std::exception &error) {
    std::cerr << "FAIL: " << error.what() << '\n';
    return 1;
  }
}
