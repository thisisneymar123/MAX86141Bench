#include <iostream>
#include <Wire.h>
#include "nirs_power.h"
#include "stream_diagnostics.h"

FakeWire Wire;
StreamDiagnosticLatch events;

template <typename Latch>
auto powerEvent(Latch &latch, const StreamDiagnosticSnapshot &event, int)
    -> decltype(latch.recordFailureAndTerminal(event), void()) {
    latch.recordFailureAndTerminal(event);
}
template <typename Latch>
void powerEvent(Latch &latch, const StreamDiagnosticSnapshot &event, long) {
    latch.recordFailure(event);
}
void onPowerFailure(const char *reason) {
    StreamDiagnosticSnapshot event;
    event.kind = "power_failure";
    event.detail = reason;
    powerEvent(events, event, 0);
}
template <typename Power>
auto observe(Power &power, int) -> decltype(power.setFailureObserver(onPowerFailure), void()) {
    power.setFailureObserver(onPowerFailure);
}
template <typename Power>
void observe(Power &, long) {}

class RejectingOutput : public Print {
 public:
    size_t write(const uint8_t *, size_t) override {
        StreamDiagnosticSnapshot output;
        output.kind = "checked_output";
        events.recordFailure(output);
        return 0;
    }
};

int main() {
    for (int route = 0; route < 3; ++route) {
        events.beginRun();
        NirsPower power;
        observe(power, 0);
        RejectingOutput sink;
        bool result = route == 0 ? power.checkFault(&sink) :
                      route == 1 ? power.enableDigital(&sink) : power.begin(&sink);
        if (result || !events.hasFailure() ||
            std::string(events.firstFailure().kind) != "power_failure") {
            std::cerr << "Power observation was overwritten by output rejection, route=" << route << "\n";
            return 1;
        }
        if (!events.hasTerminal() || std::string(events.terminal().kind) != "power_failure") {
            std::cerr << "Power fault did not retain its terminal before cleanup\n";
            return 2;
        }
        StreamDiagnosticSnapshot stop;
        stop.kind = "user_stop";
        events.recordTerminal(stop);
        if (std::string(events.terminal().kind) != "power_failure") return 3;
    }
    std::cout << "Power observation precedes rejecting output and survives STOP\n";
    return 0;
}
