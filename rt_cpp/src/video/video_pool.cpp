#include "video_pool.h"
#include "video_source.h"
#include "image_source.h"
#include "camera_source.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>

void VideoPool::add_source(const std::string& path) {
    if (std::find(paths_.begin(), paths_.end(), path) != paths_.end()) return;
    auto src = std::make_unique<VideoSource>(path);
    if (src->is_open()) {
        paths_.push_back(path);
        sources_.push_back(std::move(src));
    } else {
        fprintf(stderr, "[pool] failed to open: %s\n", path.c_str());
    }
}

void VideoPool::add_image(const std::string& path) {
    if (std::find(paths_.begin(), paths_.end(), path) != paths_.end()) return;
    auto src = std::make_unique<ImageSource>(path);
    if (src->is_open()) {
        paths_.push_back(path);
        sources_.push_back(std::move(src));
    } else {
        fprintf(stderr, "[pool] failed to open image: %s\n", path.c_str());
    }
}

void VideoPool::add_camera(int device_index) {
    auto src = std::make_unique<CameraSource>(device_index);
    if (src->is_open()) {
        paths_.push_back(src->label());
        sources_.push_back(std::move(src));
    } else {
        fprintf(stderr, "[pool] failed to open camera #%d\n", device_index);
    }
}

void VideoPool::add_frame_source(std::unique_ptr<IFrameSource> src, const std::string& display_label) {
    if (!src || !src->is_open()) return;
    paths_.push_back(display_label);
    sources_.push_back(std::move(src));
}

void VideoPool::clear() {
    sources_.clear();
    paths_.clear();
    round_robin_      = 0;
    rr_loop_baseline_ = 0;
    rr_hold_frames_   = 0;
    active_idx_       = -1;
}

void VideoPool::set_active(int idx) {
    if (idx < 0 || idx >= (int)sources_.size()) {
        active_idx_ = -1;
        // Сбрасываем baseline, чтобы после снятия фокуса воспроизведение
        // продолжилось с текущего источника, а не прыгнуло по устаревшему счетчику циклов.
        if (!sources_.empty() && round_robin_ < (int)sources_.size()) {
            rr_loop_baseline_ = sources_[round_robin_]->loop_count();
        }
    } else {
        active_idx_ = idx;
    }
}

void VideoPool::pump_uploads() {
    for (auto& s : sources_) s->pump_uploads();
}

GLuint VideoPool::get_random_frame(int w, int h, int* out_w, int* out_h) {
    if (sources_.empty()) return 0;
    int idx = (active_idx_ >= 0 && active_idx_ < (int)sources_.size())
            ? active_idx_
            : rand() % (int)sources_.size();
    // Гибридный cut: мгновенная смена картинки идет через пул закэшированных
    // текстур (задержка в 1 render-кадр), а настоящий переход на другую часть
    // видео докатывается чуть позже через фоновый seek. Seek неблокирующий,
    // так что render-поток не подвисает.
    sources_[idx]->request_seek_random();
    return sources_[idx]->get_random_frame(w, h, out_w, out_h);
}

GLuint VideoPool::get_sequential_frame(int w, int h, int* out_w, int* out_h) {
    if (sources_.empty()) return 0;
    int idx;
    if (active_idx_ >= 0 && active_idx_ < (int)sources_.size()) {
        idx = active_idx_;
    } else {
        if (round_robin_ >= (int)sources_.size()) round_robin_ = 0;
        idx = round_robin_;
        bool advance = false;
        SourceKind k = sources_[idx]->kind();
        if (k == SourceKind::Video) {
            int live_loops = sources_[idx]->loop_count();
            if (live_loops > rr_loop_baseline_) advance = true;
        } else {
            // Картинки и камеры не лупятся — держим их фиксированное время
            // (~5 с при 60 fps), потом переключаемся.
            rr_hold_frames_++;
            if (rr_hold_frames_ > 300) advance = true;
        }
        if (advance) {
            round_robin_      = (round_robin_ + 1) % (int)sources_.size();
            idx               = round_robin_;
            rr_loop_baseline_ = sources_[idx]->loop_count();
            rr_hold_frames_   = 0;
        }
    }
    return sources_[idx]->get_sequential_frame(w, h, out_w, out_h);
}

GLuint VideoPool::get_cut_frame(bool trigger_cut, int w, int h, int* out_w, int* out_h) {
    if (sources_.empty()) return 0;

    int idx;
    if (active_idx_ >= 0 && active_idx_ < (int)sources_.size()) {
        idx = active_idx_;
    } else {
        if (cut_source_idx_ < 0 || cut_source_idx_ >= (int)sources_.size()) {
            cut_source_idx_ = 0;
        }
        idx = cut_source_idx_;
    }

    if (trigger_cut) {
        if (active_idx_ < 0) {
            int pool_size = (int)sources_.size();
            if (pool_size > 1) {
                int next_idx = cut_source_idx_;
                while (next_idx == cut_source_idx_) {
                    next_idx = rand() % pool_size;
                }
                cut_source_idx_ = next_idx;
                idx = cut_source_idx_;
            } else {
                cut_source_idx_ = 0;
                idx = 0;
            }
        }
        sources_[idx]->request_seek_random();
        return sources_[idx]->get_random_frame(w, h, out_w, out_h);
    } else {
        return sources_[idx]->get_sequential_frame(w, h, out_w, out_h);
    }
}
