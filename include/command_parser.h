#ifndef MAX86141_COMMAND_PARSER_H
#define MAX86141_COMMAND_PARSER_H

#include <stdint.h>

enum class CommandType : uint8_t {
    INVALID, PROBE, TEST, NEXT, STOP, STATUS, HELP, STREAM, CABLE, RAILS, IDCHECK, DARK, WEAR, BENCH
};

enum class ParseError : uint8_t {
    NONE, EMPTY_INPUT, UNKNOWN_COMMAND, INVALID_ARGUMENTS
};

struct ParsedCommand {
    CommandType type = CommandType::INVALID;
    ParseError error = ParseError::INVALID_ARGUMENTS;
    uint8_t led = 0;
    uint8_t seconds = 0;
    uint8_t benchProfile = 0;
};

ParsedCommand parseCommand(const char* input);

#endif
