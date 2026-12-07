#ifndef MAX86141_H
#define MAX86141_H

#include <Arduino.h>
#include <SPI.h>
#include "MAX86141Registers.h"

namespace max86141 {

enum class Status : uint8_t {
  Ok = 0,
  NotInitialized,
  InvalidArgument,
  SpiClockTooHigh,
  WrongPartMax86140,
  WrongPart,
  ResetTimeout,
  TemperatureTimeout,
  InvalidLedSequence,
  InvalidSampleRate,
  InvalidPhotodiodeBias,
  LowPowerRateTooHigh,
  UnsupportedTiming,
  FifoOverflow,
  FifoCountInvalid,
  BufferTooSmall,
  VerifyFailed
};

struct FifoItem {
  FifoTag tag;
  uint32_t value; // 19-bit optical value, or 19-bit timestamp.
};

struct FifoReadResult {
  uint16_t available;
  uint16_t read;
  uint8_t overflowCount;
};

struct Configuration {
  bool singlePpg;
  bool lowPower;
  bool alcDisabled;
  bool addOffset;
  AdcRange ppg1Range;
  AdcRange ppg2Range;
  IntegrationTime integrationTime;
  SampleRate sampleRate;
  SampleAverage averaging;
  LedSettling ledSettling;
  DigitalFilter digitalFilter;
  bool burstEnabled;
  BurstRate burstRate;
  bool timestampEnabled;
  GpioControl gpioControl;
  PhotodiodeBias pd1Bias;
  PhotodiodeBias pd2Bias;
  LedSequence sequence[6];
  uint8_t ledCurrent[6];
  LedRange ledRange[6];
  uint8_t pilotCurrent;
  uint8_t fifoAlmostFull;
  bool fifoRollover;
  bool fifoStatusClearOnRead;
  bool fifoAlmostFullOnce;
  uint8_t interruptEnable1;
  uint8_t interruptEnable2;

  Configuration();
};

class MAX86141 {
 public:
  explicit MAX86141(uint8_t chipSelectPin, SPIClass &spi = SPI,
                    uint32_t spiClockHz = SPI_MAX_CLOCK_HZ);

  Status begin(bool resetDevice = true);
  // Caller owns SPI.begin/end and configures this CS as OUTPUT/HIGH first.
  // All other chip selects must remain inactive; serialize calls on the bus.
  // Performs identity/optional reset without changing bus or GPIO bindings.
  Status beginOnSharedBus(bool resetDevice = true);
  Status configure(const Configuration &configuration, bool verify = true);
  Status validate(const Configuration &configuration) const;

  Status readRegister(uint8_t address, uint8_t &value);
  Status writeRegister(uint8_t address, uint8_t value);
  Status updateRegister(uint8_t address, uint8_t mask, uint8_t value);
  Status softReset(uint16_t timeoutMs = 10);
  Status setShutdown(bool enabled);
  Status flushFifo();

  Status fifoAvailable(uint16_t &available, uint8_t &overflowCount);
  // Legacy all-or-nothing snapshot read: insufficient space is BufferTooSmall.
  Status readFIFO(FifoItem *items, size_t capacity, FifoReadResult &result);
  // One snapshot and at most one burst of min(available, capacity) words.
  // Requires non-null items and capacity 1..FIFO_DEPTH, even for an empty FIFO.
  // result.available is the snapshot count; unread words remain in the FIFO.
  Status readFIFOLimited(FifoItem *items, size_t capacity, FifoReadResult &result);

  Status startTemperatureMeasurement();
  Status temperatureReady(bool &ready);
  Status readTemperature(float &degreesC);
  Status measureTemperature(float &degreesC, uint16_t timeoutMs = 50);

  Status identify(uint8_t &partId);
  bool initialized() const { return initialized_; }
  uint32_t spiClockHz() const { return spiClockHz_; }

  static float ledCurrentMilliamp(uint8_t code, LedRange range);
  static uint8_t ledCurrentCode(float milliamp, LedRange range);
  static const char *statusString(Status status);

 private:
  Status initializeDevice(bool resetDevice);
  void readFifoItems(FifoItem *items, uint16_t count);
  Status rawRead(uint8_t address, uint8_t &value);
  Status rawWrite(uint8_t address, uint8_t value);
  Status writeVerified(uint8_t address, uint8_t value, uint8_t verifyMask);
  Status validateTiming(const Configuration &configuration, uint8_t exposures) const;
  static uint16_t nominalSps(SampleRate rate);
  static uint16_t maximumSps(uint8_t exposures, IntegrationTime tint, bool dualPulse);
  static uint8_t packSequencePair(LedSequence first, LedSequence second);
  static uint8_t packLedRanges(const LedRange *ranges);

  uint8_t chipSelectPin_;
  SPIClass &spi_;
  uint32_t spiClockHz_;
  bool initialized_;
};

} // namespace max86141

// Convenience aliases for sketches that prefer the global namespace.
using MAX86141 = max86141::MAX86141;
using MAX86141Configuration = max86141::Configuration;
using MAX86141Status = max86141::Status;
using MAX86141FifoItem = max86141::FifoItem;
using MAX86141FifoReadResult = max86141::FifoReadResult;

#endif
