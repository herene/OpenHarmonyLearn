#ifndef OHSCRCPY_CONTROL_SESSION_H
#define OHSCRCPY_CONTROL_SESSION_H
#include <atomic>
#include <functional>
#include <memory>
#include <thread>
#include <vector>
#include <cstdint>

namespace OHScrcpy {
class InputInjector;
class ControlSession {
public:
    using Sender = std::function<bool(uint32_t, const std::vector<uint8_t>&)>;
    ControlSession(int socket, int display, int width, int height,
                   Sender send, std::function<void()> disconnected,
                   std::vector<uint8_t> initial = {});
    ~ControlSession();
    bool Start();
    void Stop();
private:
    void Run();
    int fd_;
    std::unique_ptr<InputInjector> injector_;
    Sender send_;
    std::function<void()> disconnected_;
    std::vector<uint8_t> initial_;
    std::atomic<bool> running_{false};
    std::thread thread_;
};
}
#endif
