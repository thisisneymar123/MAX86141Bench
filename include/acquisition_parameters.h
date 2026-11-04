#ifndef MAX86141_ACQUISITION_PARAMETERS_H
#define MAX86141_ACQUISITION_PARAMETERS_H

#include <stdint.h>

struct AcquisitionParameters {
    uint8_t ledRangeMa = 62;
    uint8_t pa[3] = {8, 8, 8};
    uint8_t adc1 = 2;
    uint8_t adc2 = 2;
    uint8_t tint = 3;
    uint8_t addOffset = 0;

    bool valid() const {
        return (ledRangeMa == 31 || ledRangeMa == 62) &&
               pa[0] <= 8 && pa[1] <= 8 && pa[2] <= 8 &&
               adc1 <= 3 && adc2 <= 3 && tint <= 3 && addOffset <= 1;
    }

    AcquisitionParameters applied(uint8_t mode) const {
        AcquisitionParameters result = *this;
        for (uint8_t i = 0; i < 3; ++i)
            if (mode != 4 && mode != i + 1) result.pa[i] = 0;
        if (mode == 0) result.addOffset = 1;
        return result;
    }
};

#endif
