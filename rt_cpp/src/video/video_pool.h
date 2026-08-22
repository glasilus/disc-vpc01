#pragma once
#include "frame_source.h"
#include <vector>
#include <string>
#include <memory>

class VideoPool {
public:
    void add_source(const std::string& path);
    void add_image(const std::string& path);
    void add_camera(int device_index);
    void add_frame_source(std::unique_ptr<IFrameSource> src, const std::string& display_label);
    void remove(int idx);
    void clear();
    bool empty() const { return sources_.empty(); }
    int  size()  const { return (int)sources_.size(); }
    const std::vector<std::string>& paths() const { return paths_; }

    bool is_muted(int idx) const { return idx >= 0 && idx < (int)muted_.size() && muted_[idx]; }
    void set_muted(int idx, bool m);
    int  playable_count() const;

    void pump_uploads();

    GLuint get_random_frame(int w, int h, int* out_w = nullptr, int* out_h = nullptr);
    GLuint get_sequential_frame(int w, int h, int* out_w = nullptr, int* out_h = nullptr);
    GLuint get_cut_frame(bool trigger_cut, int w, int h, int* out_w = nullptr, int* out_h = nullptr);
    GLuint get_scrub_frame(int cursor, int* out_w = nullptr, int* out_h = nullptr);
    int    scrub_frame_count() const;

    void set_active(int idx);
    int  active() const { return active_idx_; }

private:
    int pick_random_playable() const;
    int next_playable(int from) const;

    std::vector<std::unique_ptr<IFrameSource>> sources_;
    std::vector<std::string>                  paths_;
    std::vector<bool>                         muted_;
    int                                       round_robin_ = 0;
    int                                       active_idx_  = -1;
    int                                       cut_source_idx_ = 0;
    int                                       rr_loop_baseline_ = 0;
    int                                       rr_hold_frames_   = 0;
};
