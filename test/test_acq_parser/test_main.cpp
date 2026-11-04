#include <unity.h>
#include "command_parser.h"
#include "stream_usb_guard.h"

void setUp() {}
void tearDown() {}

static void atomic_acquisition_accepts_explicit_bounded_parameters() {
    const ParsedCommand command = parseCommand("acq 4 30 62 8 8 8 2 2 3 0");
    TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::NONE), static_cast<int>(command.error));
    TEST_ASSERT_EQUAL_UINT8(30, command.seconds);
    TEST_ASSERT_EQUAL_UINT8(4, command.led);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(CommandType::ACQ), static_cast<int>(command.type));
    TEST_ASSERT_EQUAL_UINT8(62, command.acquisition.ledRangeMa);
    for (uint8_t pa : command.acquisition.pa) TEST_ASSERT_EQUAL_UINT8(8, pa);
    TEST_ASSERT_EQUAL_UINT8(2, command.acquisition.adc1);
    TEST_ASSERT_EQUAL_UINT8(2, command.acquisition.adc2);
    TEST_ASSERT_EQUAL_UINT8(3, command.acquisition.tint);
    TEST_ASSERT_EQUAL_UINT8(0, command.acquisition.addOffset);
    const ParsedCommand minimum = parseCommand(" \tAcQ 0 1 31 0 1 2 0 1 2 1\r\n");
    TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::NONE), static_cast<int>(minimum.error));
    TEST_ASSERT_EQUAL_UINT8(0, minimum.led);
    TEST_ASSERT_EQUAL_UINT8(1, minimum.seconds);
    TEST_ASSERT_EQUAL_UINT8(31, minimum.acquisition.ledRangeMa);
    TEST_ASSERT_EQUAL_UINT8(0, minimum.acquisition.pa[0]);
    TEST_ASSERT_EQUAL_UINT8(1, minimum.acquisition.pa[1]);
    TEST_ASSERT_EQUAL_UINT8(2, minimum.acquisition.pa[2]);
    TEST_ASSERT_EQUAL_UINT8(0, minimum.acquisition.adc1);
    TEST_ASSERT_EQUAL_UINT8(1, minimum.acquisition.adc2);
    TEST_ASSERT_EQUAL_UINT8(2, minimum.acquisition.tint);
    TEST_ASSERT_EQUAL_UINT8(1, minimum.acquisition.addOffset);
    TEST_ASSERT_EQUAL_UINT8(60, parseCommand("acq 3 60 31 8 8 8 3 3 3 1").seconds);
}

static void atomic_acquisition_rejects_bad_tokens_and_limits() {
    const char *commands[] = {
        "acq", "acq 4 30 62 8 8 8 2 2 3", "acq 4 30 62 8 8 8 2 2 3 0 0",
        "acq -1 30 62 8 8 8 2 2 3 0", "acq 5 30 62 8 8 8 2 2 3 0",
        "acq 4 0 62 8 8 8 2 2 3 0", "acq 4 61 62 8 8 8 2 2 3 0",
        "acq 4 30 93 8 8 8 2 2 3 0", "acq 4 30 124 8 8 8 2 2 3 0",
        "acq 4 30 62 9 8 8 2 2 3 0", "acq 4 30 62 8 9 8 2 2 3 0",
        "acq 4 30 62 8 8 9 2 2 3 0", "acq 4 30 62 8 8 8 4 2 3 0",
        "acq 4 30 62 8 8 8 2 4 3 0", "acq 4 30 62 8 8 8 2 2 4 0",
        "acq 4 30 62 8 8 8 2 2 3 2", "acq 4 30 62 8 8 8 2 2 3 +1",
        "acq 4 30 62 8 8 8 2 2 3 1.0", "acq 4 30 62 8 8 8 2 2 3 1e0",
        "acq 4294967296 30 62 8 8 8 2 2 3 0",
        "acq 4 30 62 8 8 8 2 2 3 18446744073709551616"
    };
    for (const char *command : commands)
        TEST_ASSERT_EQUAL_INT_MESSAGE(static_cast<int>(ParseError::INVALID_ARGUMENTS),
                                     static_cast<int>(parseCommand(command).error), command);
}

static void atomic_acquisition_cannot_bypass_confirmed_usb_loss() {
    StreamUsbGuard guard;
    guard.reset(true);
    TEST_ASSERT_TRUE(guard.commandAllowed(CommandType::ACQ));
    TEST_ASSERT_TRUE(guard.observe(false, 10));
    TEST_ASSERT_FALSE(guard.observe(false, 110));
    guard.observe(true, 111);
    TEST_ASSERT_FALSE(guard.commandAllowed(CommandType::ACQ));
    guard.reset(true);
    TEST_ASSERT_TRUE(guard.commandAllowed(CommandType::ACQ));
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(atomic_acquisition_accepts_explicit_bounded_parameters);
    RUN_TEST(atomic_acquisition_rejects_bad_tokens_and_limits);
    RUN_TEST(atomic_acquisition_cannot_bypass_confirmed_usb_loss);
    return UNITY_END();
}
