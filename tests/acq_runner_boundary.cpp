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
    bool shortWrite = false;
    int capacity = 63;
    size_t maxWrite = 0;
    size_t write(uint8_t value) override { text += static_cast<char>(value); return 1; }
    size_t write(const uint8_t *data, size_t size) override {
        if (size > maxWrite) maxWrite = size;
        if (reject || shortWrite) return 0;
        text.append(reinterpret_cast<const char *>(data), size);
        return size;
    }
    int availableForWrite() override { return reject ? 0 : capacity; }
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
    fakeSpi.clearInterruptStatus = true;
    fakePins[NIRS_CS] = HIGH;
}
static void stopped(Max86141Runner &runner) {
    require(!runner.streaming(), "capture left streaming");
    require(fakeSpi.registers[REG_SYSTEM_CONTROL] & SYSTEM_SHUTDOWN, "conversions left awake");
}
static void resetFifo() {
    fakeSpi.fifo.clear(); fakeSpi.fifoPosition = 0;
    fakeSpi.registers[REG_FIFO_DATA_COUNTER] = 0;
}
static void addFrame(uint8_t mode) {
    const uint8_t tags[] = {1, 7, 2, 8, 3, 9};
    for (uint8_t i = 0; i < (mode == 4 ? 6 : 2); ++i) {
        const uint32_t word = (static_cast<uint32_t>(tags[i]) << 19) | (100 + i);
        fakeSpi.fifo.push_back(static_cast<uint8_t>(word >> 16));
        fakeSpi.fifo.push_back(static_cast<uint8_t>(word >> 8));
        fakeSpi.fifo.push_back(static_cast<uint8_t>(word));
        ++fakeSpi.registers[REG_FIFO_DATA_COUNTER];
    }
}
static void beginCapture(Max86141Runner &runner, CaptureOutput &out, uint8_t mode) {
    fakeMillis += 250; runner.pollStream(out);
    addFrame(mode); fakeMillis += 10; runner.pollStream(out); resetFifo();
    require(runner.diagnosticAcquisitionStarted_, "capture not synchronized");
}
static void configuration(Max86141Runner &runner, CaptureOutput &out, uint8_t mode,
                          const AcquisitionParameters &parameters) {
    const uint8_t pa[] = {
        static_cast<uint8_t>(mode == 4 || mode == 1 ? parameters.pa[0] : 0),
        static_cast<uint8_t>(mode == 4 || mode == 2 ? parameters.pa[1] : 0),
        static_cast<uint8_t>(mode == 4 || mode == 3 ? parameters.pa[2] : 0)
    };
    const bool offset = mode == 0 || parameters.addOffset;
    const uint8_t expected[] = {0x2A,0,0x10,0,4,0,
        static_cast<uint8_t>((offset ? 0x40 : 0) | parameters.adc2 << 4 |
                             parameters.adc1 << 2 | parameters.tint),
        0,0xC0,0x11,static_cast<uint8_t>(mode == 4 ? 0x21 : mode ? mode : 1),
        static_cast<uint8_t>(mode == 4 ? 3 : 0),0,pa[0],pa[1],pa[2],0,0,0,0,
        static_cast<uint8_t>(parameters.ledRangeMa == 62 ? 0x15 : 0),0};
    const uint8_t regs[] = {2,3,9,10,13,16,17,18,19,21,32,33,34,35,36,37,38,39,40,41,42,43};
    char line[64];
    snprintf(line, sizeof(line), "ACQ_CONFIG protocol=1 mode=%u sps=25 avg=1 slots=%u\n", mode, mode == 4 ? 3 : 1);
    require(out.text.find(line) == 0, "timing/mode metadata wrong");
    snprintf(line, sizeof(line), "ACQ_CONFIG range_mA=%u pa=%u,%u,%u adc=%u,%u tint=%u\n",
             parameters.ledRangeMa, pa[0], pa[1], pa[2], parameters.adc1, parameters.adc2, parameters.tint);
    require(out.text.find(line) != std::string::npos, "applied range/PA/ADC metadata wrong");
    snprintf(line, sizeof(line), "ACQ_CONFIG alc=on offset_counts=%u verified=yes\n", offset ? 8192 : 0);
    require(out.text.find(line) != std::string::npos, "applied offset metadata wrong");
    size_t previous = out.text.find("verified=yes\n");
    for (size_t i = 0; i < sizeof(regs); ++i) {
        require(fakeSpi.registers[regs[i]] == expected[i], "register value wrong");
        require(fakeSpi.reads[regs[i]] >= 2, "critical register not freshly reread");
        snprintf(line, sizeof(line), "ACQ_REG addr=0x%02X value=0x%02X\n", regs[i], expected[i]);
        const size_t position = out.text.find(line);
        require(position != std::string::npos && position > previous, "actual readbacks absent or unordered");
        previous = position;
    }
    require(out.text.find("WEAR_CONFIG") == std::string::npos &&
            out.text.find("DARK_CONFIG") == std::string::npos &&
            out.text.find("BENCH_CONFIG") == std::string::npos, "custom emitted legacy metadata");
    require(out.maxWrite <= 63, "custom write exceeds USB-safe bound");
    size_t start = 0;
    while (start < out.text.size()) {
        const size_t end = out.text.find('\n', start);
        require(end != std::string::npos && end + 1 - start <= 63, "custom line exceeds63 bytes");
        start = end + 1;
    }
    require(mode == 4 ? out.text.find("elapsed_ms,") == std::string::npos :
            out.text.find("elapsed_ms,") > previous, "CSV ordering wrong");
    beginCapture(runner, out, mode);
    require(mode == 4 ? out.text.find("WEAR_SYNC discarded=0\n") != std::string::npos :
            out.text.find("WEAR_SYNC") == std::string::npos, "wear-only sync marker wrong");
}

int main(int argc, char **argv) {
    require(argc >= 2, "case required");
    const std::string name = argv[1];
    const int arg = argc > 2 ? atoi(argv[2]) : 0;
    Max86141Runner runner;
    CaptureOutput out;
    seed(runner);
    AcquisitionParameters parameters;
    parameters.pa[0] = 1; parameters.pa[1] = 4; parameters.pa[2] = 8;
    parameters.adc1 = 1; parameters.adc2 = 3; parameters.tint = 0; parameters.addOffset = 1;
    if (name == "invalid") {
        uint8_t mode = 4; uint16_t seconds = 2;
        if (arg == 0) mode = 5;
        else if (arg == 1) seconds = 0;
        else if (arg == 2) seconds = 61;
        else if (arg == 3) parameters.ledRangeMa = 93;
        else if (arg < 7) parameters.pa[arg - 4] = 9;
        else if (arg == 7) parameters.adc1 = 4;
        else if (arg == 8) parameters.adc2 = 4;
        else if (arg == 9) parameters.tint = 4;
        else parameters.addOffset = 2;
        require(!runner.startAcquisition(mode, seconds, parameters, out), "unsafe acquisition accepted");
        require(fakeSpi.writes.empty(), "unsafe request changed hardware"); return 0;
    }
    if (name == "probe") runner.probePassed_ = false;
    if (name == "safety_start") runner.setSafetyCheck(unhealthy);
    if (name == "busy") runner.streaming_ = true;
    if (name == "probe" || name == "safety_start" || name == "busy") {
        require(!runner.startAcquisition(4, 2, parameters, out), "startup gate missing");
        require(out.text.find("ACQ_") == std::string::npos, "gated request emitted capture metadata"); return 0;
    }
    if (name == "corrupt" || name == "late_corrupt") {
        fakeSpi.corruptRegister = arg;
        if (arg == 2 || arg == 10) fakeSpi.corruptMask = 2;
        if (name == "late_corrupt") fakeSpi.corruptAfterReads = arg == 13 ? 2 : 1;
        require(!runner.startAcquisition(4, 2, parameters, out), "critical mismatch accepted");
        stopped(runner);
        require(!runner.ready() && out.text.find("ACQ_CONFIG") == std::string::npos &&
                out.text.find("elapsed_ms,") == std::string::npos, "mismatch reached capture evidence"); return 0;
    }
    if (name == "metadata_capacity" || name == "metadata_short") {
        out.reject = name == "metadata_capacity"; out.shortWrite = name == "metadata_short";
        require(!runner.startAcquisition(4, 2, parameters, out), "metadata output failure accepted");
        stopped(runner); return 0;
    }
    if (name == "baseline") {
        fakeSpi.registers[0] = arg;
        require(!runner.startAcquisition(4, 2, parameters, out), "baseline AFE fault discarded");
        stopped(runner); require(!runner.ready(), "baseline fault retained readiness"); return 0;
    }
    const uint8_t mode = name == "config" || name == "quiet" ? arg % 5 : 4;
    if (name == "config") {
        parameters.ledRangeMa = arg % 10 < 5 ? 31 : 62;
        parameters.addOffset = arg < 10 ? 0 : 1;
        parameters.adc1 = arg % 4; parameters.adc2 = (arg + 1) % 4; parameters.tint = (arg + 2) % 4;
    }
    require(runner.startAcquisition(mode, 2, parameters, out), "custom start rejected");
    if (name == "config") { configuration(runner, out, mode, parameters); return 0; }
    if (name == "legacy" || name == "bench") {
        require(runner.stop(out), "stop failed"); out.text.clear();
        out.capacity = 4096;
        require(name == "bench" ? runner.startBenchStream(Max86141Runner::BenchProfile::Base, 2, out) :
                arg == 4 ? runner.startWearStream(2, out) : runner.startStream(arg, 2, out), "legacy failed after custom");
        require(fakeSpi.registers[REG_PPG_CONFIG_1] == (name != "bench" && arg == 0 ? 0x6B : 0x2B),
                "custom ADC/offset leaked to legacy");
        require(fakeSpi.registers[REG_LED_RANGE_1] == (name == "bench" ? 0x15 : 0), "custom range leaked");
        require(out.text.find("ACQ_") == std::string::npos, "custom metadata leaked"); return 0;
    }
    if (name == "stop") { require(runner.stop(out), "custom STOP failed"); stopped(runner); return 0; }
    beginCapture(runner, out, mode);
    if (name == "deadline") {
        require(!runner.streamDeadlineReached(runner.acquisitionStart_ + 1999) &&
                runner.streamDeadlineReached(runner.acquisitionStart_ + 2000), "duration guard changed"); return 0;
    }
    if (name == "safety") {
        runner.setSafetyCheck(unhealthy); fakeMillis += 10; runner.pollStream(out);
        require(!runner.streaming(), "custom skipped health guard"); return 0;
    }
    if (name == "output") {
        addFrame(mode); out.reject = true; fakeMillis += 10; runner.pollStream(out);
        stopped(runner); require(!runner.lastSucceeded(), "CSV output failure accepted"); return 0;
    }
    if (name == "poll" || name == "final") {
        fakeSpi.registers[0] = arg;
        if (name == "final") require(!runner.finishAcquisition(runner.streamStats_, out), "final alarm accepted");
        else { fakeMillis += 10; runner.pollStream(out); }
        stopped(runner); require(!runner.ready() && !runner.lastSucceeded(), "fault accepted");
        runner.printAnalogStatus(out);
        char mask[32]; snprintf(mask, sizeof(mask), "alarm_mask=0x%02X", arg);
        require(out.text.find(mask) != std::string::npos, "clear-on-read alarm lost"); return 0;
    }
    require(name == "quiet", "unknown case");
    for (uint8_t i = 0; i < 30; ++i) {
        resetFifo(); addFrame(mode); fakeMillis += 10; runner.pollStream(out);
    }
    resetFifo(); fakeMillis = runner.acquisitionStart_ + 2000; runner.pollStream(out);
    stopped(runner); require(runner.lastSucceeded(), "quiet custom capture failed");
    require(out.text.find("PASS capture count1=") != std::string::npos, "missing original PASS summary");
    runner.endTransport(); const size_t writes = fakeSpi.writes.size();
    unsigned reads = 0; for (unsigned count : fakeSpi.reads) reads += count;
    runner.printAnalogStatus(out);
    unsigned after = 0; for (unsigned count : fakeSpi.reads) after += count;
    require(writes == fakeSpi.writes.size() && reads == after, "OFF status accessed SPI");
    require(out.text.find("AFE_STATUS run=1 final=1 polls=") != std::string::npos &&
            out.text.find("alarm_mask=0x00") != std::string::npos, "missing final AFE evidence");
    return 0;
}
