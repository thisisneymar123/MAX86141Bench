#ifndef MAX86141_COMMAND_PARSER_H
#define MAX86141_COMMAND_PARSER_H

#include <stdint.h>
#include "acquisition_parameters.h"
#include "full_acquisition_parameters.h"
#include "hdr_parameters.h"

enum class CommandType : uint8_t {
    INVALID, PROBE, TEST, NEXT, STOP, STATUS, HELP, STREAM, CABLE, RAILS, IDCHECK, DARK, WEAR, BENCH, ACQ, ACQ2, HDR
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
    bool dieTemperature = false;
    AcquisitionParameters acquisition;
    FullAcquisitionParameters fullAcquisition;
    HdrParameters hdr;
};

ParsedCommand parseCommand(const char* input);

#endif
