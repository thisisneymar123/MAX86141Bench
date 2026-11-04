#include <unity.h>
#include "command_parser.h"
#include "stream_usb_guard.h"
#include "test_logic.h"
#include "full_frame_sync.h"

void setUp() {}
void tearDown() {}

static void full_command_accepts_frozen_default_payload() {
    const ParsedCommand command = parseCommand("acq2 4 30 01010108080802020300000301010800");
    TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::NONE), static_cast<int>(command.error));
    TEST_ASSERT_EQUAL_UINT8(4, command.led);
    TEST_ASSERT_EQUAL_UINT8(30, command.seconds);
}

static void full_parameters_roundtrip_masks_rates_and_registers() {
    FullAcquisitionParameters p;
    char hex[33]; p.toHex(hex);
    TEST_ASSERT_EQUAL_STRING("01010108080802020300000301010800", hex);
    TEST_ASSERT_EQUAL_UINT32(24995, p.rateNumerator());
    TEST_ASSERT_EQUAL_UINT32(1000, p.rateDenominator());
    TEST_ASSERT_EQUAL_UINT32(181, p.syncTimeoutMs());
    TEST_ASSERT_EQUAL_UINT32(60, p.endpointGraceMs());
    TEST_ASSERT_EQUAL_UINT32(733, p.minimumFrames(30));
    TEST_ASSERT_EQUAL_UINT32(766, p.maximumFrames(30));
    TEST_ASSERT_TRUE(p.frameCountValid(4,30,751*3,751*3));
    TEST_ASSERT_FALSE(p.frameCountValid(4,30,751,751));
    TEST_ASSERT_FALSE(p.frameCountValid(4,30,751*3,751*3-1));
    TEST_ASSERT_FALSE(p.frameCountValid(4,30,767*3,767*3));
    const FullAcquisitionParameters dark = p.applied(0), single = p.applied(2);
    TEST_ASSERT_EQUAL_UINT8(0, dark.data[3]); TEST_ASSERT_EQUAL_UINT8(0, dark.data[4]);
    TEST_ASSERT_EQUAL_UINT16(8192, dark.offsetCounts());
    TEST_ASSERT_EQUAL_UINT8(0, single.data[3]); TEST_ASSERT_EQUAL_UINT8(8, single.data[4]);
    TEST_ASSERT_EQUAL_UINT8(0, single.data[5]);
    p.data[14] |= 4;
    TEST_ASSERT_EQUAL_UINT8(0xE0, p.expectedRegister(0x13,4));
    p.data[9] = 6; p.data[14] |= 2;
    TEST_ASSERT_EQUAL_UINT16(4096, p.offsetCounts());
    p.data[9] = 10; p.data[10] = 7;
    TEST_ASSERT_TRUE(p.valid(4));
    TEST_ASSERT_EQUAL_UINT32(32100, p.syncTimeoutMs());
    TEST_ASSERT_EQUAL_UINT32(145, p.endpointGraceMs());
    TEST_ASSERT_EQUAL_UINT32(1, p.minimumFrames(1));
    TEST_ASSERT_EQUAL_UINT32(2, p.maximumFrames(1));
    p.data[9] = 3; p.data[10] = 1; p.data[14] |= 16;
    TEST_ASSERT_TRUE(p.valid(4));
    TEST_ASSERT_EQUAL_UINT32(8, p.rateNumerator());
    TEST_ASSERT_EQUAL_UINT32(1, p.rateDenominator());
}

static void full_scalar_and_combination_boundaries_are_checked() {
    FullAcquisitionParameters p;
    for (uint8_t i = 0; i < 3; ++i) { p.data[i] = i + 1; p.data[i+3] = 255; }
    p.data[12] = 7; p.data[13] = 6;
    TEST_ASSERT_TRUE(p.valid(4));
    TEST_ASSERT_EQUAL_UINT8(0x39,p.expectedRegister(0x2A,4));
    TEST_ASSERT_EQUAL_UINT8(0x67,p.expectedRegister(0x15,4));
    const uint8_t indices[] = {0,1,2,6,7,8,9,10,11,12,13,14,15};
    const uint8_t bad[] = {4,4,4,4,4,4,20,8,4,0,2,32,4};
    for (uint8_t i=0; i<sizeof(indices); ++i) {
        FullAcquisitionParameters invalid; invalid.data[indices[i]] = bad[i];
        TEST_ASSERT_FALSE(invalid.valid(4));
    }
    p = FullAcquisitionParameters(); p.data[9] = 4;
    TEST_ASSERT_FALSE(p.valid(4)); // low power cannot run 200 core SPS
    p.data[14] = 0; TEST_ASSERT_TRUE(p.valid(4));
    p.data[9] = 8; TEST_ASSERT_FALSE(p.valid(4)); // 3 exposures dual-pulse maximum50
    TEST_ASSERT_TRUE(p.valid(1));
    p.data[9] = 17; p.data[8] = 3;
    TEST_ASSERT_FALSE(p.valid(4)); TEST_ASSERT_TRUE(p.valid(1));
    p.data[9] = 19; p.data[8] = 0;
    TEST_ASSERT_FALSE(p.valid(1)); // software transport limit, not exposure timing
    p.data[10] = 2; TEST_ASSERT_TRUE(p.valid(1));
    p = FullAcquisitionParameters(); p.data[14] |= 16;
    TEST_ASSERT_TRUE(p.valid(4)); p.data[10] = 2; TEST_ASSERT_FALSE(p.valid(4));
    p.data[10] = 0; p.data[15] = 1; TEST_ASSERT_FALSE(p.valid(4));
}

static void full_parser_rejects_malformed_payload_and_guards_usb() {
    const char *bad[] = {"acq2", "acq2 4 0 01010108080802020300000301010800",
        "acq2 5 1 01010108080802020300000301010800", "acq2 4 61 01010108080802020300000301010800",
        "acq2 4 1 0101010808080202030000030101080", "acq2 4 1 010101080808020203000003010108000",
        "acq2 4 1 0101010808080202030000030101080G", "acq2 4 1 01010108080802020300000301010800 extra",
        "acq2 4 1 01010108080802020300000301012800", "acq2 +4 1 01010108080802020300000301010800"};
    for (const char *command : bad)
        TEST_ASSERT_NOT_EQUAL_MESSAGE(static_cast<int>(ParseError::NONE), static_cast<int>(parseCommand(command).error),command);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::NONE),static_cast<int>(parseCommand(" ACQ2 0 60 030201ffeedd00010203020305071f00\r\n").error));
    StreamUsbGuard guard; guard.reset(true);
    TEST_ASSERT_TRUE(guard.commandAllowed(CommandType::ACQ2));
    guard.observe(false,10); guard.observe(false,110);
    TEST_ASSERT_FALSE(guard.commandAllowed(CommandType::ACQ2));
}

static void full_parser_accepts_exact_optional_temperature_suffix() {
    const char *command = "acq2 4 1 01010108080802020300000301010800 temp";
    TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::NONE), static_cast<int>(parseCommand(command).error));
    TEST_ASSERT_TRUE(parseCommand(command).dieTemperature);
    TEST_ASSERT_FALSE(parseCommand("acq2 4 1 01010108080802020300000301010800").dieTemperature);
    const char *invalid[] = {
        "acq2 4 1 01010108080802020300000301010800temp",
        "acq2 4 1 01010108080802020300000301010800 temp extra",
        "acq2 4 1 01010108080802020300000301010800 temperature",
    };
    for (const char *input : invalid)
        TEST_ASSERT_NOT_EQUAL(static_cast<int>(ParseError::NONE), static_cast<int>(parseCommand(input).error));
}

static void full_start_sync_accepts_one_prefix_but_no_reordering() {
    FullFrameSync sync;
    sync.reset(6);
    for (uint8_t i=1; i<6; ++i) TEST_ASSERT_EQUAL_INT(static_cast<int>(FullFrameSync::Discard),static_cast<int>(sync.consume(i)));
    TEST_ASSERT_EQUAL_INT(static_cast<int>(FullFrameSync::Started),static_cast<int>(sync.consume(0)));
    TEST_ASSERT_EQUAL_UINT8(5,sync.discarded()); TEST_ASSERT_FALSE(sync.pending());
    sync.reset(2);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(FullFrameSync::Discard),static_cast<int>(sync.consume(1)));
    TEST_ASSERT_EQUAL_INT(static_cast<int>(FullFrameSync::Error),static_cast<int>(sync.consume(1)));
    sync.reset(6); sync.consume(3);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(FullFrameSync::Error),static_cast<int>(sync.consume(5)));
    sync.reset(2);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(FullFrameSync::Error),static_cast<int>(sync.consume(2)));
}

static void full_capture_can_have_one_complete_nonrail_frame() {
    CaptureStats stats; stats.ppg1.add(1234); stats.ppg2.add(5678);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(AssessmentResult::FAIL),static_cast<int>(assessCapture(stats).result));
    TEST_ASSERT_EQUAL_INT(static_cast<int>(AssessmentResult::PASS),static_cast<int>(assessCapture(stats,1).result));
    stats.invalidTagCount = 1;
    TEST_ASSERT_EQUAL_INT(static_cast<int>(AssessmentResult::FAIL),static_cast<int>(assessCapture(stats,1).result));
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(full_command_accepts_frozen_default_payload);
    RUN_TEST(full_parameters_roundtrip_masks_rates_and_registers);
    RUN_TEST(full_scalar_and_combination_boundaries_are_checked);
    RUN_TEST(full_parser_rejects_malformed_payload_and_guards_usb);
    RUN_TEST(full_parser_accepts_exact_optional_temperature_suffix);
    RUN_TEST(full_start_sync_accepts_one_prefix_but_no_reordering);
    RUN_TEST(full_capture_can_have_one_complete_nonrail_frame);
    return UNITY_END();
}
