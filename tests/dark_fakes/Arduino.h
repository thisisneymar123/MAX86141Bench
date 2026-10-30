#ifndef DARK_FAKE_ARDUINO_H
#define DARK_FAKE_ARDUINO_H
#include <stdint.h>
#include <stddef.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#define HIGH 1
#define LOW 0
#define INPUT 0
#define OUTPUT 1
extern uint32_t fakeMillis;
extern int fakePins[64];
inline uint32_t millis() { return fakeMillis; }
inline void delay(uint32_t ms) { fakeMillis += ms; }
inline void delayMicroseconds(uint32_t) {}
inline void pinMode(uint8_t, uint8_t) {}
inline void digitalWrite(uint8_t pin, uint8_t value) { fakePins[pin] = value; }
inline int digitalRead(uint8_t pin) { return fakePins[pin]; }
class Print {
 public:
    virtual ~Print() {}
    virtual size_t write(uint8_t value) = 0;
    virtual size_t write(const uint8_t *data, size_t size) {
        size_t written = 0;
        while (written < size && write(data[written])) ++written;
        return written;
    }
    virtual int availableForWrite() { return 4096; }
    size_t print(const char *value) { return write(reinterpret_cast<const uint8_t *>(value), strlen(value)); }
    size_t println(const char *value) { return print(value) + write(static_cast<uint8_t>('\n')); }
    size_t printf(const char *format, ...) {
        char buffer[1024];
        va_list arguments;
        va_start(arguments, format);
        const int count = vsnprintf(buffer, sizeof(buffer), format, arguments);
        va_end(arguments);
        return count > 0 && count < static_cast<int>(sizeof(buffer)) ?
            write(reinterpret_cast<const uint8_t *>(buffer), static_cast<size_t>(count)) : 0;
    }
};
#endif
