#pragma once
#include "frame_source.h"
#include <glad/glad.h>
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
}

static constexpr int kTexPoolSize  = 12;

struct DecodedFrame {
    std::vector<uint8_t> pixels;
    int width  = 0;
    int height = 0;
};

// JPEG-сжатый кадр для scrub cache. ~100-150KB вместо ~2.7MB на кадр.
struct CompressedFrame {
    std::vector<uint8_t> jpeg;   // JPEG-данные в памяти
    int width  = 0;
    int height = 0;
};

class VideoSource : public IFrameSource {
public:
    explicit VideoSource(const std::string& path);
    ~VideoSource();

    bool is_open()              const override { return open_; }
    const std::string& label()  const override { return path_; }
    SourceKind kind()           const override { return SourceKind::Video; }
    int native_width()          const override { return src_w_; }
    int native_height()         const override { return src_h_; }

    GLuint get_random_frame(int target_w, int target_h, int* out_w = nullptr, int* out_h = nullptr) override;
    GLuint get_sequential_frame(int target_w, int target_h, int* out_w = nullptr, int* out_h = nullptr) override;

    void pump_uploads() override;

private:
    void decode_thread_fn();
    bool open_decoder();
    void close_decoder();
    bool decode_next(DecodedFrame& out, int w, int h);
    void seek_random();

    std::string path_;
    bool        open_ = false;

    // Хендлы FFmpeg
    AVFormatContext* fmt_ctx_   = nullptr;
    AVCodecContext*  codec_ctx_ = nullptr;
    SwsContext*      sws_ctx_   = nullptr;
    AVFrame*         av_frame_  = nullptr;
    AVFrame*         rgb_frame_ = nullptr;
    int              video_stream_idx_ = -1;
    int64_t          duration_ts_      = 0;
    int              src_w_ = 0, src_h_ = 0;   // нативные размеры видео
    int              dec_w_ = 0, dec_h_ = 0;   // размеры декодирования (с ограничением сверху)
    double           src_fps_ = 30.0;          // нативный fps (задает темп заливки на GPU)
    double           last_upload_time_ = 0.0;  // glfwGetTime() последней заливки на GPU
public:
    // Счетчик циклов: растет каждый раз, когда декодер прыгает обратно в начало.
    // VideoPool читает его, чтобы продвигать round-robin между источниками.
    int              loop_count() const override { return loop_count_; }
    double           native_fps()  const { return src_fps_; }

    // Просит поток декодера прыгнуть на случайную позицию. Возвращается
    // сразу же (неблокирующий вызов). Пул использует это на cut-событиях,
    // чтобы каждый cut попадал в другую часть видео - визуально отклик
    // укладывается в 1 render-кадр, потому что get_random_frame до завершения
    // seek все еще отдает закэшированную текстуру.
    void             request_seek_random() override { seek_request_.store(true); queue_cv_.notify_all(); }

    int    scrub_frame_count() const override { return scrub_total_.load(std::memory_order_acquire); }
    GLuint upload_scrub_frame(int index, int* ow = nullptr, int* oh = nullptr) override;
private:
    std::atomic<int>  loop_count_{0};
    std::atomic<bool> seek_request_{false};

    // Пул GL-текстур - размеры хранятся отдельно на каждый слот, потому что
    // декодирование идет в нативном разрешении (оно может отличаться между
    // кадрами, если когда-нибудь начнем кэшировать кадры разного размера).
    GLuint tex_pool_[kTexPoolSize] = {};
    int    tex_w_[kTexPoolSize] = {};
    int    tex_h_[kTexPoolSize] = {};
    int    tex_next_        = 0;
    int    tex_ready_count_ = 0;
    int    seq_idx_         = 0;

    // Фоновый поток декодирования
    std::thread              decode_thread_;
    std::atomic<bool>        stop_thread_{false};
    std::mutex               queue_mutex_;
    std::condition_variable  queue_cv_;
    std::deque<DecodedFrame> ready_queue_;  // CPU-кадры, ждущие заливки на GPU
    int target_w_ = 1280, target_h_ = 720;

    // Scrub cache: ВСЕ кадры видео, сжатые JPEG в RAM.
    // 30 сек 720p@30fps ≈ 900 кадров × ~130KB ≈ 117MB (вместо 2.4GB сырых).
    // std::deque не инвалидирует ссылки при push_back — render-поток безопасно
    // читает по индексу < scrub_total_ пока decode-поток добавляет новые.
    std::deque<CompressedFrame> scrub_frames_;
    std::atomic<int>         scrub_total_{0};   // кол-во валидных кадров
    std::atomic<bool>        scrub_full_{false}; // true = первый проход завершён
    GLuint                   scrub_tex_ = 0;
    int                      scrub_tex_w_ = 0, scrub_tex_h_ = 0;
};
