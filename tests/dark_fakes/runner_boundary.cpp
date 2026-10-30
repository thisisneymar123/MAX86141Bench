#include <Arduino.h>
#include <SPI.h>
#include <stdlib.h>
#include <iostream>
#include <string>
#define private public
#include "max86141_runner.h"
#undef private
#include "board_pins.h"

uint32_t fakeMillis = 0;
int fakePins[64] = {};
FakeSpiState fakeSpi;
SPIClass SPI;
using namespace max86141;

class CaptureOutput : public Print {
 public:
    std::string text;
    size_t write(uint8_t value) override { text += static_cast<char>(value); return 1; }
    size_t write(const uint8_t *data, size_t size) override {
        text.append(reinterpret_cast<const char *>(data), size);
        return size;
    }
};

static void require(bool condition, const char *message) {
    if (!condition) { std::cerr << message << '\n'; exit(1); }
}
static bool healthy(Print *) { return true; }
static void seed(Max86141Runner &runner) {
    runner.transportStarted_ = true;
    runner.probePassed_ = true;
    runner.device_.initialized_ = true;
    runner.setSafetyCheck(healthy);
    fakeSpi.registers[REG_SYSTEM_CONTROL] = SYSTEM_SHUTDOWN;
    for (uint8_t reg = REG_LED1_PA; reg <= REG_LED_PILOT_PA; ++reg)
        fakeSpi.registers[reg] = 0x55;
    fakePins[NIRS_CS] = HIGH;
}
static void addFifo(uint8_t tag, uint32_t value) {
    const uint32_t word = (static_cast<uint32_t>(tag) << 19) | value;
    fakeSpi.fifo.push_back(static_cast<uint8_t>(word >> 16));
    fakeSpi.fifo.push_back(static_cast<uint8_t>(word >> 8));
    fakeSpi.fifo.push_back(static_cast<uint8_t>(word));
    ++fakeSpi.registers[REG_FIFO_DATA_COUNTER];
}

int main(int argc, char **argv) {
    require(argc >= 2, "test case required");
    const std::string name = argv[1];
    Max86141Runner runner;
    CaptureOutput out;
    seed(runner);
    if (name == "probe_gate") {
        runner.probePassed_ = false;
        require(!runner.startStream(0, 2, out), "dark accepted without successful probe");
        require(!runner.streaming(), "rejected dark capture became streaming");
        return 0;
    }
    if (name == "corrupt_current") {
        require(argc == 3, "corrupt register required");
        fakeSpi.corruptZeroRegister = atoi(argv[2]);
        require(!runner.startStream(0, 2, out), "dark accepted corrupt zero-current readback");
        require(fakeSpi.reads[fakeSpi.corruptZeroRegister] > 0, "corrupt current register was never verified");
        require(!runner.streaming(), "failed zero-current verification left capture streaming");
        require(!runner.ready(), "failed zero-current verification retained probe readiness");
        require((fakeSpi.registers[REG_SYSTEM_CONTROL] & SYSTEM_SHUTDOWN) != 0,
                "failed zero-current verification left device awake");
        for (const auto &write : fakeSpi.writes)
            if (write.address == REG_SYSTEM_CONTROL)
                require((write.value & SYSTEM_SHUTDOWN) != 0, "conversions woke before zero-current verification");
        return 0;
    }
    if (name == "led_stream") {
        require(argc == 3, "physical LED required");
        const uint8_t led = static_cast<uint8_t>(atoi(argv[2]));
        require(runner.startStream(led, 2, out), "existing LED stream rejected");
        for (uint8_t i = 0; i < 6; ++i)
            require(fakeSpi.registers[REG_LED1_PA + i] == (i == led - 1 ? 0x08 : 0),
                    "existing LED current selection changed");
        require((fakeSpi.registers[REG_PPG_CONFIG_1] & MASK_ADD_OFFSET) == 0,
                "existing optical stream unexpectedly enabled dark offset");
        require(fakeSpi.registers[REG_LED_SEQUENCE_1] == led, "existing LED sequence changed");
        return 0;
    }
    require(runner.startStream(0, 2, out), "dark start rejected; zero-current mode not implemented");
    require(runner.streaming(), "successful dark start is not streaming");
    require(runner.activeLed_ == 0 && runner.diagnosticLed_ == 0 && runner.wavelength(0) == 0,
            "dark capture mislabeled as an emitting LED");
    for (uint8_t reg = REG_LED1_PA; reg <= REG_LED_PILOT_PA; ++reg) {
        require(fakeSpi.registers[reg] == 0, "dark current register is nonzero");
        require(fakeSpi.reads[reg] > 0, "zero-current register was not read back");
    }
    for (const auto &write : fakeSpi.writes)
        if (write.address >= REG_LED1_PA && write.address <= REG_LED_PILOT_PA)
            require(write.value == 0, "dark capture wrote a nonzero LED/pilot current");
    require(fakeSpi.registers[REG_LED_SEQUENCE_1] == 1 &&
            fakeSpi.registers[REG_LED_SEQUENCE_2] == 0 && fakeSpi.registers[REG_LED_SEQUENCE_3] == 0,
            "dark capture must retain exactly one slot-1 exposure");
    require(fakeSpi.registers[REG_PPG_CONFIG_1] == 0x6B,
            "dark must enable offset, retain ALC, dual 16uA ranges and 117.3us integration");
    require(fakeSpi.registers[REG_PPG_CONFIG_2] == 0,
            "dark must retain single-pulse 25sps without averaging");
    require((fakeSpi.registers[REG_SYSTEM_CONTROL] & (SYSTEM_SINGLE_PPG | SYSTEM_SHUTDOWN)) == 0,
            "dark must acquire awake in dual-PPG mode");
    require(fakeSpi.registers[REG_LED_RANGE_1] == 0 && fakeSpi.registers[REG_LED_RANGE_2] == 0,
            "dark changed the existing LED ranges");
    if (name == "dark_csv") {
        addFifo(0x01, 8190);
        addFifo(0x07, 8195);
        CaptureStats stats;
        require(runner.readSamples(stats, out, true), "real FIFO decode failed for dark data");
        require(stats.ppg1.count == 1 && stats.ppg1.sum == 8190 &&
                stats.ppg2.count == 1 && stats.ppg2.sum == 8195, "dark modified raw ADC values");
        require(out.text.find(",0,0,0x01,1,8190\n") != std::string::npos &&
                out.text.find(",0,0,0x07,2,8195\n") != std::string::npos,
                "dark CSV must preserve tags/raw values and identify LED/wavelength zero");
    }
    return 0;
}
