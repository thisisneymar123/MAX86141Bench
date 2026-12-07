#ifndef MAX86141_DRIVER_FAKE_ARDUINO_H
#define MAX86141_DRIVER_FAKE_ARDUINO_H

#include <stddef.h>
#include <stdint.h>
#include <vector>

#define HIGH 1
#define LOW 0
#define INPUT 0
#define OUTPUT 1

namespace driver_fake {
struct GpioEvent {
  bool modeChange;
  uint8_t pin;
  uint8_t value;
};
extern unsigned long nowMs;
extern uint8_t pinLevels[64];
extern uint8_t pinModes[64];
extern std::vector<GpioEvent> gpioEvents;
}

inline unsigned long millis() { return driver_fake::nowMs; }
inline void delay(unsigned long duration) { driver_fake::nowMs += duration; }
inline void pinMode(uint8_t pin, uint8_t mode) {
  driver_fake::pinModes[pin] = mode;
  driver_fake::gpioEvents.push_back(driver_fake::GpioEvent{true, pin, mode});
}
inline void digitalWrite(uint8_t pin, uint8_t value) {
  driver_fake::pinLevels[pin] = value;
  driver_fake::gpioEvents.push_back(driver_fake::GpioEvent{false, pin, value});
}
inline int digitalRead(uint8_t pin) { return driver_fake::pinLevels[pin]; }

#endif
