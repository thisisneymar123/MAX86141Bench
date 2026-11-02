#include <unity.h>
#include "command_parser.h"

void setUp() {}
void tearDown() {}

static void bench_requires_an_explicit_named_profile_and_defaults_to_ten_seconds() {
    const char *commands[] = {"bench base", "bench offset", "bench pd2low"};
    for (uint8_t profile = 0; profile < 3; ++profile) {
        const ParsedCommand command = parseCommand(commands[profile]);
        TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::NONE), static_cast<int>(command.error));
        TEST_ASSERT_EQUAL_INT(static_cast<int>(CommandType::BENCH), static_cast<int>(command.type));
        TEST_ASSERT_EQUAL_UINT8(profile, command.benchProfile);
        TEST_ASSERT_EQUAL_UINT8(10, command.seconds);
        TEST_ASSERT_EQUAL_UINT8(0, command.led);
    }
}

static void bench_durations_accept_one_and_sixty_with_existing_command_whitespace_rules() {
    const ParsedCommand minimum = parseCommand(" \tBeNcH\tbase 1\r\n");
    TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::NONE), static_cast<int>(minimum.error));
    TEST_ASSERT_EQUAL_UINT8(1, minimum.seconds);
    TEST_ASSERT_EQUAL_UINT8(0, minimum.benchProfile);
    const ParsedCommand maximum = parseCommand("bench pd2low 60");
    TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::NONE), static_cast<int>(maximum.error));
    TEST_ASSERT_EQUAL_UINT8(60, maximum.seconds);
    TEST_ASSERT_EQUAL_UINT8(2, maximum.benchProfile);
}

static void bench_rejects_unknown_missing_and_nonliteral_profile_names() {
    const char *commands[] = {"bench", "bench 1", "bench 0", "bench unknown", "bench Base",
        "bench OFFSET", "bench pd2", "bench pd2lowx", "bench basex", "bench base,",
        "bench base1", "bench offset2", "bench base offset"};
    for (const char *command : commands) {
        TEST_ASSERT_EQUAL_INT_MESSAGE(static_cast<int>(ParseError::INVALID_ARGUMENTS),
                                     static_cast<int>(parseCommand(command).error), command);
    }
}

static void bench_rejects_unbounded_nonnumeric_and_extra_duration_tokens() {
    const char *commands[] = {"bench base 0", "bench base 61", "bench offset -1",
        "bench offset +1", "bench pd2low 1.5", "bench pd2low 1e1", "bench base 999999999999",
        "bench base 1 next", "bench offset 2 3", "bench pd2low 60x"};
    for (const char *command : commands) {
        TEST_ASSERT_EQUAL_INT_MESSAGE(static_cast<int>(ParseError::INVALID_ARGUMENTS),
                                     static_cast<int>(parseCommand(command).error), command);
    }
}

static void legacy_commands_keep_zero_bench_profile() {
    const char *commands[] = {"probe", "test", "next", "stop", "status", "help",
        "stream 1", "cable", "rails", "idcheck", "dark", "wear"};
    for (const char *command : commands) {
        const ParsedCommand parsed = parseCommand(command);
        TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::NONE), static_cast<int>(parsed.error));
        TEST_ASSERT_EQUAL_UINT8(0, parsed.benchProfile);
    }
    TEST_ASSERT_EQUAL_UINT8(0, ParsedCommand{}.benchProfile);
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(bench_requires_an_explicit_named_profile_and_defaults_to_ten_seconds);
    RUN_TEST(bench_durations_accept_one_and_sixty_with_existing_command_whitespace_rules);
    RUN_TEST(bench_rejects_unknown_missing_and_nonliteral_profile_names);
    RUN_TEST(bench_rejects_unbounded_nonnumeric_and_extra_duration_tokens);
    RUN_TEST(legacy_commands_keep_zero_bench_profile);
    return UNITY_END();
}
