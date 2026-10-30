#ifndef MAX86141_NIRS_POWER_H
#define MAX86141_NIRS_POWER_H

#include <Arduino.h>

class NirsPower {
 public:
    using FailureObserver = void (*)(const char *message);
    void setFailureObserver(FailureObserver observer) { failureObserver_ = observer; }
    static constexpr uint32_t I2C_HZ = 100000UL;
    static constexpr uint16_t I2C_TIMEOUT_MS = 50;
    static constexpr uint16_t RAIL_SETTLE_MS = 100;
    static constexpr uint16_t RAIL_OFF_SETTLE_MS = 20;
    static constexpr uint8_t OFF_RETRIES = 3;

    bool begin(Print *out);
    bool enableDigital(Print *out);
    bool enableLed(Print *out);
    bool disableLed(Print *out);
    bool disableDigital(Print *out);
    bool disable(Print *out);
    bool checkFault(Print *out);
    bool snapshot(Print &out, const char *phase);
    void printStatus(Print &out) const;

    bool ready() const { return ready_; }
    bool powered() const { return digitalEnabled_ && ledEnabled_; }
    bool digitalEnabled() const { return digitalEnabled_; }
    bool ledEnabled() const { return ledEnabled_; }
    bool digitalSupplyConfirmedOn() const { return digitalPinKnown_ && digitalPinHigh_; }
    bool faultLatched() const { return faultLatched_; }
    uint8_t address() const { return address_; }

 private:
    bool scan(Print *out);
    bool configureSafeOff(Print *out);
    bool readPair(uint8_t reg, uint16_t &value);
    bool writePair(uint8_t reg, uint16_t value);
    bool setRail(uint16_t mask, bool enabled, const char *name, Print *out);
    bool verifyRailPin(uint16_t mask, bool enabled, const char *name, Print *out);
    void printFailure(Print *out, const char *message) const;
    void notifyFailure(const char *message) const;

    bool wireStarted_ = false;
    bool ready_ = false;
    bool digitalEnabled_ = false;
    bool ledEnabled_ = false;
    bool faultLatched_ = false;
    bool offVerified_ = false;
    bool digitalPinKnown_ = false;
    bool digitalPinHigh_ = false;
    uint8_t address_ = 0;
    uint16_t latch_ = 0;
    FailureObserver failureObserver_ = nullptr;
};

#endif
