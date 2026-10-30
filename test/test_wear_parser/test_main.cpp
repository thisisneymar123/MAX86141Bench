#include <unity.h>
#include "command_parser.h"
#include "stream_usb_guard.h"

void setUp() {}
void tearDown() {}

static void wear_duration_is_bounded() {
    const ParsedCommand defaults = parseCommand("wear");
    TEST_ASSERT_EQUAL_INT(static_cast<int>(CommandType::WEAR), static_cast<int>(defaults.type));
    TEST_ASSERT_EQUAL_UINT8(10, defaults.seconds);
    const ParsedCommand maximum = parseCommand(" WEAR 60 \t");
    TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::NONE), static_cast<int>(maximum.error));
    TEST_ASSERT_EQUAL_UINT8(60, maximum.seconds);
    TEST_ASSERT_EQUAL_UINT8(1, parseCommand("wear 1").seconds);
}

static void invalid_wear_arguments_are_rejected() {
    const char *bad[] = {"wear 0", "wear 61", "wear -1", "wear 1.5", "wear 2 next", "wear 1 2"};
    for (const char *command : bad)
        TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::INVALID_ARGUMENTS),
                              static_cast<int>(parseCommand(command).error));
}

static void confirmed_usb_loss_does_not_allow_wear_restart() {
    StreamUsbGuard guard;
    guard.reset(true);
    TEST_ASSERT_TRUE(guard.observe(false, 1));
    TEST_ASSERT_FALSE(guard.observe(false, 101));
    TEST_ASSERT_FALSE(guard.commandAllowed(CommandType::WEAR));
    TEST_ASSERT_TRUE(guard.commandAllowed(CommandType::PROBE));
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(wear_duration_is_bounded);
    RUN_TEST(invalid_wear_arguments_are_rejected);
    RUN_TEST(confirmed_usb_loss_does_not_allow_wear_restart);
    return UNITY_END();
}
