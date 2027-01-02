#include "camera_source.h"
#include <cstdio>
#include <cstring>
#include <algorithm>
#include <chrono>
#include <thread>
#include <utility>
#include <cerrno>

extern "C" {
#include <libavutil/error.h>
}

static void log_cam_error(const char* where, int err) {
    char buf[256] = {};
    av_strerror(err, buf, sizeof(buf));
    fprintf(stderr, "[camera] %s failed (%d): %s\n", where, err, buf);
}

static bool avdevice_registered = false;
static void ensure_avdevice() {
    if (!avdevice_registered) {
        avdevice_register_all();
        avdevice_registered = true;
    }
}

// ── Перечисление камер (платформозависимо) ──────────────────────────────────

#if defined(_WIN32)

#define NOMINMAX
#include <windows.h>
#include <dshow.h>
#pragma comment(lib, "strmiids.lib")
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "oleaut32.lib")

static std::string bstr_to_utf8(BSTR bs) {
    if (!bs) return {};
    int wlen = SysStringLen(bs);
    int ulen = WideCharToMultiByte(CP_UTF8, 0, bs, wlen, nullptr, 0, nullptr, nullptr);
    if (ulen <= 0) return {};
    std::string s(ulen, '\0');
    WideCharToMultiByte(CP_UTF8, 0, bs, wlen, s.data(), ulen, nullptr, nullptr);
    return s;
}

std::vector<CameraInfo> enumerate_cameras() {
    std::vector<CameraInfo> result;
    // S_FALSE = COM уже был инициализирован на этом потоке, но ref-count всё
    // равно увеличен → CoUninitialize обязателен. Не звать его только при
    // RPC_E_CHANGED_MODE (чужая модель потока) и прочих ошибках.
    HRESULT hr = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
    bool we_initialized = SUCCEEDED(hr);
    ICreateDevEnum* dev_enum = nullptr;
    CoCreateInstance(CLSID_SystemDeviceEnum, nullptr, CLSCTX_INPROC_SERVER,
                     IID_ICreateDevEnum, (void**)&dev_enum);
    if (!dev_enum) { if (we_initialized) CoUninitialize(); return result; }
    IEnumMoniker* enum_mon = nullptr;
    dev_enum->CreateClassEnumerator(CLSID_VideoInputDeviceCategory, &enum_mon, 0);
    if (!enum_mon) {
        dev_enum->Release();
        if (we_initialized) CoUninitialize();
        return result;
    }
    IMoniker* mon = nullptr;
    int idx = 0;
    while (enum_mon->Next(1, &mon, nullptr) == S_OK) {
        IPropertyBag* bag = nullptr;
        mon->BindToStorage(nullptr, nullptr, IID_IPropertyBag, (void**)&bag);
        if (bag) {
            VARIANT var;
            VariantInit(&var);
            if (bag->Read(L"FriendlyName", &var, nullptr) == S_OK) {
                result.push_back({idx, bstr_to_utf8(var.bstrVal)});
            }
            VariantClear(&var);
            bag->Release();
        }
        mon->Release();
        idx++;
    }
    enum_mon->Release();
    dev_enum->Release();
    if (we_initialized) CoUninitialize();
    return result;
}

static std::string camera_url(int index) {
    auto cams = enumerate_cameras();
    for (const auto& cam : cams)
        if (cam.index == index) return "video=" + cam.name;
    return {};
}

static const char* camera_format() { return "dshow"; }

#elif defined(__APPLE__)

static std::string camera_url(int index) {
    return std::to_string(index);
}

static const char* camera_format() { return "avfoundation"; }

#else

std::vector<CameraInfo> enumerate_cameras() {
    std::vector<CameraInfo> result;
    for (int i = 0; i < 4; ++i) {
        std::string dev = "/dev/video" + std::to_string(i);
        FILE* f = fopen(dev.c_str(), "r");
        if (f) {
            fclose(f);
            result.push_back({i, dev});
        }
    }
    return result;
}

static std::string camera_url(int index) {
    return "/dev/video" + std::to_string(index);
}

static const char* camera_format() { return "v4l2"; }

#endif

// ── CameraSource ────────────────────────────────────────────────────────────

CameraSource::CameraSource(int device_index) {
    ensure_avdevice();

    glGenTextures(kCamTexPool, tex_pool_);
    for (int i = 0; i < kCamTexPool; ++i) {
        glBindTexture(GL_TEXTURE_2D, tex_pool_[i]);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    }
    glBindTexture(GL_TEXTURE_2D, 0);

    auto cams = enumerate_cameras();
    label_ = "[CAM] #" + std::to_string(device_index);
    for (const auto& cam : cams)
        if (cam.index == device_index) label_ = "[CAM] " + cam.name;

    capture_thread_ = std::thread([this, device_index] {
#if defined(_WIN32)
        HRESULT com = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
#endif
        bool ok = open_device(device_index);
        if (!ok) {
            open_.store(false);
            fprintf(stderr, "[camera] failed to open device #%d\n", device_index);
        }
        if (ok) {
            ready_.store(true);
            capture_thread_fn();
        }
        open_.store(false);
        if (sws_ctx_) { sws_freeContext(sws_ctx_); sws_ctx_ = nullptr; }
        if (av_frame_) av_frame_free(&av_frame_);
        if (codec_ctx_) avcodec_free_context(&codec_ctx_);
        if (fmt_ctx_) avformat_close_input(&fmt_ctx_);
#if defined(_WIN32)
        if (SUCCEEDED(com)) CoUninitialize();
#endif
    });
}

CameraSource::~CameraSource() {
    stop_thread_.store(true);
    queue_cv_.notify_all();
    if (capture_thread_.joinable()) capture_thread_.join();

    glDeleteTextures(kCamTexPool, tex_pool_);
}

bool CameraSource::open_device(int device_index) {
    const AVInputFormat* ifmt = av_find_input_format(camera_format());
    if (!ifmt) {
        fprintf(stderr, "[camera] input format '%s' not available\n", camera_format());
        return false;
    }

    std::string url = camera_url(device_index);
    if (url.empty()) return false;
    fprintf(stderr, "[camera] opening %s via %s\n", url.c_str(), camera_format());

    // Раньше здесь ЖЁСТКО задавались video_size=1280x720 и framerate=30. Если
    // камера не отдаёт ровно такую комбинацию (а большинство вебок отдают её
    // только в MJPEG, часть - вообще только 640x480), dshow/v4l2 отвечает
    // ошибкой, и открытие проваливалось целиком. Поэтому сначала пробуем режим
    // устройства по умолчанию, и только потом - явные подсказки.
    struct Attempt { const char* size; const char* fps; };
    static const Attempt kAttempts[] = {
        { nullptr,     nullptr },   // как отдаёт само устройство
        { "1280x720",  "30" },
        { "640x480",   "30" },
        { "640x480",   nullptr },
    };

#if defined(_WIN32)
    auto cameras = enumerate_cameras();
    int duplicate = 0;
    for (const auto& cam : cameras) {
        if (cam.index == device_index) break;
        if ("video=" + cam.name == url) ++duplicate;
    }
#endif
    int err = -1;
    for (const Attempt& a : kAttempts) {
        if (stop_thread_.load()) return false;
        AVDictionary* opts = nullptr;
        if (a.size) av_dict_set(&opts, "video_size", a.size, 0);
        if (a.fps)  av_dict_set(&opts, "framerate",  a.fps,  0);
        // На Windows dshow умеет отдавать MJPEG - без этого часть камер
        // не выдаёт HD-режимы вовсе.
#if defined(_WIN32)
        av_dict_set(&opts, "rtbufsize", "64M", 0);
        av_dict_set_int(&opts, "video_device_number", duplicate, 0);
#endif
        fmt_ctx_ = avformat_alloc_context();
        if (!fmt_ctx_) { av_dict_free(&opts); return false; }
        fmt_ctx_->interrupt_callback.callback = [](void* opaque) -> int {
            return static_cast<CameraSource*>(opaque)->stop_thread_.load() ? 1 : 0;
        };
        fmt_ctx_->interrupt_callback.opaque = this;
        err = avformat_open_input(&fmt_ctx_, url.c_str(), ifmt, &opts);
        av_dict_free(&opts);
        if (err >= 0) {
            fprintf(stderr, "[camera] opened with size=%s fps=%s\n",
                    a.size ? a.size : "device default",
                    a.fps  ? a.fps  : "device default");
            break;
        }
        log_cam_error("avformat_open_input", err);
    }
    if (err < 0) {
        fprintf(stderr, "[camera] all open attempts failed for %s\n", url.c_str());
        return false;
    }

    err = avformat_find_stream_info(fmt_ctx_, nullptr);
    if (err < 0) { log_cam_error("avformat_find_stream_info", err); return false; }

    video_stream_idx_ = av_find_best_stream(fmt_ctx_, AVMEDIA_TYPE_VIDEO, -1, -1, nullptr, 0);
    if (video_stream_idx_ < 0) {
        fprintf(stderr, "[camera] no video stream found\n");
        return false;
    }

    AVStream* stream = fmt_ctx_->streams[video_stream_idx_];
    src_w_ = stream->codecpar->width;
    src_h_ = stream->codecpar->height;

    const AVCodec* codec = avcodec_find_decoder(stream->codecpar->codec_id);
    if (!codec) {
        fprintf(stderr, "[camera] no decoder for codec\n");
        return false;
    }

    codec_ctx_ = avcodec_alloc_context3(codec);
    if (!codec_ctx_) return false;
    err = avcodec_parameters_to_context(codec_ctx_, stream->codecpar);
    if (err < 0) { log_cam_error("avcodec_parameters_to_context", err); return false; }
    codec_ctx_->thread_count = 2;

    err = avcodec_open2(codec_ctx_, codec, nullptr);
    if (err < 0) { log_cam_error("avcodec_open2", err); return false; }

    av_frame_ = av_frame_alloc();
    if (!av_frame_) return false;
    fprintf(stderr, "[camera] opened device #%d (%dx%d)\n", device_index, src_w_.load(), src_h_.load());
    return true;
}

void CameraSource::capture_thread_fn() {
    AVPacket* pkt = av_packet_alloc();
    if (!pkt) return;
    bool received_frame = false;
    int last_decode_error = 0;
    int last_read_error = 0;
    int read_failures = 0;
    unsigned color_frame = 0;
    KeyColors colors{{{0.f, 255.f, 0.f}, {0.f, 255.f, 0.f}}};

    while (!stop_thread_.load()) {
        {
            std::unique_lock<std::mutex> lk(queue_mutex_);
            queue_cv_.wait(lk, [&]{
                return stop_thread_.load() || (int)ready_queue_.size() < kCamTexPool;
            });
        }
        if (stop_thread_.load()) break;

        int read_error = av_read_frame(fmt_ctx_, pkt);
        if (read_error < 0) {
            if (read_error != last_read_error) log_cam_error("av_read_frame", read_error);
            last_read_error = read_error;
            if (++read_failures >= 200) break;
            // Камеру выдернули / поток встал: без паузы этот цикл сожрёт
            // ядро на 100%. 10 мс - незаметно для латентности, но снимает спин.
            av_packet_unref(pkt);
            std::this_thread::sleep_for(std::chrono::milliseconds(10));
            continue;
        }
        last_read_error = 0;
        read_failures = 0;
        if (pkt->stream_index != video_stream_idx_) {
            av_packet_unref(pkt);
            continue;
        }

        int err;
        do {
            err = avcodec_send_packet(codec_ctx_, pkt);
            if (err < 0 && err != AVERROR(EAGAIN)) {
                if (err != last_decode_error) log_cam_error("avcodec_send_packet", err);
                last_decode_error = err;
                break;
            }
            int received;
            while ((received = avcodec_receive_frame(codec_ctx_, av_frame_)) == 0) {
                int tw = av_frame_->width;
                int th = av_frame_->height;
                if (tw <= 0 || th <= 0) continue;
                sws_ctx_ = sws_getCachedContext(
                    sws_ctx_, tw, th, (AVPixelFormat)av_frame_->format,
                    tw, th, AV_PIX_FMT_RGB24, SWS_BILINEAR, nullptr, nullptr, nullptr);
                if (sws_ctx_) {
                    DecodedFrame frame;
                    frame.width  = tw;
                    frame.height = th;
                    frame.pixels.resize((size_t)tw * th * 3);
                    uint8_t* dst_data[4]     = { frame.pixels.data(), nullptr, nullptr, nullptr };
                    int      dst_linesize[4] = { tw * 3, 0, 0, 0 };
                    if (sws_scale(sws_ctx_, av_frame_->data, av_frame_->linesize,
                                  0, th, dst_data, dst_linesize) != th) continue;

                    if (color_frame++ % 15 == 0) {
                        constexpr size_t kSamples = 4096;
                        std::array<uint8_t, kSamples * 3> samples{};
                        size_t pixels = (size_t)tw * th;
                        size_t count = std::min(pixels, kSamples);
                        for (size_t i = 0; i < count; ++i) {
                            size_t pos = (i * pixels / count) * 3;
                            std::copy_n(frame.pixels.data() + pos, 3, samples.data() + i * 3);
                        }
                        colors = common_colors(samples.data(), count, 3);
                    }
                    frame.colors = colors;

                    if (!received_frame) {
                        fprintf(stderr, "[camera] first frame decoded: %dx%d\n", tw, th);
                        received_frame = true;
                    }

                    std::lock_guard<std::mutex> lk(queue_mutex_);
                    if (ready_queue_.size() >= kCamTexPool) ready_queue_.pop_front();
                    ready_queue_.push_back(std::move(frame));
                    queue_cv_.notify_one();
                }
            }
            if (received != AVERROR(EAGAIN) && received != AVERROR_EOF && received != last_decode_error) {
                log_cam_error("avcodec_receive_frame", received);
                last_decode_error = received;
            }
        } while (err == AVERROR(EAGAIN) && !stop_thread_.load());
        av_packet_unref(pkt);
    }
    av_packet_free(&pkt);
}

void CameraSource::pump_uploads() {
    std::unique_lock<std::mutex> lk(queue_mutex_);
    int uploaded = 0;
    while (!ready_queue_.empty() && uploaded < 2) {
        DecodedFrame& f = ready_queue_.front();
        if (f.width <= 0 || f.height <= 0 ||
            f.pixels.size() < (size_t)f.width * f.height * 3) {
            ready_queue_.pop_front();
            continue;
        }

        GLuint tex = tex_pool_[tex_next_];
        glBindTexture(GL_TEXTURE_2D, tex);
        glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
        if (tex_w_[tex_next_] == f.width && tex_h_[tex_next_] == f.height) {
            glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0,
                            f.width, f.height, GL_RGB, GL_UNSIGNED_BYTE,
                            f.pixels.data());
        } else {
            glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB, f.width, f.height, 0,
                         GL_RGB, GL_UNSIGNED_BYTE, f.pixels.data());
            tex_w_[tex_next_] = f.width;
            tex_h_[tex_next_] = f.height;
        }
        glPixelStorei(GL_UNPACK_ALIGNMENT, 4);
        colors_ = f.colors;
        tex_next_ = (tex_next_ + 1) % kCamTexPool;
        if (tex_ready_count_ < kCamTexPool) tex_ready_count_++;
        ready_queue_.pop_front();
        uploaded++;
    }
    glBindTexture(GL_TEXTURE_2D, 0);
    lk.unlock();
    queue_cv_.notify_all();
}

GLuint CameraSource::get_random_frame(int, int, int* ow, int* oh) {
    if (tex_ready_count_ == 0) return 0;
    int idx = (tex_next_ - 1 + kCamTexPool) % kCamTexPool;
    if (ow) *ow = tex_w_[idx];
    if (oh) *oh = tex_h_[idx];
    return tex_pool_[idx];
}

GLuint CameraSource::get_sequential_frame(int, int, int* ow, int* oh) {
    if (tex_ready_count_ == 0) return 0;
    int idx = (tex_next_ - 1 + kCamTexPool) % kCamTexPool;
    if (ow) *ow = tex_w_[idx];
    if (oh) *oh = tex_h_[idx];
    return tex_pool_[idx];
}
