#ifndef MAX86141_STREAM_USB_GUARD_H
#define MAX86141_STREAM_USB_GUARD_H

#include "measurement_usb_guard.h"
#include "command_parser.h"

class StreamUsbGuard {
 public:
    static constexpr uint32_t CONFIRM_MS = MeasurementUsbGuard::CONFIRM_MS;

    bool observe(bool connected, uint32_t now) {
        previouslyPending_ = pending_;
        connected_ = connected;
        if (!seenConnected_) {
            if (connected) seenConnected_ = true;
            return true;
        }
        healthy_ = loss_.observe(connected, now);
        pending_ = healthy_ && !connected;
        return healthy_;
    }

    void reset(bool connected) {
        loss_.reset();
        seenConnected_ = connected_ = connected;
        healthy_ = true;
        pending_ = false;
        previouslyPending_ = false;
    }

    bool failed() const { return !healthy_; }
    bool pending() const { return pending_; }
    bool ioReady() const { return seenConnected_ && connected_ && healthy_; }
    // A recovered host can query status or explicitly probe, but cannot resume
    // the old stream: the failed guard remains latched until that new probe.
    bool commandsReady() const { return connected_ && !pending_; }
    bool mustStopAtDeadline(bool deadlineReached) const {
        return (!ioReady() || previouslyPending_) && deadlineReached;
    }
    bool commandAllowed(CommandType command) const {
        return !failed() || command == CommandType::PROBE || command == CommandType::STATUS ||
               command == CommandType::STOP || command == CommandType::HELP;
    }
    uint32_t shortLossCount() const { return loss_.shortLossCount(); }
    uint32_t longestLossMs() const { return loss_.longestLossMs(); }

 private:
    MeasurementUsbGuard loss_;
    bool seenConnected_ = false;
    bool connected_ = false;
    bool healthy_ = true;
    bool pending_ = false;
    bool previouslyPending_ = false;
};

#endif
