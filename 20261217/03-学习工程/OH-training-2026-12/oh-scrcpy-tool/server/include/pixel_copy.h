#ifndef OHSCRCPY_PIXEL_COPY_H
#define OHSCRCPY_PIXEL_COPY_H

#include <cstdint>
#include <cstring>

namespace OHScrcpy {
enum class SourcePixels { RGBA, BGRA, RGB, RGB565 };

inline bool CopyToRgba(const uint8_t* source, int sourceStride, uint8_t* destination,
    int destinationStride, int width, int height, SourcePixels format)
{
    const int sourceBytes = format == SourcePixels::RGB565 ? 2 : format == SourcePixels::RGB ? 3 : 4;
    if (!source || !destination || width <= 0 || height <= 0 ||
        sourceStride < width * sourceBytes || destinationStride < width * 4) {
        return false;
    }
    for (int y = 0; y < height; ++y) {
        const auto* src = source + static_cast<size_t>(y) * sourceStride;
        auto* dst = destination + static_cast<size_t>(y) * destinationStride;
        if (format == SourcePixels::RGBA) {
            std::memcpy(dst, src, static_cast<size_t>(width) * 4);
            continue;
        }
        for (int x = 0; x < width; ++x) {
            if (format == SourcePixels::BGRA) {
                dst[0] = src[2]; dst[1] = src[1]; dst[2] = src[0]; dst[3] = src[3];
            } else if (format == SourcePixels::RGB) {
                dst[0] = src[0]; dst[1] = src[1]; dst[2] = src[2]; dst[3] = 255;
            } else {
                uint16_t pixel;
                std::memcpy(&pixel, src, sizeof(pixel));
                dst[0] = static_cast<uint8_t>(((pixel >> 11) & 31) * 255 / 31);
                dst[1] = static_cast<uint8_t>(((pixel >> 5) & 63) * 255 / 63);
                dst[2] = static_cast<uint8_t>((pixel & 31) * 255 / 31);
                dst[3] = 255;
            }
            src += sourceBytes;
            dst += 4;
        }
    }
    return true;
}
}
#endif
