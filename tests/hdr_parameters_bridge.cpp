#include <iostream>
#include <string>
#include "hdr_parameters.h"

int main() {
    static const uint8_t registers[] = {2,3,9,10,13,16,17,18,19,21,32,33,34,35,36,37,38,39,40,41,42,43};
    std::string hex;
    unsigned seconds;
    while (std::cin >> seconds >> hex) {
        HdrParameters parameters;
        const char *input = hex.c_str();
        if (!HdrParameters::fromHex(input, parameters) || *input || !parameters.valid()) {
            std::cout << "0\n";
            continue;
        }
        char canonical[21];
        parameters.toHex(canonical);
        std::cout << "1 " << canonical << ' ' << parameters.minimumFrames(seconds)
                  << ' ' << parameters.maximumFrames(seconds);
        for (uint8_t address : registers)
            std::cout << ' ' << unsigned(parameters.expectedRegister(address));
        std::cout << '\n';
    }
}
