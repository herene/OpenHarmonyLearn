#include "pixel_copy.h"
#include <algorithm>
#include <array>
#include <cassert>
#include <iostream>

using namespace OHScrcpy;
int main()
{
    // Two rows with source/destination padding must retain colors and alpha.
    const std::array<uint8_t, 12> bgra = {0, 0, 255, 127, 9, 9, 255, 0, 0, 255, 9, 9};
    std::array<uint8_t, 16> output;
    output.fill(99);
    assert(CopyToRgba(bgra.data(), 6, output.data(), 8, 1, 2, SourcePixels::BGRA));
    assert((output == std::array<uint8_t, 16>{255, 0, 0, 127, 99, 99, 99, 99,
        0, 0, 255, 255, 99, 99, 99, 99}));
    const uint8_t rgb[] = {255, 0, 0, 0, 255, 0};
    assert(CopyToRgba(rgb, 6, output.data(), 8, 2, 1, SourcePixels::RGB));
    assert((std::array<uint8_t, 8>{output[0], output[1], output[2], output[3],
        output[4], output[5], output[6], output[7]} ==
        std::array<uint8_t, 8>{255, 0, 0, 255, 0, 255, 0, 255}));
    const uint8_t rgb565[] = {0x00, 0xf8, 0x1f, 0x00};
    assert(CopyToRgba(rgb565, 4, output.data(), 8, 2, 1, SourcePixels::RGB565));
    assert(output[0] == 255 && output[1] == 0 && output[2] == 0);
    assert(output[4] == 0 && output[5] == 0 && output[6] == 255);
    const uint8_t rgba[] = {1, 2, 3, 4, 5, 6, 7, 8};
    assert(CopyToRgba(rgba, 8, output.data(), 8, 2, 1, SourcePixels::RGBA));
    assert(std::equal(std::begin(rgba), std::end(rgba), output.begin()));
    output.fill(99);
    assert(!CopyToRgba(rgba, 7, output.data(), 8, 2, 1, SourcePixels::RGBA));
    assert(!CopyToRgba(rgba, 8, output.data(), 7, 2, 1, SourcePixels::RGBA));
    assert(std::all_of(output.begin(), output.end(), [](uint8_t x) { return x == 99; }));
    std::cout << "RGBA, BGRA, RGB888, RGB565 colors, alpha and row padding passed\n";
}
