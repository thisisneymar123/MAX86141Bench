#ifndef MAX86141_TEST_LOGIC_H
#define MAX86141_TEST_LOGIC_H

#include <stdint.h>

static const uint32_t PPG_FULL_SCALE = 0x7FFFF;

struct SampleStats {
    uint32_t count = 0;
    uint32_t min = PPG_FULL_SCALE;
    uint32_t max = 0;
    uint64_t sum = 0;
    // Exact 96-bit second moment, stored as high 32 bits plus low 64 bits.
    uint64_t sumSquaresLow = 0;
    uint32_t sumSquaresHigh = 0;
    double mean = 0.0;
    double M2 = 0.0;
    uint32_t zeroCount = 0;
    uint32_t fullScaleCount = 0;

    void add(uint32_t sample);
    // Sample standard deviation; zero when fewer than two samples exist.
    double standardDeviation() const;
};

struct CaptureStats {
    SampleStats ppg1;
    SampleStats ppg2;
    uint32_t fifoOverflowCount = 0;
    uint32_t invalidTagCount = 0;
    bool acquisitionError = false;
};

enum class AssessmentResult : uint8_t { PASS, WARN, FAIL };

enum CaptureIssue : uint16_t {
    CAPTURE_NONE = 0,
    CAPTURE_TOO_FEW_PPG1 = 1 << 0,
    CAPTURE_TOO_FEW_PPG2 = 1 << 1,
    CAPTURE_FIFO_OVERFLOW = 1 << 2,
    CAPTURE_INVALID_TAG = 1 << 3,
    CAPTURE_ACQUISITION_ERROR = 1 << 4,
    CAPTURE_RAIL_PPG1 = 1 << 5,
    CAPTURE_RAIL_PPG2 = 1 << 6
};

struct CaptureAssessment {
    AssessmentResult result = AssessmentResult::PASS;
    uint16_t issues = CAPTURE_NONE;
};

enum class OpticalResponse : uint8_t { USER_CHECK, RESPONSE_DETECTED };

struct ChannelOpticalAssessment {
    OpticalResponse response = OpticalResponse::USER_CHECK;
    double darkMean = 0.0;
    double reflectedMean = 0.0;
    double difference = 0.0;
    double threshold = 128.0;
};

struct OpticalAssessment {
    AssessmentResult result = AssessmentResult::WARN;
    ChannelOpticalAssessment ppg1;
    ChannelOpticalAssessment ppg2;
    CaptureAssessment dark1;
    CaptureAssessment reflected;
    CaptureAssessment dark2;
};

// Slot 1 maps PPG1 to 0x01 and PPG2 to 0x07, regardless of physical LED.
// An unsupported PPG channel returns 0 (not a valid slot-1 tag).
uint8_t expectedTag(uint8_t ppgChannel);
CaptureAssessment assessCapture(const CaptureStats& capture);
CaptureAssessment assessCapture(const CaptureStats& capture, uint32_t minimumSamples);
OpticalAssessment assessOptical(const CaptureStats& dark1, const CaptureStats& reflected,
                                const CaptureStats& dark2);

#endif
