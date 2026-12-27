#include "control_session.h"
#include "control_protocol.h"
#include "logger.h"
// Only a shared_ptr declaration is needed by InputManager's unrelated
// SetWindowInputEventConsumer overload when building against the native SDK.
namespace OHOS::AppExecFwk { class EventHandler; }
#include <input_manager.h>
#include <key_event.h>
#include <pointer_event.h>
#include <database/pasteboard/oh_pasteboard.h>
#include <database/udmf/udmf.h>
#include <database/udmf/uds.h>
#include <algorithm>
#include <chrono>
#include <cerrno>
#include <map>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>

namespace OHScrcpy {
using namespace OHOS::MMI;
static int64_t NowUs() {
    return std::chrono::duration_cast<std::chrono::microseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
}

class InputInjector {
public:
    InputInjector(int display, int width, int height) : display_(display), width_(width), height_(height) {}
    ~InputInjector() { Release(); }
    int Touch(uint32_t action, uint32_t finger, uint32_t x, uint32_t y) {
        if (action > 3 || finger >= 10 || x > 65535 || y > 65535) return -EINVAL;
        if (action == 0) { Release(); return 0; }
        auto found = touches_.find(finger);
        if ((action == 1) == (found != touches_.end())) return -EINVAL;
        if (action == 1) touches_[finger] = {0, 0, NowUs()};
        auto& position = touches_[finger];
        position.x = (uint64_t(x) * (width_ - 1) + 32767) / 65535;
        position.y = (uint64_t(y) * (height_ - 1) + 32767) / 65535;
        auto event = PointerEvent::Create();
        if (!event) return -ENOMEM;
        event->SetSourceType(PointerEvent::SOURCE_TYPE_TOUCHSCREEN);
        event->SetTargetDisplayId(display_);
        event->SetPointerId(finger);
        event->SetActionTime(NowUs());
        event->SetPointerAction(action == 1 ? PointerEvent::POINTER_ACTION_DOWN :
            action == 2 ? PointerEvent::POINTER_ACTION_MOVE : PointerEvent::POINTER_ACTION_UP);
        for (const auto& [id, p] : touches_) {
            PointerEvent::PointerItem item;
            item.SetPointerId(id); item.SetDisplayX(p.x); item.SetDisplayY(p.y);
            item.SetWindowX(p.x); item.SetWindowY(p.y); item.SetDownTime(p.down);
            item.SetPressed(!(id == finger && action == 3));
            event->AddPointerItem(item);
        }
        // Same native injection API as the board's uinput, retained in-process.
        InputManager::GetInstance()->SimulateInputEvent(event);
        if (action == 3) touches_.erase(finger);
        return 0;
    }

    int Key(uint32_t action, uint32_t code) {
        if ((action != 1 && action != 2) || code == 0 || code > 3000) return -EINVAL;
        auto found = keys_.find(code);
        if (action == 2 && found == keys_.end()) return 0;
        bool repeat = action == 1 && found != keys_.end();
        if (action == 1 && !repeat) {
            keys_[code] = NowUs();
            key_order_.push_back(code);
        }
        auto event = KeyEvent::Create();
        if (!event) return -ENOMEM;
        event->SetKeyCode(code); event->SetTargetDisplayId(display_); event->SetActionTime(NowUs());
        event->SetKeyAction(action == 1 ? KeyEvent::KEY_ACTION_DOWN : KeyEvent::KEY_ACTION_UP);
        event->SetRepeat(repeat);
        // Preserve press order (e.g. Ctrl then V), as native uinput does.
        // Pasteboard shortcut detection consumes GetPressedKeys() in order.
        for (const auto key : key_order_) {
            KeyEvent::KeyItem item;
            item.SetKeyCode(key); item.SetDownTime(keys_.at(key)); item.SetPressed(!(key == code && action == 2));
            // OH's native uinput supplies uppercase Unicode for letter key
            // items. ArkUI shortcut matching (Ctrl+V/A/C) requires this even
            // though ordinary letter input also works with Unicode == 0.
            if (key >= KeyEvent::KEYCODE_A && key <= KeyEvent::KEYCODE_Z)
                item.SetUnicode('A' + key - KeyEvent::KEYCODE_A);
            event->AddKeyItem(item);
        }
        InputManager::GetInstance()->SimulateInputEvent(event);
        if (action == 2) {
            keys_.erase(code);
            key_order_.erase(std::remove(key_order_.begin(), key_order_.end(), code), key_order_.end());
        }
        return 0;
    }

    int Text(const uint8_t* bytes, size_t size) {
        if (!Control::ValidUtf8(bytes, size)) return -EINVAL;
        const std::string text(reinterpret_cast<const char*>(bytes), size);
        auto* clipboard = OH_Pasteboard_Create();
        auto* data = OH_UdmfData_Create();
        auto* record = OH_UdmfRecord_Create();
        auto* plain = OH_UdsPlainText_Create();
        int result = -ENOMEM;
        if (clipboard && data && record && plain) {
            result = OH_UdsPlainText_SetContent(plain, text.c_str());
            if (!result) result = OH_UdmfRecord_AddPlainText(record, plain);
            if (!result) result = OH_UdmfData_AddRecord(data, record);
            if (!result) result = OH_Pasteboard_SetData(clipboard, data);
        }
        if (plain) OH_UdsPlainText_Destroy(plain);
        if (record) OH_UdmfRecord_Destroy(record);
        if (data) OH_UdmfData_Destroy(data);
        if (clipboard) OH_Pasteboard_Destroy(clipboard);
        if (result) return result;
        Release();
        Key(1, KeyEvent::KEYCODE_CTRL_LEFT);
        Key(1, KeyEvent::KEYCODE_V);
        Key(2, KeyEvent::KEYCODE_V);
        Key(2, KeyEvent::KEYCODE_CTRL_LEFT);
        return 0;
    }

    void Release() {
        // Release every contact/key when focus, transport or process goes away.
        while (!touches_.empty()) {
            const auto id = touches_.begin()->first;
            const auto p = touches_.begin()->second;
            Touch(3, id, uint64_t(p.x) * 65535 / std::max(1, width_-1),
                  uint64_t(p.y) * 65535 / std::max(1, height_-1));
            touches_.erase(id);
        }
        while (!keys_.empty()) { const auto code = keys_.begin()->first; Key(2, code); keys_.erase(code); }
    }

    int Execute(uint32_t operation, const uint8_t* p, size_t size) {
        using Control::Read32;
        if (operation == Control::TOUCH && size == 16) return Touch(Read32(p), Read32(p+4), Read32(p+8), Read32(p+12));
        if (operation == Control::KEY && size == 8) return Key(Read32(p), Read32(p+4));
        if (operation == Control::TEXT) return Text(p, size);
        if (operation == Control::RELEASE && size == 0) { Release(); return 0; }
        if (operation == Control::PING && size == 0) return 0;
        return -EINVAL;
    }
private:
    struct Position { int x, y; int64_t down; };
    int display_, width_, height_;
    std::map<uint32_t, Position> touches_;
    std::map<uint32_t, int64_t> keys_;
    std::vector<uint32_t> key_order_;
};

ControlSession::ControlSession(int socket, int display, int width, int height,
    Sender send, std::function<void()> disconnected, std::vector<uint8_t> initial)
    : fd_(dup(socket)), injector_(std::make_unique<InputInjector>(display, width, height)),
      send_(std::move(send)), disconnected_(std::move(disconnected)), initial_(std::move(initial)) {}
ControlSession::~ControlSession() { Stop(); }
bool ControlSession::Start() {
    if (fd_ < 0) return false;
    running_ = true;
    thread_ = std::thread(&ControlSession::Run, this);
    return true;
}
void ControlSession::Stop() {
    running_ = false;
    if (thread_.joinable()) thread_.join();
    if (fd_ >= 0) { close(fd_); fd_ = -1; }
}
void ControlSession::Run() {
    std::vector<uint8_t> capabilities;
    Control::Put32(capabilities, Control::VERSION); Control::Put32(capabilities, 7);
    bool healthy = send_(Control::CAPS, capabilities);
    uint32_t lastSequence = 0;
    int64_t lastReceive = NowUs(), partialSince = 0;
    Control::Parser parser;
    auto handle = [&](uint32_t type, const uint8_t* data, size_t size) {
        if (type == 0) return true;
        const uint32_t sequence = Control::Read32(data), operation = Control::Read32(data+4);
        if (!sequence || (lastSequence && sequence != (lastSequence == UINT32_MAX ? 1 : lastSequence+1))) return false;
        lastSequence = sequence;
        const auto start = NowUs();
        const int status = injector_->Execute(operation, data+8, size-8);
        std::vector<uint8_t> reply;
        Control::Put32(reply, sequence); Control::Put32(reply, static_cast<uint32_t>(status));
        Control::Put32(reply, std::min<int64_t>(UINT32_MAX, NowUs()-start));
        return send_(Control::ACK, reply);
    };
    if (healthy && !initial_.empty()) healthy = parser.Feed(initial_.data(), initial_.size(), handle);
    initial_.clear();
    while (running_ && healthy) {
        pollfd descriptor{fd_, POLLIN, 0};
        const int ready = poll(&descriptor, 1, 50);
        if (ready < 0 && errno == EINTR) continue;
        if (ready < 0 || descriptor.revents & (POLLERR | POLLNVAL)) break;
        if (ready > 0) {
            uint8_t buffer[4096];
            const auto count = recv(fd_, buffer, sizeof(buffer), MSG_DONTWAIT);
            if (count == 0) break;
            if (count < 0) { if (errno == EAGAIN || errno == EINTR) continue; break; }
            lastReceive = NowUs();
            healthy = parser.Feed(buffer, count, handle);
        }
        if (parser.Partial()) { if (!partialSince) partialSince = NowUs(); }
        else partialSince = 0;
        if (NowUs() - lastReceive > 5000000 || (partialSince && NowUs()-partialSince > 2000000)) break;
    }
    injector_->Release();
    if (running_) {
        LOG_INFO("Input", "Control connection ended; all contacts and keys released");
        disconnected_();
    }
    running_ = false;
}
}
