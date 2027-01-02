#pragma once
#include "frame_source.h"
#include "chroma_key.h"
#include <string>
#include <vector>
#include <thread>
#include <mutex>
#include <condition_variable>
#include <atomic>
#include <deque>

extern "C" {
#include <libavcodec/avcodec.h>
#include <libavformat/avformat.h>
#include <libswscale/swscale.h>
#include <libavdevice/avdevice.h>
}

struct CameraInfo {
    int         index;
    std::string name;
};

std::vector<CameraInfo> enumerate_cameras();

class CameraSource : public IFrameSource {
public:
    explicit CameraSource(int device_index);
    ~CameraSource() override;

    bool               is_open()       const override { return open_; }
    bool               is_ready()      const { return ready_.load() && open_.load(); }
    const KeyColors& colors() const { return colors_; }
    const std::string& label()         const override { return label_; }
    SourceKind         kind()          const override { return SourceKind::Camera; }
    int                native_width()  const override { return src_w_; }
    int                native_height() const override { return src_h_; }

    void   pump_uploads() override;
    GLuint get_random_frame(int, int, int* ow = nullptr, int* oh = nullptr) override;
    GLuint get_sequential_frame(int, int, int* ow = nullptr, int* oh = nullptr) override;

private:
    struct DecodedFrame {
        std::vector<uint8_t> pixels;
        int width  = 0;
        int height = 0;
        KeyColors colors{};
    };

    void capture_thread_fn();
    bool open_device(int device_index);

    std::string label_;
    std::atomic<bool> open_{true};
    std::atomic<bool> ready_{false};
    std::atomic<int> src_w_{0}, src_h_{0};

    AVFormatContext* fmt_ctx_  = nullptr;
    AVCodecContext*  codec_ctx_ = nullptr;
    SwsContext*      sws_ctx_  = nullptr;
    AVFrame*         av_frame_  = nullptr;
    int              video_stream_idx_ = -1;

    static constexpr int kCamTexPool = 4;
    GLuint tex_pool_[kCamTexPool] = {};
    int    tex_w_[kCamTexPool]    = {};
    int    tex_h_[kCamTexPool]    = {};
    int    tex_next_       = 0;
    int    tex_ready_count_ = 0;
    KeyColors colors_{{{0.f, 255.f, 0.f}, {0.f, 255.f, 0.f}}};

    std::thread              capture_thread_;
    std::atomic<bool>        stop_thread_{false};
    std::mutex               queue_mutex_;
    std::condition_variable  queue_cv_;
    std::deque<DecodedFrame> ready_queue_;
};
