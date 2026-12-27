/*
 * Copyright (c) 2026 luodh0157.
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

#include "capture_wrapper.h"
#include "error_codes.h"
#include "logger.h"
#include "nv12_copy.h"

#include <chrono>
#include <poll.h>
#include <unistd.h>
#include <display_manager.h>
#include <external_window.h>
#include <native_buffer.h>
#include <parameters.h>
#include <pixel_map.h>

const std::string LOG_TAG = "Capture";

namespace OHScrcpy {

CaptureWrapper::CaptureWrapper()
    : capture_(nullptr)
    , is_created_(false)
    , is_capturing_(false) {
}

CaptureWrapper::~CaptureWrapper() {
    Destroy();
}

ErrorCode CaptureWrapper::Create(bool useSnapshot) {
    if (is_created_) {
        LOG_INFO(LOG_TAG, "ScreenCapturer has been initialized");
        return ErrorCode::SUCCESS;
    }
    
    use_snapshot_ = useSnapshot;
    last_error_.clear();
    snapshot_layout_logged_ = false;
    sample_frames_ = 0;
    dropped_snapshots_ = 0;
    screenshot_ms_ = convert_ms_ = surface_ms_ = 0;
    sample_start_ = std::chrono::steady_clock::now();
    if (use_snapshot_) {
        is_created_ = true;
        LOG_INFO(LOG_TAG, "Using OH6.1 screenshots as NV12 encoder Surface input (snapshot-v3-mipi-v1)");
        return ErrorCode::SUCCESS;
    }
    LOG_INFO(LOG_TAG, "Initializing ScreenCapturer...");
    
    capture_ = OH_AVScreenCapture_Create();
    if (capture_ == nullptr) {
        LOG_ERROR(LOG_TAG, "OH_AVScreenCapture_Create fail");
        return ErrorCode::CAPTURE_CREATE_FAILED;
    }
    
    is_created_ = true;
    return ErrorCode::SUCCESS;
}

ErrorCode CaptureWrapper::Init(const CaptureConfig& config) {
    if (!is_created_) {
        LOG_ERROR(LOG_TAG, "ScreenCapturer has not been created");
        return ErrorCode::CAPTURE_CREATE_FAILED;
    }
    
    config_ = config;
    if (use_snapshot_) {
        if (OHOS::system::GetParameter("const.security.developermode.state", "false") != "true") {
            last_error_ = "Developer mode is required for screenshot capture";
            LOG_ERROR(LOG_TAG, last_error_);
            return ErrorCode::CAPTURE_INIT_FAILED;
        }
        return ErrorCode::SUCCESS;
    }
    
    OH_VideoCaptureInfo videoCapInfo = {
        .videoFrameWidth = config.width,
        .videoFrameHeight = config.height,
        .videoSource = OH_VIDEO_SOURCE_SURFACE_RGBA
    };
    
    OH_VideoEncInfo videoEncInfo = {
        .videoCodec = config.codec == "h265" ? OH_H265 : OH_H264,
        .videoBitrate = config.bitrate,
        .videoFrameRate = config.fps
    };
    
    OH_VideoInfo videoInfo = {
        .videoCapInfo = videoCapInfo,
        .videoEncInfo = videoEncInfo
    };
    
    OH_AVScreenCaptureConfig screenConfig = {
        .captureMode = OH_CAPTURE_HOME_SCREEN,
        .dataType = OH_ORIGINAL_STREAM,
        .videoInfo = videoInfo
    };
    
    int32_t ret = OH_AVScreenCapture_Init(capture_, screenConfig);
    if (ret != AV_SCREEN_CAPTURE_ERR_OK) {
        LOG_ERROR(LOG_TAG, "OH_AVScreenCapture_Init fail, err: " + std::to_string(ret));
        return ErrorCode::CAPTURE_INIT_FAILED;
    }
    
    OH_AVScreenCapture_SetMicrophoneEnabled(capture_, false);
    
    ret = OH_AVScreenCapture_SetErrorCallback(capture_, &CaptureWrapper::OnError, this);
    if (ret != AV_SCREEN_CAPTURE_ERR_OK) {
        LOG_ERROR(LOG_TAG, "OH_AVScreenCapture_SetErrorCallback fail, err: " + std::to_string(ret));
        return ErrorCode::CAPTURE_SET_CALLBACK_FAILED;
    }
    
    ret = OH_AVScreenCapture_SetStateCallback(capture_, &CaptureWrapper::OnStateChange, this);
    if (ret != AV_SCREEN_CAPTURE_ERR_OK) {
        LOG_ERROR(LOG_TAG, "OH_AVScreenCapture_SetStateCallback fail, err: " + std::to_string(ret));
        return ErrorCode::CAPTURE_SET_CALLBACK_FAILED;
    }
    
    LOG_INFO(LOG_TAG, "Screen capturer initialized: " + std::to_string(config.width) + "x" + std::to_string(config.height));
    return ErrorCode::SUCCESS;
}

ErrorCode CaptureWrapper::StartWithSurface(OHNativeWindow* surface) {
    if (use_snapshot_ && is_created_ && surface) {
        snapshot_surface_ = surface;
        const uint64_t usage = NATIVEBUFFER_USAGE_CPU_WRITE | NATIVEBUFFER_USAGE_CPU_READ |
            NATIVEBUFFER_USAGE_MEM_DMA;
        if (OH_NativeWindow_NativeWindowHandleOpt(surface, SET_BUFFER_GEOMETRY,
                config_.encodedWidth, config_.encodedHeight) != 0 ||
            OH_NativeWindow_NativeWindowHandleOpt(surface, SET_FORMAT, NATIVEBUFFER_PIXEL_FMT_YCBCR_420_SP) != 0 ||
            OH_NativeWindow_NativeWindowHandleOpt(surface, SET_USAGE, usage) != 0 ||
            OH_NativeWindow_NativeWindowHandleOpt(surface, SET_TIMEOUT, 1000) != 0) {
            last_error_ = "Cannot configure encoder input Surface for screenshot pixels";
            LOG_ERROR(LOG_TAG, last_error_);
            return ErrorCode::CAPTURE_START_FAILED;
        }
        if (!WriteSnapshot(TakeSnapshot())) {
            return ErrorCode::CAPTURE_START_FAILED;
        }
        is_capturing_ = true;
        snapshot_running_ = true;
        snapshot_thread_ = std::thread(&CaptureWrapper::SnapshotLoop, this);
        snapshot_capture_thread_ = std::thread(&CaptureWrapper::SnapshotCaptureLoop, this);
        LOG_INFO(LOG_TAG, "Screenshot capture started: display=" + std::to_string(config_.displayId) +
            ", size=" + std::to_string(config_.width) + "x" + std::to_string(config_.height) +
            ", encoded=" + std::to_string(config_.encodedWidth) + "x" +
            std::to_string(config_.encodedHeight) + ", input=NV12");
        return ErrorCode::SUCCESS;
    }
    if (!is_created_ || capture_ == nullptr) {
        LOG_ERROR(LOG_TAG, "ScreenCapturer has not been initialized");
        return ErrorCode::CAPTURE_CREATE_FAILED;
    }
    
    if (surface == nullptr) {
        LOG_ERROR(LOG_TAG, "Surface is null");
        return ErrorCode::GENERAL_INVALID_PARAMETER;
    }
    
    int32_t ret = OH_AVScreenCapture_StartScreenCaptureWithSurface(capture_, surface);
    if (ret != 0) {
        last_error_ = "OH_AVScreenCapture_StartScreenCaptureWithSurface failed, err=" + std::to_string(ret);
        LOG_ERROR(LOG_TAG, "OH_AVScreenCapture_StartScreenCaptureWithSurface fail, err: " + std::to_string(ret));
        return ErrorCode::CAPTURE_START_FAILED;
    }
    
    is_capturing_ = true;
    LOG_INFO(LOG_TAG, "Screen capture started");
    return ErrorCode::SUCCESS;
}

ErrorCode CaptureWrapper::Stop() {
    if (use_snapshot_) {
        snapshot_running_ = false;
        snapshot_ready_.notify_all();
        if (snapshot_capture_thread_.joinable()) snapshot_capture_thread_.join();
        if (snapshot_thread_.joinable()) {
            snapshot_thread_.join();
        }
        pending_snapshot_ = {};
        snapshot_surface_ = nullptr;
        is_capturing_ = false;
        return ErrorCode::SUCCESS;
    }
    if (capture_ && is_capturing_) {
        OH_AVScreenCapture_StopScreenCapture(capture_);
        is_capturing_ = false;
        LOG_INFO(LOG_TAG, "Screen capture stopped");
    }
    return ErrorCode::SUCCESS;
}

ErrorCode CaptureWrapper::Destroy() {
    if (use_snapshot_) {
        Stop();
    }
    if (capture_) {
        if (is_capturing_) {
            Stop();
        }
        OH_AVScreenCapture_Release(capture_);
        capture_ = nullptr;
        LOG_INFO(LOG_TAG, "Screen capture released");
    }
    
    is_created_ = false;
    return ErrorCode::SUCCESS;
}

void CaptureWrapper::SetMicrophoneEnabled(bool enabled) {
    if (capture_) {
        OH_AVScreenCapture_SetMicrophoneEnabled(capture_, enabled);
    }
}

void CaptureWrapper::SetErrorCallback(ErrorCallback callback) {
    error_callback_ = callback;
}

void CaptureWrapper::SetStateCallback(StateCallback callback) {
    state_callback_ = callback;
}

bool CaptureWrapper::IsReady() const {
    return is_created_ && (use_snapshot_ || capture_ != nullptr);
}

bool CaptureWrapper::IsCapturing() const {
    return is_capturing_;
}

bool CaptureWrapper::SnapshotError(const std::string& message) {
    std::lock_guard<std::mutex> lock(error_mutex_);
    last_error_ = message;
    LOG_ERROR(LOG_TAG, message);
    return false;
}

CaptureWrapper::SnapshotFrame CaptureWrapper::TakeSnapshot() {
    const auto started = std::chrono::steady_clock::now();
    using namespace OHOS;
    using namespace OHOS::Rosen;
    const auto display = DisplayManager::GetInstance().GetDisplayById(config_.displayId);
    if (!display) {
        SnapshotError("Default display disappeared during screenshot capture");
        return {};
    }
    SnapShotConfig shot;
    shot.displayId_ = config_.displayId;
    shot.imageRect_ = {0, 0, display->GetWidth(), display->GetHeight()};
    shot.imageSize_ = {config_.width, config_.height};
    shot.rotation_ = 0;
    DmErrorCode error = DmErrorCode::DM_OK;
    auto pixels = DisplayManager::GetInstance().GetScreenshotwithConfig(shot, &error, false);
    const auto captured = std::chrono::steady_clock::now();
    if (!pixels || pixels->GetWidth() != config_.width || pixels->GetHeight() != config_.height) {
        SnapshotError("OH6.1 screenshot failed, display=" + std::to_string(config_.displayId) +
            ", error=" + std::to_string(static_cast<int>(error)));
        return {};
    }
    return {pixels, std::chrono::duration<double, std::milli>(captured-started).count()};
}

bool CaptureWrapper::WriteSnapshot(const SnapshotFrame& frame) {
    using namespace OHOS;
    const auto& pixels = frame.pixels;
    if (!pixels) return false;
    const auto captured = std::chrono::steady_clock::now();
    SourcePixels format;
    switch (pixels->GetPixelFormat()) {
        case Media::PixelFormat::RGBA_8888: format = SourcePixels::RGBA; break;
        case Media::PixelFormat::BGRA_8888: format = SourcePixels::BGRA; break;
        case Media::PixelFormat::RGB_888: format = SourcePixels::RGB; break;
        case Media::PixelFormat::RGB_565: format = SourcePixels::RGB565; break;
        default:
            return SnapshotError("Unsupported screenshot pixel format: " +
                std::to_string(static_cast<int>(pixels->GetPixelFormat())));
    }
    struct PendingBuffer {
        OHNativeWindow* window;
        OHNativeWindowBuffer* buffer = nullptr;
        ~PendingBuffer() {
            if (buffer) {
                OH_NativeWindow_NativeWindowAbortBuffer(window, buffer);
            }
        }
    } pending{snapshot_surface_};
    int fenceFd = -1;
    int ret = OH_NativeWindow_NativeWindowRequestBuffer(snapshot_surface_, &pending.buffer, &fenceFd);
    if (ret != 0) {
        return SnapshotError("Encoder Surface RequestBuffer failed, error=" + std::to_string(ret));
    }
    if (fenceFd >= 0) {
        pollfd fence{fenceFd, POLLIN, 0};
        const int ready = poll(&fence, 1, 1000);
        close(fenceFd);
        if (ready <= 0 || !(fence.revents & POLLIN)) {
            return SnapshotError("Encoder Surface release fence did not become ready");
        }
    }
    OH_NativeBuffer* buffer = nullptr;
    void* address = nullptr;
    if (OH_NativeBuffer_FromNativeWindowBuffer(pending.buffer, &buffer) != 0 ||
        OH_NativeBuffer_Map(buffer, &address) != 0) {
        return SnapshotError("Cannot map encoder input Surface buffer");
    }
    OH_NativeBuffer_Config bufferConfig{};
    OH_NativeBuffer_GetConfig(buffer, &bufferConfig);
    const int stride = pixels->GetRowStride() ? pixels->GetRowStride() : pixels->GetRowBytes();
    const auto* handle = OH_NativeWindow_GetBufferHandleFromNative(pending.buffer);
    const auto convert_start = std::chrono::steady_clock::now();
    // The board's MPP ignores BufferHandle.stride and derives it from coded width.
    // Refuse a different layout instead of feeding shifted Y/UV rows to hardware.
    const bool copied = handle && bufferConfig.width == config_.encodedWidth &&
        bufferConfig.height == config_.encodedHeight && bufferConfig.stride == config_.encodedWidth &&
        bufferConfig.format == NATIVEBUFFER_PIXEL_FMT_YCBCR_420_SP &&
        CopyToNv12(pixels->GetPixels(), stride, format, config_.width, config_.height,
            static_cast<uint8_t*>(address), handle->size, bufferConfig.stride,
            config_.encodedWidth, config_.encodedHeight);
    const auto converted = std::chrono::steady_clock::now();
    if (!snapshot_layout_logged_) {
        LOG_INFO(LOG_TAG, "Snapshot pixel layout: sourceFormat=" +
            std::to_string(static_cast<int>(pixels->GetPixelFormat())) + ", sourceStride=" +
            std::to_string(stride) + ", NV12 stride=" + std::to_string(bufferConfig.stride) +
            ", buffer=" + std::to_string(bufferConfig.width) + "x" + std::to_string(bufferConfig.height));
        snapshot_layout_logged_ = true;
    }
    OH_NativeBuffer_Unmap(buffer);
    if (!copied) {
        return SnapshotError("Screenshot and NV12 encoder Surface layout do not match: stride=" +
            std::to_string(bufferConfig.stride) + ", expected=" + std::to_string(config_.encodedWidth));
    }
    const uint64_t timestamp = std::chrono::duration_cast<std::chrono::nanoseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
    OH_NativeWindow_NativeWindowHandleOpt(snapshot_surface_, SET_UI_TIMESTAMP, timestamp);
    ret = OH_NativeWindow_NativeWindowFlushBuffer(snapshot_surface_, pending.buffer, -1, Region{});
    if (ret != 0) {
        return SnapshotError("Encoder Surface FlushBuffer failed, error=" + std::to_string(ret));
    }
    pending.buffer = nullptr;
    const auto finished = std::chrono::steady_clock::now();
    auto ms = [](auto duration) { return std::chrono::duration<double, std::milli>(duration).count(); };
    screenshot_ms_ += frame.capture_ms;
    convert_ms_ += ms(converted-convert_start);
    surface_ms_ += ms(finished-captured) - ms(converted-convert_start);
    ++sample_frames_;
    const double elapsed = ms(finished-sample_start_);
    if (elapsed >= 5000) {
        LOG_INFO(LOG_TAG, "Capture stats: fps=" + std::to_string(sample_frames_*1000/elapsed) +
            " screenshot_ms=" + std::to_string(screenshot_ms_/sample_frames_) +
            " nv12_ms=" + std::to_string(convert_ms_/sample_frames_) +
            " surface_ms=" + std::to_string(surface_ms_/sample_frames_) +
            " replaced_raw_frames=" + std::to_string(dropped_snapshots_.load()));
        sample_frames_ = 0;
        screenshot_ms_ = convert_ms_ = surface_ms_ = 0;
        sample_start_ = finished;
    }
    return true;
}

void CaptureWrapper::SnapshotLoop() {
    while (snapshot_running_) {
        SnapshotFrame frame;
        {
            std::unique_lock<std::mutex> lock(snapshot_mutex_);
            snapshot_ready_.wait(lock, [this] { return !snapshot_running_ || pending_snapshot_.pixels; });
            if (!snapshot_running_) return;
            frame = std::move(pending_snapshot_);
        }
        if (!WriteSnapshot(frame)) {
            snapshot_running_ = false;
            snapshot_ready_.notify_all();
            HandleError(AV_SCREEN_CAPTURE_ERR_UNKNOWN);
            return;
        }
    }
}

void CaptureWrapper::SnapshotCaptureLoop() {
    const auto interval = std::chrono::microseconds(1000000 / config_.fps);
    while (snapshot_running_) {
        const auto deadline = std::chrono::steady_clock::now() + interval;
        auto frame = TakeSnapshot();
        if (!frame.pixels) {
            snapshot_running_ = false;
            snapshot_ready_.notify_all();
            HandleError(AV_SCREEN_CAPTURE_ERR_UNKNOWN);
            return;
        }
        {
            std::lock_guard<std::mutex> lock(snapshot_mutex_);
            if (pending_snapshot_.pixels) ++dropped_snapshots_;
            std::swap(frame, pending_snapshot_);
        }
        snapshot_ready_.notify_one();
        // Release a replaced PixelMap outside the lock. The encoder worker
        // owns the previous frame while the next screenshot is acquired.
        frame = {};
        std::unique_lock<std::mutex> lock(snapshot_mutex_);
        snapshot_ready_.wait_until(lock, deadline, [this] { return !snapshot_running_; });
    }
}

void CaptureWrapper::OnError(OH_AVScreenCapture* capture, int32_t errorCode, void* userData) {
    CaptureWrapper* self = static_cast<CaptureWrapper*>(userData);
    if (self) {
        self->HandleError(errorCode);
    }
}

void CaptureWrapper::OnStateChange(OH_AVScreenCapture* capture, OH_AVScreenCaptureStateCode stateCode, void* userData) {
    CaptureWrapper* self = static_cast<CaptureWrapper*>(userData);
    if (self) {
        self->HandleStateChange(stateCode);
    }
}

void CaptureWrapper::HandleError(int32_t errorCode) {
    LOG_ERROR(LOG_TAG, "Screen capture error: " + std::to_string(errorCode));
    if (error_callback_) {
        error_callback_(errorCode);
    }
}

void CaptureWrapper::HandleStateChange(OH_AVScreenCaptureStateCode stateCode) {
    switch (stateCode) {
        case OH_SCREEN_CAPTURE_STATE_STARTED:
            LOG_INFO(LOG_TAG, "Screen capture state: STARTED");
            break;
        case OH_SCREEN_CAPTURE_STATE_STOPPED_BY_CALL:
            LOG_INFO(LOG_TAG, "Screen capture state: STOPPED_BY_CALL");
            break;
        case OH_SCREEN_CAPTURE_STATE_CANCELED:
            LOG_INFO(LOG_TAG, "Screen capture state: CANCELED");
            break;
        default:
            LOG_INFO(LOG_TAG, "Screen capture state code: " + std::to_string(static_cast<int32_t>(stateCode)));
            break;
    }
    
    if (state_callback_) {
        state_callback_(static_cast<int32_t>(stateCode));
    }
}

} // namespace OHScrcpy
