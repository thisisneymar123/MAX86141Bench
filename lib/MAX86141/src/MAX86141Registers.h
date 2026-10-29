#ifndef MAX86141_REGISTERS_H
#define MAX86141_REGISTERS_H

#include <stdint.h>

namespace max86141 {

enum Register : uint8_t {
  REG_INTERRUPT_STATUS_1 = 0x00,
  REG_INTERRUPT_STATUS_2 = 0x01,
  REG_INTERRUPT_ENABLE_1 = 0x02,
  REG_INTERRUPT_ENABLE_2 = 0x03,
  REG_FIFO_WRITE_POINTER = 0x04,
  REG_FIFO_READ_POINTER = 0x05,
  REG_FIFO_OVERFLOW_COUNTER = 0x06,
  REG_FIFO_DATA_COUNTER = 0x07,
  REG_FIFO_DATA = 0x08,
  REG_FIFO_CONFIG_1 = 0x09,
  REG_FIFO_CONFIG_2 = 0x0A,
  REG_SYSTEM_CONTROL = 0x0D,
  REG_PPG_SYNC_CONTROL = 0x10,
  REG_PPG_CONFIG_1 = 0x11,
  REG_PPG_CONFIG_2 = 0x12,
  REG_PPG_CONFIG_3 = 0x13,
  REG_PROX_INTERRUPT_THRESHOLD = 0x14,
  REG_PHOTODIODE_BIAS = 0x15,
  REG_PICKET_FENCE = 0x16,
  REG_LED_SEQUENCE_1 = 0x20,
  REG_LED_SEQUENCE_2 = 0x21,
  REG_LED_SEQUENCE_3 = 0x22,
  REG_LED1_PA = 0x23,
  REG_LED2_PA = 0x24,
  REG_LED3_PA = 0x25,
  REG_LED4_PA = 0x26,
  REG_LED5_PA = 0x27,
  REG_LED6_PA = 0x28,
  REG_LED_PILOT_PA = 0x29,
  REG_LED_RANGE_1 = 0x2A,
  REG_LED_RANGE_2 = 0x2B,
  REG_S1_HI_RES_DAC1 = 0x2C,
  REG_S2_HI_RES_DAC1 = 0x2D,
  REG_S3_HI_RES_DAC1 = 0x2E,
  REG_S4_HI_RES_DAC1 = 0x2F,
  REG_S5_HI_RES_DAC1 = 0x30,
  REG_S6_HI_RES_DAC1 = 0x31,
  REG_S1_HI_RES_DAC2 = 0x32,
  REG_S2_HI_RES_DAC2 = 0x33,
  REG_S3_HI_RES_DAC2 = 0x34,
  REG_S4_HI_RES_DAC2 = 0x35,
  REG_S5_HI_RES_DAC2 = 0x36,
  REG_S6_HI_RES_DAC2 = 0x37,
  REG_DIE_TEMP_CONFIG = 0x40,
  REG_DIE_TEMP_INTEGER = 0x41,
  REG_DIE_TEMP_FRACTION = 0x42,
  REG_SHA_COMMAND = 0xF0,
  REG_SHA_CONFIG = 0xF1,
  REG_MEMORY_CONTROL = 0xF2,
  REG_MEMORY_INDEX = 0xF3,
  REG_MEMORY_DATA = 0xF4,
  REG_PART_ID = 0xFF
};

static const uint8_t SPI_WRITE_COMMAND = 0x00;
static const uint8_t SPI_READ_COMMAND = 0xFF;
static const uint32_t SPI_MAX_CLOCK_HZ = 4000000UL;
static const uint8_t PART_ID_MAX86140 = 0x24;
static const uint8_t PART_ID_MAX86141 = 0x25;
static const uint16_t FIFO_DEPTH = 128;

enum Interrupt1Mask : uint8_t {
  INT_A_FULL = 0x80, INT_DATA_READY = 0x40, INT_ALC_OVERFLOW = 0x20,
  INT_PROXIMITY = 0x10, INT_LED_COMPLIANCE = 0x08,
  INT_DIE_TEMP_READY = 0x04, INT_VDD_OUT_OF_RANGE = 0x02,
  INT_POWER_READY = 0x01
};
static const uint8_t INT_SHA_DONE = 0x01;

// Public field masks and shifts from the Rev 5 register map. Full-width
// registers use 0xFF and shift 0 so generic register tooling can use them too.
enum FieldMask : uint8_t {
  MASK_FULL_BYTE = 0xFF,
  MASK_INTERRUPT_ENABLE_1 = 0xFE,
  MASK_INTERRUPT_STATUS_2 = 0x01,
  MASK_INTERRUPT_ENABLE_2 = 0x01,
  MASK_FIFO_POINTER = 0x7F,
  MASK_FIFO_OVERFLOW_COUNTER = 0x7F,
  MASK_FIFO_ALMOST_FULL = 0x7F,
  MASK_FIFO_CONFIG_2 = 0x1E,
  MASK_SYSTEM_CONTROL = 0x0F,
  MASK_TIMESTAMP_ENABLE = 0x80,
  MASK_FORCE_SYNC = 0x10,
  MASK_GPIO_CONTROL = 0x0F,
  MASK_ALC_DISABLE = 0x80,
  MASK_ADD_OFFSET = 0x40,
  MASK_PPG2_ADC_RANGE = 0x30,
  MASK_PPG1_ADC_RANGE = 0x0C,
  MASK_PPG_INTEGRATION_TIME = 0x03,
  MASK_PPG_SAMPLE_RATE = 0xF8,
  MASK_SAMPLE_AVERAGE = 0x07,
  MASK_LED_SETTLING = 0xC0,
  MASK_DIGITAL_FILTER = 0x20,
  MASK_BURST_RATE = 0x06,
  MASK_BURST_ENABLE = 0x01,
  MASK_PD2_BIAS = 0x70,
  MASK_PD1_BIAS = 0x07,
  MASK_PICKET_FENCE_ENABLE = 0x80,
  MASK_PICKET_FENCE_ORDER = 0x40,
  MASK_PICKET_FENCE_TIME_CONSTANT = 0x30,
  MASK_PICKET_FENCE_INITIAL_VALUE = 0x0C,
  MASK_PICKET_FENCE_THRESHOLD = 0x03,
  MASK_LED_SEQUENCE_EVEN = 0xF0,
  MASK_LED_SEQUENCE_ODD = 0x0F,
  MASK_LED3_RANGE = 0x30,
  MASK_LED2_RANGE = 0x0C,
  MASK_LED1_RANGE = 0x03,
  MASK_HI_RES_DAC_OVERRIDE = 0x80,
  MASK_HI_RES_DAC_CODE = 0x3F,
  MASK_TEMP_ENABLE = 0x01,
  MASK_TEMP_FRACTION = 0x0F,
  MASK_SHA_ENABLE = 0x02,
  MASK_SHA_START = 0x01,
  MASK_MEMORY_WRITE_ENABLE = 0x02,
  MASK_MEMORY_BANK = 0x01
};

enum FieldShift : uint8_t {
  SHIFT_ZERO = 0,
  SHIFT_TIMESTAMP_ENABLE = 7,
  SHIFT_FORCE_SYNC = 4,
  SHIFT_PPG2_ADC_RANGE = 4,
  SHIFT_PPG1_ADC_RANGE = 2,
  SHIFT_PPG_SAMPLE_RATE = 3,
  SHIFT_LED_SETTLING = 6,
  SHIFT_DIGITAL_FILTER = 5,
  SHIFT_BURST_RATE = 1,
  SHIFT_PD2_BIAS = 4,
  SHIFT_PICKET_FENCE_ENABLE = 7,
  SHIFT_PICKET_FENCE_ORDER = 6,
  SHIFT_PICKET_FENCE_TIME_CONSTANT = 4,
  SHIFT_PICKET_FENCE_INITIAL_VALUE = 2,
  SHIFT_LED_SEQUENCE_EVEN = 4,
  SHIFT_LED3_RANGE = 4,
  SHIFT_LED2_RANGE = 2,
  SHIFT_HI_RES_DAC_OVERRIDE = 7,
  SHIFT_SHA_ENABLE = 1,
  SHIFT_MEMORY_WRITE_ENABLE = 1
};

enum FifoConfig2Mask : uint8_t {
  FIFO_FLUSH = 0x10, FIFO_STATUS_CLEAR_ON_READ = 0x08,
  FIFO_AFULL_ONCE = 0x04, FIFO_ROLLOVER = 0x02
};

enum SystemControlMask : uint8_t {
  SYSTEM_SINGLE_PPG = 0x08, SYSTEM_LOW_POWER = 0x04,
  SYSTEM_SHUTDOWN = 0x02, SYSTEM_RESET = 0x01
};

enum PpgSyncMask : uint8_t {
  SYNC_TIMESTAMP_ENABLE = 0x80, SYNC_FORCE = 0x10
};
enum PpgConfig1Mask : uint8_t {
  PPG_ALC_DISABLE = 0x80, PPG_ADD_OFFSET = 0x40
};
enum PpgConfig3Mask : uint8_t {
  PPG_DIGITAL_FILTER_FDM = 0x20, PPG_BURST_ENABLE = 0x01
};
enum PicketFenceMask : uint8_t {
  PICKET_FENCE_ENABLE = 0x80, PICKET_FENCE_FOUR_POINT = 0x40
};
static const uint8_t HI_RES_DAC_OVERRIDE = 0x80;
static const uint8_t TEMP_ENABLE = 0x01;
static const uint8_t SHA_ENABLE = 0x02;
static const uint8_t SHA_START = 0x01;
static const uint8_t MEMORY_WRITE_ENABLE = 0x02;
static const uint8_t MEMORY_BANK_SELECT = 0x01;

enum class LedSequence : uint8_t {
  None = 0x0, Led1 = 0x1, Led2 = 0x2, Led3 = 0x3,
  Led1And2 = 0x4, Led1And3 = 0x5, Led2And3 = 0x6,
  Led1And2And3 = 0x7, PilotLed1 = 0x8, DirectAmbient = 0x9,
  Led4 = 0xA, Led5 = 0xB, Led6 = 0xC
};

enum class FifoTag : uint8_t {
  Ppg1Ledc1 = 0x01, Ppg1Ledc2 = 0x02, Ppg1Ledc3 = 0x03,
  Ppg1Ledc4 = 0x04, Ppg1Ledc5 = 0x05, Ppg1Ledc6 = 0x06,
  Ppg2Ledc1 = 0x07, Ppg2Ledc2 = 0x08, Ppg2Ledc3 = 0x09,
  Ppg2Ledc4 = 0x0A, Ppg2Ledc5 = 0x0B, Ppg2Ledc6 = 0x0C,
  Picket1Ledc1 = 0x0D, Picket1Ledc2 = 0x0E, Picket1Ledc3 = 0x0F,
  Picket2Ledc1 = 0x13, Picket2Ledc2 = 0x14, Picket2Ledc3 = 0x15,
  Proximity1 = 0x19, Proximity2 = 0x1A,
  InvalidData = 0x1E, Timestamp = 0x1F
};

enum class AdcRange : uint8_t { Microamps4 = 0, Microamps8 = 1, Microamps16 = 2, Microamps32 = 3 };
enum class IntegrationTime : uint8_t { Us14_8 = 0, Us29_4 = 1, Us58_7 = 2, Us117_3 = 3 };
enum class SampleRate : uint8_t {
  Sps25 = 0x00, Sps50 = 0x01, Sps84 = 0x02, Sps100 = 0x03,
  Sps200 = 0x04, Sps400 = 0x05,
  DualPulse25 = 0x06, DualPulse50 = 0x07, DualPulse84 = 0x08, DualPulse100 = 0x09,
  Sps8 = 0x0A, Sps16 = 0x0B, Sps32 = 0x0C, Sps64 = 0x0D,
  Sps128 = 0x0E, Sps256 = 0x0F, Sps512 = 0x10,
  Sps1024 = 0x11, Sps2048 = 0x12, Sps4096 = 0x13
};
enum class SampleAverage : uint8_t { Avg1 = 0, Avg2 = 1, Avg4 = 2, Avg8 = 3, Avg16 = 4, Avg32 = 5, Avg64 = 6, Avg128 = 7 };
enum class LedSettling : uint8_t { Us4 = 0, Us6 = 1, Us8 = 2, Us12 = 3 };
enum class BurstRate : uint8_t { Hz8 = 0, Hz32 = 1, Hz84 = 2, Hz256 = 3 };
enum class PhotodiodeBias : uint8_t { Pf0To65 = 1, Pf65To130 = 5, Pf130To260 = 6, Pf260To520 = 7 };
enum class LedRange : uint8_t { Milliamp31 = 0, Milliamp62 = 1, Milliamp93 = 2, Milliamp124 = 3 };
enum class GpioControl : uint8_t {
  InternalTimingMuxControl = 0x0,
  ExternalClockMuxControl = 0x1,
  TargetSampleInternalTiming = 0x2,
  TargetSampleExternalClock = 0x3,
  ControllerSampleInternalTiming = 0x4,
  ControllerSampleExternalClock = 0x5,
  TargetExposure = 0x6,
  ControllerExposureInternalTiming = 0x7,
  ControllerExposureExternalClock = 0x8,
  HardwareForceSyncExternalClock = 0x9,
  SampleSyncOneShot = 0xA
};
enum class DigitalFilter : uint8_t { CDM = 0, FDM = 1 };
enum class PicketFenceOrder : uint8_t { PreviousSample = 0, FourPointFit = 1 };
enum class PicketFenceTimeConstant : uint8_t { Samples146 = 0, Samples72 = 1, Samples35 = 2, Samples17 = 3 };
enum class PicketFenceInitialValue : uint8_t { Code64 = 0, Code48 = 1, Code32 = 2, Code24 = 3 };
enum class PicketFenceThreshold : uint8_t { Sigma4 = 0, Sigma8 = 1, Sigma16 = 2, Sigma32 = 3 };
enum class ShaCommand : uint8_t { MacWithRomId = 0x35, MacWithoutRomId = 0x36 };
enum class MemoryBank : uint8_t { Bank0 = 0, Bank1 = 1 };

} // namespace max86141

#endif
