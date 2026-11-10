#include <unity.h>
#include "command_parser.h"
#include "stream_usb_guard.h"

void setUp() {}
void tearDown() {}

static void accepts_atomic_hdr_request() {
    const ParsedCommand command = parseCommand("hdr 30 01010404040808080302");
    TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::NONE), static_cast<int>(command.error));
    TEST_ASSERT_EQUAL_UINT8(30, command.seconds);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(CommandType::HDR), static_cast<int>(command.type));
    char hex[21];
    command.hdr.toHex(hex);
    TEST_ASSERT_EQUAL_STRING("01010404040808080302", hex);
}

static void rejects_invalid_or_ambiguous_hdr_request() {
    const char *bad[] = {
        "hdr", "hdr 0 01010404040808080302", "hdr 61 01010404040808080302",
        "hdr +1 01010404040808080302", "hdr 1 0101040404080808030",
        "hdr 1 010104040408080803020", "hdr 1 01010404040808080302 temp",
        "hdr 1 04010404040808080302", "hdr 1 01010404040808080402",
        "hdr 1 01010804040408080302", "hdr 1 0101040404080808030G",
    };
    for (const char *input : bad)
        TEST_ASSERT_NOT_EQUAL_MESSAGE(static_cast<int>(ParseError::NONE),
                                      static_cast<int>(parseCommand(input).error), input);
}

static void rejects_hdr_after_latched_usb_loss() {
    StreamUsbGuard guard;
    guard.reset(true);
    TEST_ASSERT_TRUE(guard.commandAllowed(CommandType::HDR));
    guard.observe(false, 10);
    guard.observe(false, 110);
    TEST_ASSERT_FALSE(guard.commandAllowed(CommandType::HDR));
    TEST_ASSERT_TRUE(guard.commandAllowed(CommandType::STOP));
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(accepts_atomic_hdr_request);
    RUN_TEST(rejects_invalid_or_ambiguous_hdr_request);
    RUN_TEST(rejects_hdr_after_latched_usb_loss);
    return UNITY_END();
}
