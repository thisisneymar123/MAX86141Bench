#include "MAX86141.h"

namespace max86141 {

namespace {
static bool enumInRange(uint8_t value, uint8_t maximum) { return value <= maximum; }
static bool validBias(uint8_t value) { return value == 1 || value == 5 || value == 6 || value == 7; }
static uint8_t systemValue(const Configuration &c, bool shutdown) {
  return static_cast<uint8_t>((c.singlePpg ? SYSTEM_SINGLE_PPG : 0) |
                              (c.lowPower ? SYSTEM_LOW_POWER : 0) |
                              (shutdown ? SYSTEM_SHUTDOWN : 0));
}
} // namespace

Configuration::Configuration()
    : singlePpg(false), lowPower(true), alcDisabled(false), addOffset(false),
      ppg1Range(AdcRange::Microamps16), ppg2Range(AdcRange::Microamps16),
      integrationTime(IntegrationTime::Us117_3), sampleRate(SampleRate::Sps25),
      averaging(SampleAverage::Avg1), ledSettling(LedSettling::Us12),
      digitalFilter(DigitalFilter::CDM), burstEnabled(false), burstRate(BurstRate::Hz8),
      timestampEnabled(false), gpioControl(GpioControl::InternalTimingMuxControl),
      pd1Bias(PhotodiodeBias::Pf0To65), pd2Bias(PhotodiodeBias::Pf0To65),
      pilotCurrent(0), fifoAlmostFull(16), fifoRollover(true),
      fifoStatusClearOnRead(false), fifoAlmostFullOnce(false),
      interruptEnable1(INT_A_FULL), interruptEnable2(0) {
  for (uint8_t i = 0; i < 6; ++i) {
    sequence[i] = LedSequence::None;
    ledCurrent[i] = 0;
    ledRange[i] = LedRange::Milliamp31;
  }
  sequence[0] = LedSequence::Led1;
  sequence[1] = LedSequence::Led2;
}

MAX86141::MAX86141(uint8_t chipSelectPin, SPIClass &spi, uint32_t spiClockHz)
    : chipSelectPin_(chipSelectPin), spi_(spi), spiClockHz_(spiClockHz), initialized_(false) {}

Status MAX86141::begin(bool resetDevice) {
  if (spiClockHz_ == 0 || spiClockHz_ > SPI_MAX_CLOCK_HZ) return Status::SpiClockTooHigh;
  pinMode(chipSelectPin_, OUTPUT);
  digitalWrite(chipSelectPin_, HIGH);
  spi_.begin();
  return initializeDevice(resetDevice);
}

Status MAX86141::beginOnSharedBus(bool resetDevice) {
  if (spiClockHz_ == 0 || spiClockHz_ > SPI_MAX_CLOCK_HZ) return Status::SpiClockTooHigh;
  // Do not initialize/end SPI or reconfigure any GPIO on a caller-owned bus.
  // A failed re-probe must not retain an earlier successful initialization.
  initialized_ = false;
  return initializeDevice(resetDevice);
}

Status MAX86141::initializeDevice(bool resetDevice) {
  uint8_t part = 0;
  Status status = rawRead(REG_PART_ID, part);
  if (status != Status::Ok) return status;
  if (part == PART_ID_MAX86140) return Status::WrongPartMax86140;
  if (part != PART_ID_MAX86141) return Status::WrongPart;
  initialized_ = true;
  if (resetDevice) {
    status = softReset();
    if (status != Status::Ok) initialized_ = false;
  }
  return status;
}

Status MAX86141::identify(uint8_t &partId) {
  Status s = rawRead(REG_PART_ID, partId);
  if (s != Status::Ok) return s;
  if (partId == PART_ID_MAX86141) return Status::Ok;
  return partId == PART_ID_MAX86140 ? Status::WrongPartMax86140 : Status::WrongPart;
}

Status MAX86141::rawRead(uint8_t address, uint8_t &value) {
  spi_.beginTransaction(SPISettings(spiClockHz_, MSBFIRST, SPI_MODE0));
  digitalWrite(chipSelectPin_, LOW);
  spi_.transfer(address);
  spi_.transfer(SPI_READ_COMMAND);
  value = spi_.transfer(0x00);
  digitalWrite(chipSelectPin_, HIGH);
  spi_.endTransaction();
  return Status::Ok;
}

Status MAX86141::rawWrite(uint8_t address, uint8_t value) {
  spi_.beginTransaction(SPISettings(spiClockHz_, MSBFIRST, SPI_MODE0));
  digitalWrite(chipSelectPin_, LOW);
  spi_.transfer(address);
  spi_.transfer(SPI_WRITE_COMMAND);
  spi_.transfer(value);
  digitalWrite(chipSelectPin_, HIGH);
  spi_.endTransaction();
  return Status::Ok;
}

Status MAX86141::readRegister(uint8_t address, uint8_t &value) {
  if (!initialized_) return Status::NotInitialized;
  return rawRead(address, value);
}

Status MAX86141::writeRegister(uint8_t address, uint8_t value) {
  if (!initialized_) return Status::NotInitialized;
  return rawWrite(address, value);
}

Status MAX86141::updateRegister(uint8_t address, uint8_t mask, uint8_t value) {
  if (!initialized_) return Status::NotInitialized;
  uint8_t current = 0;
  Status s = rawRead(address, current);
  if (s != Status::Ok) return s;
  return rawWrite(address, static_cast<uint8_t>((current & ~mask) | (value & mask)));
}

Status MAX86141::softReset(uint16_t timeoutMs) {
  if (!initialized_) return Status::NotInitialized;
  Status s = rawWrite(REG_SYSTEM_CONTROL, SYSTEM_RESET);
  if (s != Status::Ok) return s;
  const unsigned long start = millis();
  uint8_t value = SYSTEM_RESET;
  do {
    delay(1);
    s = rawRead(REG_SYSTEM_CONTROL, value);
    if (s != Status::Ok) return s;
    if ((value & SYSTEM_RESET) == 0) {
      uint8_t ignored = 0;
      s = rawRead(REG_INTERRUPT_STATUS_1, ignored);
      if (s != Status::Ok) return s;
      return rawRead(REG_INTERRUPT_STATUS_2, ignored);
    }
  } while (static_cast<unsigned long>(millis() - start) < timeoutMs);
  return Status::ResetTimeout;
}

Status MAX86141::setShutdown(bool enabled) {
  return updateRegister(REG_SYSTEM_CONTROL, SYSTEM_SHUTDOWN,
                        enabled ? SYSTEM_SHUTDOWN : 0);
}

Status MAX86141::flushFifo() {
  return updateRegister(REG_FIFO_CONFIG_2, FIFO_FLUSH, FIFO_FLUSH);
}

uint16_t MAX86141::nominalSps(SampleRate rate) {
  static const uint16_t table[20] = {25, 50, 84, 100, 200, 400, 25, 50, 84, 100,
                                      8, 16, 32, 64, 128, 256, 512, 1024, 2048, 4096};
  const uint8_t code = static_cast<uint8_t>(rate);
  return code < 20 ? table[code] : 0;
}

uint16_t MAX86141::maximumSps(uint8_t exposures, IntegrationTime tint, bool dualPulse) {
  static const uint16_t single[6][4] = {
      {4096, 2048, 2048, 1024}, {2048, 1024, 1024, 512},
      {1024, 1024, 512, 512}, {1024, 512, 512, 400},
      {512, 512, 512, 256}, {512, 512, 400, 256}};
  static const uint16_t dual[6][4] = {
      {100, 100, 100, 100}, {100, 84, 84, 84}, {50, 50, 50, 50},
      {25, 25, 25, 25}, {25, 25, 25, 25}, {25, 25, 25, 25}};
  if (exposures < 1 || exposures > 6) return 0;
  const uint8_t t = static_cast<uint8_t>(tint);
  if (t > 3) return 0;
  return dualPulse ? dual[exposures - 1][t] : single[exposures - 1][t];
}

Status MAX86141::validateTiming(const Configuration &c, uint8_t exposures) const {
  const uint8_t rateCode = static_cast<uint8_t>(c.sampleRate);
  if (rateCode > 0x13) return Status::InvalidSampleRate;
  const bool dualPulse = rateCode >= 0x06 && rateCode <= 0x09;
  if (nominalSps(c.sampleRate) > maximumSps(exposures, c.integrationTime, dualPulse))
    return Status::UnsupportedTiming;
  // Rev 5 conflicts: Detailed Description says LP <=128 sps; register text says <=256.
  // The conservative limit is therefore 128 sps.
  if (c.lowPower && nominalSps(c.sampleRate) > 128) return Status::LowPowerRateTooHigh;
  if (c.burstEnabled) {
    // Maximum SMP_AVE code from the Rev 5 PPG Configuration 3 table.
    static const int8_t maximumAverage[20][4] = {
      {1, -1, -1, -1}, {2, 0, -1, -1}, {3, 1, -1, -1}, {3, 1, -1, -1},
      {4, 2, 0, -1}, {5, 3, 1, -1}, {1, -1, -1, -1}, {2, 0, -1, -1},
      {3, 1, -1, -1}, {3, 1, -1, -1}, {-1, -1, -1, -1}, {0, -1, -1, -1},
      {1, -1, -1, -1}, {2, 0, -1, -1}, {3, 1, 0, -1}, {4, 2, 1, -1},
      {5, 3, 2, -1}, {6, 4, 3, 0}, {7, 5, 4, 1}, {7, 6, 5, 2}
    };
    const int8_t maximum = maximumAverage[rateCode][static_cast<uint8_t>(c.burstRate)];
    if (maximum < 0 || static_cast<uint8_t>(c.averaging) > static_cast<uint8_t>(maximum))
      return Status::UnsupportedTiming;
  }
  return Status::Ok;
}

Status MAX86141::validate(const Configuration &c) const {
  if (!enumInRange(static_cast<uint8_t>(c.ppg1Range), 3) ||
      !enumInRange(static_cast<uint8_t>(c.ppg2Range), 3) ||
      !enumInRange(static_cast<uint8_t>(c.integrationTime), 3) ||
      !enumInRange(static_cast<uint8_t>(c.averaging), 7) ||
      !enumInRange(static_cast<uint8_t>(c.ledSettling), 3) ||
      !enumInRange(static_cast<uint8_t>(c.digitalFilter), 1) ||
      !enumInRange(static_cast<uint8_t>(c.burstRate), 3) ||
      !enumInRange(static_cast<uint8_t>(c.gpioControl), 0x0A) ||
      c.fifoAlmostFull > 127 || (c.interruptEnable1 & 0x01) != 0 ||
      (c.interruptEnable2 & 0xFE) != 0)
    return Status::InvalidArgument;
  if (!validBias(static_cast<uint8_t>(c.pd1Bias)) ||
      !validBias(static_cast<uint8_t>(c.pd2Bias))) return Status::InvalidPhotodiodeBias;

  bool sawNone = false;
  uint8_t exposures = 0;
  for (uint8_t i = 0; i < 6; ++i) {
    const uint8_t sequence = static_cast<uint8_t>(c.sequence[i]);
    if (sequence > 0x0C) return Status::InvalidLedSequence;
    if (sequence == 0) sawNone = true;
    else {
      if (sawNone) return Status::InvalidLedSequence;
      ++exposures;
    }
    if (static_cast<uint8_t>(c.ledRange[i]) > 3) return Status::InvalidArgument;
  }
  if (exposures == 0) return Status::InvalidLedSequence;
  return validateTiming(c, exposures);
}

uint8_t MAX86141::packSequencePair(LedSequence first, LedSequence second) {
  return static_cast<uint8_t>((static_cast<uint8_t>(second) << 4) |
                              static_cast<uint8_t>(first));
}

uint8_t MAX86141::packLedRanges(const LedRange *ranges) {
  return static_cast<uint8_t>(static_cast<uint8_t>(ranges[0]) |
                              (static_cast<uint8_t>(ranges[1]) << 2) |
                              (static_cast<uint8_t>(ranges[2]) << 4));
}

Status MAX86141::writeVerified(uint8_t address, uint8_t value, uint8_t verifyMask) {
  Status s = rawWrite(address, value);
  if (s != Status::Ok || verifyMask == 0) return s;
  uint8_t actual = 0;
  s = rawRead(address, actual);
  if (s != Status::Ok) return s;
  return (actual & verifyMask) == (value & verifyMask) ? Status::Ok : Status::VerifyFailed;
}

Status MAX86141::configure(const Configuration &c, bool verify) {
  if (!initialized_) return Status::NotInitialized;
  Status s = validate(c);
  if (s != Status::Ok) return s;

  // Halt conversions before changing timing and optical routing.
  s = writeVerified(REG_SYSTEM_CONTROL, systemValue(c, true), verify ? 0x0E : 0);
  if (s != Status::Ok) return s;

  const uint8_t sync = static_cast<uint8_t>((c.timestampEnabled ? SYNC_TIMESTAMP_ENABLE : 0) |
                                             static_cast<uint8_t>(c.gpioControl));
  const uint8_t ppg1 = static_cast<uint8_t>((c.alcDisabled ? PPG_ALC_DISABLE : 0) |
      (c.addOffset ? PPG_ADD_OFFSET : 0) | (static_cast<uint8_t>(c.ppg2Range) << 4) |
      (static_cast<uint8_t>(c.ppg1Range) << 2) | static_cast<uint8_t>(c.integrationTime));
  const uint8_t ppg2 = static_cast<uint8_t>((static_cast<uint8_t>(c.sampleRate) << 3) |
                                             static_cast<uint8_t>(c.averaging));
  const uint8_t ppg3 = static_cast<uint8_t>((static_cast<uint8_t>(c.ledSettling) << 6) |
      (c.digitalFilter == DigitalFilter::FDM ? PPG_DIGITAL_FILTER_FDM : 0) |
      (static_cast<uint8_t>(c.burstRate) << 1) | (c.burstEnabled ? PPG_BURST_ENABLE : 0));
  const uint8_t fifo2 = static_cast<uint8_t>((c.fifoStatusClearOnRead ? FIFO_STATUS_CLEAR_ON_READ : 0) |
      (c.fifoAlmostFullOnce ? FIFO_AFULL_ONCE : 0) | (c.fifoRollover ? FIFO_ROLLOVER : 0));
  const uint8_t pdbias = static_cast<uint8_t>((static_cast<uint8_t>(c.pd2Bias) << 4) |
                                               static_cast<uint8_t>(c.pd1Bias));

  const struct { uint8_t address, value, verifyMask; } writes[] = {
    {REG_INTERRUPT_ENABLE_1, c.interruptEnable1, 0xFE},
    {REG_INTERRUPT_ENABLE_2, c.interruptEnable2, 0x01},
    {REG_FIFO_CONFIG_1, c.fifoAlmostFull, 0x7F},
    {REG_FIFO_CONFIG_2, fifo2, 0x0E},
    {REG_PPG_SYNC_CONTROL, sync, 0x9F},
    {REG_PPG_CONFIG_1, ppg1, 0xFF}, {REG_PPG_CONFIG_2, ppg2, 0xFF},
    {REG_PPG_CONFIG_3, ppg3, 0xE7}, {REG_PHOTODIODE_BIAS, pdbias, 0x77},
    {REG_LED_SEQUENCE_1, packSequencePair(c.sequence[0], c.sequence[1]), 0xFF},
    {REG_LED_SEQUENCE_2, packSequencePair(c.sequence[2], c.sequence[3]), 0xFF},
    {REG_LED_SEQUENCE_3, packSequencePair(c.sequence[4], c.sequence[5]), 0xFF},
    {REG_LED1_PA, c.ledCurrent[0], 0xFF}, {REG_LED2_PA, c.ledCurrent[1], 0xFF},
    {REG_LED3_PA, c.ledCurrent[2], 0xFF}, {REG_LED4_PA, c.ledCurrent[3], 0xFF},
    {REG_LED5_PA, c.ledCurrent[4], 0xFF}, {REG_LED6_PA, c.ledCurrent[5], 0xFF},
    {REG_LED_PILOT_PA, c.pilotCurrent, 0xFF},
    {REG_LED_RANGE_1, packLedRanges(&c.ledRange[0]), 0x3F},
    {REG_LED_RANGE_2, packLedRanges(&c.ledRange[3]), 0x3F}
  };
  for (size_t i = 0; i < sizeof(writes) / sizeof(writes[0]); ++i) {
    s = writeVerified(writes[i].address, writes[i].value,
                      verify ? writes[i].verifyMask : 0);
    if (s != Status::Ok) return s;
  }
  s = flushFifo();
  if (s != Status::Ok) return s;
  s = writeVerified(REG_SYSTEM_CONTROL, systemValue(c, false), verify ? 0x0E : 0);
  if (s != Status::Ok) {
    (void)rawWrite(REG_SYSTEM_CONTROL, systemValue(c, true));
    return s;
  }
  if (!verify) return Status::Ok;

  // The device can silently clamp an infeasible rate/average or disable burst.
  // Re-check those auto-adjusted fields after conversions have been started.
  uint8_t actual = 0;
  s = rawRead(REG_PPG_CONFIG_2, actual);
  if (s != Status::Ok || actual != ppg2) {
    const Status failure = s != Status::Ok ? s : Status::VerifyFailed;
    (void)rawWrite(REG_SYSTEM_CONTROL, systemValue(c, true));
    return failure;
  }
  s = rawRead(REG_PPG_CONFIG_3, actual);
  if (s != Status::Ok || (actual & 0xE7) != (ppg3 & 0xE7)) {
    const Status failure = s != Status::Ok ? s : Status::VerifyFailed;
    (void)rawWrite(REG_SYSTEM_CONTROL, systemValue(c, true));
    return failure;
  }
  return Status::Ok;
}

Status MAX86141::fifoAvailable(uint16_t &available, uint8_t &overflowCount) {
  if (!initialized_) return Status::NotInitialized;
  uint8_t count = 0;
  Status s = rawRead(REG_FIFO_OVERFLOW_COUNTER, overflowCount);
  if (s != Status::Ok) return s;
  overflowCount &= 0x7F;
  s = rawRead(REG_FIFO_DATA_COUNTER, count);
  if (s != Status::Ok) return s;
  if (overflowCount == 0 && count > FIFO_DEPTH) return Status::FifoCountInvalid;
  available = overflowCount == 0 ? count : FIFO_DEPTH;
  return Status::Ok;
}

Status MAX86141::readFIFO(FifoItem *items, size_t capacity, FifoReadResult &result) {
  result.available = result.read = 0;
  result.overflowCount = 0;
  if (!initialized_) return Status::NotInitialized;
  Status s = fifoAvailable(result.available, result.overflowCount);
  if (s != Status::Ok) return s;
  if (result.overflowCount != 0) return Status::FifoOverflow;
  if (result.available > capacity || (result.available != 0 && items == 0))
    return Status::BufferTooSmall;
  if (result.available == 0) return Status::Ok;

  readFifoItems(items, result.available);
  result.read = result.available;
  return Status::Ok;
}

Status MAX86141::readFIFOLimited(FifoItem *items, size_t capacity, FifoReadResult &result) {
  result.available = result.read = 0;
  result.overflowCount = 0;
  if (!initialized_) return Status::NotInitialized;
  if (items == 0 || capacity == 0 || capacity > FIFO_DEPTH) return Status::InvalidArgument;
  Status s = fifoAvailable(result.available, result.overflowCount);
  if (s != Status::Ok) return s;
  if (result.overflowCount != 0) return Status::FifoOverflow;
  const uint16_t count = result.available < capacity ? result.available : static_cast<uint16_t>(capacity);
  if (count == 0) return Status::Ok;

  readFifoItems(items, count);
  result.read = count;
  return Status::Ok;
}

void MAX86141::readFifoItems(FifoItem *items, uint16_t count) {
  spi_.beginTransaction(SPISettings(spiClockHz_, MSBFIRST, SPI_MODE0));
  digitalWrite(chipSelectPin_, LOW);
  spi_.transfer(REG_FIFO_DATA);
  spi_.transfer(SPI_READ_COMMAND);
  for (uint16_t i = 0; i < count; ++i) {
    const uint8_t a = spi_.transfer(0x00);
    const uint8_t b = spi_.transfer(0x00);
    const uint8_t c = spi_.transfer(0x00);
    items[i].tag = static_cast<FifoTag>((a >> 3) & 0x1F);
    items[i].value = ((static_cast<uint32_t>(a) << 16) |
                      (static_cast<uint32_t>(b) << 8) | c) & 0x7FFFFUL;
  }
  digitalWrite(chipSelectPin_, HIGH);
  spi_.endTransaction();
}

Status MAX86141::startTemperatureMeasurement() {
  return writeRegister(REG_DIE_TEMP_CONFIG, TEMP_ENABLE);
}

Status MAX86141::temperatureReady(bool &ready) {
  uint8_t config = 0;
  Status s = readRegister(REG_DIE_TEMP_CONFIG, config);
  if (s != Status::Ok) return s;
  ready = (config & TEMP_ENABLE) == 0; // TEMP_EN self-clears on completion.
  return Status::Ok;
}

Status MAX86141::readTemperature(float &degreesC) {
  if (!initialized_) return Status::NotInitialized;
  // Rev 5 explicitly requires integer and fraction to be read in one burst.
  spi_.beginTransaction(SPISettings(spiClockHz_, MSBFIRST, SPI_MODE0));
  digitalWrite(chipSelectPin_, LOW);
  spi_.transfer(REG_DIE_TEMP_INTEGER);
  spi_.transfer(SPI_READ_COMMAND);
  const int8_t integer = static_cast<int8_t>(spi_.transfer(0x00));
  const uint8_t fraction = static_cast<uint8_t>(spi_.transfer(0x00) & 0x0F);
  digitalWrite(chipSelectPin_, HIGH);
  spi_.endTransaction();
  degreesC = static_cast<float>(integer) + static_cast<float>(fraction) * 0.0625f;
  return Status::Ok;
}

Status MAX86141::measureTemperature(float &degreesC, uint16_t timeoutMs) {
  Status s = startTemperatureMeasurement();
  if (s != Status::Ok) return s;
  const unsigned long start = millis();
  bool ready = false;
  do {
    delay(1);
    s = temperatureReady(ready);
    if (s != Status::Ok) return s;
    if (ready) return readTemperature(degreesC);
  } while (static_cast<unsigned long>(millis() - start) < timeoutMs);
  return Status::TemperatureTimeout;
}

float MAX86141::ledCurrentMilliamp(uint8_t code, LedRange range) {
  static const float fullScale[4] = {31.0f, 62.0f, 93.0f, 124.0f};
  const uint8_t r = static_cast<uint8_t>(range);
  return r < 4 ? (static_cast<float>(code) * fullScale[r] / 255.0f) : 0.0f;
}

uint8_t MAX86141::ledCurrentCode(float milliamp, LedRange range) {
  static const float fullScale[4] = {31.0f, 62.0f, 93.0f, 124.0f};
  const uint8_t r = static_cast<uint8_t>(range);
  if (r >= 4 || milliamp <= 0.0f) return 0;
  if (milliamp >= fullScale[r]) return 255;
  return static_cast<uint8_t>(milliamp * 255.0f / fullScale[r] + 0.5f);
}

const char *MAX86141::statusString(Status status) {
  switch (status) {
    case Status::Ok: return "ok";
    case Status::NotInitialized: return "not initialized";
    case Status::InvalidArgument: return "invalid argument";
    case Status::SpiClockTooHigh: return "SPI clock exceeds 4 MHz";
    case Status::WrongPartMax86140: return "MAX86140 detected (one PPG channel)";
    case Status::WrongPart: return "unexpected part ID";
    case Status::ResetTimeout: return "soft-reset timeout";
    case Status::TemperatureTimeout: return "temperature timeout";
    case Status::InvalidLedSequence: return "invalid/non-contiguous LED sequence";
    case Status::InvalidSampleRate: return "reserved sample-rate code";
    case Status::InvalidPhotodiodeBias: return "not-recommended photodiode bias";
    case Status::LowPowerRateTooHigh: return "low-power mode limited to 128 sps";
    case Status::UnsupportedTiming: return "exposure/TINT/sample-rate combination unsupported";
    case Status::FifoOverflow: return "FIFO data lost";
    case Status::FifoCountInvalid: return "FIFO count exceeds 128";
    case Status::BufferTooSmall: return "FIFO destination capacity too small";
    case Status::VerifyFailed: return "register readback mismatch";
  }
  return "unknown";
}

} // namespace max86141
