#ifndef MAX86141_FULL_FRAME_SYNC_H
#define MAX86141_FULL_FRAME_SYNC_H
#include <stdint.h>

class FullFrameSync {
 public:
    enum Result { Discard, Started, Error };
    void reset(uint8_t words) { words_=words; expected_=words; discarded_=0; pending_=true; }
    Result consume(uint8_t index) {
        if (!pending_ || index >= words_ || (expected_ < words_ && index != expected_)) return Error;
        if (index == 0) { pending_=false; return Started; }
        if (++discarded_ >= words_) return Error;
        expected_ = (index + 1) % words_;
        return Discard;
    }
    bool pending() const { return pending_; }
    uint8_t discarded() const { return discarded_; }
 private:
    uint8_t words_=2, expected_=2, discarded_=0;
    bool pending_=false;
};
#endif
