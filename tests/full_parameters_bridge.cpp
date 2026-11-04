#include <iostream>
#include <string>
#include "full_acquisition_parameters.h"

int main() {
    unsigned mode, seconds;
    std::string hex;
    const uint8_t addresses[]={2,3,9,10,13,16,17,18,19,21,32,33,34,35,36,37,38,39,40,41,42,43};
    const char digits[]="0123456789ABCDEF";
    while (std::cin >> mode >> seconds >> hex) {
        const char *input=hex.c_str();
        FullAcquisitionParameters p;
        const bool valid=FullAcquisitionParameters::fromHex(input,p) && !*input &&
                         mode<=4 && seconds>=1 && seconds<=60 && p.valid(mode);
        std::cout << valid;
        if (valid) {
            char applied[33]; p.applied(mode).toHex(applied);
            std::cout << ' ' << applied << ' ' << p.rateNumerator() << ' ' << p.rateDenominator()
                      << ' ' << p.applied(mode).offsetCounts() << ' ' << p.syncTimeoutMs() << ' ' << p.endpointGraceMs()
                      << ' ' << p.minimumFrames(seconds) << ' ' << p.maximumFrames(seconds) << ' ';
            for (uint8_t address:addresses) {
                const uint8_t value=p.expectedRegister(address,mode);
                std::cout << digits[value>>4] << digits[value&15];
            }
        }
        std::cout << '\n';
    }
}
