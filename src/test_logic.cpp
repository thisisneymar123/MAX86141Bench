#include "test_logic.h"

#include <math.h>

namespace {

// Exact products need at most 301 bits for 19-bit samples and uint32 counts.
// Twelve 32-bit words also leave room for the full uint32 sample input range.
struct WideUInt {
    static const unsigned WORDS = 12;
    uint32_t words[WORDS] = {};

    explicit WideUInt(uint64_t value = 0) {
        words[0] = static_cast<uint32_t>(value);
        words[1] = static_cast<uint32_t>(value >> 32);
    }

    int compare(const WideUInt& other) const {
        for (unsigned i = WORDS; i > 0; --i) {
            if (words[i - 1] < other.words[i - 1]) return -1;
            if (words[i - 1] > other.words[i - 1]) return 1;
        }
        return 0;
    }

    WideUInt operator+(const WideUInt& other) const {
        WideUInt result;
        uint64_t carry = 0;
        for (unsigned i = 0; i < WORDS; ++i) {
            const uint64_t value = static_cast<uint64_t>(words[i]) + other.words[i] + carry;
            result.words[i] = static_cast<uint32_t>(value);
            carry = value >> 32;
        }
        return result;
    }

    // The caller establishes that the left operand is at least the right.
    WideUInt operator-(const WideUInt& other) const {
        WideUInt result;
        uint64_t borrow = 0;
        for (unsigned i = 0; i < WORDS; ++i) {
            const uint64_t right = static_cast<uint64_t>(other.words[i]) + borrow;
            result.words[i] = static_cast<uint32_t>(static_cast<uint64_t>(words[i]) - right);
            borrow = static_cast<uint64_t>(words[i]) < right ? 1 : 0;
        }
        return result;
    }

    WideUInt operator*(const WideUInt& other) const {
        WideUInt result;
        for (unsigned i = 0; i < WORDS; ++i) {
            uint64_t carry = 0;
            for (unsigned j = 0; i + j < WORDS; ++j) {
                const uint64_t value = static_cast<uint64_t>(words[i]) * other.words[j] +
                    result.words[i + j] + carry;
                result.words[i + j] = static_cast<uint32_t>(value);
                carry = value >> 32;
            }
        }
        return result;
    }

    double toDouble() const {
        double value = 0.0;
        for (unsigned i = WORDS; i > 0; --i) value = value * 4294967296.0 + words[i - 1];
        return value;
    }
};

WideUInt varianceNumerator(const SampleStats& stats) {
    WideUInt squares(stats.sumSquaresLow);
    squares.words[2] = stats.sumSquaresHigh;
    return WideUInt(stats.count) * squares - WideUInt(stats.sum) * WideUInt(stats.sum);
}

bool meetsNoiseThreshold(const WideUInt& differenceSquared, const WideUInt& denominatorSquared,
                         const SampleStats& dark) {
    if (dark.count < 2) return true;
    const WideUInt varianceDenominator = WideUInt(dark.count) * WideUInt(dark.count - 1);
    return (differenceSquared * varianceDenominator).compare(
        WideUInt(25) * varianceNumerator(dark) * denominatorSquared) >= 0;
}

}  // namespace

void SampleStats::add(uint32_t sample) {
    ++count;
    if (sample < min) min = sample;
    if (sample > max) max = sample;
    sum += sample;
    const uint64_t previousSquares = sumSquaresLow;
    sumSquaresLow += static_cast<uint64_t>(sample) * sample;
    if (sumSquaresLow < previousSquares) ++sumSquaresHigh;
    const double delta = static_cast<double>(sample) - mean;
    mean += delta / count;
    M2 += delta * (static_cast<double>(sample) - mean);
    if (sample == 0) ++zeroCount;
    if (sample == PPG_FULL_SCALE) ++fullScaleCount;
}

double SampleStats::standardDeviation() const {
    if (count < 2) return 0.0;
    const double denominator = static_cast<double>(count) * (count - 1);
    return sqrt(varianceNumerator(*this).toDouble() / denominator);
}

uint8_t expectedTag(uint8_t ppgChannel) {
    if (ppgChannel == 1) return 0x01;
    if (ppgChannel == 2) return 0x07;
    return 0;
}

namespace {

bool railDominated(const SampleStats& stats) {
    const uint64_t railCount = static_cast<uint64_t>(stats.zeroCount) + stats.fullScaleCount;
    return stats.count > 0 && railCount * 100 >= static_cast<uint64_t>(stats.count) * 95;
}

ChannelOpticalAssessment assessChannel(const SampleStats& dark1, const SampleStats& reflected,
                                       const SampleStats& dark2) {
    ChannelOpticalAssessment assessment;
    if (!dark1.count || !dark2.count || !reflected.count) return assessment;
    assessment.darkMean = (static_cast<double>(dark1.sum) / dark1.count +
                           static_cast<double>(dark2.sum) / dark2.count) / 2.0;
    assessment.reflectedMean = static_cast<double>(reflected.sum) / reflected.count;

    const WideUInt reflectedNumerator = WideUInt(2) * WideUInt(reflected.sum) *
        WideUInt(dark1.count) * WideUInt(dark2.count);
    const WideUInt darkNumerator = (WideUInt(dark1.sum) * WideUInt(dark2.count) +
        WideUInt(dark2.sum) * WideUInt(dark1.count)) * WideUInt(reflected.count);
    const WideUInt differenceNumerator = reflectedNumerator.compare(darkNumerator) >= 0 ?
        reflectedNumerator - darkNumerator : darkNumerator - reflectedNumerator;
    const WideUInt denominator = WideUInt(2) * WideUInt(reflected.count) *
        WideUInt(dark1.count) * WideUInt(dark2.count);
    assessment.difference = differenceNumerator.toDouble() / denominator.toDouble();
    const double deviation1 = dark1.standardDeviation();
    const double deviation2 = dark2.standardDeviation();
    const double noiseThreshold = 5.0 * (deviation1 > deviation2 ? deviation1 : deviation2);
    assessment.threshold = noiseThreshold > 128.0 ? noiseThreshold : 128.0;
    if (differenceNumerator.compare(WideUInt(128) * denominator) < 0) return assessment;
    const WideUInt differenceSquared = differenceNumerator * differenceNumerator;
    const WideUInt denominatorSquared = denominator * denominator;
    if (meetsNoiseThreshold(differenceSquared, denominatorSquared, dark1) &&
        meetsNoiseThreshold(differenceSquared, denominatorSquared, dark2)) {
        assessment.response = OpticalResponse::RESPONSE_DETECTED;
    }
    return assessment;
}

}  // namespace

CaptureAssessment assessCapture(const CaptureStats& capture) {
    return assessCapture(capture, 25);
}

CaptureAssessment assessCapture(const CaptureStats& capture, uint32_t minimumSamples) {
    CaptureAssessment assessment;
    if (capture.ppg1.count < minimumSamples) assessment.issues |= CAPTURE_TOO_FEW_PPG1;
    if (capture.ppg2.count < minimumSamples) assessment.issues |= CAPTURE_TOO_FEW_PPG2;
    if (capture.fifoOverflowCount) assessment.issues |= CAPTURE_FIFO_OVERFLOW;
    if (capture.invalidTagCount) assessment.issues |= CAPTURE_INVALID_TAG;
    if (capture.acquisitionError) assessment.issues |= CAPTURE_ACQUISITION_ERROR;
    if (assessment.issues != CAPTURE_NONE) assessment.result = AssessmentResult::FAIL;

    if (railDominated(capture.ppg1)) assessment.issues |= CAPTURE_RAIL_PPG1;
    if (railDominated(capture.ppg2)) assessment.issues |= CAPTURE_RAIL_PPG2;
    if (assessment.result != AssessmentResult::FAIL && assessment.issues != CAPTURE_NONE) {
        assessment.result = AssessmentResult::WARN;
    }
    return assessment;
}

OpticalAssessment assessOptical(const CaptureStats& dark1, const CaptureStats& reflected,
                                const CaptureStats& dark2) {
    OpticalAssessment assessment;
    assessment.dark1 = assessCapture(dark1);
    assessment.reflected = assessCapture(reflected);
    assessment.dark2 = assessCapture(dark2);
    assessment.ppg1 = assessChannel(dark1.ppg1, reflected.ppg1, dark2.ppg1);
    assessment.ppg2 = assessChannel(dark1.ppg2, reflected.ppg2, dark2.ppg2);

    if (assessment.dark1.result == AssessmentResult::FAIL ||
        assessment.reflected.result == AssessmentResult::FAIL ||
        assessment.dark2.result == AssessmentResult::FAIL) {
        assessment.result = AssessmentResult::FAIL;
    } else if (assessment.dark1.result == AssessmentResult::PASS &&
               assessment.reflected.result == AssessmentResult::PASS &&
               assessment.dark2.result == AssessmentResult::PASS &&
               assessment.ppg1.response == OpticalResponse::RESPONSE_DETECTED &&
               assessment.ppg2.response == OpticalResponse::RESPONSE_DETECTED) {
        assessment.result = AssessmentResult::PASS;
    }
    return assessment;
}
