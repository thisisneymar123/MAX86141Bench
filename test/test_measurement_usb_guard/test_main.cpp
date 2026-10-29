#include <stdint.h>
#include <unity.h>

#if defined(__has_include)
#if __has_include("measurement_usb_guard.h")
#include "measurement_usb_guard.h"
#define MEASUREMENT_USB_GUARD_AVAILABLE 1
#endif
#endif
#ifndef MEASUREMENT_USB_GUARD_AVAILABLE
#define MEASUREMENT_USB_GUARD_AVAILABLE 0
#endif

void setUp() {}
void tearDown() {}

static void test_measurement_usb_guard_exists() {
    TEST_ASSERT_TRUE_MESSAGE(MEASUREMENT_USB_GUARD_AVAILABLE,
                             "measurement_usb_guard.h must provide the power-only USB guard");
}

#if MEASUREMENT_USB_GUARD_AVAILABLE
static void test_connected_observations_start_healthy_without_recovery_count() {
    MeasurementUsbGuard guard;
    TEST_ASSERT_TRUE(guard.observe(true, 0));
    TEST_ASSERT_TRUE(guard.observe(true, 5000));
    TEST_ASSERT_EQUAL_UINT32(0, guard.shortLossCount());
    TEST_ASSERT_EQUAL_UINT32(0, guard.longestLossMs());
}

static void test_loss_is_tolerated_at_99_ms_and_fails_at_100_ms() {
    MeasurementUsbGuard guard;
    TEST_ASSERT_TRUE(guard.observe(false, 500));
    TEST_ASSERT_EQUAL_UINT32(0, guard.longestLossMs());
    TEST_ASSERT_TRUE(guard.observe(false, 599));
    TEST_ASSERT_EQUAL_UINT32(99, guard.longestLossMs());
    TEST_ASSERT_FALSE(guard.observe(false, 600));
    TEST_ASSERT_EQUAL_UINT32(100, guard.longestLossMs());
    TEST_ASSERT_EQUAL_UINT32(0, guard.shortLossCount());
}

static void test_early_recovery_counts_once_and_records_full_observed_duration() {
    MeasurementUsbGuard guard;
    TEST_ASSERT_TRUE(guard.observe(false, 100));
    TEST_ASSERT_TRUE(guard.observe(false, 120));
    TEST_ASSERT_TRUE(guard.observe(true, 199));
    TEST_ASSERT_EQUAL_UINT32(1, guard.shortLossCount());
    TEST_ASSERT_EQUAL_UINT32(99, guard.longestLossMs());
    TEST_ASSERT_TRUE(guard.observe(true, 10000));
    TEST_ASSERT_EQUAL_UINT32(1, guard.shortLossCount());
    TEST_ASSERT_EQUAL_UINT32(99, guard.longestLossMs());
}

static void test_multiple_brief_losses_have_independent_deadlines_and_maximum() {
    MeasurementUsbGuard guard;
    TEST_ASSERT_TRUE(guard.observe(false, 100));
    TEST_ASSERT_TRUE(guard.observe(true, 130));
    TEST_ASSERT_TRUE(guard.observe(false, 200));
    TEST_ASSERT_TRUE(guard.observe(true, 280));
    TEST_ASSERT_TRUE(guard.observe(false, 400));
    TEST_ASSERT_TRUE(guard.observe(true, 410));
    TEST_ASSERT_EQUAL_UINT32(3, guard.shortLossCount());
    TEST_ASSERT_EQUAL_UINT32(80, guard.longestLossMs());
}

static void test_consecutive_false_observations_keep_original_deadline() {
    MeasurementUsbGuard guard;
    TEST_ASSERT_TRUE(guard.observe(false, 1000));
    TEST_ASSERT_TRUE(guard.observe(false, 1020));
    TEST_ASSERT_TRUE(guard.observe(false, 1080));
    TEST_ASSERT_TRUE(guard.observe(false, 1099));
    TEST_ASSERT_FALSE(guard.observe(false, 1100));
    TEST_ASSERT_EQUAL_UINT32(100, guard.longestLossMs());
}

static void test_first_recovery_at_deadline_is_a_confirmed_failure() {
    MeasurementUsbGuard guard;
    TEST_ASSERT_TRUE(guard.observe(false, 100));
    TEST_ASSERT_FALSE(guard.observe(true, 200));
    TEST_ASSERT_EQUAL_UINT32(0, guard.shortLossCount());
    TEST_ASSERT_EQUAL_UINT32(100, guard.longestLossMs());
}

static void test_first_recovery_after_deadline_records_late_failure_duration() {
    MeasurementUsbGuard guard;
    TEST_ASSERT_TRUE(guard.observe(false, 100));
    TEST_ASSERT_FALSE(guard.observe(true, 350));
    TEST_ASSERT_EQUAL_UINT32(0, guard.shortLossCount());
    TEST_ASSERT_EQUAL_UINT32(250, guard.longestLossMs());
}

static void test_failure_stays_latched_and_freezes_diagnostics() {
    MeasurementUsbGuard guard;
    TEST_ASSERT_TRUE(guard.observe(false, 100));
    TEST_ASSERT_TRUE(guard.observe(true, 130));
    TEST_ASSERT_TRUE(guard.observe(false, 200));
    TEST_ASSERT_FALSE(guard.observe(false, 325));
    TEST_ASSERT_FALSE(guard.observe(true, 326));
    TEST_ASSERT_FALSE(guard.observe(false, 10000));
    TEST_ASSERT_FALSE(guard.observe(true, 20000));
    TEST_ASSERT_EQUAL_UINT32(1, guard.shortLossCount());
    TEST_ASSERT_EQUAL_UINT32(125, guard.longestLossMs());
}

static void test_pending_loss_and_recovery_handle_unsigned_clock_wrap() {
    MeasurementUsbGuard guard;
    TEST_ASSERT_TRUE(guard.observe(false, 0xFFFFFFF0U));
    TEST_ASSERT_TRUE(guard.observe(false, 0));
    TEST_ASSERT_EQUAL_UINT32(16, guard.longestLossMs());
    TEST_ASSERT_TRUE(guard.observe(true, 83));
    TEST_ASSERT_EQUAL_UINT32(1, guard.shortLossCount());
    TEST_ASSERT_EQUAL_UINT32(99, guard.longestLossMs());
    TEST_ASSERT_TRUE(guard.observe(false, 0xFFFFFFF0U));
    TEST_ASSERT_FALSE(guard.observe(false, 84));
    TEST_ASSERT_EQUAL_UINT32(100, guard.longestLossMs());
}

static void test_reset_clears_pending_loss_and_diagnostics() {
    MeasurementUsbGuard guard;
    TEST_ASSERT_TRUE(guard.observe(false, 100));
    TEST_ASSERT_TRUE(guard.observe(true, 130));
    TEST_ASSERT_TRUE(guard.observe(false, 200));
    TEST_ASSERT_TRUE(guard.observe(false, 260));
    guard.reset();
    TEST_ASSERT_EQUAL_UINT32(0, guard.shortLossCount());
    TEST_ASSERT_EQUAL_UINT32(0, guard.longestLossMs());
    TEST_ASSERT_TRUE(guard.observe(true, 10000));
    TEST_ASSERT_EQUAL_UINT32(0, guard.shortLossCount());
    TEST_ASSERT_TRUE(guard.observe(false, 11000));
    TEST_ASSERT_TRUE(guard.observe(false, 11099));
    TEST_ASSERT_FALSE(guard.observe(false, 11100));
}

static void test_reset_clears_latched_failure_for_a_fresh_loss() {
    MeasurementUsbGuard guard;
    TEST_ASSERT_TRUE(guard.observe(false, 100));
    TEST_ASSERT_FALSE(guard.observe(false, 200));
    guard.reset();
    TEST_ASSERT_TRUE(guard.observe(true, 500));
    TEST_ASSERT_EQUAL_UINT32(0, guard.shortLossCount());
    TEST_ASSERT_EQUAL_UINT32(0, guard.longestLossMs());
    TEST_ASSERT_TRUE(guard.observe(false, 1000));
    TEST_ASSERT_TRUE(guard.observe(true, 1010));
    TEST_ASSERT_EQUAL_UINT32(1, guard.shortLossCount());
    TEST_ASSERT_EQUAL_UINT32(10, guard.longestLossMs());
}
#endif

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_measurement_usb_guard_exists);
#if MEASUREMENT_USB_GUARD_AVAILABLE
    RUN_TEST(test_connected_observations_start_healthy_without_recovery_count);
    RUN_TEST(test_loss_is_tolerated_at_99_ms_and_fails_at_100_ms);
    RUN_TEST(test_early_recovery_counts_once_and_records_full_observed_duration);
    RUN_TEST(test_multiple_brief_losses_have_independent_deadlines_and_maximum);
    RUN_TEST(test_consecutive_false_observations_keep_original_deadline);
    RUN_TEST(test_first_recovery_at_deadline_is_a_confirmed_failure);
    RUN_TEST(test_first_recovery_after_deadline_records_late_failure_duration);
    RUN_TEST(test_failure_stays_latched_and_freezes_diagnostics);
    RUN_TEST(test_pending_loss_and_recovery_handle_unsigned_clock_wrap);
    RUN_TEST(test_reset_clears_pending_loss_and_diagnostics);
    RUN_TEST(test_reset_clears_latched_failure_for_a_fresh_loss);
#endif
    return UNITY_END();
}
