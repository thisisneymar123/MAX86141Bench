#include "command_parser.h"

#include <string.h>

namespace {

bool isSpace(char ch) {
    return ch == ' ' || ch == '\t' || ch == '\n' || ch == '\r' || ch == '\v' || ch == '\f';
}

void skipSpace(const char*& input) {
    while (isSpace(*input)) ++input;
}

ParsedCommand invalid(ParseError error) {
    ParsedCommand command;
    command.error = error;
    return command;
}

bool readDuration(const char*& input, uint8_t& seconds) {
    unsigned value = 0;
    bool hasDigit = false;
    while (*input && !isSpace(*input)) {
        if (*input < '0' || *input > '9') return false;
        hasDigit = true;
        value = value * 10 + static_cast<unsigned>(*input - '0');
        if (value > 60) return false;
        ++input;
    }
    if (!hasDigit || value == 0) return false;
    seconds = static_cast<uint8_t>(value);
    return true;
}

}  // namespace

ParsedCommand parseCommand(const char* input) {
    if (!input) return invalid(ParseError::EMPTY_INPUT);
    skipSpace(input);
    if (!*input) return invalid(ParseError::EMPTY_INPUT);

    char name[8] = {};
    unsigned length = 0;
    while (*input && !isSpace(*input)) {
        if (length == sizeof(name) - 1) return invalid(ParseError::UNKNOWN_COMMAND);
        const char ch = *input++;
        name[length++] = (ch >= 'A' && ch <= 'Z') ? static_cast<char>(ch + ('a' - 'A')) : ch;
    }
    skipSpace(input);

    ParsedCommand command;
    if (strcmp(name, "probe") == 0) command.type = CommandType::PROBE;
    else if (strcmp(name, "test") == 0) command.type = CommandType::TEST;
    else if (strcmp(name, "next") == 0) command.type = CommandType::NEXT;
    else if (strcmp(name, "stop") == 0) command.type = CommandType::STOP;
    else if (strcmp(name, "status") == 0) command.type = CommandType::STATUS;
    else if (strcmp(name, "help") == 0) command.type = CommandType::HELP;
    else if (strcmp(name, "stream") == 0) command.type = CommandType::STREAM;
    else if (strcmp(name, "cable") == 0) command.type = CommandType::CABLE;
    else if (strcmp(name, "rails") == 0) command.type = CommandType::RAILS;
    else if (strcmp(name, "idcheck") == 0) command.type = CommandType::IDCHECK;
    else if (strcmp(name, "dark") == 0) command.type = CommandType::DARK;
    else if (strcmp(name, "wear") == 0) command.type = CommandType::WEAR;
    else if (strcmp(name, "bench") == 0) command.type = CommandType::BENCH;
    else return invalid(ParseError::UNKNOWN_COMMAND);

    if (command.type == CommandType::STREAM) {
        if (*input < '1' || *input > '3') return invalid(ParseError::INVALID_ARGUMENTS);
        command.led = static_cast<uint8_t>(*input++ - '0');
        if (*input && !isSpace(*input)) return invalid(ParseError::INVALID_ARGUMENTS);
        skipSpace(input);
        command.seconds = 10;
        if (*input && !readDuration(input, command.seconds)) return invalid(ParseError::INVALID_ARGUMENTS);
        skipSpace(input);
    }
    else if (command.type == CommandType::BENCH) {
        char profile[7] = {};
        unsigned profileLength = 0;
        while (*input && !isSpace(*input)) {
            if (profileLength == sizeof(profile) - 1) return invalid(ParseError::INVALID_ARGUMENTS);
            profile[profileLength++] = *input++;
        }
        if (strcmp(profile, "base") == 0) command.benchProfile = 0;
        else if (strcmp(profile, "offset") == 0) command.benchProfile = 1;
        else if (strcmp(profile, "pd2low") == 0) command.benchProfile = 2;
        else return invalid(ParseError::INVALID_ARGUMENTS);
        skipSpace(input);
        command.seconds = 10;
        if (*input && !readDuration(input, command.seconds)) return invalid(ParseError::INVALID_ARGUMENTS);
        skipSpace(input);
    }
    else if (command.type == CommandType::RAILS || command.type == CommandType::DARK ||
             command.type == CommandType::WEAR) {
        command.seconds = command.type == CommandType::RAILS ? 30 : 10;
        if (*input && !readDuration(input, command.seconds)) return invalid(ParseError::INVALID_ARGUMENTS);
        skipSpace(input);
    }

    if (*input) return invalid(ParseError::INVALID_ARGUMENTS);
    command.error = ParseError::NONE;
    return command;
}
