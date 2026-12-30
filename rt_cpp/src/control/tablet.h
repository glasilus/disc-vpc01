#pragma once
#include <atomic>
#include <cstdint>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
#include <nlohmann/json.hpp>

class TabletControl {
public:
    ~TabletControl();
    bool start();
    void stop();
    bool running() const { return running_.load(); }
    const std::vector<std::string>& addresses() const { return addresses_; }
    const std::string& error() const { return error_; }
    void publish(nlohmann::json state);
    std::vector<nlohmann::json> commands();

private:
    void serve();
    std::atomic<bool> running_{false};
    std::thread thread_;
    intptr_t listener_ = -1;
    std::string token_, error_;
    std::vector<std::string> addresses_;
    std::mutex mutex_;
    std::string state_ = "{}";
    std::vector<nlohmann::json> commands_;
};
