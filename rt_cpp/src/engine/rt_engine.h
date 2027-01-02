#pragma once
#include <initializer_list>
#include <string>
#include <vector>
#include <memory>
#include <utility>
#include <cstdint>
#include "../audio/audio_analyzer.h"
#include "../audio/segment.h"
#include "../video/video_pool.h"
#include "../video/camera_source.h"
#include "../video/overlay_manager.h"
#include "../effects/effect_chain.h"

struct EngineSettings {
    int camera_device = -1;
    ChromaKeyParams camera_chroma{ChromaMode::Manual};
    float chaos             = 0.5f;
    float sensitivity       = 1.0f;
    float master_intensity  = 1.0f;
    float cut_interval      = 0.3f;
    float overlay_intensity = 0.0f;
    int   overlay_placement = 0;   // 0=Random, 1=Random Corner, 2=Center
    float overlay_scale     = 0.5f; // 0.1..1.0
    // Политика выбора кадра:
    //   0 = Continuous - линейное воспроизведение одного источника, только эффекты.
    //   1 = Cut        - случайные склейки на битах / импактах / дропах.
    int   cut_mode          = 1;
    bool  sequential        = false;  // легаси, оставлено ради старых пресетов
    ChromaKeyParams overlay_chroma;
    FxGateParams fx_gate{false, 0, {ChromaMode::Manual}};
    int   aspect_mode       = 1;   // AspectMode: 0=Contain 1=Cover 2=Stretch 3=Native
    // зеркало на выводе: output-окно и bare-режим, но не превью в GUI
    bool  out_mirror_h      = false;
    bool  out_mirror_v      = false;
    // фейд при открытии и закрытии output-окна
    bool  out_fade          = false;
    float out_fade_sec      = 0.5f;  // 0.1..5.0
    EffectParams fx[(int)FxId::COUNT];
    int fx_slots[10] = {
        (int)FxId::FLASH, (int)FxId::STUTTER, (int)FxId::GHOST,
        (int)FxId::BLOCKGLITCH, (int)FxId::PIXEL_SORT, (int)FxId::ZOOMGLITCH,
        (int)FxId::PHASESHIFT, (int)FxId::PFRAME_LAG, (int)FxId::MVEC_BLOOM,
        (int)FxId::CURSOR_STORM
    };
    bool fx_hold[10] = {};

    void bind_fx(int slot, int id) {
        if (slot < 0 || slot >= 10 || id < -1 || id >= (int)FxId::COUNT) return;
        if (id >= 0)
            for (int i = 0; i < 10; ++i)
                if (i != slot && fx_slots[i] == id) fx_slots[i] = fx_slots[slot];
        fx_slots[slot] = id;
    }

    // Разумные дефолты trigger-mode для каждого эффекта, чтобы цепочка выглядела
    // адекватно сразу после старта (и после сброса пресета). "Смотрящие" фильтры
    // плавно следуют за аудио (Sustained); визуализаторы просто горят, если включены
    // (Manual); резкие глитчи остаются на дефолтном Auto (атака на акцент, спад).
    // Это только дефолты - GUI и пресеты могут переопределить любой из них.
    EngineSettings() {
        fx[(int)FxId::SPECTRUM].variant = 0;
        auto set_mode = [&](FxId id, TriggerMode m){ fx[(int)id].mode = (int)m; };
        for (FxId id : { FxId::NEGATIVE, FxId::POSTERIZE,
                         FxId::FISHEYE, FxId::KALI, FxId::VHSTRACK,
                         FxId::MOSAIC, FxId::ASCII,
                         FxId::PFRAME_LAG, FxId::MVEC_BLOOM, FxId::SELF_CANNIBALIZE })
            set_mode(id, TriggerMode::Sustained);
        for (FxId id : { FxId::SPECTRUM, FxId::VIZ_ALCHEMY,
                         FxId::FFT_PHASE_CORRUPT, FxId::CURSOR_STORM, FxId::MOTION_ECHO, FxId::SLIT_SCAN })
            set_mode(id, TriggerMode::Manual);
    }
};

struct Scene {
    std::string        name;
    EngineSettings     settings;
    std::vector<std::pair<uint64_t, bool>> source_muted;
    std::vector<uint64_t> source_order;
    uint64_t active_source = 0;
    bool               occupied      = false;
};

static constexpr int kMaxScenes = 8;

struct CanvasPreset {
    const char* label;
    int         width;
    int         height;
};
// Разрешения канваса, доступные из GUI. Движок по умолчанию берёт первое.
static constexpr CanvasPreset kCanvasPresets[] = {
    {"1280 x 720  (16:9)",  1280,  720},
    {"1920 x 1080 (16:9)",  1920, 1080},
    {"1024 x 768  (4:3)",   1024,  768},
};
static constexpr int kCanvasPresetCount = (int)(sizeof(kCanvasPresets) / sizeof(kCanvasPresets[0]));

class RtEngine {
public:
    RtEngine()  = default;
    ~RtEngine() { destroy(); }

    bool init(int width, int height);
    void destroy();

    // Переконфигурировать разрешение внутреннего канваса (FBO). Можно звать в любой
    // момент из render-потока - пересоздаёт все ping-pong и history FBO.
    void set_canvas_size(int w, int h);

    int canvas_width()  const { return width_; }
    int canvas_height() const { return height_; }

    // Вызывается раз за кадр рендера. Возвращает GL-текстуру для отображения.
    GLuint process_frame(float dt, EngineSettings& settings);

    AudioAnalyzer&  audio()    { return audio_; }
    VideoPool&      video()    { return pool_; }
    bool set_camera_overlay(int index);
    int camera_overlay() const { return camera_pending_ ? pending_camera_index_ : camera_index_; }
    OverlayManager& overlays() { return overlays_; }

    Segment current_segment() const { return last_segment_; }
    AudioStats current_stats() const { return last_stats_; }

    bool blackout = false;
    bool freeze   = false;

    // ── Tap-tempo метроном ────────────────────────────────────────────────────
    // Если включён, подмешивает синтетический бит по сетке настуканного BPM
    // (через OR с детектированным из аудио битом), чтобы склейки и эффекты
    // держали темп даже когда в материале слабый или неоднозначный transient.
    bool  metronome = false;
    void  set_bpm(float b) { bpm_ = (b < 0.f) ? 0.f : (b > 300.f ? 300.f : b); }
    float bpm() const { return bpm_; }

private:
    AudioAnalyzer  audio_;
    VideoPool      pool_;
    std::shared_ptr<CameraSource> camera_overlay_;
    std::shared_ptr<CameraSource> camera_pending_;
    int camera_index_ = -1;
    int pending_camera_index_ = -1;
    OverlayManager overlays_;
    EffectChain    fx_;

    GLuint black_tex_      = 0;
    GLuint last_frame_tex_ = 0;
    uint64_t last_pool_generation_ = 0;
    int    last_frame_w_   = 0;
    int    last_frame_h_   = 0;

    float  time_since_cut_ = 0.f;
    float  elapsed_time_   = 0.f;
    float  bpm_            = 0.f;
    float  beat_phase_    = 0.f;

    AudioStats last_stats_   = {};
    Segment    last_segment_ = {};

    int width_ = 0, height_ = 0;

    // Scrub mode
    float  scrub_cursor_  = 0.f;  // позиция в scrub-кеше (float для плавного хода)
    int    last_cut_mode_ = -1;   // чтобы ловить вход в режим и вставать в начало

    // Состояние активного оверлея (значения фиксируются по биту и держатся между кадрами)
    GLuint current_overlay_tex_ = 0;
    KeyColors current_overlay_colors_{};
    size_t overlay_generation_ = 0;
    float  current_overlay_x_   = 0.f;
    float  current_overlay_y_   = 0.f;
    float  current_overlay_w_   = 0.3f;
    float  current_overlay_h_   = 0.3f;
};
