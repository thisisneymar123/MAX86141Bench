#ifndef MAX86141_STREAM_DIAGNOSTICS_H
#define MAX86141_STREAM_DIAGNOSTICS_H

#include <stddef.h>
#include <stdint.h>

// Text fields refer to static diagnostic strings; recording performs no I/O.
struct StreamDiagnosticSnapshot {
    const char *kind = "none";
    const char *site = "none";
    const char *detail = "none";
    const char *command = "boot";
    uint32_t atMs = 0;
    uint32_t observedUsbMs = 0;
    uint32_t usbShortLosses = 0;
    uint32_t usbLongestLossMs = 0;
    uint32_t elapsedMs = 0;
    uint32_t durationMs = 0;
    uint32_t count1 = 0;
    uint32_t count2 = 0;
    uint32_t txAcceptedRows = 0;
    uint32_t overflow = 0;
    uint32_t invalidTags = 0;
    size_t requested = 0;
    size_t written = 0;
    int available = -1;
    uint8_t led = 0;
    bool usbObserved = false;
    bool previousUsb = false;
    bool usbPending = false;
    bool outputFailed = false;
    bool ready = false;
    bool transport = false;
    bool streaming = false;
    bool settling = false;
    bool digitalOn = false;
    bool ledOn = false;
    bool faultLatched = false;
    bool acquisitionError = false;
};

class StreamDiagnosticLatch {
 public:
    uint32_t beginRun() {
        ++runId_;
        hasFailure_ = hasTerminal_ = false;
        failure_ = StreamDiagnosticSnapshot{};
        terminal_ = StreamDiagnosticSnapshot{};
        return runId_;
    }
    bool recordFailure(const StreamDiagnosticSnapshot &event) {
        if (hasFailure_) return false;
        failure_ = event;
        hasFailure_ = true;
        return true;
    }
    bool recordTerminal(const StreamDiagnosticSnapshot &event) {
        if (hasTerminal_) return false;
        terminal_ = event;
        hasTerminal_ = true;
        return true;
    }
    void recordFailureAndTerminal(const StreamDiagnosticSnapshot &event) {
        recordFailure(event);
        recordTerminal(event);
    }
    uint32_t runId() const { return runId_; }
    bool hasFailure() const { return hasFailure_; }
    bool hasTerminal() const { return hasTerminal_; }
    const StreamDiagnosticSnapshot &firstFailure() const { return failure_; }
    const StreamDiagnosticSnapshot &terminal() const { return terminal_; }

 private:
    uint32_t runId_ = 0;
    bool hasFailure_ = false;
    bool hasTerminal_ = false;
    StreamDiagnosticSnapshot failure_;
    StreamDiagnosticSnapshot terminal_;
};

#endif
