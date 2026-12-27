#include "nv12_copy.h"
#include <array>
#include <cassert>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

using namespace OHScrcpy;

int main(int argc, char** argv)
{
    assert(SnapshotEncodedWidth(720) == 768);
    assert(SnapshotEncodedWidth(800) == 832);
    assert(SnapshotEncodedWidth(1280) == 1280);
    assert(SnapshotEncodedHeight(721) == 736);
    const std::array<std::array<uint8_t, 3>, 6> colors = {{{0,0,0}, {255,255,255},
        {255,0,0}, {0,255,0}, {0,0,255}, {128,128,128}}};
    // Independent BT.601 golden values for black, white, red, green, blue, gray.
    const int golden[6][3] = {{16,128,128}, {235,128,128}, {82,90,240},
        {144,54,34}, {41,240,110}, {126,128,128}};
    for (int color = 0; color < 6; ++color) {
        for (auto format : {SourcePixels::RGBA, SourcePixels::BGRA, SourcePixels::RGB}) {
            const int bytes = format == SourcePixels::RGB ? 3 : 4;
            std::array<uint8_t, 24> source{};
            for (int y = 0; y < 2; ++y) {
                for (int x = 0; x < 2; ++x) {
                    auto* p = source.data() + y * 12 + x * bytes;
                    p[format == SourcePixels::BGRA ? 2 : 0] = colors[color][0];
                    p[1] = colors[color][1];
                    p[format == SourcePixels::BGRA ? 0 : 2] = colors[color][2];
                }
            }
            std::array<uint8_t, 26> output;
            output.fill(99);
            assert(CopyToNv12(source.data(), 12, format, 2, 2, output.data(), 24, 4, 4, 4));
            assert(output[0] == golden[color][0] && output[1] == golden[color][0]);
            assert(output[4] == golden[color][0] && output[5] == golden[color][0]);
            assert(output[16] == golden[color][1] && output[17] == golden[color][2]);
            for (int i : {2,3,6,7,8,9,10,11,12,13,14,15}) assert(output[i] == 16);
            for (int i : {18,19,20,21,22,23}) assert(output[i] == 128);
            assert(output[24] == 99 && output[25] == 99);
        }
    }
    // Chroma is averaged over a 2x2 square, not taken from the first pixel.
    const uint8_t mixed[] = {255,0,0, 0,255,0, 0,0,255, 255,255,255};
    std::array<uint8_t, 6> mixedOut;
    assert(CopyToNv12(mixed, 6, SourcePixels::RGB, 2, 2, mixedOut.data(), 6, 2, 2, 2));
    assert(mixedOut[4] == 128 && mixedOut[5] == 128);
    const uint8_t red565[] = {0, 0xf8};
    std::array<uint8_t, 6> oddOut;
    assert(CopyToNv12(red565, 2, SourcePixels::RGB565, 1, 1, oddOut.data(), 6, 2, 2, 2));
    assert(oddOut[0] == 82 && oddOut[1] == 16 && oddOut[2] == 16);
    assert(oddOut[4] == 90 && oddOut[5] == 240);
    mixedOut.fill(99);
    assert(!CopyToNv12(mixed, 5, SourcePixels::RGB, 2, 2, mixedOut.data(), 6, 2, 2, 2));
    assert(!CopyToNv12(mixed, 6, SourcePixels::RGB, 2, 2, mixedOut.data(), 5, 2, 2, 2));
    for (auto value : mixedOut) assert(value == 99);

    if (argc == 3 || argc == 4) {
        const int width = argc == 4 ? std::stoi(argv[3]) : 720;
        assert(width > 0);
        const int height = 1280, encodedWidth = SnapshotEncodedWidth(width);
        std::vector<uint8_t> rgba(width * height * 4);
        for (int y = 0; y < height; ++y) {
            for (int x = 0; x < width; ++x) {
                const auto& color = colors[x * 6 / width];
                const int offset = (y * width + x) * 4;
                for (int c = 0; c < 3; ++c) rgba[offset + c] = (y / 160) % 2 ? color[c] / 2 : color[c];
                rgba[offset + 3] = 255;
            }
        }
        std::vector<uint8_t> nv12(encodedWidth * height * 3 / 2);
        assert(CopyToNv12(rgba.data(), width * 4, SourcePixels::RGBA, width, height,
            nv12.data(), nv12.size(), encodedWidth, encodedWidth, height));
        std::ofstream(argv[1], std::ios::binary).write(reinterpret_cast<char*>(nv12.data()), nv12.size());
        std::ofstream(argv[2], std::ios::binary).write(reinterpret_cast<char*>(rgba.data()), rgba.size());
    }
    std::cout << "NV12 golden colors, chroma averaging, RGB565, odd edges, padding and capacity passed\n";
}
