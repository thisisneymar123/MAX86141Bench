#include <unity.h>

#if defined(__has_include)
#if __has_include("stream_diagnostics.h")
#include "stream_diagnostics.h"
#define STREAM_DIAGNOSTICS_AVAILABLE 1
#endif
#endif
#ifndef STREAM_DIAGNOSTICS_AVAILABLE
#define STREAM_DIAGNOSTICS_AVAILABLE 0
#endif

void setUp() {}
void tearDown() {}

static void test_stream_failure_latch_is_available() {
    TEST_ASSERT_TRUE_MESSAGE(STREAM_DIAGNOSTICS_AVAILABLE,
                             "stream failure diagnostics must survive cleanup");
}

#if STREAM_DIAGNOSTICS_AVAILABLE
static void test_first_failure_is_copied_before_source_state_changes() {
    StreamDiagnosticLatch latch;
    latch.beginRun();
    StreamDiagnosticSnapshot event;
    event.kind = "usb_observed_false";
    event.site = "loop";
    event.atMs = 26324;
    event.count1 = 658;
    event.txAcceptedRows = 1316;
    event.usbObserved = false;
    event.previousUsb = true;
    TEST_ASSERT_TRUE(latch.recordFailure(event));
    event.kind = "cleanup";
    event.count1 = 0;
    event.txAcceptedRows = 0;
    TEST_ASSERT_EQUAL_STRING("usb_observed_false", latch.firstFailure().kind);
    TEST_ASSERT_EQUAL_UINT32(26324, latch.firstFailure().atMs);
    TEST_ASSERT_EQUAL_UINT32(658, latch.firstFailure().count1);
    TEST_ASSERT_EQUAL_UINT32(1316, latch.firstFailure().txAcceptedRows);
    TEST_ASSERT_FALSE(latch.firstFailure().usbObserved);
    TEST_ASSERT_TRUE(latch.firstFailure().previousUsb);
}

static void test_later_failure_and_stop_preserve_original_failure() {
    StreamDiagnosticLatch latch;
    latch.beginRun();
    StreamDiagnosticSnapshot event;
    event.kind = "runner_output_capacity";
    event.available = 0;
    event.requested = 34;
    event.written = 0;
    TEST_ASSERT_TRUE(latch.recordFailure(event));
    event.kind = "checked_output";
    event.available = 256;
    TEST_ASSERT_FALSE(latch.recordFailure(event));
    event.kind = "user_stop";
    latch.recordTerminal(event);
    TEST_ASSERT_TRUE(latch.hasFailure());
    TEST_ASSERT_EQUAL_STRING("runner_output_capacity", latch.firstFailure().kind);
    TEST_ASSERT_EQUAL_INT(0, latch.firstFailure().available);
    TEST_ASSERT_EQUAL_UINT32(34, latch.firstFailure().requested);
    TEST_ASSERT_EQUAL_UINT32(0, latch.firstFailure().written);
}

static void test_normal_completion_is_not_failure_and_survives_later_stop() {
    StreamDiagnosticLatch latch;
    latch.beginRun();
    StreamDiagnosticSnapshot event;
    event.kind = "stream_complete";
    event.count1 = event.count2 = 1500;
    TEST_ASSERT_TRUE(latch.recordTerminal(event));
    event.kind = "user_stop";
    event.count1 = 0;
    TEST_ASSERT_FALSE(latch.recordTerminal(event));
    TEST_ASSERT_FALSE(latch.hasFailure());
    TEST_ASSERT_TRUE(latch.hasTerminal());
    TEST_ASSERT_EQUAL_STRING("stream_complete", latch.terminal().kind);
    TEST_ASSERT_EQUAL_UINT32(1500, latch.terminal().count1);
}

static void test_new_probe_run_clears_old_failure_and_terminal() {
    StreamDiagnosticLatch latch;
    TEST_ASSERT_EQUAL_UINT32(0, latch.runId());
    TEST_ASSERT_FALSE(latch.hasFailure());
    TEST_ASSERT_FALSE(latch.hasTerminal());
    TEST_ASSERT_EQUAL_UINT32(1, latch.beginRun());
    StreamDiagnosticSnapshot event;
    event.kind = "first_run_fault";
    latch.recordFailure(event);
    latch.recordTerminal(event);
    TEST_ASSERT_EQUAL_UINT32(2, latch.beginRun());
    TEST_ASSERT_FALSE(latch.hasFailure());
    TEST_ASSERT_FALSE(latch.hasTerminal());
    TEST_ASSERT_EQUAL_STRING("none", latch.firstFailure().kind);
    TEST_ASSERT_EQUAL_STRING("none", latch.terminal().kind);
    event.kind = "second_run_fault";
    TEST_ASSERT_TRUE(latch.recordFailure(event));
    TEST_ASSERT_EQUAL_STRING("second_run_fault", latch.firstFailure().kind);
}

static void test_failure_after_terminal_remains_a_separate_event() {
    StreamDiagnosticLatch latch;
    latch.beginRun();
    StreamDiagnosticSnapshot event;
    event.kind = "stream_complete";
    event.atMs = 60000;
    latch.recordTerminal(event);
    event.kind = "shutdown_readback";
    event.atMs = 60005;
    latch.recordFailure(event);
    TEST_ASSERT_EQUAL_STRING("stream_complete", latch.terminal().kind);
    TEST_ASSERT_EQUAL_UINT32(60000, latch.terminal().atMs);
    TEST_ASSERT_EQUAL_STRING("shutdown_readback", latch.firstFailure().kind);
    TEST_ASSERT_EQUAL_UINT32(60005, latch.firstFailure().atMs);
}
#endif

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_stream_failure_latch_is_available);
#if STREAM_DIAGNOSTICS_AVAILABLE
    RUN_TEST(test_first_failure_is_copied_before_source_state_changes);
    RUN_TEST(test_later_failure_and_stop_preserve_original_failure);
    RUN_TEST(test_normal_completion_is_not_failure_and_survives_later_stop);
    RUN_TEST(test_new_probe_run_clears_old_failure_and_terminal);
    RUN_TEST(test_failure_after_terminal_remains_a_separate_event);
#endif
    return UNITY_END();
}
