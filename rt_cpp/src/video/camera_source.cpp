#include "camera_source.h"
#include <cstdio>
#include <cstring>
#include <algorithm>
#include <chrono>
#include <thread>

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
    if (index >= 0 && index < (int)cams.size())
        return "video=" + cams[index].name;
    return "video=0";
}

static const char* camera_format() { return "dshow"; }

#elif defined(__APPLE__)

std::vector<CameraInfo> enumerate_cameras() {
    // AVFoundation камеры перечисляются через FFmpeg avfoundation input;
    // для простоты отдаём дефолтные индексы.
    return {{0, "Default Camera"}};
}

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

    open_ = open_device(device_index);
    if (!open_) {
        fprintf(stderr, "[camera] failed to open device #%d\n", device_index);
        return;
    }

    auto cams = enumerate_cameras();
    if (device_index >= 0 && device_index < (int)cams.size())
        label_ = "[CAM] " + cams[device_index].name;
    else
        label_ = "[CAM] #" + std::to_string(device_index);

    capture_thread_ = std::thread(&CameraSource::capture_thread_fn, this);
}

CameraSource::~CameraSource() {
    stop_thread_.store(true);
    queue_cv_.notify_all();
    if (capture_thread_.joinable()) capture_thread_.join();

    if (sws_ctx_)   sws_freeContext(sws_ctx_);
    if (av_frame_)  av_frame_free(&av_frame_);
    if (codec_ctx_) avcodec_free_context(&codec_ctx_);
    if (fmt_ctx_)   avformat_close_input(&fmt_ctx_);
    glDeleteTextures(kCamTexPool, tex_pool_);
}

bool CameraSource::open_device(int device_index) {
    const AVInputFormat* ifmt = av_find_input_format(camera_format());
    if (!ifmt) {
        fprintf(stderr, "[camera] input format '%s' not available\n", camera_format());
        return false;
    }

    std::string url = camera_url(device_index);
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

    int err = -1;
    for (const Attempt& a : kAttempts) {
        AVDictionary* opts = nullptr;
        if (a.size) av_dict_set(&opts, "video_size", a.size, 0);
        if (a.fps)  av_dict_set(&opts, "framerate",  a.fps,  0);
        // На Windows dshow умеет отдавать MJPEG - без этого часть камер
        // не выдаёт HD-режимы вовсе.
#if defined(_WIN32)
        av_dict_set(&opts, "rtbufsize", "64M", 0);
#endif
        fmt_ctx_ = nullptr;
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
    avcodec_parameters_to_context(codec_ctx_, stream->codecpar);
    codec_ctx_->thread_count = 2;

    err = avcodec_open2(codec_ctx_, codec, nullptr);
    if (err < 0) { log_cam_error("avcodec_open2", err); return false; }

    av_frame_ = av_frame_alloc();
    fprintf(stderr, "[camera] opened device #%d (%dx%d)\n", device_index, src_w_, src_h_);
    return true;
}

void CameraSource::capture_thread_fn() {
    AVPacket* pkt = av_packet_alloc();

    while (!stop_thread_.load()) {
        {
            std::unique_lock<std::mutex> lk(queue_mutex_);
            queue_cv_.wait(lk, [&]{
                return stop_thread_.load() || (int)ready_queue_.size() < kCamTexPool;
            });
        }
        if (stop_thread_.load()) break;

        if (av_read_frame(fmt_ctx_, pkt) < 0) {
            // Камеру выдернули / поток встал: без паузы этот цикл сожрёт
            // ядро на 100%. 10 мс - незаметно для латентности, но снимает спин.
            av_packet_unref(pkt);
            std::this_thread::sleep_for(std::chrono::milliseconds(10));
            continue;
        }
        if (pkt->stream_index != video_stream_idx_) {
            av_packet_unref(pkt);
            continue;
        }

        if (avcodec_send_packet(codec_ctx_, pkt) == 0) {
            if (avcodec_receive_frame(codec_ctx_, av_frame_) == 0) {
                int tw = av_frame_->width;
                int th = av_frame_->height;
                if (!sws_ctx_) {
                    sws_ctx_ = sws_getContext(
                        tw, th, (AVPixelFormat)av_frame_->format,
                        tw, th, AV_PIX_FMT_RGB24,
                        SWS_BILINEAR, nullptr, nullptr, nullptr);
                }
                if (sws_ctx_) {
                    DecodedFrame frame;
                    frame.width  = tw;
                    frame.height = th;
                    frame.pixels.resize((size_t)tw * th * 3);
                    uint8_t* dst_data[4]     = { frame.pixels.data(), nullptr, nullptr, nullptr };
                    int      dst_linesize[4] = { tw * 3, 0, 0, 0 };
                    sws_scale(sws_ctx_,
                              av_frame_->data, av_frame_->linesize, 0, th,
                              dst_data, dst_linesize);

                    std::lock_guard<std::mutex> lk(queue_mutex_);
                    ready_queue_.push_back(std::move(frame));
                    queue_cv_.notify_one();
                }
            }
        }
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
