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
using Profile = Max86141Runner::BenchProfile;

class CaptureOutput : public Print {
 public:
    std::string text;
    bool reject = false;
    bool shortWrite = false;
    size_t maxWrite = 0;
    size_t write(uint8_t value) override { text += static_cast<char>(value); return 1; }
    size_t write(const uint8_t *data, size_t size) override {
        if (size > maxWrite) maxWrite = size;
        if (reject || shortWrite) return 0;
        text.append(reinterpret_cast<const char *>(data), size);
        return size;
    }
    int availableForWrite() override { return reject ? 0 : 4096; }
};

static unsigned failures = 0;
static bool failureWhileAwake = false;
static bool repeatAlarm = false;
static void observe(const char *, const char *, const char *, int, size_t, size_t) {
    ++failures;
    failureWhileAwake |= !(fakeSpi.registers[REG_SYSTEM_CONTROL] & SYSTEM_SHUTDOWN);
    if (repeatAlarm) fakeSpi.registers[REG_INTERRUPT_STATUS_1] |= INT_LED_COMPLIANCE;
}
static void require(bool condition, const char *message) {
    if (!condition) { std::cerr << message << '\n'; exit(1); }
}
static bool healthy(Print *) { return true; }
static bool unhealthy(Print *) { return false; }
static void seed(Max86141Runner &runner) {
    runner.transportStarted_ = runner.probePassed_ = runner.device_.initialized_ = true;
    runner.setSafetyCheck(healthy);
    runner.setFailureObserver(observe);
    fakeSpi.registers[REG_SYSTEM_CONTROL] = SYSTEM_SHUTDOWN;
    fakeSpi.clearInterruptStatus = true;
    fakePins[NIRS_CS] = HIGH;
}
static void resetFifo() {
    fakeSpi.fifo.clear(); fakeSpi.fifoPosition = 0;
    fakeSpi.registers[REG_FIFO_DATA_COUNTER] = 0;
}
static void addFrame() {
    const uint8_t tags[] = {1, 7, 2, 8, 3, 9};
    for (uint8_t i = 0; i < 6; ++i) {
        const uint32_t word = (static_cast<uint32_t>(tags[i]) << 19) | (100 + i);
        fakeSpi.fifo.push_back(static_cast<uint8_t>(word >> 16));
        fakeSpi.fifo.push_back(static_cast<uint8_t>(word >> 8));
        fakeSpi.fifo.push_back(static_cast<uint8_t>(word));
        ++fakeSpi.registers[REG_FIFO_DATA_COUNTER];
    }
}
static void beginCapture(Max86141Runner &runner, CaptureOutput &out) {
    fakeMillis += 250; runner.pollStream(out);
    addFrame(); fakeMillis += 10; runner.pollStream(out); resetFifo();
    require(runner.diagnosticAcquisitionStarted_, "bench frame did not synchronize");
}
static void assertStopped(Max86141Runner &runner) {
    require(!runner.streaming(), "capture left streaming");
    require(fakeSpi.registers[REG_SYSTEM_CONTROL] & SYSTEM_SHUTDOWN, "conversions left awake");
}
static void assertAlarm(Max86141Runner &runner, CaptureOutput &out, unsigned flag, bool awake = true) {
    assertStopped(runner);
    require(!runner.lastSucceeded() && !runner.ready(), "analog alarm accepted capture/readiness");
    require(failures != 0 && (!awake || failureWhileAwake), "alarm did not notify ordered cleanup observer before shutdown");
    const unsigned reads = fakeSpi.reads[0] + fakeSpi.reads[1];
    runner.endTransport();
    runner.printAnalogStatus(out);
    require(fakeSpi.reads[0] + fakeSpi.reads[1] == reads, "OFF status performed SPI reads");
    require(out.text.find("final=1") != std::string::npos, "alarm summary not finalized");
    char mask[32]; snprintf(mask, sizeof(mask), "alarm_mask=0x%02X", flag);
    require(out.text.find(mask) != std::string::npos, "clear-on-read analog alarm was lost");
    require(fakeSpi.registers[REG_INTERRUPT_STATUS_1] == 0, "fake status did not clear on read");
    const std::string counts = std::string("alc_ovf=") + ((flag & 0x20) ? "1" : "0") +
        " led_comp=" + ((flag & 0x08) ? "1" : "0") + " vdd_oor=" + ((flag & 0x02) ? "1" : "0");
    require(out.text.find(counts) != std::string::npos, "latched alarm counters incorrect");
}

int main(int argc, char **argv) {
    require(argc >= 2, "case required");
    const std::string name = argv[1];
    const int arg = argc > 2 ? atoi(argv[2]) : 0;
    Max86141Runner runner;
    CaptureOutput out;
    seed(runner);
    if (name == "invalid_profile") {
        require(!runner.startBenchStream(static_cast<Profile>(3), 2, out), "unknown profile accepted");
        assertStopped(runner); return 0;
    }
    if (name == "probe_gate") {
        runner.probePassed_ = false;
        require(!runner.startBenchStream(Profile::Base, 2, out), "bench accepted without probe");
        assertStopped(runner); return 0;
    }
    if (name == "duration") {
        require(!runner.startBenchStream(Profile::Base, 0, out), "zero duration accepted");
        runner.probePassed_ = true;
        require(!runner.startBenchStream(Profile::Base, 61, out), "unbounded duration accepted");
        assertStopped(runner); return 0;
    }
    if (name == "corrupt_config" || name == "late_corruption") {
        fakeSpi.corruptRegister = name == "late_corruption" ? REG_PPG_CONFIG_1 : arg;
        if (arg == REG_INTERRUPT_ENABLE_1 || arg == REG_FIFO_CONFIG_2) fakeSpi.corruptMask = 2;
        if (name == "late_corruption") fakeSpi.corruptAfterReads = 1;
        require(!runner.startBenchStream(Profile::Base, 2, out), "bench accepted corrupt readback");
        assertStopped(runner);
        require(!runner.ready() && out.text.find("elapsed_ms,") == std::string::npos,
                "corrupt snapshot reached formal capture");
        return 0;
    }
    if (name == "baseline") {
        fakeSpi.registers[REG_INTERRUPT_STATUS_1] = arg;
        require(!runner.startBenchStream(Profile::Base, 2, out), "prestart analog fault discarded");
        assertAlarm(runner, out, arg, false); return 0;
    }
    if (name == "metadata_output" || name == "metadata_short_write") {
        out.reject = name == "metadata_output";
        out.shortWrite = name == "metadata_short_write";
        require(!runner.startBenchStream(Profile::Base, 2, out), "bench ignored metadata output rejection");
        assertStopped(runner); return 0;
    }
    if (name == "informational") {
        fakeSpi.registers[REG_INTERRUPT_STATUS_1] = INT_DATA_READY | INT_POWER_READY;
        fakeSpi.registers[REG_INTERRUPT_STATUS_2] = INT_SHA_DONE;
    }
    const Profile profile = name == "config" ? static_cast<Profile>(arg) : Profile::Pd2Low;
    require(runner.startBenchStream(profile, 2, out), "bench start rejected");
    require(fakeSpi.registers[REG_INTERRUPT_ENABLE_1] == 0x2A,
            "analog alarm interrupts not enabled; LED_COMP cannot assert");
    if (name == "config") {
        const uint8_t expectedPpg = arg == 0 ? 0x2B : arg == 1 ? 0x6B : 0x4B;
        require(fakeSpi.registers[REG_PPG_CONFIG_1] == expectedPpg, "PD ranges/offset wrong");
        require(fakeSpi.registers[REG_LED_RANGE_1] == 0x15 &&
                fakeSpi.registers[REG_LED_RANGE_2] == 0, "bench range is not62mA for active LEDs only");
        for (uint8_t i = 0; i < 6; ++i)
            require(fakeSpi.registers[REG_LED1_PA + i] == (i < 3 ? 8 : 0), "bench PA changed");
        require(fakeSpi.registers[REG_LED_PILOT_PA] == 0, "bench pilot lit");
        const char *profiles[] = {"base", "offset", "pd2low"};
        require(out.text.find(std::string("BENCH_CONFIG protocol=1 run=1 profile=") + profiles[arg] +
                " leds=1,2,3 pa=8 range_mA=62\n") != std::string::npos, "profile metadata missing");
        const std::string ranges = std::string("BENCH_CONFIG pd1_range_nA=16384 pd2_range_nA=") +
            (arg == 2 ? "4096" : "16384") + " offset_counts=" + (arg == 0 ? "0" : "8192") + " alc=on\n";
        require(out.text.find(ranges) != std::string::npos, "range/offset metadata incoherent");
        require(out.text.find("BENCH_CONFIG sps=25 ppg=2 slots=3 tint_us=117.3 tags=01,07,02,08,03,09\n")
                != std::string::npos, "timing/tag metadata missing");
        const uint8_t regs[] = {0x02,0x03,0x09,0x0A,0x0D,0x10,0x11,0x12,0x13,0x15,
            0x20,0x21,0x22,0x23,0x24,0x25,0x26,0x27,0x28,0x29,0x2A,0x2B};
        for (uint8_t reg : regs) {
            char row[64]; snprintf(row, sizeof(row), "BENCH_REG addr=0x%02X value=0x%02X\n", reg, fakeSpi.registers[reg]);
            require(out.text.find(row) != std::string::npos && fakeSpi.reads[reg] >= 2,
                    "critical snapshot is missing or not actual readback");
        }
        require(out.text.find("elapsed_ms,") == std::string::npos, "CSV began before sync");
        beginCapture(runner, out);
        require(out.text.rfind("BENCH_REG") < out.text.find("elapsed_ms,"), "snapshot interleaved CSV");
        return 0;
    }
    if (name == "legacy" || name == "legacy_fault") {
        require(runner.stop(out), "bench stop failed");
        out.text.clear();
        require(arg == 4 ? runner.startWearStream(2, out) : runner.startStream(arg, 2, out), "legacy failed after bench");
        require(fakeSpi.registers[REG_LED_RANGE_1] == 0 && fakeSpi.registers[REG_LED_RANGE_2] == 0,
                "62mA range leaked into legacy");
        require(fakeSpi.registers[REG_PPG_CONFIG_1] == (arg == 0 ? 0x6B : 0x2B),
                "bench PD2 range or offset leaked into legacy");
        require(out.text.find("BENCH_") == std::string::npos, "bench metadata leaked into legacy");
        require(fakeSpi.registers[REG_INTERRUPT_ENABLE_1] == 0x2A, "legacy compliance monitor not enabled");
        if (name == "legacy_fault") {
            fakeSpi.registers[REG_INTERRUPT_STATUS_1] = INT_LED_COMPLIANCE;
            require(!runner.readSamples(runner.streamStats_, out, false), "legacy analog fault accepted");
            assertAlarm(runner, out, INT_LED_COMPLIANCE);
        }
        return 0;
    }
    if (name == "stop") {
        require(runner.stop(out), "bench stop failed"); assertStopped(runner);
        runner.endTransport(); const size_t writes = fakeSpi.writes.size();
        const unsigned reads = fakeSpi.reads[REG_SYSTEM_CONTROL];
        runner.printAnalogStatus(out);
        require(fakeSpi.writes.size() == writes && fakeSpi.reads[REG_SYSTEM_CONTROL] == reads,
                "cached status touched OFF transport");
        require(out.text.find("final=1") != std::string::npos, "stop did not freeze AFE summary"); return 0;
    }
    if (name == "unfinalized") {
        runner.endTransport();
        unsigned reads = 0; for (unsigned n : fakeSpi.reads) reads += n;
        runner.printAnalogStatus(out);
        unsigned after = 0; for (unsigned n : fakeSpi.reads) after += n;
        require(reads == after && out.text.find("final=0") != std::string::npos,
                "unverified transport removal invented final analog evidence"); return 0;
    }
    if (name == "line_bounds") {
        runner.analogRun_ = runner.analogPolls_ = UINT32_MAX;
        runner.analogAlcOverflow_ = runner.analogLedCompliance_ = runner.analogVddOutOfRange_ = UINT32_MAX;
        runner.printAnalogStatus(out);
        require(out.maxWrite <= 128, "metadata/status exceeded existing CheckedSerialOutput write limit");
        return 0;
    }
    beginCapture(runner, out);
    if (name == "enabled_compliance" || name == "repeat_alarm") {
        // Rev5 LED_COMP status is gated by its interrupt enable bit.
        if (fakeSpi.registers[REG_INTERRUPT_ENABLE_1] & INT_LED_COMPLIANCE)
            fakeSpi.registers[REG_INTERRUPT_STATUS_1] |= INT_LED_COMPLIANCE;
        repeatAlarm = name == "repeat_alarm";
        fakeMillis += 10; runner.pollStream(out);
        assertStopped(runner);
        require(!runner.lastSucceeded() && failures && failureWhileAwake,
                "enabled hardware compliance fault was not rejected before shutdown");
        runner.printAnalogStatus(out);
        require(out.text.find(repeatAlarm ? "led_comp=2" : "led_comp=1") != std::string::npos,
                "repeated clear-on-read fault counts lost"); return 0;
    }
    if (name == "poll" || name == "finish") {
        fakeSpi.registers[REG_INTERRUPT_STATUS_1] = arg;
        if (name == "finish") require(!runner.finishAcquisition(runner.streamStats_, out), "final alarm accepted");
        else { fakeMillis += 10; runner.pollStream(out); }
        assertAlarm(runner, out, arg); return 0;
    }
    if (name == "safety") {
        runner.setSafetyCheck(unhealthy); fakeMillis += 10; runner.pollStream(out);
        require(!runner.streaming(), "bench skipped safety check"); return 0;
    }
    if (name == "output") {
        addFrame(); out.reject = true; fakeMillis += 10; runner.pollStream(out);
        assertStopped(runner); require(!runner.lastSucceeded(), "bench ignored output failure"); return 0;
    }
    if (name == "deadline") {
        require(!runner.streamDeadlineReached(runner.acquisitionStart_ + 1999) &&
                runner.streamDeadlineReached(runner.acquisitionStart_ + 2000), "bench deadline changed");
        return 0;
    }
    require(name == "quiet" || name == "informational", "unknown case");
    for (uint8_t i = 0; i < 20; ++i) {
        resetFifo(); addFrame(); fakeMillis += 10; runner.pollStream(out);
    }
    resetFifo(); fakeMillis = runner.acquisitionStart_ + 2000; runner.pollStream(out);
    require(runner.lastSucceeded(), "quiet capture failed"); assertStopped(runner);
    const size_t header = out.text.find("elapsed_ms,");
    const size_t summary = out.text.find("PASS capture count1=");
    require(header != std::string::npos && summary != std::string::npos, "quiet capture omitted CSV/summary");
    require(out.text.substr(header, summary - header).find("AFE_STATUS") == std::string::npos,
            "poll metadata interleaved successful CSV");
    fakeSpi.registers[REG_INTERRUPT_STATUS_1] = 0x2A;
    fakeSpi.registers[REG_INTERRUPT_STATUS_2] = 1;
    runner.endTransport();
    unsigned reads = 0; for (unsigned n : fakeSpi.reads) reads += n;
    runner.printAnalogStatus(out);
    unsigned after = 0; for (unsigned n : fakeSpi.reads) after += n;
    require(reads == after, "OFF summary accessed SPI");
    const char *expectedStatus = name == "quiet" ? "status1_or=0x00 status2_or=0x00 alarm_mask=0x00\n" :
        "status1_or=0x41 status2_or=0x01 alarm_mask=0x00\n";
    require(out.text.find("AFE_STATUS run=1 final=1 polls=") != std::string::npos &&
            out.text.find(expectedStatus) != std::string::npos &&
            out.text.find("AFE_STATUS run=1 alc_ovf=0 led_comp=0 vdd_oor=0\n") != std::string::npos,
            "quiet cached status invalid");
    return 0;
}
