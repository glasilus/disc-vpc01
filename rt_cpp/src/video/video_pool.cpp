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
        ids_.push_back(next_id_++);
        muted_.push_back(false);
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
        ids_.push_back(next_id_++);
        muted_.push_back(false);
    } else {
        fprintf(stderr, "[pool] failed to open image: %s\n", path.c_str());
    }
}

void VideoPool::add_camera(int device_index) {
    auto src = camera(device_index);
    if (src) {
        if (std::find(sources_.begin(), sources_.end(), src) != sources_.end()) return;
        paths_.push_back(src->label());
        sources_.push_back(std::move(src));
        ids_.push_back(next_id_++);
        muted_.push_back(false);
    } else {
        fprintf(stderr, "[pool] failed to open camera #%d\n", device_index);
    }
}

std::shared_ptr<CameraSource> VideoPool::camera(int device_index) {
    if (device_index < 0) return {};
    auto& cached = cameras_[device_index];
    if (auto src = cached.lock(); src && src->is_open()) return src;
    auto src = std::make_shared<CameraSource>(device_index);
    if (!src->is_open()) return {};
    cached = src;
    return src;
}

void VideoPool::add_frame_source(std::unique_ptr<IFrameSource> src, const std::string& display_label) {
    if (!src || !src->is_open()) return;
    paths_.push_back(display_label);
    sources_.push_back(std::move(src));
    ids_.push_back(next_id_++);
    muted_.push_back(false);
}

void VideoPool::remove(int idx) {
    if (idx < 0 || idx >= (int)sources_.size()) return;
    ++generation_;
    sources_.erase(sources_.begin() + idx);
    ids_.erase(ids_.begin() + idx);
    paths_.erase(paths_.begin() + idx);
    muted_.erase(muted_.begin() + idx);
    if (active_idx_ == idx)       active_idx_ = -1;
    else if (active_idx_ > idx)   active_idx_--;
    if (cut_source_idx_ > idx) --cut_source_idx_;
    if (round_robin_ > idx) --round_robin_;
    if (cut_source_idx_ >= (int)sources_.size()) cut_source_idx_ = 0;
    if (round_robin_ >= (int)sources_.size())    round_robin_ = 0;
}

void VideoPool::remove_failed_cameras() {
    for (int i = size() - 1; i >= 0; --i)
        if (sources_[i]->kind() == SourceKind::Camera && !sources_[i]->is_open()) remove(i);
}

void VideoPool::move(int from, int to) {
    if (from < 0 || to < 0 || from >= size() || to >= size() || from == to) return;
    auto reorder = [from, to](auto& items) {
        if (from < to)
            std::rotate(items.begin() + from, items.begin() + from + 1, items.begin() + to + 1);
        else
            std::rotate(items.begin() + to, items.begin() + from, items.begin() + from + 1);
    };
    auto index = [from, to](int i) {
        if (i == from) return to;
        if (from < to && i > from && i <= to) return i - 1;
        if (from > to && i >= to && i < from) return i + 1;
        return i;
    };
    reorder(sources_);
    reorder(ids_);
    reorder(paths_);
    reorder(muted_);
    active_idx_ = index(active_idx_);
    cut_source_idx_ = index(cut_source_idx_);
    round_robin_ = index(round_robin_);
}

void VideoPool::clear() {
    ++generation_;
    sources_.clear();
    ids_.clear();
    paths_.clear();
    muted_.clear();
    round_robin_      = 0;
    cut_source_idx_   = 0;
    rr_loop_baseline_ = 0;
    rr_hold_frames_   = 0;
    active_idx_       = -1;
}

int VideoPool::index_of(uint64_t id) const {
    auto it = std::find(ids_.begin(), ids_.end(), id);
    return it == ids_.end() ? -1 : (int)(it - ids_.begin());
}

void VideoPool::set_muted(int idx, bool m) {
    if (idx >= 0 && idx < (int)muted_.size()) muted_[idx] = m;
}

int VideoPool::playable_count() const {
    int c = 0;
    for (int i = 0; i < (int)sources_.size(); i++)
        if (!muted_[i]) c++;
    return c;
}

int VideoPool::pick_random_playable() const {
    int n = playable_count();
    if (n == 0) return -1;
    int pick = rand() % n;
    for (int i = 0; i < (int)sources_.size(); i++) {
        if (muted_[i]) continue;
        if (pick == 0) return i;
        pick--;
    }
    return 0;
}

int VideoPool::next_playable(int from) const {
    int n = (int)sources_.size();
    if (n == 0) return 0;
    for (int step = 1; step <= n; step++) {
        int idx = (from + step) % n;
        if (!muted_[idx]) return idx;
    }
    return from;
}

void VideoPool::set_active(int idx) {
    if (idx < 0 || idx >= (int)sources_.size()) {
        active_idx_ = -1;
        if (!sources_.empty() && round_robin_ < (int)sources_.size()) {
            rr_loop_baseline_ = sources_[round_robin_]->loop_count();
        }
    } else {
        active_idx_ = idx;
    }
}

void VideoPool::pump_uploads(IFrameSource* extra) {
    bool extra_pumped = false;
    for (int i = 0; i < (int)sources_.size(); i++) {
        if (!muted_[i] || i == active_idx_) {
            sources_[i]->pump_uploads();
            if (sources_[i].get() == extra) extra_pumped = true;
        }
    }
    if (extra && !extra_pumped) extra->pump_uploads();
}

GLuint VideoPool::get_random_frame(int w, int h, int* out_w, int* out_h) {
    if (sources_.empty()) return 0;
    int idx;
    if (active_idx_ >= 0 && active_idx_ < (int)sources_.size()) {
        idx = active_idx_;
    } else {
        idx = pick_random_playable();
        if (idx < 0) return 0;
    }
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
        if (muted_[round_robin_]) {
            round_robin_ = next_playable(round_robin_);
            rr_loop_baseline_ = sources_[round_robin_]->loop_count();
            rr_hold_frames_ = 0;
        }
        idx = round_robin_;
        bool advance = false;
        SourceKind k = sources_[idx]->kind();
        if (k == SourceKind::Video) {
            int live_loops = sources_[idx]->loop_count();
            if (live_loops > rr_loop_baseline_) advance = true;
        } else {
            rr_hold_frames_++;
            if (rr_hold_frames_ > 300) advance = true;
        }
        if (advance) {
            round_robin_      = next_playable(round_robin_);
            idx               = round_robin_;
            rr_loop_baseline_ = sources_[idx]->loop_count();
            rr_hold_frames_   = 0;
        }
    }
    if (active_idx_ < 0 && playable_count() == 0) return 0;
    return sources_[idx]->get_sequential_frame(w, h, out_w, out_h);
}

GLuint VideoPool::get_cut_frame(bool trigger_cut, int w, int h, int* out_w, int* out_h) {
    if (sources_.empty()) return 0;

    int idx;
    if (active_idx_ >= 0 && active_idx_ < (int)sources_.size()) {
        idx = active_idx_;
    } else {
        // Всё замьючено - отдаём пустой кадр (движок покажет чёрное).
        if (playable_count() == 0) return 0;
        if (cut_source_idx_ < 0 || cut_source_idx_ >= (int)sources_.size()) {
            cut_source_idx_ = 0;
        }
        if (muted_[cut_source_idx_]) {
            cut_source_idx_ = next_playable(cut_source_idx_);
        }
        idx = cut_source_idx_;
    }

    if (trigger_cut) {
        if (active_idx_ < 0) {
            int n = playable_count();
            if (n > 1) {
                int next_idx = cut_source_idx_;
                int attempts = 0;
                while ((next_idx == cut_source_idx_ || muted_[next_idx]) && attempts < 20) {
                    next_idx = rand() % (int)sources_.size();
                    attempts++;
                }
                if (!muted_[next_idx]) cut_source_idx_ = next_idx;
                idx = cut_source_idx_;
            }
        }
        sources_[idx]->request_seek_random();
        return sources_[idx]->get_random_frame(w, h, out_w, out_h);
    } else {
        return sources_[idx]->get_sequential_frame(w, h, out_w, out_h);
    }
}

int VideoPool::scrub_frame_count() const {
    int idx = active_idx_;
    if (idx < 0 || idx >= (int)sources_.size()) {
        // Берем первый немутированный видео-источник
        for (int i = 0; i < (int)sources_.size(); i++) {
            if (!muted_[i] && sources_[i]->kind() == SourceKind::Video) { idx = i; break; }
        }
    }
    if (idx < 0 || idx >= (int)sources_.size()) return 0;
    return sources_[idx]->scrub_frame_count();
}

GLuint VideoPool::get_scrub_frame(int cursor, int* out_w, int* out_h) {
    if (sources_.empty()) return 0;
    int idx = active_idx_;
    if (idx < 0 || idx >= (int)sources_.size()) {
        for (int i = 0; i < (int)sources_.size(); i++) {
            if (!muted_[i] && sources_[i]->kind() == SourceKind::Video) { idx = i; break; }
        }
    }
    if (idx < 0 || idx >= (int)sources_.size()) return 0;
    return sources_[idx]->upload_scrub_frame(cursor, out_w, out_h);
}
