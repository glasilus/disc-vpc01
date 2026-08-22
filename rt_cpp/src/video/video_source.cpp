#include "video_source.h"
#include <GLFW/glfw3.h>
#include <algorithm>
#include <cstdlib>
#include <cstring>
#include <cstdio>
#include <stdexcept>
#include <chrono>
#include <thread>
#include <vector>
#include <stb_image.h>
#define STB_IMAGE_WRITE_IMPLEMENTATION
#include <stb_image_write.h>

extern "C" {
#include <libavutil/error.h>
#include <libavutil/log.h>
}

// Callback для stbi_write_jpg_to_func — пишет JPEG в std::vector<uint8_t>.
static void jpeg_write_vec(void* ctx, void* data, int size) {
    auto* v = static_cast<std::vector<uint8_t>*>(ctx);
    auto* p = static_cast<const uint8_t*>(data);
    v->insert(v->end(), p, p + size);
}

static void log_av_error(const char* where, int err) {
    char buf[256] = {};
    av_strerror(err, buf, sizeof(buf));
    fprintf(stderr, "[video] %s failed (%d): %s\n", where, err, buf);
}

VideoSource::VideoSource(const std::string& path) : path_(path) {
    fprintf(stderr, "[video] VideoSource ctor: %s\n", path.c_str());

    // Создаем GL-текстуры (вызывать обязательно из render-потока)
    glGenTextures(kTexPoolSize, tex_pool_);
    for (int i = 0; i < kTexPoolSize; ++i) {
        glBindTexture(GL_TEXTURE_2D, tex_pool_[i]);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    }
    glBindTexture(GL_TEXTURE_2D, 0);

    // Текстура для scrub mode (одна, переиспользуется)
    glGenTextures(1, &scrub_tex_);
    glBindTexture(GL_TEXTURE_2D, scrub_tex_);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glBindTexture(GL_TEXTURE_2D, 0);

    open_ = open_decoder();
    if (!open_) { fprintf(stderr, "[video] open_decoder failed for %s\n", path.c_str()); return; }

    // Запускаем фоновый поток декодирования
    fprintf(stderr, "[video] launching decode thread for %s\n", path.c_str());
    decode_thread_ = std::thread(&VideoSource::decode_thread_fn, this);
}

VideoSource::~VideoSource() {
    stop_thread_.store(true);
    queue_cv_.notify_all();
    if (decode_thread_.joinable()) decode_thread_.join();
    scrub_stop_.store(true);
    if (scrub_thread_.joinable()) scrub_thread_.join();
    close_decoder();
    glDeleteTextures(kTexPoolSize, tex_pool_);
    if (scrub_tex_) glDeleteTextures(1, &scrub_tex_);
}

bool VideoSource::open_decoder() {
    fmt_ctx_ = nullptr;
    // ВАЖНО: path_ обязан быть UTF-8. На Windows FFmpeg разбирает UTF-8 пути
    // через wchar-хелперы avutil; ANSI-пути (CP1251 и т.п.) молча ломаются.
    int err = avformat_open_input(&fmt_ctx_, path_.c_str(), nullptr, nullptr);
    if (err < 0) { log_av_error("avformat_open_input", err); return false; }

    err = avformat_find_stream_info(fmt_ctx_, nullptr);
    if (err < 0) { log_av_error("avformat_find_stream_info", err); return false; }

    video_stream_idx_ = av_find_best_stream(fmt_ctx_, AVMEDIA_TYPE_VIDEO, -1, -1, nullptr, 0);
    if (video_stream_idx_ < 0) {
        fprintf(stderr, "[video] no video stream in %s\n", path_.c_str());
        return false;
    }

    AVStream* stream = fmt_ctx_->streams[video_stream_idx_];
    duration_ts_     = fmt_ctx_->duration;
    src_w_           = stream->codecpar->width;
    src_h_           = stream->codecpar->height;

    // Частота кадров: нужен avg_frame_rate. Если он нулевой, откатываемся на
    // r_frame_rate (для VFR-источников он может врать, но хотя бы не ноль).
    AVRational fr = stream->avg_frame_rate;
    if (fr.num <= 0 || fr.den <= 0) fr = stream->r_frame_rate;
    src_fps_ = (fr.num > 0 && fr.den > 0) ? av_q2d(fr) : 30.0;
    if (src_fps_ < 1.0 || src_fps_ > 240.0) src_fps_ = 30.0;

    const AVCodec* codec = avcodec_find_decoder(stream->codecpar->codec_id);
    if (!codec) {
        fprintf(stderr, "[video] no decoder for codec in %s\n", path_.c_str());
        return false;
    }

    codec_ctx_ = avcodec_alloc_context3(codec);
    avcodec_parameters_to_context(codec_ctx_, stream->codecpar);
    codec_ctx_->thread_count = 2;
    err = avcodec_open2(codec_ctx_, codec, nullptr);
    if (err < 0) { log_av_error("avcodec_open2", err); return false; }

    av_frame_  = av_frame_alloc();
    rgb_frame_ = av_frame_alloc();
    fprintf(stderr, "[video] opened %s (%dx%d)\n", path_.c_str(), src_w_, src_h_);
    return true;
}

void VideoSource::close_decoder() {
    if (sws_ctx_)   { sws_freeContext(sws_ctx_); sws_ctx_ = nullptr; }
    if (av_frame_)  { av_frame_free(&av_frame_); }
    if (rgb_frame_) { av_frame_free(&rgb_frame_); }
    if (codec_ctx_) { avcodec_free_context(&codec_ctx_); }
    if (fmt_ctx_)   { avformat_close_input(&fmt_ctx_); }
}

void VideoSource::seek_random() {
    if (!fmt_ctx_ || duration_ts_ <= 0) return;
    int64_t ts = (int64_t)((double)rand() / RAND_MAX * duration_ts_);
    av_seek_frame(fmt_ctx_, -1, ts, AVSEEK_FLAG_BACKWARD);
    avcodec_flush_buffers(codec_ctx_);
}

bool VideoSource::decode_next(DecodedFrame& out, int /*w*/, int /*h*/) {
    // Ограничиваем разрешение декодирования, иначе 4K-видео сожрет гигабайты
    // RAM при умножении на пул из 30 кадров (4K × 30 ≈ 720 МБ). 1920×1080
    // с запасом хватает под любой канвас, который мы показываем, а эффекты
    // все равно работают уже на канвасе.
    constexpr int kMaxW = 1920, kMaxH = 1080;
    const int nw_src = codec_ctx_->width, nh_src = codec_ctx_->height;
    int tw = nw_src, th = nh_src;
    if (tw > kMaxW || th > kMaxH) {
        float s = std::min((float)kMaxW / tw, (float)kMaxH / th);
        tw = std::max(2, (int)(tw * s) & ~1);   // sws не любит нечетные размеры
        th = std::max(2, (int)(th * s) & ~1);
    }

    if (!sws_ctx_) {
        sws_ctx_ = sws_getContext(
            nw_src, nh_src, codec_ctx_->pix_fmt,
            tw,     th,     AV_PIX_FMT_RGB24,
            SWS_BILINEAR, nullptr, nullptr, nullptr);
        dec_w_ = tw; dec_h_ = th;
    }
    if (!sws_ctx_) return false;

    out.width  = dec_w_;
    out.height = dec_h_;
    out.pixels.resize((size_t)dec_w_ * dec_h_ * 3);

    uint8_t* dst_data[4]    = { out.pixels.data(), nullptr, nullptr, nullptr };
    int      dst_linesize[4] = { dec_w_ * 3, 0, 0, 0 };

    AVPacket* pkt = av_packet_alloc();
    bool got_frame = false;
    int  tries = 0;

    while (!got_frame && tries < 500) {
        if (av_read_frame(fmt_ctx_, pkt) < 0) {
            // Конец файла - зацикливаем сначала
            av_seek_frame(fmt_ctx_, video_stream_idx_, 0, AVSEEK_FLAG_BACKWARD);
            avcodec_flush_buffers(codec_ctx_);
            loop_count_.fetch_add(1, std::memory_order_relaxed);
            av_packet_free(&pkt);
            pkt = av_packet_alloc();
            tries++;
            continue;
        }
        if (pkt->stream_index != video_stream_idx_) {
            av_packet_unref(pkt);
            tries++;
            continue;
        }
        if (avcodec_send_packet(codec_ctx_, pkt) == 0) {
            if (avcodec_receive_frame(codec_ctx_, av_frame_) == 0) {
                sws_scale(sws_ctx_,
                    av_frame_->data, av_frame_->linesize, 0, nh_src,
                    dst_data, dst_linesize);
                got_frame = true;
            }
        }
        av_packet_unref(pkt);
        tries++;
    }
    av_packet_free(&pkt);
    return got_frame;
}

void VideoSource::decode_thread_fn() {
    while (!stop_thread_.load()) {
        // Обрабатываем запрос на seek в начале итерации, чтобы он вытеснял
        // любое незавершенное декодирование. Уже готовые кадры в очереди
        // выбрасываем - они относятся к СТАРОЙ позиции и проиграются поверх cut'а.
        if (seek_request_.exchange(false)) {
            seek_random();
            std::lock_guard<std::mutex> lk(queue_mutex_);
            ready_queue_.clear();
            // Заставляем pump_uploads залить кадры без ожидания темпа, чтобы
            // новые кадры после seek попали на экран уже на следующем render-тике.
            last_upload_time_ = 0.0;
        }

        {
            std::unique_lock<std::mutex> lk(queue_mutex_);
            queue_cv_.wait(lk, [&]{
                return stop_thread_.load() || seek_request_.load() ||
                       (int)ready_queue_.size() < kTexPoolSize;
            });
        }
        if (stop_thread_.load()) break;
        if (seek_request_.load()) continue;  // перезапускаем итерацию ради обработки seek

        DecodedFrame frame;
        if (decode_next(frame, 0, 0)) {
            // Scrub-кеш этот поток НЕ трогает: он постоянно прыгает по
            // request_seek_random(), и кадры шли бы вразнобой. Кеш строит
            // отдельный линейный декодер - см. scrub_thread_fn().
            std::lock_guard<std::mutex> lk(queue_mutex_);
            ready_queue_.push_back(std::move(frame));
            queue_cv_.notify_one();
        }
    }
}

void VideoSource::pump_uploads() {
    // Задаем темп заливки на GPU по нативному FPS источника. Без этого
    // ограничения render-цикл вычерпывал бы очередь декодированных кадров
    // со своей скоростью (~60 Гц), проигрывая 30-fps видео вдвое быстрее.
    // Поток декодера сам блокируется, когда очередь заполнена, так что
    // CPU/RAM остаются в разумных пределах.
    const double now      = glfwGetTime();
    const double interval = 1.0 / std::max(1.0, src_fps_);
    if (last_upload_time_ == 0.0) last_upload_time_ = now;
    double behind = now - last_upload_time_;
    int budget = (int)(behind / interval);
    if (budget <= 0) return;
    if (budget > 3) budget = 3;   // ограничиваем догон, чтобы не было рывка кадров
    last_upload_time_ += budget * interval;

    std::unique_lock<std::mutex> lk(queue_mutex_);
    int uploaded = 0;
    while (!ready_queue_.empty() && uploaded < budget) {
        DecodedFrame& f = ready_queue_.front();

        // Подстраховка: не отдаем в glTexImage2D нулевые/отрицательные размеры
        // или буфер меньше ожидаемого w*h*3. Битый DecodedFrame здесь может
        // уронить GL-драйвер на некоторых видеокартах.
        if (f.width <= 0 || f.height <= 0 ||
            f.pixels.size() < (size_t)f.width * f.height * 3) {
            fprintf(stderr, "[video] skipping bad frame: %dx%d buf=%zu\n",
                    f.width, f.height, f.pixels.size());
            ready_queue_.pop_front();
            continue;
        }

        GLuint tex = tex_pool_[tex_next_];
        glBindTexture(GL_TEXTURE_2D, tex);
        // Строки RGB произвольной ширины не обязаны быть выровнены по 4 байта - сообщаем GL.
        glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
        // После того как слот один раз заполнен кадром, последующие заливки
        // того же размера идут через glTexSubImage2D - он просто перезаписывает
        // пиксели в уже выделенном хранилище. glTexImage2D при каждом вызове
        // заново выделяет память на GPU, фрагментируя ее в драйвере и подсаживая
        // render-цикл на слабом железе.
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
        if (tex_ready_count_ == 0) {
            fprintf(stderr, "[video] first GPU upload: %dx%d (path=%s)\n",
                    f.width, f.height, path_.c_str());
        }
        tex_next_ = (tex_next_ + 1) % kTexPoolSize;
        if (tex_ready_count_ < kTexPoolSize) tex_ready_count_++;
        ready_queue_.pop_front();
        uploaded++;
    }
    glBindTexture(GL_TEXTURE_2D, 0);
    lk.unlock();
    queue_cv_.notify_all();
}

GLuint VideoSource::get_random_frame(int /*w*/, int /*h*/, int* out_w, int* out_h) {
    pump_uploads();
    if (tex_ready_count_ == 0) return 0;
    int idx = rand() % tex_ready_count_;
    if (out_w) *out_w = tex_w_[idx];
    if (out_h) *out_h = tex_h_[idx];
    return tex_pool_[idx];
}

GLuint VideoSource::get_sequential_frame(int /*w*/, int /*h*/, int* out_w, int* out_h) {
    pump_uploads();
    if (tex_ready_count_ == 0) return 0;
    // Показываем самый свежий залитый слот. pump_uploads сама ограничена
    // темпом src_fps_, так что воспроизведение идет на нативной скорости
    // независимо от FPS рендера. Индексация seq_idx_ по темпу рендера
    // давала двойную скорость - 12-слотовый пул прокручивался быстрее,
    // чем успевали появляться новые кадры.
    int idx = (tex_next_ - 1 + kTexPoolSize) % kTexPoolSize;
    if (out_w) *out_w = tex_w_[idx];
    if (out_h) *out_h = tex_h_[idx];
    return tex_pool_[idx];
}

void VideoSource::ensure_scrub_cache() const {
    bool expected = false;
    if (!scrub_started_.compare_exchange_strong(expected, true)) return;
    auto* self = const_cast<VideoSource*>(this);
    self->scrub_thread_ = std::thread(&VideoSource::scrub_thread_fn, self);
}

// Строит scrub-кеш собственным декодером: открывает файл заново и проходит его
// ЛИНЕЙНО от начала до EOF. Не зависит от playback-декодера (тот прыгает по
// seek'ам в Cut-режиме) и не ограничен темпом воспроизведения.
void VideoSource::scrub_thread_fn() {
    AVFormatContext* fc  = nullptr;
    AVCodecContext*  cc  = nullptr;
    SwsContext*      sws = nullptr;
    AVFrame*         fr  = nullptr;
    AVPacket*        pkt = nullptr;
    int              vsi = -1;

    auto cleanup = [&]{
        if (sws) sws_freeContext(sws);
        if (fr)  av_frame_free(&fr);
        if (pkt) av_packet_free(&pkt);
        if (cc)  avcodec_free_context(&cc);
        if (fc)  avformat_close_input(&fc);
    };

    if (avformat_open_input(&fc, path_.c_str(), nullptr, nullptr) < 0) { cleanup(); return; }
    if (avformat_find_stream_info(fc, nullptr) < 0)                    { cleanup(); return; }
    vsi = av_find_best_stream(fc, AVMEDIA_TYPE_VIDEO, -1, -1, nullptr, 0);
    if (vsi < 0) { cleanup(); return; }

    AVStream* st = fc->streams[vsi];
    const AVCodec* codec = avcodec_find_decoder(st->codecpar->codec_id);
    if (!codec) { cleanup(); return; }

    cc = avcodec_alloc_context3(codec);
    avcodec_parameters_to_context(cc, st->codecpar);
    cc->thread_count = 1;   // кеш строится в фоне - не отнимаем ядра у playback
    if (avcodec_open2(cc, codec, nullptr) < 0) { cleanup(); return; }

    // Кеш держим не крупнее 720p: он всё равно уходит в JPEG, а на слабой
    // машине с 4 ГБ RAM разница между 720p и 1080p - это сотни мегабайт.
    constexpr int kCacheMaxW = 1280, kCacheMaxH = 720;
    int cw = cc->width, ch = cc->height;
    if (cw <= 0 || ch <= 0) { cleanup(); return; }
    if (cw > kCacheMaxW || ch > kCacheMaxH) {
        float s = std::min((float)kCacheMaxW / cw, (float)kCacheMaxH / ch);
        cw = std::max(2, (int)(cw * s) & ~1);
        ch = std::max(2, (int)(ch * s) & ~1);
    }

    // sws создаём лениво по формату ПЕРВОГО декодированного кадра: до декода
    // cc->pix_fmt у части кодеков ещё AV_PIX_FMT_NONE.
    fr  = av_frame_alloc();
    pkt = av_packet_alloc();
    std::vector<uint8_t> rgb((size_t)cw * ch * 3);
    uint8_t* dst[4]  = { rgb.data(), nullptr, nullptr, nullptr };
    int      dstls[4] = { cw * 3, 0, 0, 0 };

    fprintf(stderr, "[scrub] building cache for %s (%dx%d)\n", path_.c_str(), cw, ch);

    while (!scrub_stop_.load(std::memory_order_relaxed)) {
        if (av_read_frame(fc, pkt) < 0) break;             // EOF - весь файл пройден
        if (pkt->stream_index != vsi) { av_packet_unref(pkt); continue; }

        if (avcodec_send_packet(cc, pkt) == 0) {
            while (avcodec_receive_frame(cc, fr) == 0) {
                if (!sws) {
                    sws = sws_getContext(fr->width, fr->height, (AVPixelFormat)fr->format,
                                         cw, ch, AV_PIX_FMT_RGB24,
                                         SWS_BILINEAR, nullptr, nullptr, nullptr);
                    if (!sws) { av_packet_unref(pkt); cleanup(); return; }
                }
                sws_scale(sws, fr->data, fr->linesize, 0, fr->height, dst, dstls);
                try {
                    CompressedFrame cf;
                    cf.width = cw; cf.height = ch;
                    cf.jpeg.reserve((size_t)cw * ch / 8);
                    stbi_write_jpg_to_func(jpeg_write_vec, &cf.jpeg, cw, ch, 3, rgb.data(), 85);
                    if (!cf.jpeg.empty()) {
                        size_t n;
                        {
                            std::lock_guard<std::mutex> lk(scrub_mutex_);
                            scrub_frames_.push_back(std::move(cf));
                            n = scrub_frames_.size();
                        }
                        scrub_total_.store((int)n, std::memory_order_release);
                    }
                } catch (const std::bad_alloc&) {
                    fprintf(stderr, "[scrub] OOM at %d frames, cache truncated\n",
                            scrub_total_.load(std::memory_order_relaxed));
                    av_packet_unref(pkt);
                    scrub_full_.store(true, std::memory_order_release);
                    cleanup();
                    return;
                }
            }
        }
        av_packet_unref(pkt);
        // Небольшая уступка планировщику: на двухъядерном ноуте построение кеша
        // на полной скорости заметно дёргает живую картинку.
        std::this_thread::sleep_for(std::chrono::milliseconds(2));
    }

    scrub_full_.store(true, std::memory_order_release);
    fprintf(stderr, "[scrub] cache complete: %d frames\n",
            scrub_total_.load(std::memory_order_relaxed));
    cleanup();
}

GLuint VideoSource::upload_scrub_frame(int index, int* ow, int* oh) {
    ensure_scrub_cache();
    int cnt = scrub_total_.load(std::memory_order_acquire);
    if (cnt == 0 || index < 0 || index >= cnt) return 0;

    // Под локом только берём адрес элемента: deque гарантирует, что уже
    // вставленные элементы не переезжают, а стирания мы не делаем никогда,
    // поэтому указатель остаётся валидным и после разблокировки.
    const CompressedFrame* cf = nullptr;
    {
        std::lock_guard<std::mutex> lk(scrub_mutex_);
        if (index >= (int)scrub_frames_.size()) return 0;
        cf = &scrub_frames_[index];
    }
    if (cf->width <= 0 || cf->height <= 0 || cf->jpeg.empty()) return 0;

    // Декодируем JPEG из RAM обратно в RGB (~1мс на кадр)
    int jw = 0, jh = 0, jc = 0;
    unsigned char* px = stbi_load_from_memory(
        cf->jpeg.data(), (int)cf->jpeg.size(), &jw, &jh, &jc, 3);
    if (!px || jw <= 0 || jh <= 0) { if (px) stbi_image_free(px); return 0; }

    glBindTexture(GL_TEXTURE_2D, scrub_tex_);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
    if (scrub_tex_w_ == jw && scrub_tex_h_ == jh) {
        glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0,
                        jw, jh, GL_RGB, GL_UNSIGNED_BYTE, px);
    } else {
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB, jw, jh, 0,
                     GL_RGB, GL_UNSIGNED_BYTE, px);
        scrub_tex_w_ = jw;
        scrub_tex_h_ = jh;
    }
    glPixelStorei(GL_UNPACK_ALIGNMENT, 4);
    glBindTexture(GL_TEXTURE_2D, 0);
    stbi_image_free(px);

    if (ow) *ow = jw;
    if (oh) *oh = jh;
    return scrub_tex_;
}
