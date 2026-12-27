#ifndef OHSCRCPY_CONTROL_PROTOCOL_H
#define OHSCRCPY_CONTROL_PROTOCOL_H
#include <cstdint>
#include <algorithm>
#include <cstddef>
#include <functional>
#include <vector>

namespace OHScrcpy::Control {
constexpr uint32_t VERSION = 1, CAPS = 10, ACK = 11, COMMAND = 12;
constexpr uint32_t TOUCH = 1, KEY = 2, TEXT = 3, RELEASE = 4, PING = 5;
constexpr size_t MAX_TEXT = 4096, MAX_PAYLOAD = MAX_TEXT + 8;
inline uint32_t Read32(const uint8_t* p) {
    return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | p[3];
}
inline void Put32(std::vector<uint8_t>& bytes, uint32_t value) {
    for (int shift = 24; shift >= 0; shift -= 8) bytes.push_back(uint8_t(value >> shift));
}
inline bool ValidUtf8(const uint8_t* p, size_t size) {
    if (size == 0 || size > MAX_TEXT) return false;
    for (size_t i = 0; i < size;) {
        uint32_t c = p[i++], minimum = 0; int extra = 0;
        if (!c) return false;
        if (c < 128) continue;
        if (c >= 0xc2 && c <= 0xdf) { c &= 31; extra = 1; minimum = 128; }
        else if (c >= 0xe0 && c <= 0xef) { c &= 15; extra = 2; minimum = 2048; }
        else if (c >= 0xf0 && c <= 0xf4) { c &= 7; extra = 3; minimum = 65536; }
        else return false;
        if (i + extra > size) return false;
        while (extra--) { if ((p[i] & 0xc0) != 0x80) return false; c = (c << 6) | (p[i++] & 63); }
        if (c < minimum || c > 0x10ffff || (c >= 0xd800 && c <= 0xdfff)) return false;
    }
    return true;
}

// Incremental framing: handles fragmented/coalesced packets without scanning
// for magic bytes inside an invalid control message.
class Parser {
public:
    using Handler = std::function<bool(uint32_t, const uint8_t*, size_t)>;
    bool Feed(const uint8_t* data, size_t size, const Handler& handler) {
        while (size) {
            const size_t need = bytes_.size() < 8 ? 8 : 8 + Read32(bytes_.data() + 4);
            const size_t count = std::min(size, need - bytes_.size());
            bytes_.insert(bytes_.end(), data, data + count);
            size -= count; data += count;
            if (bytes_.size() < 8) continue;
            const auto type = Read32(bytes_.data()), length = Read32(bytes_.data() + 4);
            if ((type != 0 && type != COMMAND) || length > MAX_PAYLOAD ||
                (type == 0 && length != 0) || (type == COMMAND && length < 8)) return false;
            if (bytes_.size() == 8 + length) {
                if (!handler(type, bytes_.data() + 8, length)) return false;
                bytes_.clear();
            }
        }
        return true;
    }
    bool Partial() const { return !bytes_.empty(); }
private:
    std::vector<uint8_t> bytes_;
};
}
#endif
