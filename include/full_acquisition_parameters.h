#ifndef MAX86141_FULL_ACQUISITION_PARAMETERS_H
#define MAX86141_FULL_ACQUISITION_PARAMETERS_H

#include <stdint.h>

// Wire format is fixed at 16 bytes. All interpretation and limits are checked
// before a request can reach the powered acquisition path.
struct FullAcquisitionParameters {
    uint8_t data[16] = {1, 1, 1, 8, 8, 8, 2, 2, 3, 0, 0, 3, 1, 1, 8, 0};
    bool alcDisabled() const { return data[14] & 1; }
    bool addOffset() const { return data[14] & 2; }
    bool filterFdm() const { return data[14] & 4; }
    bool lowPower() const { return data[14] & 8; }
    bool burstEnabled() const { return data[14] & 16; }
    bool dualPulse() const { return data[9] >= 6 && data[9] <= 9; }

    static uint16_t nominalSps(uint8_t code) {
        static const uint16_t rates[] = {25,50,84,100,200,400,25,50,84,100,
                                         8,16,32,64,128,256,512,1024,2048,4096};
        return code < 20 ? rates[code] : 0;
    }
    uint32_t rateNumerator() const {
        static const uint32_t rates[] = {24995,50027,84021,99902,199805,399610,
            24995,50027,84021,99902,8000,16000,32000,64000,128000,256000,
            512000,1024000,2048000,4096000};
        static const uint16_t burst[] = {8,32,84,256};
        return burstEnabled() ? (data[15] < 4 ? burst[data[15]] : 0) :
               data[9] < 20 ? rates[data[9]] : 0;
    }
    uint32_t rateDenominator() const {
        return burstEnabled() ? 1 : data[10] < 8 ? 1000UL << data[10] : 0;
    }
    uint16_t offsetCounts() const { return addOffset() ? (dualPulse() ? 4096 : 8192) : 0; }
    uint32_t syncTimeoutMs() const {
        const uint32_t num = rateNumerator(), den = rateDenominator();
        return num && den ? 100 + (2000UL * den + num - 1) / num : 0;
    }
    uint32_t endpointGraceMs() const {
        const uint16_t sps = nominalSps(data[9]);
        return sps ? (1000UL + sps - 1) / sps + 20 : 0;
    }
    uint32_t minimumFrames(uint16_t seconds) const {
        const uint64_t n = static_cast<uint64_t>(seconds) * rateNumerator() * 98;
        const uint32_t value = static_cast<uint32_t>(n / (100ULL * rateDenominator()));
        return value > 1 ? value - 1 : 1;
    }
    uint32_t maximumFrames(uint16_t seconds) const {
        const uint64_t n = static_cast<uint64_t>(seconds) * rateNumerator() * 102;
        const uint64_t d = 100ULL * rateDenominator();
        return static_cast<uint32_t>((n + d - 1) / d) + 1;
    }
    bool frameCountValid(uint8_t mode, uint16_t seconds, uint32_t count1, uint32_t count2) const {
        const uint8_t slots = mode == 4 ? 3 : 1;
        const uint32_t frames = count1 / slots;
        return count1 == count2 && count1 % slots == 0 &&
               frames >= minimumFrames(seconds) && frames <= maximumFrames(seconds);
    }
    const char *validationError(uint8_t mode) const {
        if (mode > 4) return "invalid full mode";
        for (uint8_t i = 0; i < 3; ++i) if (data[i] > 3) return "invalid full LED range";
        if (data[6] > 3 || data[7] > 3 || data[8] > 3 || data[9] > 19 ||
            data[10] > 7 || data[11] > 3 || data[15] > 3 || (data[14] & 0xE0))
            return "invalid full scalar or reserved flags";
        for (uint8_t i = 12; i <= 13; ++i)
            if (data[i] != 1 && data[i] != 5 && data[i] != 6 && data[i] != 7)
                return "invalid full photodiode bias";
        // Mirror the Rev5 exposure/TINT and burst-average tables used by the
        // low-level driver; never rely on the chip silently changing settings.
        static const uint16_t single[2][4] = {{4096,2048,2048,1024},{1024,1024,512,512}};
        static const uint16_t dual[2][4] = {{100,100,100,100},{50,50,50,50}};
        const uint8_t exposures = mode == 4 ? 1 : 0;
        const uint16_t maximum = dualPulse() ? dual[exposures][data[8]] : single[exposures][data[8]];
        if (nominalSps(data[9]) > maximum) return "unsupported full exposure timing";
        if (lowPower() && nominalSps(data[9]) > 128) return "full low power requires SPS<=128";
        if (burstEnabled()) {
            static const int8_t maxAverage[20][4] = {
                {1,-1,-1,-1},{2,0,-1,-1},{3,1,-1,-1},{3,1,-1,-1},
                {4,2,0,-1},{5,3,1,-1},{1,-1,-1,-1},{2,0,-1,-1},
                {3,1,-1,-1},{3,1,-1,-1},{-1,-1,-1,-1},{0,-1,-1,-1},
                {1,-1,-1,-1},{2,0,-1,-1},{3,1,0,-1},{4,2,1,-1},
                {5,3,2,-1},{6,4,3,0},{7,5,4,1},{7,6,5,2}};
            const int8_t maximumAverage = maxAverage[data[9]][data[15]];
            if (maximumAverage < 0 || data[10] > maximumAverage)
                return "unsupported full burst average";
        }
        const uint8_t rows = mode == 4 ? 6 : 2;
        if (static_cast<uint64_t>(rateNumerator()) * rows > 2048ULL * rateDenominator())
            return "full CSV transport budget exceeded";
        return nullptr;
    }
    bool valid(uint8_t mode) const { return validationError(mode) == nullptr; }
    FullAcquisitionParameters applied(uint8_t mode) const {
        FullAcquisitionParameters result = *this;
        for (uint8_t i = 0; i < 3; ++i) if (mode != 4 && mode != i + 1) result.data[3 + i] = 0;
        if (mode == 0) result.data[14] |= 2;
        return result;
    }
    void toHex(char (&out)[33]) const {
        static const char hex[] = "0123456789ABCDEF";
        for (uint8_t i = 0; i < 16; ++i) {
            out[2*i] = hex[data[i] >> 4]; out[2*i+1] = hex[data[i] & 15];
        }
        out[32] = 0;
    }
    static int8_t hexDigit(char ch) {
        return ch >= '0' && ch <= '9' ? ch - '0' : ch >= 'A' && ch <= 'F' ? ch - 'A' + 10 :
               ch >= 'a' && ch <= 'f' ? ch - 'a' + 10 : -1;
    }
    static bool fromHex(const char *&input, FullAcquisitionParameters &result) {
        FullAcquisitionParameters parsed;
        for (uint8_t i = 0; i < 16; ++i) {
            const int8_t hi = hexDigit(*input); if (hi < 0) return false; ++input;
            const int8_t lo = hexDigit(*input); if (lo < 0) return false; ++input;
            parsed.data[i] = static_cast<uint8_t>((hi << 4) | lo);
        }
        result = parsed;
        return true;
    }
    uint8_t expectedRegister(uint8_t address, uint8_t mode) const {
        const FullAcquisitionParameters p = applied(mode);
        switch (address) {
            case 0x02: return 0x2A; case 0x09: return 0x10;
            case 0x0D: return p.lowPower() ? 4 : 0;
            case 0x11: return (p.alcDisabled()?0x80:0) | (p.addOffset()?0x40:0) |
                                p.data[7]<<4 | p.data[6]<<2 | p.data[8];
            case 0x12: return p.data[9]<<3 | p.data[10];
            case 0x13: return p.data[11]<<6 | (p.filterFdm()?0x20:0) |
                                p.data[15]<<1 | (p.burstEnabled()?1:0);
            case 0x15: return p.data[13]<<4 | p.data[12];
            case 0x20: return mode == 4 ? 0x21 : mode == 0 ? 1 : mode;
            case 0x21: return mode == 4 ? 3 : 0;
            case 0x23: case 0x24: case 0x25: return p.data[3 + address - 0x23];
            case 0x2A: return p.data[0] | p.data[1]<<2 | p.data[2]<<4;
            default: return 0;
        }
    }
};

#endif
