#include <unity.h>
#include <math.h>
#include <initializer_list>

// Unity's default native build omits double assertions; keep comparisons in double precision.
#define ASSERT_DOUBLE_NEAR(tolerance, expected, actual) \
    TEST_ASSERT_TRUE_MESSAGE(fabs((expected) - (actual)) <= (tolerance), "Double precision comparison failed")

#include "command_parser.h"
#include "test_logic.h"

#if defined(__has_include)
#if __has_include("nirs_power_logic.h")
#include "nirs_power_logic.h"
#define NIRS_POWER_LOGIC_AVAILABLE 1
#endif
#endif
#ifndef NIRS_POWER_LOGIC_AVAILABLE
#define NIRS_POWER_LOGIC_AVAILABLE 0
#endif

void setUp() {}
void tearDown() {}

static void test_simple_commands() {
    const char* inputs[] = {"probe", "test", "next", "stop", "status", "help"};
    const CommandType expected[] = {
        CommandType::PROBE, CommandType::TEST, CommandType::NEXT,
        CommandType::STOP, CommandType::STATUS, CommandType::HELP
    };
    for (unsigned i = 0; i < 6; ++i) {
        const ParsedCommand command = parseCommand(inputs[i]);
        TEST_ASSERT_EQUAL_INT(static_cast<int>(expected[i]), static_cast<int>(command.type));
        TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::NONE), static_cast<int>(command.error));
        TEST_ASSERT_EQUAL_UINT8(0, command.led);
        TEST_ASSERT_EQUAL_UINT8(0, command.seconds);
    }
}

static void test_ascii_case_and_whitespace_normalization() {
    const ParsedCommand command = parseCommand(" \tStReAm\r\n 2\v\f  17 \t");
    TEST_ASSERT_EQUAL_INT(static_cast<int>(CommandType::STREAM), static_cast<int>(command.type));
    TEST_ASSERT_EQUAL_UINT8(2, command.led);
    TEST_ASSERT_EQUAL_UINT8(17, command.seconds);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(CommandType::HELP),
                          static_cast<int>(parseCommand("\tHeLp \r\n").type));
}

static void test_stream_defaults_and_duration_boundaries() {
    for (uint8_t led = 1; led <= 3; ++led) {
        char input[] = "stream 1";
        input[7] = static_cast<char>('0' + led);
        const ParsedCommand command = parseCommand(input);
        TEST_ASSERT_EQUAL_INT(static_cast<int>(CommandType::STREAM), static_cast<int>(command.type));
        TEST_ASSERT_EQUAL_UINT8(led, command.led);
        TEST_ASSERT_EQUAL_UINT8(10, command.seconds);
    }
    TEST_ASSERT_EQUAL_UINT8(1, parseCommand("stream 1 1").seconds);
    TEST_ASSERT_EQUAL_UINT8(60, parseCommand("stream 3 60").seconds);
}

static void assert_invalid_arguments(const char* input) {
    const ParsedCommand command = parseCommand(input);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(CommandType::INVALID), static_cast<int>(command.type));
    TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::INVALID_ARGUMENTS), static_cast<int>(command.error));
    TEST_ASSERT_EQUAL_UINT8(0, command.led);
    TEST_ASSERT_EQUAL_UINT8(0, command.seconds);
}

static void test_dark_defaults_and_boundaries() {
    const char* inputs[] = {"dark", "dark 1", "dark 60", " \tDaRk 17 \r\n"};
    const uint8_t seconds[] = {10, 1, 60, 17};
    for (unsigned i = 0; i < 4; ++i) {
        const ParsedCommand command = parseCommand(inputs[i]);
        TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::NONE), static_cast<int>(command.error));
        TEST_ASSERT_NOT_EQUAL(static_cast<int>(CommandType::INVALID), static_cast<int>(command.type));
        TEST_ASSERT_EQUAL_UINT8(0, command.led);
        TEST_ASSERT_EQUAL_UINT8(seconds[i], command.seconds);
        TEST_ASSERT_EQUAL_INT(static_cast<int>(CommandType::DARK), static_cast<int>(command.type));
    }
}

static void test_dark_rejects_invalid_duration_and_extra_tokens() {
    const char* inputs[] = {"dark 0", "dark 61", "dark -1", "dark 1.5", "dark +2",
                            "dark x", "dark 3x", "dark 2 extra", "dark 1 2",
                            "dark 999999999999999999999999999999"};
    for (const char* input : inputs) assert_invalid_arguments(input);
}

static void test_stream_rejects_missing_or_invalid_led() {
    const char* inputs[] = {"stream", "stream 0", "stream 4", "stream -1",
                            "stream x", "stream 1.0", "stream 12"};
    for (const char* input : inputs) assert_invalid_arguments(input);
}

static void test_stream_rejects_invalid_duration() {
    const char* inputs[] = {"stream 1 0", "stream 2 61", "stream 3 -1", "stream 1 x",
                            "stream 1 1.5", "stream 1 +2", "stream 1 3x",
                            "stream 1 999999999999999999999999999999"};
    for (const char* input : inputs) assert_invalid_arguments(input);
}

static void test_rejects_trailing_tokens() {
    const char* inputs[] = {"probe extra", "test 1", "next 2", "stop now", "status x",
                            "help me", "stream 1 10 extra", "stream 1 2 3"};
    for (const char* input : inputs) assert_invalid_arguments(input);
}

static void test_cable_command_is_argument_free() {
    for (const char* input : {"cable", " CABLE \r\n"}) {
        const ParsedCommand command = parseCommand(input);
        TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::NONE), static_cast<int>(command.error));
        TEST_ASSERT_NOT_EQUAL(static_cast<int>(CommandType::INVALID), static_cast<int>(command.type));
        TEST_ASSERT_EQUAL_UINT8(0, command.led);
        TEST_ASSERT_EQUAL_UINT8(0, command.seconds);
    }
    assert_invalid_arguments("cable 1");
}

static void test_rails_defaults_to_thirty_seconds() {
    const ParsedCommand command = parseCommand("rails");
    TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::NONE), static_cast<int>(command.error));
    TEST_ASSERT_EQUAL_INT(static_cast<int>(CommandType::RAILS), static_cast<int>(command.type));
    TEST_ASSERT_EQUAL_UINT8(0, command.led);
    TEST_ASSERT_EQUAL_UINT8(30, command.seconds);
}

static void test_idcheck_is_argument_free() {
    for (const char* input : {"idcheck", " \tIdChEcK \r\n"}) {
        const ParsedCommand command = parseCommand(input);
        TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::NONE), static_cast<int>(command.error));
        TEST_ASSERT_NOT_EQUAL(static_cast<int>(CommandType::INVALID), static_cast<int>(command.type));
        TEST_ASSERT_EQUAL_INT(static_cast<int>(CommandType::IDCHECK), static_cast<int>(command.type));
        TEST_ASSERT_EQUAL_UINT8(0, command.led);
        TEST_ASSERT_EQUAL_UINT8(0, command.seconds);
    }
    assert_invalid_arguments("idcheck 1");
}

static void test_rails_duration_boundaries_and_whitespace() {
    const char* inputs[] = {"rails 1", "rails 60", " \tRaIlS\r\n 17 \v\f"};
    const uint8_t expectedSeconds[] = {1, 60, 17};
    for (unsigned i = 0; i < 3; ++i) {
        const ParsedCommand command = parseCommand(inputs[i]);
        TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::NONE), static_cast<int>(command.error));
        TEST_ASSERT_EQUAL_INT(static_cast<int>(CommandType::RAILS), static_cast<int>(command.type));
        TEST_ASSERT_EQUAL_UINT8(0, command.led);
        TEST_ASSERT_EQUAL_UINT8(expectedSeconds[i], command.seconds);
    }
}

static void test_rails_rejects_invalid_duration() {
    const char* inputs[] = {"rails 0", "rails 61", "rails -1", "rails 1.5", "rails +2",
                            "rails x", "rails 3x", "rails 999999999999999999999999999999"};
    for (const char* input : inputs) assert_invalid_arguments(input);
}

static void test_rails_rejects_extra_arguments() {
    for (const char* input : {"rails 1 2", "rails 30 extra"}) assert_invalid_arguments(input);
}

static void test_empty_input() {
    const char* inputs[] = {nullptr, "", " \t\r\n\v\f"};
    for (const char* input : inputs) {
        const ParsedCommand command = parseCommand(input);
        TEST_ASSERT_EQUAL_INT(static_cast<int>(CommandType::INVALID), static_cast<int>(command.type));
        TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::EMPTY_INPUT), static_cast<int>(command.error));
    }
}

static void test_unknown_and_oversized_command() {
    const char* inputs[] = {"unknown", "probes", "streaming", "abcdefghijklmnopqrstuvwxyz"};
    for (const char* input : inputs) {
        const ParsedCommand command = parseCommand(input);
        TEST_ASSERT_EQUAL_INT(static_cast<int>(CommandType::INVALID), static_cast<int>(command.type));
        TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::UNKNOWN_COMMAND), static_cast<int>(command.error));
    }
}

static void test_nirs_power_logic_module_exists() {
    TEST_ASSERT_TRUE_MESSAGE(NIRS_POWER_LOGIC_AVAILABLE,
                             "nirs_power_logic.h must provide testable TCA9555 decisions");
}

#if NIRS_POWER_LOGIC_AVAILABLE
static void test_tca9555_address_selection_requires_exactly_one_candidate() {
    bool acknowledgements[8] = {};
    TcaAddressSelection selection = selectTca9555Address(acknowledgements);
    TEST_ASSERT_FALSE(selection.unique());
    TEST_ASSERT_FALSE(selection.usable());
    TEST_ASSERT_EQUAL_UINT8(0, selection.count);
    TEST_ASSERT_EQUAL_HEX8(0x00, selection.address);

    for (uint8_t index = 0; index < 8; ++index) {
        bool oneCandidate[8] = {};
        oneCandidate[index] = true;
        selection = selectTca9555Address(oneCandidate);
        TEST_ASSERT_TRUE(selection.unique());
        TEST_ASSERT_EQUAL_UINT8(1, selection.count);
        TEST_ASSERT_EQUAL_HEX8(0x20 + index, selection.address);
        TEST_ASSERT_EQUAL(index == 0, selection.usable());
    }

    acknowledgements[3] = true;
    acknowledgements[6] = true;
    selection = selectTca9555Address(acknowledgements);
    TEST_ASSERT_FALSE(selection.unique());
    TEST_ASSERT_FALSE(selection.usable());
    TEST_ASSERT_EQUAL_UINT8(2, selection.count);
    TEST_ASSERT_EQUAL_HEX8(0x00, selection.address);
}

static void test_nirs_tca9555_masks_match_confirmed_board_wiring() {
    TEST_ASSERT_EQUAL_HEX8(0x20, TCA9555_FIRST_ADDRESS);
    TEST_ASSERT_EQUAL_HEX8(0x27, TCA9555_LAST_ADDRESS);
    TEST_ASSERT_EQUAL_HEX8(0x20, TCA9555_EXPECTED_ADDRESS);
    TEST_ASSERT_EQUAL_HEX16(1U << 2, NIRS_5V_EN_MASK);
    TEST_ASSERT_EQUAL_HEX16(1U << 3, NIRS_3V3D_EN_MASK);
    TEST_ASSERT_EQUAL_HEX16(1U << 11, NIRS_FAULT_MASK);
}

static void test_nirs_power_register_updates_preserve_unrelated_tca_bits() {
    TEST_ASSERT_EQUAL_HEX16(0xFFF3, nirsDisabledLatch(0xFFFF));
    TEST_ASSERT_EQUAL_HEX16(0xA508, nirsSetRail(0xA500, NIRS_3V3D_EN_MASK, true));
    TEST_ASSERT_EQUAL_HEX16(0xA50C, nirsSetRail(0xA508, NIRS_5V_EN_MASK, true));
    TEST_ASSERT_EQUAL_HEX16(0xA508, nirsSetRail(0xA50C, NIRS_5V_EN_MASK, false));
    TEST_ASSERT_EQUAL_HEX16(0xFFF3, nirsPowerDirection(0xFFFF));
    TEST_ASSERT_EQUAL_HEX16(0x0800, nirsPowerDirection(0x0000));
}

static void test_tca9555_port_order_and_fault_polarity_are_explicit() {
    TEST_ASSERT_EQUAL_HEX16(0x080C, packTcaPorts(0x0C, 0x08));
    TEST_ASSERT_EQUAL_HEX8(0x0C, tcaPort0(0x080C));
    TEST_ASSERT_EQUAL_HEX8(0x08, tcaPort1(0x080C));
    TEST_ASSERT_EQUAL_HEX16(0xF7FF, nirsFaultPolarity(0xFFFF));
    TEST_ASSERT_EQUAL_HEX16(0x0000, nirsFaultPolarity(0x0000));
}

static void test_nirs_fault_is_active_low_on_tca_p13() {
    TEST_ASSERT_FALSE(nirsFaultAsserted(0xFFFF));
    TEST_ASSERT_TRUE(nirsFaultAsserted(0xF7FF));
}
#endif

static CaptureStats constantCapture(uint32_t ppg1, uint32_t ppg2, unsigned count = 25) {
    CaptureStats capture;
    for (unsigned i = 0; i < count; ++i) {
        capture.ppg1.add(ppg1);
        capture.ppg2.add(ppg2);
    }
    return capture;
}

static void assert_result(AssessmentResult expected, AssessmentResult actual) {
    TEST_ASSERT_EQUAL_INT(static_cast<int>(expected), static_cast<int>(actual));
}

static void test_slot1_tag_mapping_is_channel_not_led() {
    TEST_ASSERT_EQUAL_HEX8(0x01, expectedTag(1));
    TEST_ASSERT_EQUAL_HEX8(0x07, expectedTag(2));
    TEST_ASSERT_EQUAL_HEX8(0x00, expectedTag(0));
    TEST_ASSERT_EQUAL_HEX8(0x00, expectedTag(3));
}

static void test_welford_stats_known_vector() {
    SampleStats stats;
    for (uint32_t value : {2u, 4u, 4u, 4u, 5u, 5u, 7u, 9u}) stats.add(value);
    TEST_ASSERT_EQUAL_UINT32(8, stats.count);
    TEST_ASSERT_EQUAL_UINT32(2, stats.min);
    TEST_ASSERT_EQUAL_UINT32(9, stats.max);
    TEST_ASSERT_TRUE_MESSAGE(stats.sum == 40ULL, "Exact 64-bit sum mismatch");
    TEST_ASSERT_TRUE_MESSAGE(stats.sumSquaresLow == 232ULL, "Exact second moment mismatch");
    TEST_ASSERT_EQUAL_UINT32(0, stats.sumSquaresHigh);
    ASSERT_DOUBLE_NEAR(0.000001, 5.0, stats.mean);
    ASSERT_DOUBLE_NEAR(0.000001, 32.0, stats.M2);
    ASSERT_DOUBLE_NEAR(0.000001, 2.1380899353, stats.standardDeviation());
    TEST_ASSERT_EQUAL_UINT32(0, stats.zeroCount);
    TEST_ASSERT_EQUAL_UINT32(0, stats.fullScaleCount);
}

static void test_rail_counts_use_19_bit_full_scale() {
    SampleStats stats;
    for (uint32_t value : {0u, 0x7FFFFu, 0x3FFFFu, 0u}) stats.add(value);
    TEST_ASSERT_EQUAL_UINT32(4, stats.count);
    TEST_ASSERT_EQUAL_UINT32(0, stats.min);
    TEST_ASSERT_EQUAL_UINT32(0x7FFFF, stats.max);
    TEST_ASSERT_EQUAL_UINT32(2, stats.zeroCount);
    TEST_ASSERT_EQUAL_UINT32(1, stats.fullScaleCount);
}

static void test_sum_exceeds_32_bits_without_overflow() {
    SampleStats stats;
    for (unsigned i = 0; i < 10000; ++i) stats.add(0x7FFFF);
    TEST_ASSERT_TRUE_MESSAGE(stats.sum == 5242870000ULL, "Sum must exceed 32 bits without overflow");
    ASSERT_DOUBLE_NEAR(0.000001, 524287.0, stats.mean);
    ASSERT_DOUBLE_NEAR(0.000001, 0.0, stats.M2);
}

static void test_empty_and_singleton_stats() {
    SampleStats stats;
    TEST_ASSERT_EQUAL_UINT32(0, stats.count);
    ASSERT_DOUBLE_NEAR(0.000001, 0.0, stats.standardDeviation());
    stats.add(123);
    TEST_ASSERT_EQUAL_UINT32(1, stats.count);
    TEST_ASSERT_EQUAL_UINT32(123, stats.min);
    TEST_ASSERT_EQUAL_UINT32(123, stats.max);
    ASSERT_DOUBLE_NEAR(0.000001, 0.0, stats.standardDeviation());
}

static void test_exact_second_moment_carries_past_64_bits() {
    // Valid aggregate of 67109120 identical 19-bit full-scale samples.
    SampleStats stats;
    stats.count = 67109120;
    stats.min = stats.max = 524287;
    stats.sum = 35184439197440ULL;
    stats.sumSquaresLow = 18446744073508225280ULL;
    stats.mean = 524287.0;
    stats.fullScaleCount = stats.count;
    stats.add(524287);
    TEST_ASSERT_TRUE_MESSAGE(stats.sumSquaresLow == 274675532033ULL, "Second-moment low-word carry mismatch");
    TEST_ASSERT_EQUAL_UINT32(1, stats.sumSquaresHigh);
    ASSERT_DOUBLE_NEAR(0.000001, 0.0, stats.standardDeviation());
}

static void test_capture_minimum_is_25_per_channel() {
    CaptureStats capture = constantCapture(100, 200);
    assert_result(AssessmentResult::PASS, assessCapture(capture).result);
    TEST_ASSERT_EQUAL_UINT16(CAPTURE_NONE, assessCapture(capture).issues);
    capture.ppg1 = constantCapture(100, 200, 24).ppg1;
    assert_result(AssessmentResult::FAIL, assessCapture(capture).result);
    TEST_ASSERT_BITS_HIGH(CAPTURE_TOO_FEW_PPG1, assessCapture(capture).issues);
    capture = constantCapture(100, 200);
    capture.ppg2 = constantCapture(100, 200, 24).ppg2;
    assert_result(AssessmentResult::FAIL, assessCapture(capture).result);
    TEST_ASSERT_BITS_HIGH(CAPTURE_TOO_FEW_PPG2, assessCapture(capture).issues);
    assert_result(AssessmentResult::FAIL, assessCapture(CaptureStats()).result);
}

static void test_capture_overflow_is_failure() {
    CaptureStats capture = constantCapture(100, 200);
    capture.fifoOverflowCount = 1;
    assert_result(AssessmentResult::FAIL, assessCapture(capture).result);
    TEST_ASSERT_BITS_HIGH(CAPTURE_FIFO_OVERFLOW, assessCapture(capture).issues);
}

static void test_capture_invalid_tag_is_failure() {
    CaptureStats capture = constantCapture(100, 200);
    capture.invalidTagCount = 1;
    assert_result(AssessmentResult::FAIL, assessCapture(capture).result);
    TEST_ASSERT_BITS_HIGH(CAPTURE_INVALID_TAG, assessCapture(capture).issues);
}

static void test_capture_acquisition_error_is_failure() {
    CaptureStats capture = constantCapture(100, 200);
    capture.acquisitionError = true;
    assert_result(AssessmentResult::FAIL, assessCapture(capture).result);
    TEST_ASSERT_BITS_HIGH(CAPTURE_ACQUISITION_ERROR, assessCapture(capture).issues);
}

static void test_zero_warning_at_exact_95_percent() {
    CaptureStats capture;
    for (unsigned i = 0; i < 100; ++i) {
        capture.ppg1.add(i < 95 ? 0 : 100);
        capture.ppg2.add(200);
    }
    assert_result(AssessmentResult::WARN, assessCapture(capture).result);
    TEST_ASSERT_BITS_HIGH(CAPTURE_RAIL_PPG1, assessCapture(capture).issues);
}

static void test_full_scale_warning_at_exact_95_percent() {
    CaptureStats capture;
    for (unsigned i = 0; i < 100; ++i) {
        capture.ppg1.add(100);
        capture.ppg2.add(i < 95 ? 0x7FFFF : 200);
    }
    assert_result(AssessmentResult::WARN, assessCapture(capture).result);
    TEST_ASSERT_BITS_HIGH(CAPTURE_RAIL_PPG2, assessCapture(capture).issues);
}

static void test_94_percent_rail_is_not_warning() {
    CaptureStats capture;
    for (unsigned i = 0; i < 100; ++i) {
        capture.ppg1.add(i < 94 ? 0 : 100);
        capture.ppg2.add(i < 94 ? 0x7FFFF : 200);
    }
    assert_result(AssessmentResult::PASS, assessCapture(capture).result);
}

static void test_mixed_rails_are_warning_and_failures_take_priority() {
    CaptureStats capture;
    for (unsigned i = 0; i < 100; ++i) {
        capture.ppg1.add(i < 50 ? 0 : (i < 95 ? 0x7FFFF : 100));
        capture.ppg2.add(200);
    }
    assert_result(AssessmentResult::WARN, assessCapture(capture).result);
    capture.fifoOverflowCount = 1;
    const CaptureAssessment assessment = assessCapture(capture);
    assert_result(AssessmentResult::FAIL, assessment.result);
    TEST_ASSERT_BITS_HIGH(CAPTURE_RAIL_PPG1 | CAPTURE_FIFO_OVERFLOW, assessment.issues);
}

static void test_optical_floor_threshold_boundary_and_average_dark_mean() {
    const CaptureStats dark1 = constantCapture(900, 1800);
    const CaptureStats dark2 = constantCapture(1100, 2200, 50);
    const OpticalAssessment boundary = assessOptical(dark1, constantCapture(1128, 1872), dark2);
    assert_result(AssessmentResult::PASS, boundary.result);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(OpticalResponse::RESPONSE_DETECTED),
                          static_cast<int>(boundary.ppg1.response));
    TEST_ASSERT_EQUAL_INT(static_cast<int>(OpticalResponse::RESPONSE_DETECTED),
                          static_cast<int>(boundary.ppg2.response));
    ASSERT_DOUBLE_NEAR(0.000001, 1000.0, boundary.ppg1.darkMean);
    ASSERT_DOUBLE_NEAR(0.000001, 2000.0, boundary.ppg2.darkMean);
    ASSERT_DOUBLE_NEAR(0.000001, 128.0, boundary.ppg1.difference);
    ASSERT_DOUBLE_NEAR(0.000001, 128.0, boundary.ppg2.threshold);
    const OpticalAssessment below = assessOptical(dark1, constantCapture(1127, 1873), dark2);
    assert_result(AssessmentResult::WARN, below.result);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(OpticalResponse::USER_CHECK),
                          static_cast<int>(below.ppg1.response));
}

static void test_optical_one_channel_response_is_user_check() {
    const CaptureStats dark = constantCapture(1000, 2000);
    const OpticalAssessment first = assessOptical(dark, constantCapture(1300, 2001), dark);
    assert_result(AssessmentResult::WARN, first.result);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(OpticalResponse::RESPONSE_DETECTED),
                          static_cast<int>(first.ppg1.response));
    TEST_ASSERT_EQUAL_INT(static_cast<int>(OpticalResponse::USER_CHECK),
                          static_cast<int>(first.ppg2.response));
    const OpticalAssessment second = assessOptical(dark, constantCapture(1001, 2300), dark);
    assert_result(AssessmentResult::WARN, second.result);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(OpticalResponse::USER_CHECK),
                          static_cast<int>(second.ppg1.response));
    TEST_ASSERT_EQUAL_INT(static_cast<int>(OpticalResponse::RESPONSE_DETECTED),
                          static_cast<int>(second.ppg2.response));
}

static void test_optical_exact_boundary_with_large_fractional_dark_means() {
    CaptureStats dark1;
    const CaptureStats dark2 = constantCapture(500000, 500000);
    CaptureStats reflected;
    for (unsigned i = 0; i < 25; ++i) {
        const uint32_t darkSample = i < 4 ? 500002 : 500000;
        const uint32_t reflectedSample = i < 4 ? 500129 : 500128;
        dark1.ppg1.add(darkSample);
        dark1.ppg2.add(darkSample);
        reflected.ppg1.add(reflectedSample);
        reflected.ppg2.add(reflectedSample);
    }
    const OpticalAssessment assessment = assessOptical(dark1, reflected, dark2);
    ASSERT_DOUBLE_NEAR(0.000001, 500000.16, assessment.ppg1.darkMean);
    ASSERT_DOUBLE_NEAR(0.000001, 500128.16, assessment.ppg1.reflectedMean);
    ASSERT_DOUBLE_NEAR(0.000001, 128.0, assessment.ppg1.threshold);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(OpticalResponse::RESPONSE_DETECTED),
                          static_cast<int>(assessment.ppg1.response));
    TEST_ASSERT_EQUAL_INT(static_cast<int>(OpticalResponse::RESPONSE_DETECTED),
                          static_cast<int>(assessment.ppg2.response));
    assert_result(AssessmentResult::PASS, assessment.result);
}

static void test_optical_just_below_boundary_with_large_fractional_dark_means() {
    CaptureStats dark1;
    const CaptureStats dark2 = constantCapture(500000, 500000);
    CaptureStats reflected;
    for (unsigned i = 0; i < 25; ++i) {
        const uint32_t darkSample = i < 4 ? 500002 : 500000;
        const uint32_t reflectedSample = i < 4 ? 500129 : (i == 24 ? 500127 : 500128);
        dark1.ppg1.add(darkSample);
        dark1.ppg2.add(darkSample);
        reflected.ppg1.add(reflectedSample);
        reflected.ppg2.add(reflectedSample);
    }
    const OpticalAssessment assessment = assessOptical(dark1, reflected, dark2);
    ASSERT_DOUBLE_NEAR(0.000001, 127.96, assessment.ppg1.difference);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(OpticalResponse::USER_CHECK),
                          static_cast<int>(assessment.ppg1.response));
    TEST_ASSERT_EQUAL_INT(static_cast<int>(OpticalResponse::USER_CHECK),
                          static_cast<int>(assessment.ppg2.response));
    assert_result(AssessmentResult::WARN, assessment.result);
}

static void test_optical_unequal_counts_do_not_promote_subthreshold_response() {
    CaptureStats dark1;
    CaptureStats dark2;
    CaptureStats reflected;
    for (unsigned i = 0; i < 997; ++i) {
        const uint32_t sample = i < 296 ? 500001 : 500000;
        dark1.ppg1.add(sample);
        dark1.ppg2.add(sample);
    }
    for (unsigned i = 0; i < 1009; ++i) {
        const uint32_t sample = i < 63 ? 500001 : 500000;
        dark2.ppg1.add(sample);
        dark2.ppg2.add(sample);
    }
    for (unsigned i = 0; i < 1013; ++i) {
        const uint32_t sample = i < 182 ? 500129 : 500128;
        reflected.ppg1.add(sample);
        reflected.ppg2.add(sample);
    }
    // Exact response: 128 - 3 / 2038101298, strictly below the 128-count floor.
    const OpticalAssessment assessment = assessOptical(dark1, reflected, dark2);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(OpticalResponse::USER_CHECK),
                          static_cast<int>(assessment.ppg1.response));
    TEST_ASSERT_EQUAL_INT(static_cast<int>(OpticalResponse::USER_CHECK),
                          static_cast<int>(assessment.ppg2.response));
    assert_result(AssessmentResult::WARN, assessment.result);
}

static void test_optical_exact_thresholds_with_near_uint32_max_unequal_counts() {
    // Valid constant-sample aggregates; literal moments independently computed as n*x and n*x*x.
    CaptureStats dark1;
    dark1.ppg1.count = 4294967295U;
    dark1.ppg1.min = dark1.ppg1.max = 500000;
    dark1.ppg1.sum = 2147483647500000ULL;
    dark1.ppg1.sumSquaresLow = 3830667474846006272ULL;
    dark1.ppg1.sumSquaresHigh = 58;
    dark1.ppg1.mean = 500000.0;
    dark1.ppg2 = dark1.ppg1;
    CaptureStats dark2;
    dark2.ppg1.count = 4294967293U;
    dark2.ppg1.min = dark2.ppg1.max = 500000;
    dark2.ppg1.sum = 2147483646500000ULL;
    dark2.ppg1.sumSquaresLow = 3830666974846006272ULL;
    dark2.ppg1.sumSquaresHigh = 58;
    dark2.ppg1.mean = 500000.0;
    dark2.ppg2 = dark2.ppg1;
    CaptureStats reflected;
    reflected.ppg1.count = 4294967291U;
    reflected.ppg1.min = reflected.ppg1.max = 500128;
    reflected.ppg1.sum = 2148033401313248ULL;
    reflected.ppg1.sumSquaresLow = 4380492656838102016ULL;
    reflected.ppg1.sumSquaresHigh = 58;
    reflected.ppg1.mean = 500128.0;
    reflected.ppg2 = reflected.ppg1;
    assert_result(AssessmentResult::PASS, assessOptical(dark1, reflected, dark2).result);
    ASSERT_DOUBLE_NEAR(0.000001, 0.0, dark1.ppg1.standardDeviation());

    // Equal counts at +/-26 plus one mean sample: exact sample SD is 26, threshold 130.
    dark1.ppg1.min = 499974;
    dark1.ppg1.max = 500026;
    dark1.ppg1.sumSquaresLow = 3830670378243897016ULL;
    dark1.ppg1.M2 = 2903397890744.0;
    dark1.ppg2 = dark1.ppg1;
    reflected.ppg1.min = reflected.ppg1.max = 500130;
    reflected.ppg1.sum = 2148041991247830ULL;
    reflected.ppg1.sumSquaresLow = 4389084807623224172ULL;
    reflected.ppg1.mean = 500130.0;
    reflected.ppg2 = reflected.ppg1;
    assert_result(AssessmentResult::PASS, assessOptical(dark1, reflected, dark2).result);
    ASSERT_DOUBLE_NEAR(0.000001, 26.0, dark1.ppg1.standardDeviation());

    // Lowering one reflected sample gives 130 - 1/4294967291, which must not pass.
    reflected.ppg1.min = 500129;
    reflected.ppg1.sum = 2148041991247829ULL;
    reflected.ppg1.sumSquaresLow = 4389084807622223913ULL;
    reflected.ppg1.mean = static_cast<double>(reflected.ppg1.sum) / reflected.ppg1.count;
    reflected.ppg2 = reflected.ppg1;
    const OpticalAssessment below = assessOptical(dark1, reflected, dark2);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(OpticalResponse::USER_CHECK),
                          static_cast<int>(below.ppg1.response));
    TEST_ASSERT_EQUAL_INT(static_cast<int>(OpticalResponse::USER_CHECK),
                          static_cast<int>(below.ppg2.response));
    assert_result(AssessmentResult::WARN, below.result);
}

static void test_optical_both_channels_and_no_response() {
    const CaptureStats dark = constantCapture(1000, 2000);
    assert_result(AssessmentResult::PASS, assessOptical(dark, constantCapture(1400, 1600), dark).result);
    assert_result(AssessmentResult::WARN, assessOptical(dark, dark, dark).result);
}

static void test_optical_uses_maximum_dark_sample_deviation_per_channel() {
    CaptureStats dark1;
    CaptureStats dark2;
    // Twelve samples on each side plus the mean give sample SDs exactly 26 and 52.
    for (unsigned i = 0; i < 25; ++i) {
        dark1.ppg1.add(i < 12 ? 974 : (i < 24 ? 1026 : 1000));
        dark1.ppg2.add(2000);
        dark2.ppg1.add(1000);
        dark2.ppg2.add(i < 12 ? 1948 : (i < 24 ? 2052 : 2000));
    }
    const OpticalAssessment below = assessOptical(dark1, constantCapture(1129, 2259), dark2);
    ASSERT_DOUBLE_NEAR(0.000001, 130.0, below.ppg1.threshold);
    ASSERT_DOUBLE_NEAR(0.000001, 260.0, below.ppg2.threshold);
    assert_result(AssessmentResult::WARN, below.result);
    const OpticalAssessment above = assessOptical(dark1, constantCapture(1130, 2260), dark2);
    assert_result(AssessmentResult::PASS, above.result);
}

static void test_optical_failures_propagate_from_each_capture() {
    const CaptureStats good = constantCapture(1000, 2000);
    CaptureStats failed = good;
    failed.acquisitionError = true;
    const OpticalAssessment first = assessOptical(failed, good, good);
    assert_result(AssessmentResult::FAIL, first.result);
    assert_result(AssessmentResult::FAIL, first.dark1.result);
    const OpticalAssessment middle = assessOptical(good, failed, good);
    assert_result(AssessmentResult::FAIL, middle.result);
    assert_result(AssessmentResult::FAIL, middle.reflected.result);
    const OpticalAssessment last = assessOptical(good, good, failed);
    assert_result(AssessmentResult::FAIL, last.result);
    assert_result(AssessmentResult::FAIL, last.dark2.result);
}

static void test_optical_capture_warning_stays_warning_not_failure() {
    const CaptureStats dark = constantCapture(0, 0);
    const OpticalAssessment assessment = assessOptical(dark, constantCapture(1000, 2000), dark);
    assert_result(AssessmentResult::WARN, assessment.result);
    assert_result(AssessmentResult::WARN, assessment.dark1.result);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(OpticalResponse::RESPONSE_DETECTED),
                          static_cast<int>(assessment.ppg1.response));
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_dark_defaults_and_boundaries);
    RUN_TEST(test_dark_rejects_invalid_duration_and_extra_tokens);
    RUN_TEST(test_simple_commands);
    RUN_TEST(test_ascii_case_and_whitespace_normalization);
    RUN_TEST(test_stream_defaults_and_duration_boundaries);
    RUN_TEST(test_stream_rejects_missing_or_invalid_led);
    RUN_TEST(test_stream_rejects_invalid_duration);
    RUN_TEST(test_rejects_trailing_tokens);
    RUN_TEST(test_cable_command_is_argument_free);
    RUN_TEST(test_idcheck_is_argument_free);
    RUN_TEST(test_rails_defaults_to_thirty_seconds);
    RUN_TEST(test_rails_duration_boundaries_and_whitespace);
    RUN_TEST(test_rails_rejects_invalid_duration);
    RUN_TEST(test_rails_rejects_extra_arguments);
    RUN_TEST(test_empty_input);
    RUN_TEST(test_unknown_and_oversized_command);
    RUN_TEST(test_nirs_power_logic_module_exists);
#if NIRS_POWER_LOGIC_AVAILABLE
    RUN_TEST(test_tca9555_address_selection_requires_exactly_one_candidate);
    RUN_TEST(test_nirs_tca9555_masks_match_confirmed_board_wiring);
    RUN_TEST(test_nirs_power_register_updates_preserve_unrelated_tca_bits);
    RUN_TEST(test_tca9555_port_order_and_fault_polarity_are_explicit);
    RUN_TEST(test_nirs_fault_is_active_low_on_tca_p13);
#endif
    RUN_TEST(test_slot1_tag_mapping_is_channel_not_led);
    RUN_TEST(test_welford_stats_known_vector);
    RUN_TEST(test_rail_counts_use_19_bit_full_scale);
    RUN_TEST(test_sum_exceeds_32_bits_without_overflow);
    RUN_TEST(test_empty_and_singleton_stats);
    RUN_TEST(test_exact_second_moment_carries_past_64_bits);
    RUN_TEST(test_capture_minimum_is_25_per_channel);
    RUN_TEST(test_capture_overflow_is_failure);
    RUN_TEST(test_capture_invalid_tag_is_failure);
    RUN_TEST(test_capture_acquisition_error_is_failure);
    RUN_TEST(test_zero_warning_at_exact_95_percent);
    RUN_TEST(test_full_scale_warning_at_exact_95_percent);
    RUN_TEST(test_94_percent_rail_is_not_warning);
    RUN_TEST(test_mixed_rails_are_warning_and_failures_take_priority);
    RUN_TEST(test_optical_floor_threshold_boundary_and_average_dark_mean);
    RUN_TEST(test_optical_one_channel_response_is_user_check);
    RUN_TEST(test_optical_exact_boundary_with_large_fractional_dark_means);
    RUN_TEST(test_optical_just_below_boundary_with_large_fractional_dark_means);
    RUN_TEST(test_optical_unequal_counts_do_not_promote_subthreshold_response);
    RUN_TEST(test_optical_exact_thresholds_with_near_uint32_max_unequal_counts);
    RUN_TEST(test_optical_both_channels_and_no_response);
    RUN_TEST(test_optical_uses_maximum_dark_sample_deviation_per_channel);
    RUN_TEST(test_optical_failures_propagate_from_each_capture);
    RUN_TEST(test_optical_capture_warning_stays_warning_not_failure);
    return UNITY_END();
}
