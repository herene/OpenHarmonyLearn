#ifndef OHSCRCPY_NV12_COPY_H
#define OHSCRCPY_NV12_COPY_H

#include "pixel_copy.h"
#include <algorithm>
#include <cstddef>
#if defined(__ARM_NEON) && !defined(OHSCRCPY_DISABLE_NEON)
#include <arm_neon.h>
#endif

namespace OHScrcpy {
// RoboPi DRM rows align to 64 bytes; its MPP encoder derives strides from width.
// Use matching allocation/coded dimensions and crop the padding after decoding.
inline int SnapshotEncodedWidth(int width) { return (width + 63) / 64 * 64; }
inline int SnapshotEncodedHeight(int height) { return (height + 15) / 16 * 16; }

inline void ReadRgb(const uint8_t* p, SourcePixels format, int& r, int& g, int& b)
{
    if (format == SourcePixels::RGB565) {
        uint16_t value;
        std::memcpy(&value, p, sizeof(value));
        r = ((value >> 11) & 31) * 255 / 31;
        g = ((value >> 5) & 63) * 255 / 63;
        b = (value & 31) * 255 / 31;
    } else {
        r = p[format == SourcePixels::BGRA ? 2 : 0];
        g = p[1];
        b = p[format == SourcePixels::BGRA ? 0 : 2];
    }
}

// BT.601 limited-range NV12: Y followed by interleaved U,V, averaged over 2x2.
// Padding is black. No RGB resizing is needed to satisfy the hardware stride.
inline bool CopyToNv12(const uint8_t* source, int sourceStride, SourcePixels format,
    int width, int height, uint8_t* destination, size_t capacity,
    int destinationStride, int encodedWidth, int encodedHeight, bool useNeon = true)
{
    const int bytes = format == SourcePixels::RGB565 ? 2 : format == SourcePixels::RGB ? 3 : 4;
    if (!source || !destination || width <= 0 || height <= 0 ||
        encodedWidth < width || encodedHeight < height || encodedWidth % 2 || encodedHeight % 2 ||
        sourceStride < int64_t(width) * bytes || destinationStride < encodedWidth) {
        return false;
    }
    const size_t ySize = static_cast<size_t>(destinationStride) * encodedHeight;
    if (capacity < ySize + ySize / 2) {
        return false;
    }
    auto* uv = destination + ySize;
    // Only initialize padding; every visible Y/UV sample is overwritten below.
    for (int y = 0; y < height; ++y)
        std::memset(destination + size_t(y)*destinationStride + width, 16, destinationStride-width);
    std::memset(destination + size_t(height)*destinationStride, 16, size_t(encodedHeight-height)*destinationStride);
    const int uvWidth = (width + 1) / 2 * 2, uvHeight = (height + 1) / 2;
    for (int y = 0; y < uvHeight; ++y)
        std::memset(uv + size_t(y)*destinationStride + uvWidth, 128, destinationStride-uvWidth);
    std::memset(uv + size_t(uvHeight)*destinationStride, 128, size_t(encodedHeight/2-uvHeight)*destinationStride);
    for (int y = 0; y < height; y += 2) {
        int x = 0;
#if defined(__ARM_NEON) && !defined(OHSCRCPY_DISABLE_NEON)
        if (useNeon && y+1 < height && (format == SourcePixels::RGBA || format == SourcePixels::BGRA)) {
            const int ri = format == SourcePixels::BGRA ? 2 : 0, bi = 2-ri;
            auto luma = [](uint8x16_t r, uint8x16_t g, uint8x16_t b) {
                auto half = [](uint8x8_t r, uint8x8_t g, uint8x8_t b) {
                    auto sum = vmull_u8(r, vdup_n_u8(66));
                    sum = vmlal_u8(sum, g, vdup_n_u8(129));
                    sum = vmlal_u8(sum, b, vdup_n_u8(25));
                    return vshrn_n_u16(vaddq_u16(sum, vdupq_n_u16(128)), 8);
                };
                return vaddq_u8(vcombine_u8(half(vget_low_u8(r), vget_low_u8(g), vget_low_u8(b)),
                    half(vget_high_u8(r), vget_high_u8(g), vget_high_u8(b))), vdupq_n_u8(16));
            };
            auto chroma = [](int16x8_t r, int16x8_t g, int16x8_t b, int16_t cr, int16_t cg, int16_t cb) {
                auto half = [&](int16x4_t r, int16x4_t g, int16x4_t b) {
                    auto value = vmlal_n_s16(vdupq_n_s32(131584), r, cr);
                    value = vmlal_n_s16(value, g, cg);
                    value = vmlal_n_s16(value, b, cb);
                    return vshrn_n_s32(value, 10);
                };
                return vmovn_u16(vreinterpretq_u16_s16(vcombine_s16(
                    half(vget_low_s16(r), vget_low_s16(g), vget_low_s16(b)),
                    half(vget_high_s16(r), vget_high_s16(g), vget_high_s16(b)))));
            };
            for (; x+16 <= width; x+=16) {
                const auto a = vld4q_u8(source + size_t(y)*sourceStride + x*4);
                const auto b = vld4q_u8(source + size_t(y+1)*sourceStride + x*4);
                vst1q_u8(destination + size_t(y)*destinationStride+x, luma(a.val[ri], a.val[1], a.val[bi]));
                vst1q_u8(destination + size_t(y+1)*destinationStride+x, luma(b.val[ri], b.val[1], b.val[bi]));
                auto sum = [](uint8x16_t a, uint8x16_t b) {
                    return vreinterpretq_s16_u16(vaddq_u16(vpaddlq_u8(a), vpaddlq_u8(b)));
                };
                const auto r = sum(a.val[ri], b.val[ri]), g = sum(a.val[1], b.val[1]), blue = sum(a.val[bi], b.val[bi]);
                uint8x8x2_t out{{chroma(r, g, blue, -38, -74, 112), chroma(r, g, blue, 112, -94, -18)}};
                vst2_u8(uv + size_t(y/2)*destinationStride+x, out);
            }
        }
#else
        (void)useNeon;
#endif
        for (; x < width; x += 2) {
            int sumR = 0, sumG = 0, sumB = 0;
            for (int dy = 0; dy < 2; ++dy) {
                const int sy = std::min(y + dy, height - 1);
                const auto* row = source + static_cast<size_t>(sy) * sourceStride;
                for (int dx = 0; dx < 2; ++dx) {
                    const int sx = std::min(x + dx, width - 1);
                    int r, g, b;
                    ReadRgb(row + sx * bytes, format, r, g, b);
                    sumR += r; sumG += g; sumB += b;
                    if (y + dy < height && x + dx < width) {
                        destination[static_cast<size_t>(y + dy) * destinationStride + x + dx] =
                            static_cast<uint8_t>(((66 * r + 129 * g + 25 * b + 128) >> 8) + 16);
                    }
                }
            }
            // Bias before division keeps negative coefficients well-defined in C++.
            const int u = (-38 * sumR - 74 * sumG + 112 * sumB + 4 * 128 * 256 + 512) / 1024;
            const int v = (112 * sumR - 94 * sumG - 18 * sumB + 4 * 128 * 256 + 512) / 1024;
            const size_t offset = static_cast<size_t>(y / 2) * destinationStride + x;
            uv[offset] = static_cast<uint8_t>(u);
            uv[offset + 1] = static_cast<uint8_t>(v);
        }
    }
    return true;
}
}
#endif
