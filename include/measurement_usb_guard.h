#ifndef MAX86141_MEASUREMENT_USB_GUARD_H
#define MAX86141_MEASUREMENT_USB_GUARD_H

#include <stdint.h>

class MeasurementUsbGuard {
public:
    static constexpr uint32_t CONFIRM_MS = 100;

    bool observe(bool connected, uint32_t now) {
        if (failed_) return false;
        if (!pending_) {
            if (!connected) {
                pending_ = true;
                lostAt_ = now;
            }
            return true;
        }

        const uint32_t elapsed = now - lostAt_;
        if (elapsed > longestLossMs_) longestLossMs_ = elapsed;
        // A late recovery cannot prove the connection returned before the deadline.
        if (elapsed >= CONFIRM_MS) {
            failed_ = true;
            return false;
        }
        if (connected) {
            ++shortLossCount_;
            pending_ = false;
        }
        return true;
    }

    void reset() {
        pending_ = false;
        failed_ = false;
        lostAt_ = 0;
        shortLossCount_ = 0;
        longestLossMs_ = 0;
    }

    uint32_t shortLossCount() const { return shortLossCount_; }
    uint32_t longestLossMs() const { return longestLossMs_; }

private:
    bool pending_ = false;
    bool failed_ = false;
    uint32_t lostAt_ = 0;
    uint32_t shortLossCount_ = 0;
    uint32_t longestLossMs_ = 0;
};

#endif
