#ifndef MAX86141_HDR_PARAMETERS_H
#define MAX86141_HDR_PARAMETERS_H

#include <stdint.h>

struct HdrParameters {
    // Low/high range, three low PA codes, three high PA codes, ADC1/ADC2.
    uint8_t data[10] = {1,1,4,4,4,8,8,8,3,2};

    bool valid() const {
        if (data[0]>3 || data[1]>3 || data[8]>3 || data[9]>3) return false;
        for (uint8_t i=0;i<3;++i)
            if (uint16_t(data[0]+1)*data[2+i] > uint16_t(data[1]+1)*data[5+i]) return false;
        return true;
    }
    uint32_t rateNumerator() const { return 24995; }
    uint32_t rateDenominator() const { return 1000; }
    uint32_t syncTimeoutMs() const { return 181; }
    uint32_t endpointGraceMs() const { return 60; }
    uint32_t minimumFrames(uint16_t seconds) const {
        const uint32_t frames=uint64_t(seconds)*24995*98/100000;
        return frames>1 ? frames-1 : 1;
    }
    uint32_t maximumFrames(uint16_t seconds) const {
        return (uint64_t(seconds)*24995*102+99999)/100000+1;
    }
    bool frameCountValid(uint16_t seconds, uint32_t count1, uint32_t count2) const {
        return count1==count2 && count1%6==0 && count1/6>=minimumFrames(seconds) &&
               count1/6<=maximumFrames(seconds);
    }
    void toHex(char (&out)[21]) const {
        static const char hex[]="0123456789ABCDEF";
        for (uint8_t i=0;i<10;++i) {out[2*i]=hex[data[i]>>4];out[2*i+1]=hex[data[i]&15];}
        out[20]=0;
    }
    static int8_t hexDigit(char ch) {
        return ch>='0' && ch<='9' ? ch-'0' : ch>='A' && ch<='F' ? ch-'A'+10 :
               ch>='a' && ch<='f' ? ch-'a'+10 : -1;
    }
    static bool fromHex(const char *&input, HdrParameters &result) {
        HdrParameters parsed;
        for (uint8_t i=0;i<10;++i) {
            const int8_t hi=hexDigit(*input);if (hi<0) return false;++input;
            const int8_t lo=hexDigit(*input);if (lo<0) return false;++input;
            parsed.data[i]=uint8_t(hi<<4|lo);
        }
        result=parsed;
        return true;
    }
    uint8_t expectedRegister(uint8_t address) const {
        switch (address) {
            case 0x02: return 0x2A;
            case 0x09: return 0x10;
            case 0x0D: return 0x04;
            case 0x11: return data[9]<<4|data[8]<<2|3;
            case 0x13: return 0xC0;
            case 0x15: return 0x11;
            case 0x20: return 0x21;
            case 0x21: return 0xA3;
            case 0x22: return 0xCB;
            case 0x23: case 0x24: case 0x25: return data[2+address-0x23];
            case 0x26: case 0x27: case 0x28: return data[5+address-0x26];
            case 0x2A: return data[0]*0x15;
            case 0x2B: return data[1]*0x15;
            default: return 0;
        }
    }
};

#endif
