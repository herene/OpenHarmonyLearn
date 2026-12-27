// Read-only SDK/board compatibility check. Does not inject input.
#include <cstdio>
#include <window_manager/oh_display_manager.h>
#include <window_manager/oh_display_capture.h>
#include <multimodalinput/oh_input_manager.h>
int main() {
    NativeDisplayManager_DisplayInfo* display = nullptr;
    int result = OH_NativeDisplayManager_CreatePrimaryDisplay(&display);
    std::printf("display_result=%d\n", result);
    if (!display) return 1;
    std::printf("display=%u name=%s size=%dx%d\n", display->id, display->name, display->width, display->height);
    OH_PixelmapNative* pixels = nullptr;
    result = OH_NativeDisplayManager_CaptureScreenPixelmap(display->id, &pixels);
    std::printf("capture_result=%d pixels=%p\n", result, pixels);
    if (pixels) {
        void* data = nullptr;
        std::printf("access_result=%d\n", OH_PixelmapNative_AccessPixels(pixels, &data));
        if (data) OH_PixelmapNative_UnaccessPixels(pixels);
        OH_PixelmapNative_Release(pixels);
    }
    OH_NativeDisplayManager_DestroyDisplay(display);
    Input_InjectionStatus status = UNAUTHORIZED;
    std::printf("input_query=%d\n", OH_Input_QueryAuthorizedStatus(&status));
    std::printf("input_status=%d\n", status);
    return result == 0 ? 0 : 1;
}
