#include <stdint.h>
#include <unity.h>
#include "command_parser.h"

#if defined(__has_include)
#if __has_include("stream_usb_guard.h")
#include "stream_usb_guard.h"
#define STREAM_USB_GUARD_AVAILABLE 1
#endif
#endif
#ifndef STREAM_USB_GUARD_AVAILABLE
#define STREAM_USB_GUARD_AVAILABLE 0
#endif

void setUp() {}
void tearDown() {}
static void test_transient_stream_usb_guard_exists() {
    TEST_ASSERT_TRUE_MESSAGE(STREAM_USB_GUARD_AVAILABLE,
                             "one USB false observation must not abort a stream");
}

#if STREAM_USB_GUARD_AVAILABLE
template <typename Guard>
auto mustStopAtDeadline(const Guard &guard, bool reached, int)
    -> decltype(guard.mustStopAtDeadline(reached), bool()) {
    return guard.mustStopAtDeadline(reached);
}
template <typename Guard>
bool mustStopAtDeadline(const Guard &, bool, long) { return false; }
template <typename Guard>
auto commandAllowed(const Guard &guard, CommandType command, int)
    -> decltype(guard.commandAllowed(command), bool()) {
    return guard.commandAllowed(command);
}
template <typename Guard>
bool commandAllowed(const Guard &, CommandType, long) { return true; }

static void test_unresolved_usb_loss_cannot_extend_capture_deadline() {
    StreamUsbGuard guard;
    guard.reset(true);
    TEST_ASSERT_TRUE(guard.observe(false, 59999));
    TEST_ASSERT_FALSE(mustStopAtDeadline(guard, false, 0));
    TEST_ASSERT_TRUE(mustStopAtDeadline(guard, true, 0));
    TEST_ASSERT_TRUE(guard.observe(true, 60000));
    TEST_ASSERT_TRUE(mustStopAtDeadline(guard, true, 0));
    TEST_ASSERT_TRUE(guard.observe(true, 60001));
    TEST_ASSERT_FALSE(mustStopAtDeadline(guard, true, 0));
}

static void test_recovery_after_original_deadline_cannot_erase_prior_pending() {
    StreamUsbGuard guard;
    guard.reset(true);
    TEST_ASSERT_TRUE(guard.observe(false, 59999));
    TEST_ASSERT_TRUE(guard.observe(true, 60001));
    TEST_ASSERT_TRUE(guard.ioReady());
    TEST_ASSERT_TRUE(mustStopAtDeadline(guard, true, 0));
}

static void test_confirmed_loss_restricts_powered_commands_until_probe_reset() {
    StreamUsbGuard guard;
    guard.reset(true);
    guard.observe(false, 10);
    guard.observe(false, 110);
    guard.observe(true, 111);
    TEST_ASSERT_TRUE(commandAllowed(guard, CommandType::STATUS, 0));
    TEST_ASSERT_TRUE(commandAllowed(guard, CommandType::STOP, 0));
    TEST_ASSERT_TRUE(commandAllowed(guard, CommandType::PROBE, 0));
    TEST_ASSERT_TRUE(commandAllowed(guard, CommandType::HELP, 0));
    TEST_ASSERT_FALSE(commandAllowed(guard, CommandType::RAILS, 0));
    TEST_ASSERT_FALSE(commandAllowed(guard, CommandType::IDCHECK, 0));
    TEST_ASSERT_FALSE(commandAllowed(guard, CommandType::CABLE, 0));
    TEST_ASSERT_FALSE(commandAllowed(guard, CommandType::STREAM, 0));
    TEST_ASSERT_FALSE(commandAllowed(guard, CommandType::DARK, 0));
    TEST_ASSERT_FALSE(commandAllowed(guard, CommandType::BENCH, 0));
    TEST_ASSERT_FALSE(commandAllowed(guard, CommandType::TEST, 0));
    TEST_ASSERT_FALSE(commandAllowed(guard, CommandType::NEXT, 0));
    guard.reset(true);
    TEST_ASSERT_TRUE(commandAllowed(guard, CommandType::RAILS, 0));
    TEST_ASSERT_TRUE(commandAllowed(guard, CommandType::STREAM, 0));
    TEST_ASSERT_TRUE(commandAllowed(guard, CommandType::DARK, 0));
    TEST_ASSERT_TRUE(commandAllowed(guard, CommandType::BENCH, 0));
}

static void test_bench_cannot_restart_after_usb_reconnect_without_new_probe() {
    StreamUsbGuard guard;
    guard.reset(true);
    TEST_ASSERT_TRUE(guard.commandAllowed(parseCommand("bench base 2").type));
    TEST_ASSERT_TRUE(guard.observe(false, 10));
    TEST_ASSERT_FALSE(guard.observe(false, 110));
    TEST_ASSERT_FALSE(guard.observe(true, 111));
    TEST_ASSERT_TRUE(guard.commandsReady());
    const char *commands[] = {"bench base", "bench offset 2", "bench pd2low 60"};
    for (const char *command : commands) {
        const ParsedCommand parsed = parseCommand(command);
        TEST_ASSERT_EQUAL_INT(static_cast<int>(ParseError::NONE), static_cast<int>(parsed.error));
        TEST_ASSERT_FALSE(guard.commandAllowed(parsed.type));
    }
    TEST_ASSERT_TRUE(guard.commandAllowed(CommandType::PROBE));
    guard.reset(true);
    TEST_ASSERT_TRUE(guard.commandAllowed(CommandType::BENCH));
}

static void test_waiting_for_first_host_never_enables_io_or_confirms_loss() {
    StreamUsbGuard guard;
    TEST_ASSERT_TRUE(guard.observe(false, 0));
    TEST_ASSERT_TRUE(guard.observe(false, 10000));
    TEST_ASSERT_FALSE(guard.failed());
    TEST_ASSERT_FALSE(guard.ioReady());
    TEST_ASSERT_FALSE(guard.commandsReady());
    TEST_ASSERT_TRUE(guard.observe(true, 10001));
    TEST_ASSERT_TRUE(guard.ioReady());
}

static void test_short_loss_holds_fifo_and_output_then_recovers() {
    StreamUsbGuard guard;
    guard.reset(true);
    TEST_ASSERT_TRUE(guard.observe(false, 100));
    TEST_ASSERT_TRUE(guard.pending());
    TEST_ASSERT_FALSE(guard.ioReady());
    TEST_ASSERT_FALSE(guard.commandsReady());
    TEST_ASSERT_TRUE(guard.observe(false, 198));
    TEST_ASSERT_TRUE(guard.observe(true, 199));
    TEST_ASSERT_FALSE(guard.pending());
    TEST_ASSERT_TRUE(guard.ioReady());
    TEST_ASSERT_TRUE(guard.commandsReady());
    TEST_ASSERT_EQUAL_UINT32(1, guard.shortLossCount());
    TEST_ASSERT_EQUAL_UINT32(99, guard.longestLossMs());
}

static void test_exact_deadline_confirms_loss_and_reconnect_requires_new_probe() {
    StreamUsbGuard guard;
    guard.reset(true);
    TEST_ASSERT_TRUE(guard.observe(false, 500));
    TEST_ASSERT_FALSE(guard.observe(false, 600));
    TEST_ASSERT_TRUE(guard.failed());
    TEST_ASSERT_FALSE(guard.ioReady());
    TEST_ASSERT_FALSE(guard.observe(true, 601));
    TEST_ASSERT_TRUE(guard.commandsReady());
    TEST_ASSERT_FALSE(guard.ioReady());
    guard.reset(true);
    TEST_ASSERT_TRUE(guard.observe(true, 602));
    TEST_ASSERT_TRUE(guard.ioReady());
    TEST_ASSERT_EQUAL_UINT32(0, guard.shortLossCount());
}

static void test_first_recovery_at_deadline_is_not_short_loss() {
    StreamUsbGuard guard;
    guard.reset(true);
    TEST_ASSERT_TRUE(guard.observe(false, 10));
    TEST_ASSERT_FALSE(guard.observe(true, 110));
    TEST_ASSERT_TRUE(guard.failed());
    TEST_ASSERT_EQUAL_UINT32(0, guard.shortLossCount());
    TEST_ASSERT_EQUAL_UINT32(100, guard.longestLossMs());
}

static void test_separate_short_losses_do_not_accumulate_into_disconnect() {
    StreamUsbGuard guard;
    guard.reset(true);
    for (uint32_t i = 0; i < 200; ++i) {
        TEST_ASSERT_TRUE(guard.observe(false, i * 100));
        TEST_ASSERT_TRUE(guard.observe(true, i * 100 + 1));
        TEST_ASSERT_TRUE(guard.ioReady());
    }
    TEST_ASSERT_EQUAL_UINT32(200, guard.shortLossCount());
    TEST_ASSERT_EQUAL_UINT32(1, guard.longestLossMs());
    TEST_ASSERT_FALSE(guard.failed());
}

static void test_loss_duration_handles_unsigned_clock_wrap() {
    StreamUsbGuard guard;
    guard.reset(true);
    TEST_ASSERT_TRUE(guard.observe(false, UINT32_MAX - 49));
    TEST_ASSERT_TRUE(guard.observe(true, 49));
    TEST_ASSERT_EQUAL_UINT32(99, guard.longestLossMs());
    TEST_ASSERT_TRUE(guard.ioReady());
}
#endif

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_transient_stream_usb_guard_exists);
#if STREAM_USB_GUARD_AVAILABLE
    RUN_TEST(test_unresolved_usb_loss_cannot_extend_capture_deadline);
    RUN_TEST(test_recovery_after_original_deadline_cannot_erase_prior_pending);
    RUN_TEST(test_confirmed_loss_restricts_powered_commands_until_probe_reset);
    RUN_TEST(test_bench_cannot_restart_after_usb_reconnect_without_new_probe);
    RUN_TEST(test_waiting_for_first_host_never_enables_io_or_confirms_loss);
    RUN_TEST(test_short_loss_holds_fifo_and_output_then_recovers);
    RUN_TEST(test_exact_deadline_confirms_loss_and_reconnect_requires_new_probe);
    RUN_TEST(test_first_recovery_at_deadline_is_not_short_loss);
    RUN_TEST(test_separate_short_losses_do_not_accumulate_into_disconnect);
    RUN_TEST(test_loss_duration_handles_unsigned_clock_wrap);
#endif
    return UNITY_END();
}
