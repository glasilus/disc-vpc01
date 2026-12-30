#if defined(_WIN32)
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <ws2tcpip.h>
#include <iphlpapi.h>
using Socket = SOCKET;
static constexpr Socket invalid_socket = INVALID_SOCKET;
static void close_socket(Socket s) { closesocket(s); }
#else
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <netdb.h>
#include <ifaddrs.h>
#include <net/if.h>
#include <unistd.h>
using Socket = int;
static constexpr Socket invalid_socket = -1;
static void close_socket(Socket s) { close(s); }
#endif

#include "tablet.h"
#include "tablet_assets.h"
#include <algorithm>
#include <cctype>
#include <random>
#include <sstream>

static constexpr int tablet_port = 8765;

static std::string session_token() {
    std::random_device random;
    std::uniform_int_distribution<int> byte(0, 255);
    const char* hex = "0123456789abcdef";
    std::string token;
    for (int i = 0; i < 16; ++i) {
        int b = byte(random);
        token += hex[b >> 4]; token += hex[b & 15];
    }
    return token;
}

static std::vector<std::string> local_addresses() {
    std::vector<std::string> addresses;
    auto add = [&](const sockaddr* address) {
        if (!address || address->sa_family != AF_INET) return;
        char ip[INET_ADDRSTRLEN]{};
        auto* addr = reinterpret_cast<const sockaddr_in*>(address);
        if (!inet_ntop(AF_INET, &addr->sin_addr, ip, sizeof(ip))) return;
        std::string s(ip);
        if (s.rfind("127.", 0) != 0 && std::find(addresses.begin(), addresses.end(), s) == addresses.end())
            addresses.push_back(s);
    };
#if defined(_WIN32)
    ULONG size = 16384;
    std::vector<unsigned char> buffer(size);
    auto* adapters = reinterpret_cast<IP_ADAPTER_ADDRESSES*>(buffer.data());
    ULONG result = GetAdaptersAddresses(AF_INET, GAA_FLAG_SKIP_ANYCAST | GAA_FLAG_SKIP_MULTICAST |
        GAA_FLAG_SKIP_DNS_SERVER, nullptr, adapters, &size);
    if (result == ERROR_BUFFER_OVERFLOW) {
        buffer.resize(size);
        adapters = reinterpret_cast<IP_ADAPTER_ADDRESSES*>(buffer.data());
        result = GetAdaptersAddresses(AF_INET, GAA_FLAG_SKIP_ANYCAST | GAA_FLAG_SKIP_MULTICAST |
            GAA_FLAG_SKIP_DNS_SERVER, nullptr, adapters, &size);
    }
    if (result == NO_ERROR)
        for (auto* a = adapters; a; a = a->Next)
            if (a->OperStatus == IfOperStatusUp && a->IfType != IF_TYPE_SOFTWARE_LOOPBACK)
                for (auto* u = a->FirstUnicastAddress; u; u = u->Next) add(u->Address.lpSockaddr);
#else
    ifaddrs* list = nullptr;
    if (getifaddrs(&list) == 0) {
        for (auto* p = list; p; p = p->ifa_next)
            if ((p->ifa_flags & IFF_UP) && !(p->ifa_flags & IFF_LOOPBACK)) add(p->ifa_addr);
        freeifaddrs(list);
    }
#endif
    return addresses;
}

static void socket_timeout(Socket s) {
#if defined(_WIN32)
    DWORD ms = 1000;
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, reinterpret_cast<const char*>(&ms), sizeof(ms));
    setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, reinterpret_cast<const char*>(&ms), sizeof(ms));
#else
    timeval tv{1, 0};
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
#if defined(SO_NOSIGPIPE)
    int yes = 1;
    setsockopt(s, SOL_SOCKET, SO_NOSIGPIPE, &yes, sizeof(yes));
#endif
#endif
}

static void respond(Socket s, int status, const char* type, const std::string& body) {
    std::string response = "HTTP/1.1 " + std::to_string(status) +
        (status == 200 ? " OK\r\n" : " Error\r\n") + "Content-Type: " + type +
        "\r\nCache-Control: no-store\r\nConnection: close\r\nContent-Length: " +
        std::to_string(body.size()) + "\r\n\r\n" + body;
    size_t sent = 0;
    while (sent < response.size()) {
#if defined(MSG_NOSIGNAL)
        constexpr int flags = MSG_NOSIGNAL;
#else
        constexpr int flags = 0;
#endif
        int n = send(s, response.data() + sent, (int)(response.size() - sent), flags);
        if (n <= 0) break;
        sent += n;
    }
}

TabletControl::~TabletControl() { stop(); }

bool TabletControl::start() {
    if (running()) return true;
    error_.clear();
#if defined(_WIN32)
    WSADATA data{};
    if (WSAStartup(MAKEWORD(2, 2), &data) != 0) { error_ = "Cannot start network"; return false; }
#endif
    Socket s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    sockaddr_in addr{};
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_ANY);
    addr.sin_port = htons(tablet_port);
    if (s == invalid_socket || bind(s, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) != 0 || listen(s, 8) != 0) {
        if (s != invalid_socket) close_socket(s);
#if defined(_WIN32)
        WSACleanup();
#endif
        error_ = "Cannot open TCP port 8765";
        return false;
    }
    token_ = session_token();
    addresses_.clear();
    for (const auto& ip : local_addresses())
        addresses_.push_back("http://" + ip + ":" + std::to_string(tablet_port) + "/#" + token_);
    if (addresses_.empty()) addresses_.push_back("http://<PC-IP>:8765/#" + token_);
    listener_ = (intptr_t)s;
    running_.store(true);
    thread_ = std::thread(&TabletControl::serve, this);
    return true;
}

void TabletControl::stop() {
    if (!running_.exchange(false)) return;
    if (thread_.joinable()) thread_.join();
    close_socket((Socket)listener_);
    listener_ = -1;
#if defined(_WIN32)
    WSACleanup();
#endif
    std::lock_guard<std::mutex> lock(mutex_);
    commands_.clear();
}

void TabletControl::publish(nlohmann::json state) {
    std::string text = state.dump();
    std::lock_guard<std::mutex> lock(mutex_);
    state_ = std::move(text);
}

std::vector<nlohmann::json> TabletControl::commands() {
    std::lock_guard<std::mutex> lock(mutex_);
    std::vector<nlohmann::json> result;
    result.swap(commands_);
    return result;
}

void TabletControl::serve() {
    Socket listener = (Socket)listener_;
    while (running()) {
        fd_set read_set;
        FD_ZERO(&read_set); FD_SET(listener, &read_set);
        timeval wait{0, 200000};
#if defined(_WIN32)
        int ready = select(0, &read_set, nullptr, nullptr, &wait);
#else
        int ready = select(listener + 1, &read_set, nullptr, nullptr, &wait);
#endif
        if (ready <= 0) continue;
        Socket client = accept(listener, nullptr, nullptr);
        if (client == invalid_socket) continue;
        socket_timeout(client);
        std::string request;
        char buf[2048];
        size_t end = std::string::npos, length = 0;
        while (request.size() < 12288) {
            int n = recv(client, buf, sizeof(buf), 0);
            if (n <= 0) break;
            request.append(buf, n);
            if (end == std::string::npos && (end = request.find("\r\n\r\n")) != std::string::npos) {
                std::string head = request.substr(0, end);
                std::transform(head.begin(), head.end(), head.begin(), [](unsigned char c){ return (char)std::tolower(c); });
                auto pos = head.find("\r\ncontent-length:");
                if (pos != std::string::npos) {
                    try { length = std::stoul(head.substr(pos + 17)); } catch (...) { length = 12288; }
                }
                if (length > 2048) break;
            }
            if (end != std::string::npos && request.size() >= end + 4 + length) break;
        }
        if (end == std::string::npos || length > 2048 || request.size() < end + 4 + length) {
            respond(client, 400, "text/plain", "Bad request");
        } else {
            std::string head = request.substr(0, end);
            std::transform(head.begin(), head.end(), head.begin(), [](unsigned char c){ return (char)std::tolower(c); });
            bool session = head.find("\r\nx-session: " + token_ + "\r\n") != std::string::npos ||
                           (head.size() >= token_.size() && head.compare(head.size() - token_.size(), token_.size(), token_) == 0 &&
                            head.find("\r\nx-session: " + token_) != std::string::npos);
            if (request.rfind("GET / HTTP/", 0) == 0) {
                respond(client, 200, "text/html; charset=utf-8", tablet_html);
            } else if (request.rfind("GET /style.css HTTP/", 0) == 0) {
                respond(client, 200, "text/css; charset=utf-8", tablet_css);
            } else if (request.rfind("GET /app.js HTTP/", 0) == 0) {
                respond(client, 200, "text/javascript; charset=utf-8", tablet_app);
            } else if (request.rfind("GET /state.js HTTP/", 0) == 0) {
                respond(client, 200, "text/javascript; charset=utf-8", tablet_state_js);
            } else if (request.rfind("GET /controls.js HTTP/", 0) == 0) {
                respond(client, 200, "text/javascript; charset=utf-8", tablet_controls);
            } else if (!session) {
                respond(client, 403, "text/plain", "Session required");
            } else if (request.rfind("GET /state HTTP/", 0) == 0) {
                std::string state;
                { std::lock_guard<std::mutex> lock(mutex_); state = state_; }
                respond(client, 200, "application/json", state);
            } else if (request.rfind("POST /command HTTP/", 0) == 0) {
                auto cmd = nlohmann::json::parse(request.substr(end + 4, length), nullptr, false);
                if (!cmd.is_object()) respond(client, 400, "text/plain", "Invalid command");
                else {
                    bool queued = false;
                    {
                        std::lock_guard<std::mutex> lock(mutex_);
                        if (commands_.size() < 256) { commands_.push_back(std::move(cmd)); queued = true; }
                    }
                    if (queued) respond(client, 200, "application/json", "{}");
                    else respond(client, 503, "text/plain", "Queue full");
                }
            } else respond(client, 404, "text/plain", "Not found");
        }
        close_socket(client);
    }
}
