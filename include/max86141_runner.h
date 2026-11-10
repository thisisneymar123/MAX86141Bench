#ifndef MAX86141_RUNNER_H
#define MAX86141_RUNNER_H

#include <Arduino.h>
#include <SPI.h>
#include <MAX86141.h>
#include "test_logic.h"
#include "stream_diagnostics.h"
#include "acquisition_parameters.h"
#include "full_acquisition_parameters.h"
#include "hdr_parameters.h"
#include "full_frame_sync.h"

class Max86141Runner {
 public:
    enum class BenchProfile : uint8_t { Base = 0, Offset = 1, Pd2Low = 2 };
    using SafetyCheck = bool (*)(Print *out);
    using FailureObserver = void (*)(const char *kind, const char *site,
                                    const char *detail, int available,
                                    size_t requested, size_t written);

    static constexpr uint32_t SPI_CLOCK_HZ = 1000000UL;
    static constexpr uint32_t CAPTURE_MS = 2000;
    static constexpr uint32_t POLL_MS = 10;
    static constexpr uint32_t SETTLE_MS = 250;
    static constexpr uint16_t RESET_TIMEOUT_MS = 20;
    static constexpr uint16_t TEMPERATURE_TIMEOUT_MS = 100;
    static constexpr uint8_t LED_PA = 0x08;

    Max86141Runner();
    bool beginTransport(Print &out);
    bool diagnoseMiso(Print &out, const char *phase);
    bool diagnosePassivePins(Print &out, const char *phase, uint16_t holdDownMs,
                             SafetyCheck health);
    bool cableLoopback(Print &out, SafetyCheck health);
    bool diagnoseGpioId(Print &out, SafetyCheck health);
    void endTransport();
    void invalidateProbe();
    void setSafetyCheck(SafetyCheck check) { safetyCheck_ = check; }
    void setFailureObserver(FailureObserver observer) { failureObserver_ = observer; }
    void resetDiagnosticCounters();
    StreamDiagnosticSnapshot diagnosticSnapshot(uint32_t now) const;
    bool probe(Print &out);
    bool captureLed(uint8_t led, CaptureStats &stats, Print &out);
    bool startStream(uint8_t led, uint16_t seconds, Print &out);
    bool startDarkStream(uint16_t seconds, Print &out);
    bool startWearStream(uint16_t seconds, Print &out);
    bool startBenchStream(BenchProfile profile, uint16_t seconds, Print &out);
    bool startAcquisition(uint8_t mode, uint16_t seconds,
                          const AcquisitionParameters &parameters, Print &out);
    bool startFullAcquisition(uint8_t mode, uint16_t seconds,
                              const FullAcquisitionParameters &parameters, Print &out,
                              bool dieTemperature = false);
    bool startHdrAcquisition(uint16_t seconds, const HdrParameters &parameters, Print &out);
    void printAnalogStatus(Print &out) const;
    void pollStream(Print &out);
    bool stop(Print &out);
    void abortOutput();
    bool streaming() const { return streaming_; }
    bool streamDeadlineReached(uint32_t now) const {
        return streaming_ && diagnosticAcquisitionStarted_ &&
               now - acquisitionStart_ >= streamDuration_;
    }
    bool transportStarted() const { return transportStarted_; }
    bool ready() const { return probePassed_; }
    bool digitalPassed() const { return identityPassed_; }
    bool resetConfigurationPassed() const { return resetConfigurationPassed_; }
    bool lastSucceeded() const { return lastSucceeded_; }
    const char *lastStatus() const { return lastStatus_; }
    static uint16_t wavelength(uint8_t led);

 private:
    enum class ShutdownVerification { RequestOnly, VerifyReadback };

    bool safetyOk(Print &out);
    uint8_t diagnosticPartRead(uint32_t clockHz, uint8_t command);
    bool diagnosticBiasedRead(Print &out);
    bool finishShutdown(Print &out,
                        ShutdownVerification verification = ShutdownVerification::VerifyReadback);
    void requestShutdown();
    bool fail(const char *reason, Print &out);
    bool check(MAX86141Status status, Print &out);
    bool configureLed(uint8_t led, Print &out, int8_t benchProfile = -1,
                      const AcquisitionParameters *parameters = nullptr,
                      const FullAcquisitionParameters *full = nullptr,
                      const HdrParameters *hdr = nullptr);
    bool startConfiguredStream(uint8_t mode, uint16_t seconds, Print &out,
                               int8_t benchProfile = -1,
                               const AcquisitionParameters *parameters = nullptr,
                               const FullAcquisitionParameters *full = nullptr,
                               const HdrParameters *hdr = nullptr);
    bool printBenchConfiguration(Print &out);
    bool printAcquisitionConfiguration(uint8_t mode, const AcquisitionParameters &parameters, Print &out);
    bool printFullConfiguration(uint8_t mode, const FullAcquisitionParameters &parameters, Print &out);
    bool printHdrConfiguration(const HdrParameters &parameters, Print &out);
    bool printAcquisitionLine(Print &out, const char *format, ...);
    bool printBenchLine(Print &out, const char *format, ...);
    void resetAnalogStatus();
    bool cacheAnalogStatus();
    bool pollAnalogStatus(Print &out);
    void pollTemperature(Print &out);
    bool readSamples(CaptureStats &stats, Print &out, bool emit);
    bool printHeader(Print &out);
    bool finishAcquisition(CaptureStats &stats, Print &out);
    bool atFrameBoundary() const {
        return nextChannel_ == 1 && ((activeLed_ != 4 && !hdrMode_) || nextWearWord_ == 0);
    }
    void notifyFailure(const char *kind, const char *site, const char *detail,
                       int available = -1, size_t requested = 0, size_t written = 0);
    SPIClass spi_;
    MAX86141 device_;
    MAX86141FifoItem items_[128];
    CaptureStats streamStats_;
    bool transportStarted_ = false;
    bool probePassed_ = false;
    bool identityPassed_ = false;
    bool resetConfigurationPassed_ = false;
    bool streaming_ = false;
    bool lastSucceeded_ = false;
    const char *lastStatus_ = "not probed";
    uint8_t activeLed_ = 0;
    uint8_t nextChannel_ = 1;
    uint8_t nextWearWord_ = 0;
    bool wearSyncPending_ = false;
    uint8_t wearSyncExpected_ = 6;
    uint8_t wearSyncDiscarded_ = 0;
    uint32_t wearSyncStart_ = 0;
    uint32_t acquisitionStart_ = 0;
    uint32_t streamStart_ = 0;
    uint32_t streamDuration_ = 0;
    uint32_t lastPoll_ = 0;
    bool streamSettling_ = false;
    bool temperatureEnabled_ = false;
    bool temperaturePending_ = false;
    uint32_t temperatureStartElapsed_ = 0;
    uint32_t nextTemperatureElapsed_ = 0;
    SafetyCheck safetyCheck_ = nullptr;
    FailureObserver failureObserver_ = nullptr;
    uint32_t txAcceptedRows_ = 0;
    uint8_t diagnosticLed_ = 0;
    bool diagnosticAcquisitionStarted_ = false;
    int8_t activeBenchProfile_ = -1;
    bool fullMode_ = false;
    bool hdrMode_ = false;
    HdrParameters hdrParameters_;
    FullAcquisitionParameters fullParameters_;
    FullFrameSync fullSync_;
    uint32_t fullSyncStart_ = 0;
    uint32_t analogRun_ = 0;
    uint32_t analogPolls_ = 0;
    uint32_t analogAlcOverflow_ = 0;
    uint32_t analogLedCompliance_ = 0;
    uint32_t analogVddOutOfRange_ = 0;
    uint8_t analogStatus1_ = 0;
    uint8_t analogStatus2_ = 0;
    uint8_t analogAlarmMask_ = 0;
    bool analogMonitoring_ = false;
    bool analogFinal_ = false;
    bool analogReadFailed_ = false;
};
#endif
