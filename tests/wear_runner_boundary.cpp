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
    bool reject = false;
    size_t write(uint8_t value) override { text += static_cast<char>(value); return 1; }
    size_t write(const uint8_t *data, size_t size) override {
        if (reject) return 0;
        text.append(reinterpret_cast<const char *>(data), size);
        return size;
    }
    int availableForWrite() override { return reject ? 0 : 4096; }
};

static void require(bool condition, const char *message) {
    if (!condition) { std::cerr << message << '\n'; exit(1); }
}
static bool healthy(Print *) { return true; }
static bool unhealthy(Print *) { return false; }
static void seed(Max86141Runner &runner) {
    runner.transportStarted_ = runner.probePassed_ = runner.device_.initialized_ = true;
    runner.setSafetyCheck(healthy);
    fakeSpi.registers[REG_SYSTEM_CONTROL] = SYSTEM_SHUTDOWN;
    fakePins[NIRS_CS] = HIGH;
}
static void addFifo(uint8_t tag, uint32_t value) {
    const uint32_t word = (static_cast<uint32_t>(tag) << 19) | value;
    fakeSpi.fifo.push_back(static_cast<uint8_t>(word >> 16));
    fakeSpi.fifo.push_back(static_cast<uint8_t>(word >> 8));
    fakeSpi.fifo.push_back(static_cast<uint8_t>(word));
    ++fakeSpi.registers[REG_FIFO_DATA_COUNTER];
}
static void resetFifo() {
    fakeSpi.fifo.clear();
    fakeSpi.fifoPosition = 0;
    fakeSpi.registers[REG_FIFO_DATA_COUNTER] = 0;
}
static void addFrame() {
    const uint8_t tags[] = {1, 7, 2, 8, 3, 9};
    for (uint8_t i = 0; i < 6; ++i) addFifo(tags[i], 100 + i);
}

int main(int argc, char **argv) {
    require(argc >= 2, "case required");
    std::string name = argv[1];
    Max86141Runner runner;
    CaptureOutput out;
    seed(runner);
    if (name == "probe_gate") {
        runner.probePassed_ = false;
        require(!runner.startWearStream(2, out), "wear accepted without probe");
        require(!runner.streaming(), "rejected wear started");
        return 0;
    }
    if (name == "duration") {
        require(!runner.startWearStream(0, out), "zero duration accepted");
        runner.probePassed_ = true;
        require(!runner.startWearStream(61, out), "unbounded duration accepted");
        return 0;
    }
    if (name == "single_led_4") {
        require(!runner.startStream(4, 2, out), "single LED path accepted physical LED4");
        return 0;
    }
    if (name == "corrupt_config") {
        require(argc == 3, "register required");
        fakeSpi.corruptRegister = atoi(argv[2]);
        require(!runner.startWearStream(2, out), "wear accepted corrupted readback");
        require(!runner.streaming() && !runner.ready(), "corrupt config retained readiness");
        require((fakeSpi.registers[REG_SYSTEM_CONTROL] & SYSTEM_SHUTDOWN) != 0,
                "corrupt config left conversions awake");
        return 0;
    }
    require(runner.startWearStream(2, out), "wear start rejected");
    require(runner.streaming() && runner.diagnosticLed_ == 4, "wear diagnostic mode missing");
    require(fakeSpi.registers[REG_LED_SEQUENCE_1] == 0x21 &&
            fakeSpi.registers[REG_LED_SEQUENCE_2] == 0x03 &&
            fakeSpi.registers[REG_LED_SEQUENCE_3] == 0, "wear exposures are not sequential LED1,2,3");
    for (uint8_t i = 0; i < 6; ++i)
        require(fakeSpi.registers[REG_LED1_PA + i] == (i < 3 ? 8 : 0), "wear current changed");
    require(fakeSpi.registers[REG_LED_PILOT_PA] == 0, "pilot is not off");
    require(fakeSpi.registers[REG_PPG_CONFIG_1] == 0x2B &&
            fakeSpi.registers[REG_PPG_CONFIG_2] == 0 &&
            fakeSpi.registers[REG_LED_RANGE_1] == 0, "wear ALC/range/timing changed");
    require(out.text.find("WEAR_CONFIG protocol=1 sps=25 ppg=2 slots=3 offset_counts=0\n") != std::string::npos &&
            out.text.find("WEAR_CONFIG leds=1,2,3 pa=8 range_mA=31 verified=yes\n") != std::string::npos &&
            out.text.find("WEAR_CONFIG tags=01,07,02,08,03,09\n") != std::string::npos,
            "wear metadata contract missing");
    if (name == "config") return 0;
    if (name == "synchronize") {
        addFifo(7, 90); addFifo(2, 91); addFifo(8, 92);
        fakeMillis += 10;
        runner.pollStream(out);
        require(runner.streaming(), "arbitrary legal settling phase was rejected");
        resetFifo();
        fakeMillis += 250;
        runner.pollStream(out);
        require(!runner.diagnosticAcquisitionStarted_, "acquisition clock started before frame sync");
        require(out.text.find("elapsed_ms,") == std::string::npos, "wear header preceded frame sync");
        addFifo(8, 90); addFifo(3, 91);
        fakeMillis += 10; runner.pollStream(out); resetFifo();
        require(!runner.diagnosticAcquisitionStarted_, "partial pre-frame started acquisition");
        addFifo(9, 92); addFrame();
        fakeMillis += 10; runner.pollStream(out);
        require(runner.diagnosticAcquisitionStarted_ && runner.acquisitionStart_ == fakeMillis - 2,
                "acquisition did not start exactly at synchronized first sample");
        require(runner.streamStats_.ppg1.count == 3 && runner.streamStats_.ppg2.count == 3 &&
                runner.txAcceptedRows_ == 6, "pre-frame data polluted sample counters");
        const size_t sync = out.text.find("WEAR_SYNC discarded=3\n");
        const size_t header = out.text.find("elapsed_ms,led,wavelength_nm,tag,ppg,value\n");
        require(sync != std::string::npos && header != std::string::npos && sync < header,
                "pre-acquisition discarded-word metadata missing or after header");
        return 0;
    }
    if (name == "sync_timeout" || name == "sync_order") {
        fakeMillis += 250; runner.pollStream(out);
        if (name == "sync_timeout") fakeMillis += 100;
        else { addFifo(7, 1); addFifo(3, 1); fakeMillis += 10; }
        runner.pollStream(out);
        require(!runner.streaming() && !runner.diagnosticAcquisitionStarted_,
                "unsynchronized or corrupt pre-frame was accepted");
        require(out.text.find("elapsed_ms,") == std::string::npos, "failed sync emitted a capture header");
        return 0;
    }
    // Decoder cases begin at a formally aligned frame; synchronization is tested above.
    runner.nextWearWord_ = 0;
    if (name == "wrong_tag") {
        addFifo(7, 99);
        CaptureStats stats;
        require(!runner.readSamples(stats, out, true), "wear accepted wrong first tag");
        require(stats.invalidTagCount == 1 && !runner.streaming(), "wrong tag did not hard fail");
        return 0;
    }
    if (name == "overflow") {
        fakeSpi.registers[REG_FIFO_OVERFLOW_COUNTER] = 1;
        CaptureStats stats;
        require(!runner.readSamples(stats, out, true), "wear accepted FIFO overflow");
        require(stats.fifoOverflowCount == 1 && !runner.streaming(), "overflow did not hard fail");
        return 0;
    }
    if (name == "safety") {
        runner.setSafetyCheck(unhealthy);
        CaptureStats stats;
        require(!runner.readSamples(stats, out, true) && !runner.streaming(), "wear skipped power safety");
        return 0;
    }
    if (name == "output") {
        addFrame();
        out.reject = true;
        CaptureStats stats;
        require(!runner.readSamples(stats, out, true), "wear ignored output failure");
        require(stats.acquisitionError && !runner.streaming(), "output failure left streaming");
        return 0;
    }
    if (name == "half_frame") {
        CaptureStats stats;
        for (unsigned i = 0; i < 10; ++i) {
            resetFifo(); addFrame();
            require(runner.readSamples(stats, out, true), "good frame rejected");
        }
        resetFifo(); addFifo(1, 0); addFifo(7, 0);
        require(runner.readSamples(stats, out, true), "partial FIFO chunk must remain pending");
        require(!runner.finishAcquisition(stats, out), "wear completed a partial six-word frame");
        return 0;
    }
    if (name == "deadline") {
        fakeMillis += 250;
        runner.pollStream(out);
        addFrame();
        fakeMillis += 10;
        runner.pollStream(out);
        require(!runner.streamDeadlineReached(runner.acquisitionStart_ + 1999) &&
                 runner.streamDeadlineReached(runner.acquisitionStart_ + 2000), "wear deadline is not original duration");
        return 0;
    }
    if (name == "csv") {
        CaptureStats stats;
        // Split a frame across FIFO reads: chunk boundaries are not frame boundaries.
        addFifo(1, 100); addFifo(7, 101); addFifo(2, 102);
        require(runner.readSamples(stats, out, true), "first FIFO chunk rejected");
        resetFifo(); addFifo(8, 103); addFifo(3, 104); addFifo(9, 105);
        require(runner.readSamples(stats, out, true), "second FIFO chunk rejected");
        require(stats.ppg1.count == 3 && stats.ppg2.count == 3 && runner.txAcceptedRows_ == 6,
                "wear aggregate counters incorrect");
        const char *rows[] = {",1,660,0x01,1,100\n", ",1,660,0x07,2,101\n",
            ",2,770,0x02,1,102\n", ",2,770,0x08,2,103\n",
            ",3,850,0x03,1,104\n", ",3,850,0x09,2,105\n"};
        for (const char *row : rows) require(out.text.find(row) != std::string::npos, "wear raw CSV mapping changed");
        return 0;
    }
    require(false, "unknown case");
}
