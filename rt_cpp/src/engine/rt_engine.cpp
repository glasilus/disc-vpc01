#include "rt_engine.h"
#include <vector>
#include <cstring>
#include <cmath>
#include <algorithm>

bool RtEngine::init(int w, int h) {
    width_ = w; height_ = h;

    // Чёрная текстура (fallback / blackout). Всегда 1×1 - мы никогда не сэмплим
    // из неё по координатам, только как сплошной цвет.
    uint8_t black_px[3] = {0, 0, 0};
    glGenTextures(1, &black_tex_);
    glBindTexture(GL_TEXTURE_2D, black_tex_);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB, 1, 1, 0, GL_RGB, GL_UNSIGNED_BYTE, black_px);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glBindTexture(GL_TEXTURE_2D, 0);

    return fx_.init(w, h);
}

void RtEngine::set_canvas_size(int w, int h) {
    if (w == width_ && h == height_) return;
    width_ = w; height_ = h;
    fx_.resize(w, h);
    last_frame_tex_ = 0;  // ссылка привязана к старому размеру, больше не валидна
}

void RtEngine::destroy() {
    camera_pending_.reset();
    camera_overlay_.reset();
    pool_.clear();
    overlays_.clear();
    fx_.destroy();
    if (black_tex_) { glDeleteTextures(1, &black_tex_); black_tex_ = 0; }
    audio_.stop();
}

bool RtEngine::set_camera_overlay(int index) {
    if (index < 0) {
        camera_pending_.reset();
        pending_camera_index_ = -1;
        camera_overlay_.reset();
        camera_index_ = -1;
        return true;
    }
    if (index == camera_index_) {
        camera_pending_.reset();
        pending_camera_index_ = -1;
        return true;
    }
    if (index == pending_camera_index_) return true;
    auto camera = pool_.camera(index);
    if (!camera) return false;
    camera_pending_ = std::move(camera);
    pending_camera_index_ = index;
    return true;
}

GLuint RtEngine::process_frame(float dt, EngineSettings& settings) {
    pool_.remove_failed_cameras();
    if (camera_overlay_ && !camera_overlay_->is_open()) {
        camera_overlay_.reset();
        if (settings.camera_device == camera_index_) settings.camera_device = -1;
        camera_index_ = -1;
    }
    if (camera_pending_ && settings.camera_device == pending_camera_index_) {
        if (!camera_pending_->is_open()) {
            camera_pending_.reset();
            pending_camera_index_ = -1;
            settings.camera_device = camera_index_;
        } else if (camera_pending_->is_ready()) {
            camera_overlay_ = std::move(camera_pending_);
            camera_index_ = pending_camera_index_;
            pending_camera_index_ = -1;
        }
    }
    if (last_pool_generation_ != pool_.generation()) {
        last_frame_tex_ = 0;
        last_frame_w_ = last_frame_h_ = 0;
        last_pool_generation_ = pool_.generation();
    }
    if ((settings.camera_device != camera_index_ ||
         (camera_pending_ && settings.camera_device != pending_camera_index_)) &&
        !set_camera_overlay(settings.camera_device)) {
        fprintf(stderr, "[camera] cannot open overlay #%d\n", settings.camera_device);
        settings.camera_device = camera_index_;
    }
    elapsed_time_   += dt;
    time_since_cut_ += dt;

    // ── Audio ─────────────────────────────────────────────────────────────────
    last_stats_   = audio_.get_stats();

    // Tap-tempo метроном: подмешиваем синтетический бит по сетке через OR.
    if (metronome && bpm_ > 1.f) {
        beat_phase_ += dt * bpm_ / 60.f;
        if (beat_phase_ >= 1.f) { beat_phase_ -= 1.f; last_stats_.beat = true; }
    }

    float gate    = audio_.get_gate() * settings.sensitivity;
    last_segment_ = classify_segment(last_stats_, gate);

    if (blackout) return black_tex_;

    // ── Выбор видеокадра ──────────────────────────────────────────────────────
    // Пока freeze - не грузим кадры на GPU, иначе декодер продолжит перезаписывать
    // текстуры, на которые указывает last_frame_tex_, и "замороженная" картинка
    // будет заметно плыть. Поток декодера просто заблокируется на очереди, когда
    // забьётся его CPU-буфер (~0.1 сек запаса) - это нормально.
    if (!freeze) {
        pool_.pump_uploads(camera_overlay_.get());
    }

    GLuint frame_tex = 0;
    int    frame_w = 0, frame_h = 0;
    bool   trigger_cut = false;

    // Вход в Scrub всегда начинается с начальной точки клипа, а не с того
    // места, где курсор остался с прошлого включения режима.
    if (settings.cut_mode != last_cut_mode_) {
        if (settings.cut_mode == 2) scrub_cursor_ = 0.f;
        last_cut_mode_ = settings.cut_mode;
    }

    if (freeze) {
        frame_tex = last_frame_tex_ ? last_frame_tex_ : black_tex_;
        frame_w   = last_frame_w_;
        frame_h   = last_frame_h_;
    } else if (settings.cut_mode == 0) {
        // Continuous: линейное воспроизведение одного источника, без склеек.
        // Эффекты по-прежнему реагируют на аудио. Это то, что нужно большинству
        // VJ, когда в музыке нет чёткого бита или нужна стабильная визуальная база.
        frame_tex = pool_.get_sequential_frame(width_, height_, &frame_w, &frame_h);
    } else if (settings.cut_mode == 2) {
        // ── Scrub: клип «дышит» вдоль своей длины прямо от громкости ──────────
        // У клипа есть НАЧАЛЬНАЯ ТОЧКА, и курсор от неё не заворачивается:
        // тишина откатывает его назад и он упирается в начало, звук гонит
        // вперёд. Скорость - непрерывная функция громкости, а не два режима.
        int total = pool_.scrub_frame_count();
        if (total > 0) {
            // gate - калиброванный порог тишины, ref - «обычная» громкость
            // трека. Отсчёт от них делает ход одинаковым на тихом и громком
            // материале, без ручной подстройки под каждый трек.
            float gate = audio_.get_gate() * settings.sensitivity;
            float ref  = std::max(last_stats_.rms_mean, gate * 2.f);

            // lvl: 0 - тишина (на пороге и ниже), 0.5 - средняя громкость
            // трека, 1 - заметно громче среднего.
            float lvl = 0.f;
            if (last_stats_.rms > gate && ref > gate)
                lvl = std::clamp((last_stats_.rms - gate) / (ref - gate), 0.f, 2.f) * 0.5f;

            // Точка равновесия: ниже неё клип отматывается назад, выше - идёт
            // вперёд. Отсюда и «дыхание»: провал в музыке тянет назад, подъём
            // толкает вперёд, и картинка качается вместе со звуком.
            constexpr float kPivot     = 0.30f;
            constexpr float kFwdFps    = 150.f;  // кадров/сек на пике
            constexpr float kRewindFps = 120.f;  // кадров/сек отката

            float drive = lvl - kPivot;
            float speed_fps = drive * (drive > 0.f ? kFwdFps : kRewindFps);

            // Через dt - иначе скорость скраба зависела бы от FPS рендера.
            scrub_cursor_ += speed_fps * dt;
            scrub_cursor_ = std::clamp(scrub_cursor_, 0.f, (float)(total - 1));

            frame_tex = pool_.get_scrub_frame((int)scrub_cursor_, &frame_w, &frame_h);
        }
    } else {
        // Cut: случайные склейки на битах / импактах / дропах. cut_interval
        // ограничивает более мягкие склейки (build / sustain), чтобы не мельтешило.
        auto t = last_segment_.type;
        const float kMinCutSec = 0.030f;  // антиспам для hard-trigger, 30 мс (time_since_cut_ в секундах)
        bool hard_trigger = (t == SegmentType::IMPACT || t == SegmentType::DROP ||
                             last_stats_.beat);
        bool soft_trigger = (t == SegmentType::BUILD ||
                             (t == SegmentType::SUSTAIN && last_stats_.beat));

        if (hard_trigger && time_since_cut_ >= kMinCutSec) {
            time_since_cut_ = 0.f;
            trigger_cut = true;
        } else if (soft_trigger && time_since_cut_ >= settings.cut_interval) {
            time_since_cut_ = 0.f;
            trigger_cut = true;
        }

        frame_tex = pool_.get_cut_frame(trigger_cut, width_, height_, &frame_w, &frame_h);
    }

    if (!freeze) {
        if (!pool_.has_playable()) {
            last_frame_tex_ = 0;
            frame_tex = black_tex_;
            frame_w = frame_h = 1;
        } else if (!frame_tex) {
            frame_tex = last_frame_tex_ ? last_frame_tex_ : black_tex_;
            frame_w   = last_frame_w_;
            frame_h   = last_frame_h_;
        } else {
            last_frame_tex_ = frame_tex;
            last_frame_w_   = frame_w;
            last_frame_h_   = frame_h;
        }
    }

    // ── Оверлей ───────────────────────────────────────────────────────────────
    if (overlay_generation_ != overlays_.generation()) {
        overlay_generation_ = overlays_.generation();
        current_overlay_tex_ = 0;
    }
    if (settings.overlay_intensity <= 0.01f || overlays_.empty()) {
        current_overlay_tex_ = 0;
    } else {
        bool overlay_beat = false;
        if (settings.cut_mode == 1) {
            // В Cut: смена оверлея синхронизирована точно со склейками видео
            overlay_beat = trigger_cut;
        } else {
            // Continuous / Scrub: смена оверлея на битах / импактах
            overlay_beat = (last_stats_.beat || last_segment_.type == SegmentType::IMPACT);
        }

        if (overlay_beat) {
            if ((float)rand() / RAND_MAX < settings.overlay_intensity) {
                const OverlayEntry* ov = overlays_.random_entry();
                if (ov) {
                    current_overlay_tex_ = ov->tex;
                    current_overlay_colors_ = ov->colors;
                    float s = std::clamp(settings.overlay_scale, 0.1f, 1.f);
                    float scale = s * 0.6f + (float)rand() / RAND_MAX * s * 0.4f;
                    current_overlay_w_ = scale;
                    current_overlay_h_ = scale * ((float)ov->height / (float)ov->width)
                                                 * ((float)width_  / (float)height_);
                    switch (settings.overlay_placement) {
                    default: // Random
                        current_overlay_x_ = (float)rand() / RAND_MAX * std::max(0.f, 1.f - current_overlay_w_);
                        current_overlay_y_ = (float)rand() / RAND_MAX * std::max(0.f, 1.f - current_overlay_h_);
                        break;
                    case 1: { // Random Corner
                        int corner = rand() % 4;
                        current_overlay_x_ = (corner & 1) ? std::max(0.f, 1.f - current_overlay_w_) : 0.f;
                        current_overlay_y_ = (corner & 2) ? std::max(0.f, 1.f - current_overlay_h_) : 0.f;
                        break;
                    }
                    case 2: // Center
                        current_overlay_x_ = std::max(0.f, (1.f - current_overlay_w_) * 0.5f);
                        current_overlay_y_ = std::max(0.f, (1.f - current_overlay_h_) * 0.5f);
                        break;
                    }
                }
            } else {
                current_overlay_tex_ = 0;
            }
        }
    }

    // ── Chroma key ────────────────────────────────────────────────────────────
    auto ck = resolve_key(settings.overlay_chroma, current_overlay_colors_);

    // ── Применение эффектов ───────────────────────────────────────────────────
    int camera_w = 0, camera_h = 0;
    GLuint camera_tex = camera_overlay_ ? camera_overlay_->get_sequential_frame(0, 0, &camera_w, &camera_h) : 0;
    auto camera_key = camera_overlay_ ? resolve_key(settings.camera_chroma, camera_overlay_->colors())
                                      : settings.camera_chroma;
    AspectMode am = (AspectMode)settings.aspect_mode;
    return fx_.apply(
        frame_tex, frame_w, frame_h, am,
        current_overlay_tex_, current_overlay_x_, current_overlay_y_,
        current_overlay_w_, current_overlay_h_, ck, settings.fx_gate,
        settings.overlay_intensity,
        last_segment_,
        last_stats_,
        settings.chaos,
        settings.master_intensity,
        elapsed_time_,
        dt,
        settings.fx, camera_tex, camera_w, camera_h, camera_key
    );
}
