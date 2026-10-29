#ifndef MAX86141_RAIL_MEASUREMENT_H
#define MAX86141_RAIL_MEASUREMENT_H

#include <stdint.h>

enum class RailMeasurementEnd {
    NONE,
    STOP_REQUESTED,
    TIMEOUT,
    OUTPUT_BACKPRESSURE,
    USB_DISCONNECT,
    POWER_FAULT,
    COMMAND_ABORT,
    START_FAILED,
    DIAGNOSTIC_COMPLETE
};

inline const char* railMeasurementEndName(RailMeasurementEnd reason) {
    switch (reason) {
        case RailMeasurementEnd::NONE: return "none";
        case RailMeasurementEnd::STOP_REQUESTED: return "stop_requested";
        case RailMeasurementEnd::TIMEOUT: return "timeout";
        case RailMeasurementEnd::OUTPUT_BACKPRESSURE: return "output_backpressure";
        case RailMeasurementEnd::USB_DISCONNECT: return "usb_disconnect";
        case RailMeasurementEnd::POWER_FAULT: return "power_fault";
        case RailMeasurementEnd::COMMAND_ABORT: return "command_abort";
        case RailMeasurementEnd::START_FAILED: return "start_failed";
        case RailMeasurementEnd::DIAGNOSTIC_COMPLETE: return "diagnostic_complete";
    }
    return "unknown";
}

class RailMeasurementWindow {
public:
    bool start(uint32_t now, uint8_t seconds) {
        if (active_ || seconds == 0 || seconds > 60) return false;
        startedAt_ = now;
        durationMs_ = static_cast<uint32_t>(seconds) * 1000U;
        endReason_ = RailMeasurementEnd::NONE;
        elapsedMs_ = 0;
        active_ = true;
        return true;
    }

    bool active() const { return active_; }
    RailMeasurementEnd endReason() const { return endReason_; }
    uint32_t requestedMs() const { return durationMs_; }

    uint32_t elapsedMs(uint32_t now) const {
        return active_ ? static_cast<uint32_t>(now - startedAt_) : elapsedMs_;
    }

    bool expired(uint32_t now) const {
        return active_ && static_cast<uint32_t>(now - startedAt_) >= durationMs_;
    }

    uint32_t remainingMs(uint32_t now) const {
        if (!active_) return 0;
        const uint32_t elapsed = now - startedAt_;
        return elapsed >= durationMs_ ? 0 : durationMs_ - elapsed;
    }

    void stop(uint32_t now, RailMeasurementEnd reason) {
        if (!active_) return;
        elapsedMs_ = now - startedAt_;
        endReason_ = reason;
        active_ = false;
    }

private:
    bool active_ = false;
    uint32_t startedAt_ = 0;
    uint32_t durationMs_ = 0;
    uint32_t elapsedMs_ = 0;
    RailMeasurementEnd endReason_ = RailMeasurementEnd::NONE;
};

#endif
