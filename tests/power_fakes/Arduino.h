#ifndef DIAGNOSTIC_TEST_ARDUINO_H
#define DIAGNOSTIC_TEST_ARDUINO_H
#include <stddef.h>
#include <stdint.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
class Print {
 public:
    virtual ~Print() {}
    virtual size_t write(const uint8_t *data, size_t size) = 0;
    size_t print(const char *text) { return write(reinterpret_cast<const uint8_t *>(text), strlen(text)); }
    size_t println(const char *text) { return print(text) + print("\n"); }
    size_t printf(const char *format, ...) {
        char data[256];
        va_list args;
        va_start(args, format);
        int size = vsnprintf(data, sizeof(data), format, args);
        va_end(args);
        return size > 0 && size < 256 ? write(reinterpret_cast<const uint8_t *>(data), size) : 0;
    }
};
inline void delay(uint32_t) {}
#endif
