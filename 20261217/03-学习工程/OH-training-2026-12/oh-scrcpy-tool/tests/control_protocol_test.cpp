#include "control_protocol.h"
#include <cassert>
#include <iostream>
using namespace OHScrcpy::Control;
int main() {
    std::vector<uint8_t> wire;
    Put32(wire, 0); Put32(wire, 0);
    Put32(wire, COMMAND); Put32(wire, 8); Put32(wire, 1); Put32(wire, RELEASE);
    Put32(wire, COMMAND); Put32(wire, 8); Put32(wire, 2); Put32(wire, PING);
    for (size_t split = 0; split <= wire.size(); ++split) {
        Parser parser;
        int calls = 0;
        auto handler = [&](uint32_t kind, const uint8_t* p, size_t size) {
            if (calls == 0) assert(kind == 0 && size == 0);
            else { assert(kind == COMMAND && size == 8); assert(Read32(p) == uint32_t(calls)); }
            ++calls;
            return true;
        };
        assert(parser.Feed(wire.data(), split, handler));
        assert(parser.Feed(wire.data()+split, wire.size()-split, handler));
        assert(calls == 3 && !parser.Partial());
    }
    for (auto [kind, length] : {std::pair<uint32_t,uint32_t>{COMMAND, MAX_PAYLOAD+1},
                              {COMMAND, 7}, {0, 1}, {999, 0}}) {
        Parser parser; std::vector<uint8_t> invalid;
        Put32(invalid, kind); Put32(invalid, length);
        assert(!parser.Feed(invalid.data(), invalid.size(), [](auto, auto, auto) { assert(false); return true; }));
    }
    const std::string valid = "Hello \xe4\xb8\xad\xe6\x96\x87 \xf0\x9f\x98\x80\n";
    assert(ValidUtf8(reinterpret_cast<const uint8_t*>(valid.data()), valid.size()));
    for (const std::string invalid : std::vector<std::string>{std::string("\0", 1), "\xc0\x80", "\xed\xa0\x80", "\xf4\x90\x80\x80", "\xe4\xb8"})
        assert(!ValidUtf8(reinterpret_cast<const uint8_t*>(invalid.data()), invalid.size()));
    std::cout << "Control framing, fragmentation, length limits and UTF-8 validation passed\n";
}
