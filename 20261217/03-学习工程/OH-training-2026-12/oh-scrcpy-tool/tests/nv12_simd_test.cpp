#include "nv12_copy.h"
#include <cassert>
#include <chrono>
#include <iostream>
#include <random>
#include <vector>
using namespace OHScrcpy;
int main() {
    std::mt19937 random(12345);
    for (auto format : {SourcePixels::RGBA, SourcePixels::BGRA, SourcePixels::RGB, SourcePixels::RGB565}) {
        const int bytes = format == SourcePixels::RGB ? 3 : format == SourcePixels::RGB565 ? 2 : 4;
        for (int w : {1,2,15,16,17,31,63,64,65,720,800}) for (int h : {1,2,3,16,17,40}) {
            const int ew=SnapshotEncodedWidth(w), eh=SnapshotEncodedHeight(h), stride=w*bytes+12;
            std::vector<uint8_t> src(stride*h+32), scalar(ew*eh*3/2+32,0xaa), simd=scalar;
            for (auto& p : src) p=random()%256;
            assert(CopyToNv12(src.data()+3,stride,format,w,h,scalar.data(),scalar.size()-32,ew,ew,eh,false));
            assert(CopyToNv12(src.data()+3,stride,format,w,h,simd.data(),simd.size()-32,ew,ew,eh,true));
            assert(scalar==simd);
            for (size_t i=simd.size()-32;i<simd.size();++i) assert(simd[i]==0xaa);
        }
    }
    std::cout << "SIMD equals scalar for 264 random format/size/stride cases including unaligned input and odd edges\n";
    const int w=800,h=1280,ew=SnapshotEncodedWidth(w);
    std::vector<uint8_t> src(w*h*4),dst(ew*h*3/2);
    for (auto& p:src) p=random()%256;
    for (bool simd : {false,true}) {
        std::vector<double> samples;
        for(int i=0;i<45;++i) {
            const auto start=std::chrono::steady_clock::now();
            assert(CopyToNv12(src.data(),w*4,SourcePixels::RGBA,w,h,dst.data(),dst.size(),ew,ew,h,simd));
            auto ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
            if(i>=5) samples.push_back(ms);
        }
        std::sort(samples.begin(),samples.end());
        std::cout << (simd?"neon":"scalar") << " median_ms=" << samples[samples.size()/2]
                  << " p95_ms=" << samples[samples.size()*95/100] << " checksum=" << int(dst[0]) << '\n';
    }
}
