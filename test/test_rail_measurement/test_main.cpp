#include <stdint.h>
#include <unity.h>

#if defined(__has_include)
#if __has_include("rail_measurement.h")
#include "rail_measurement.h"
#define RAIL_MEASUREMENT_AVAILABLE 1
#endif
#endif
#ifndef RAIL_MEASUREMENT_AVAILABLE
#define RAIL_MEASUREMENT_AVAILABLE 0
#endif

void setUp() {}
void tearDown() {}

static void test_rail_measurement_window_exists() {
    TEST_ASSERT_TRUE_MESSAGE(RAIL_MEASUREMENT_AVAILABLE,
                             "rail_measurement.h must provide the production safety timer");
}

#if RAIL_MEASUREMENT_AVAILABLE
static void test_window_is_inactive_until_explicit_start() {
    const RailMeasurementWindow window;
    TEST_ASSERT_FALSE(window.active());
    TEST_ASSERT_EQUAL_INT(static_cast<int>(RailMeasurementEnd::NONE),
                          static_cast<int>(window.endReason()));
    TEST_ASSERT_EQUAL_UINT32(0, window.requestedMs());
    TEST_ASSERT_EQUAL_UINT32(0, window.elapsedMs(0));
    TEST_ASSERT_EQUAL_UINT32(0, window.elapsedMs(UINT32_MAX));
    TEST_ASSERT_FALSE(window.expired(0));
    TEST_ASSERT_FALSE(window.expired(UINT32_MAX));
    TEST_ASSERT_EQUAL_UINT32(0, window.remainingMs(0));
    TEST_ASSERT_EQUAL_UINT32(0, window.remainingMs(UINT32_MAX));
}

static void test_window_expires_at_exact_duration_and_stays_active() {
    RailMeasurementWindow window;
    TEST_ASSERT_TRUE(window.start(100, 1));
    TEST_ASSERT_TRUE(window.active());
    TEST_ASSERT_FALSE(window.expired(100));
    TEST_ASSERT_EQUAL_UINT32(1000, window.remainingMs(100));
    TEST_ASSERT_FALSE(window.expired(1099));
    TEST_ASSERT_EQUAL_UINT32(1, window.remainingMs(1099));
    TEST_ASSERT_TRUE(window.expired(1100));
    TEST_ASSERT_EQUAL_UINT32(0, window.remainingMs(1100));
    TEST_ASSERT_TRUE(window.expired(1101));
    TEST_ASSERT_EQUAL_UINT32(0, window.remainingMs(1101));
    TEST_ASSERT_TRUE(window.active());
}

static void test_window_accepts_sixty_second_upper_boundary() {
    RailMeasurementWindow window;
    TEST_ASSERT_TRUE(window.start(200, 60));
    TEST_ASSERT_EQUAL_UINT32(60000, window.remainingMs(200));
    TEST_ASSERT_FALSE(window.expired(60199));
    TEST_ASSERT_EQUAL_UINT32(1, window.remainingMs(60199));
    TEST_ASSERT_TRUE(window.expired(60200));
}

static void test_window_rejects_invalid_duration_without_activation() {
    RailMeasurementWindow window;
    TEST_ASSERT_FALSE(window.start(100, 0));
    TEST_ASSERT_FALSE(window.start(200, 61));
    TEST_ASSERT_FALSE(window.start(300, 255));
    TEST_ASSERT_FALSE(window.active());
    TEST_ASSERT_FALSE(window.expired(100000));
    TEST_ASSERT_EQUAL_UINT32(0, window.remainingMs(100000));
    TEST_ASSERT_TRUE(window.start(400, 1));
    TEST_ASSERT_EQUAL_UINT32(1000, window.remainingMs(400));
}

static void test_active_window_cannot_be_restarted_or_extended() {
    RailMeasurementWindow window;
    TEST_ASSERT_TRUE(window.start(100, 1));
    TEST_ASSERT_FALSE(window.start(600, 60));
    TEST_ASSERT_EQUAL_UINT32(500, window.remainingMs(600));
    TEST_ASSERT_FALSE(window.expired(1099));
    TEST_ASSERT_TRUE(window.expired(1100));
    TEST_ASSERT_FALSE(window.start(1101, 60));
    TEST_ASSERT_EQUAL_UINT32(0, window.remainingMs(1101));
    TEST_ASSERT_TRUE(window.active());
}

static void test_invalid_start_preserves_an_existing_deadline() {
    RailMeasurementWindow window;
    TEST_ASSERT_TRUE(window.start(100, 1));
    TEST_ASSERT_FALSE(window.start(600, 0));
    TEST_ASSERT_FALSE(window.start(700, 61));
    TEST_ASSERT_TRUE(window.active());
    TEST_ASSERT_EQUAL_UINT32(300, window.remainingMs(800));
    TEST_ASSERT_FALSE(window.expired(1099));
    TEST_ASSERT_TRUE(window.expired(1100));
}

static void test_stop_deactivates_and_allows_a_fresh_window() {
    RailMeasurementWindow window;
    window.stop(50, RailMeasurementEnd::STOP_REQUESTED);
    TEST_ASSERT_FALSE(window.active());
    TEST_ASSERT_EQUAL_INT(static_cast<int>(RailMeasurementEnd::NONE),
                          static_cast<int>(window.endReason()));
    TEST_ASSERT_EQUAL_UINT32(0, window.elapsedMs(50));
    TEST_ASSERT_TRUE(window.start(100, 1));
    window.stop(600, RailMeasurementEnd::STOP_REQUESTED);
    TEST_ASSERT_FALSE(window.active());
    TEST_ASSERT_FALSE(window.expired(1100));
    TEST_ASSERT_EQUAL_UINT32(0, window.remainingMs(1100));
    TEST_ASSERT_TRUE(window.start(2000, 2));
    TEST_ASSERT_EQUAL_UINT32(2000, window.remainingMs(2000));
    TEST_ASSERT_FALSE(window.expired(3999));
    TEST_ASSERT_TRUE(window.expired(4000));
}

static void test_millis_wrap_preserves_exact_deadline() {
    RailMeasurementWindow window;
    TEST_ASSERT_TRUE(window.start(0xFFFFFF00U, 1));
    TEST_ASSERT_EQUAL_UINT32(1000, window.remainingMs(0xFFFFFF00U));
    TEST_ASSERT_FALSE(window.expired(0xFFFFFFFFU));
    TEST_ASSERT_EQUAL_UINT32(745, window.remainingMs(0xFFFFFFFFU));
    TEST_ASSERT_FALSE(window.expired(0));
    TEST_ASSERT_EQUAL_UINT32(744, window.remainingMs(0));
    TEST_ASSERT_FALSE(window.expired(743));
    TEST_ASSERT_EQUAL_UINT32(1, window.remainingMs(743));
    TEST_ASSERT_TRUE(window.expired(744));
    TEST_ASSERT_EQUAL_UINT32(0, window.remainingMs(744));
    TEST_ASSERT_TRUE(window.expired(745));
    TEST_ASSERT_EQUAL_UINT32(0, window.remainingMs(745));
    TEST_ASSERT_TRUE(window.active());
}

static void test_end_reason_names_identify_each_shutdown_path() {
    TEST_ASSERT_EQUAL_STRING("none", railMeasurementEndName(RailMeasurementEnd::NONE));
    TEST_ASSERT_EQUAL_STRING("stop_requested", railMeasurementEndName(RailMeasurementEnd::STOP_REQUESTED));
    TEST_ASSERT_EQUAL_STRING("timeout", railMeasurementEndName(RailMeasurementEnd::TIMEOUT));
    TEST_ASSERT_EQUAL_STRING("output_backpressure", railMeasurementEndName(RailMeasurementEnd::OUTPUT_BACKPRESSURE));
    TEST_ASSERT_EQUAL_STRING("usb_disconnect", railMeasurementEndName(RailMeasurementEnd::USB_DISCONNECT));
    TEST_ASSERT_EQUAL_STRING("power_fault", railMeasurementEndName(RailMeasurementEnd::POWER_FAULT));
    TEST_ASSERT_EQUAL_STRING("command_abort", railMeasurementEndName(RailMeasurementEnd::COMMAND_ABORT));
    TEST_ASSERT_EQUAL_STRING("start_failed", railMeasurementEndName(RailMeasurementEnd::START_FAILED));
    TEST_ASSERT_EQUAL_STRING("diagnostic_complete", railMeasurementEndName(RailMeasurementEnd::DIAGNOSTIC_COMPLETE));
}

static void test_early_stop_latches_actual_elapsed_and_requested_duration() {
    RailMeasurementWindow window;
    TEST_ASSERT_TRUE(window.start(100, 60));
    TEST_ASSERT_EQUAL_UINT32(12345, window.elapsedMs(12445));
    TEST_ASSERT_EQUAL_UINT32(60000, window.requestedMs());
    window.stop(12445, RailMeasurementEnd::STOP_REQUESTED);
    TEST_ASSERT_FALSE(window.active());
    TEST_ASSERT_EQUAL_INT(static_cast<int>(RailMeasurementEnd::STOP_REQUESTED),
                          static_cast<int>(window.endReason()));
    TEST_ASSERT_EQUAL_UINT32(12345, window.elapsedMs(12445));
    TEST_ASSERT_EQUAL_UINT32(12345, window.elapsedMs(100000));
    TEST_ASSERT_EQUAL_UINT32(60000, window.requestedMs());
    TEST_ASSERT_EQUAL_UINT32(0, window.remainingMs(12445));
}

static void test_timeout_records_actual_elapsed_beyond_deadline() {
    RailMeasurementWindow window;
    TEST_ASSERT_TRUE(window.start(100, 60));
    TEST_ASSERT_TRUE(window.expired(60600));
    TEST_ASSERT_EQUAL_UINT32(60500, window.elapsedMs(60600));
    window.stop(60600, RailMeasurementEnd::TIMEOUT);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(RailMeasurementEnd::TIMEOUT),
                          static_cast<int>(window.endReason()));
    TEST_ASSERT_EQUAL_UINT32(60500, window.elapsedMs(100000));
    TEST_ASSERT_EQUAL_UINT32(60000, window.requestedMs());
}

static void test_repeated_cleanup_preserves_first_stop_diagnostics() {
    RailMeasurementWindow window;
    TEST_ASSERT_TRUE(window.start(100, 60));
    window.stop(20100, RailMeasurementEnd::OUTPUT_BACKPRESSURE);
    window.stop(30100, RailMeasurementEnd::USB_DISCONNECT);
    window.stop(60100, RailMeasurementEnd::TIMEOUT);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(RailMeasurementEnd::OUTPUT_BACKPRESSURE),
                          static_cast<int>(window.endReason()));
    TEST_ASSERT_EQUAL_UINT32(20000, window.elapsedMs(100000));
    TEST_ASSERT_EQUAL_UINT32(60000, window.requestedMs());
}

static void test_successful_restart_clears_previous_stop_diagnostics() {
    RailMeasurementWindow window;
    TEST_ASSERT_TRUE(window.start(100, 60));
    window.stop(20100, RailMeasurementEnd::POWER_FAULT);
    TEST_ASSERT_TRUE(window.start(30000, 2));
    TEST_ASSERT_EQUAL_INT(static_cast<int>(RailMeasurementEnd::NONE),
                          static_cast<int>(window.endReason()));
    TEST_ASSERT_EQUAL_UINT32(0, window.elapsedMs(30000));
    TEST_ASSERT_EQUAL_UINT32(500, window.elapsedMs(30500));
    TEST_ASSERT_EQUAL_UINT32(2000, window.requestedMs());
}

static void test_rejected_restart_preserves_active_window_diagnostics() {
    RailMeasurementWindow window;
    TEST_ASSERT_TRUE(window.start(100, 60));
    TEST_ASSERT_FALSE(window.start(20100, 1));
    TEST_ASSERT_FALSE(window.start(30100, 0));
    TEST_ASSERT_TRUE(window.active());
    TEST_ASSERT_EQUAL_INT(static_cast<int>(RailMeasurementEnd::NONE),
                          static_cast<int>(window.endReason()));
    TEST_ASSERT_EQUAL_UINT32(30000, window.elapsedMs(30100));
    TEST_ASSERT_EQUAL_UINT32(60000, window.requestedMs());
    TEST_ASSERT_EQUAL_UINT32(30000, window.remainingMs(30100));
}

static void test_rejected_start_preserves_latched_stop_diagnostics() {
    RailMeasurementWindow window;
    TEST_ASSERT_TRUE(window.start(100, 60));
    window.stop(20100, RailMeasurementEnd::COMMAND_ABORT);
    TEST_ASSERT_FALSE(window.start(30100, 0));
    TEST_ASSERT_FALSE(window.start(40100, 61));
    TEST_ASSERT_FALSE(window.active());
    TEST_ASSERT_EQUAL_INT(static_cast<int>(RailMeasurementEnd::COMMAND_ABORT),
                          static_cast<int>(window.endReason()));
    TEST_ASSERT_EQUAL_UINT32(20000, window.elapsedMs(100000));
    TEST_ASSERT_EQUAL_UINT32(60000, window.requestedMs());
}

static void test_millis_wrap_preserves_actual_stop_elapsed() {
    RailMeasurementWindow window;
    TEST_ASSERT_TRUE(window.start(0xFFFFFF00U, 1));
    TEST_ASSERT_EQUAL_UINT32(256, window.elapsedMs(0));
    TEST_ASSERT_TRUE(window.expired(900));
    TEST_ASSERT_EQUAL_UINT32(1156, window.elapsedMs(900));
    window.stop(900, RailMeasurementEnd::TIMEOUT);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(RailMeasurementEnd::TIMEOUT),
                          static_cast<int>(window.endReason()));
    TEST_ASSERT_EQUAL_UINT32(1156, window.elapsedMs(5000));
    TEST_ASSERT_EQUAL_UINT32(1000, window.requestedMs());
}
#endif

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_rail_measurement_window_exists);
#if RAIL_MEASUREMENT_AVAILABLE
    RUN_TEST(test_window_is_inactive_until_explicit_start);
    RUN_TEST(test_window_expires_at_exact_duration_and_stays_active);
    RUN_TEST(test_window_accepts_sixty_second_upper_boundary);
    RUN_TEST(test_window_rejects_invalid_duration_without_activation);
    RUN_TEST(test_active_window_cannot_be_restarted_or_extended);
    RUN_TEST(test_invalid_start_preserves_an_existing_deadline);
    RUN_TEST(test_stop_deactivates_and_allows_a_fresh_window);
    RUN_TEST(test_millis_wrap_preserves_exact_deadline);
    RUN_TEST(test_end_reason_names_identify_each_shutdown_path);
    RUN_TEST(test_early_stop_latches_actual_elapsed_and_requested_duration);
    RUN_TEST(test_timeout_records_actual_elapsed_beyond_deadline);
    RUN_TEST(test_repeated_cleanup_preserves_first_stop_diagnostics);
    RUN_TEST(test_successful_restart_clears_previous_stop_diagnostics);
    RUN_TEST(test_rejected_restart_preserves_active_window_diagnostics);
    RUN_TEST(test_rejected_start_preserves_latched_stop_diagnostics);
    RUN_TEST(test_millis_wrap_preserves_actual_stop_elapsed);
#endif
    return UNITY_END();
}
