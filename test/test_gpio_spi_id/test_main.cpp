#include <stddef.h>
#include <stdint.h>
#include <vector>
#include <unity.h>

#if defined(__has_include)
#if __has_include("gpio_spi_id.h")
#include "gpio_spi_id.h"
#define GPIO_SPI_ID_AVAILABLE 1
#endif
#endif
#ifndef GPIO_SPI_ID_AVAILABLE
#define GPIO_SPI_ID_AVAILABLE 0
#endif

void setUp() {}
void tearDown() {}

static void test_gpio_part_id_kernel_exists() {
    TEST_ASSERT_TRUE_MESSAGE(GPIO_SPI_ID_AVAILABLE,
                             "gpio_spi_id.h must provide the independent GPIO PART_ID read");
}

#if GPIO_SPI_ID_AVAILABLE
struct Event {
    char kind;
    uint16_t value;
    bool csHigh;
    bool clockHigh;
    bool mosiHigh;
};

struct FakePort {
    std::vector<Event> events;
    uint8_t input[3];
    size_t samples = 0;
    uint32_t elapsedUs = 0;
    bool csHigh = true;
    bool clockHigh = false;
    bool mosiHigh = false;

    FakePort(uint8_t first, uint8_t second, uint8_t third)
        : input{first, second, third} {}

    void record(char kind, uint16_t value) {
        events.push_back(Event{kind, value, csHigh, clockHigh, mosiHigh});
    }
    void cs(bool high) { csHigh = high; record('C', high); }
    void clock(bool high) { clockHigh = high; record('K', high); }
    void mosi(bool high) { mosiHigh = high; record('O', high); }
    void waitUs(uint16_t duration) {
        record('W', duration);
        elapsedUs += duration;
    }
    bool miso() {
        const bool bit = samples < 24 &&
                         (input[samples / 8] & (0x80U >> (samples % 8))) != 0;
        ++samples;
        record('R', bit);
        return bit;
    }
};

static void expectEvent(const FakePort &port, size_t &position, char kind,
                        uint16_t value) {
    TEST_ASSERT_LESS_THAN(port.events.size(), position);
    TEST_ASSERT_EQUAL_CHAR(kind, port.events[position].kind);
    TEST_ASSERT_EQUAL_UINT16(value, port.events[position].value);
    ++position;
}

static void assertReadOnlyWire(const FakePort &port, bool mode3,
                               uint16_t halfPeriodUs) {
    size_t position = 0;
    expectEvent(port, position, 'C', 1);
    expectEvent(port, position, 'K', mode3);
    expectEvent(port, position, 'O', 0);
    expectEvent(port, position, 'C', 0);
    expectEvent(port, position, 'W', 20);
    for (size_t bit = 0; bit < 24; ++bit) {
        if (mode3) expectEvent(port, position, 'K', 0);
        expectEvent(port, position, 'O', bit < 16 ? 1 : 0);
        expectEvent(port, position, 'W', halfPeriodUs);
        expectEvent(port, position, 'K', 1);
        TEST_ASSERT_LESS_THAN(port.events.size(), position);
        TEST_ASSERT_EQUAL_CHAR('R', port.events[position].kind);
        TEST_ASSERT_FALSE(port.events[position].csHigh);
        TEST_ASSERT_TRUE(port.events[position].clockHigh);
        TEST_ASSERT_EQUAL(bit < 16, port.events[position].mosiHigh);
        ++position;
        expectEvent(port, position, 'W', halfPeriodUs);
        if (!mode3) expectEvent(port, position, 'K', 0);
    }
    expectEvent(port, position, 'W', 20);
    expectEvent(port, position, 'C', 1);
    expectEvent(port, position, 'O', 0);
    TEST_ASSERT_EQUAL_UINT32(position, port.events.size());
    TEST_ASSERT_EQUAL_UINT32(24, port.samples);
    TEST_ASSERT_EQUAL_UINT32(40U + 48U * halfPeriodUs, port.elapsedUs);
    TEST_ASSERT_TRUE(port.csHigh);
    TEST_ASSERT_EQUAL(mode3, port.clockHigh);
    TEST_ASSERT_FALSE(port.mosiHigh);

    size_t rises = 0;
    size_t falls = 0;
    for (size_t i = 0; i < port.events.size(); ++i) {
        if (port.events[i].kind == 'K' && !port.events[i].csHigh) {
            if (port.events[i].value) ++rises;
            else ++falls;
        }
    }
    TEST_ASSERT_EQUAL_UINT32(24, rises);
    TEST_ASSERT_EQUAL_UINT32(24, falls);
}

static void test_mode0_reads_literal_part_id_with_one_read_only_frame() {
    FakePort port(0x00, 0x00, 0x25);
    const maxdiag::IdRead result = maxdiag::readPartId(port, 10);
    TEST_ASSERT_EQUAL_HEX8(0x00, result.addressRx);
    TEST_ASSERT_EQUAL_HEX8(0x00, result.commandRx);
    TEST_ASSERT_EQUAL_HEX8(0x25, result.part);
    assertReadOnlyWire(port, false, 10);
}

static void test_mode0_preserves_all_received_bytes_msb_first() {
    FakePort port(0xA5, 0x3C, 0x81);
    const maxdiag::IdRead result = maxdiag::readPartId(port, 100, false);
    TEST_ASSERT_EQUAL_HEX8(0xA5, result.addressRx);
    TEST_ASSERT_EQUAL_HEX8(0x3C, result.commandRx);
    TEST_ASSERT_EQUAL_HEX8(0x81, result.part);
    assertReadOnlyWire(port, false, 100);
}

static void test_mode3_falls_before_data_and_samples_on_rising_edges() {
    FakePort port(0xA5, 0x3C, 0x81);
    const maxdiag::IdRead result = maxdiag::readPartId(port, 100, true);
    TEST_ASSERT_EQUAL_HEX8(0xA5, result.addressRx);
    TEST_ASSERT_EQUAL_HEX8(0x3C, result.commandRx);
    TEST_ASSERT_EQUAL_HEX8(0x81, result.part);
    assertReadOnlyWire(port, true, 100);
}
#endif

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_gpio_part_id_kernel_exists);
#if GPIO_SPI_ID_AVAILABLE
    RUN_TEST(test_mode0_reads_literal_part_id_with_one_read_only_frame);
    RUN_TEST(test_mode0_preserves_all_received_bytes_msb_first);
    RUN_TEST(test_mode3_falls_before_data_and_samples_on_rising_edges);
#endif
    return UNITY_END();
}
