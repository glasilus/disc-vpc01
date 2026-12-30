#pragma once
#include <atomic>
#include <cstdint>

// POD-снимок, который пишет audio-поток, а render-поток читает lock-free.
static constexpr int kVizBins = 16;   // нормализованные полосы спектра для визуализаторов

struct AudioStats {
    float rms         = 0.f;
    float rms_mean    = 0.f;
    float bass        = 0.f;
    float mid         = 0.f;
    float treble      = 0.f;
    float flatness    = 0.f;   // spectral flatness [0..1]
    float trend_slope = 0.f;   // положительный = нарастание, отрицательный = спад
    bool  beat        = false;
    bool  is_noisy    = false;

    // ── Нормализованные (с AGC) значения для визуалов ──────────────────────
    // Автогейн приводит их к стабильному диапазону 0..1, чтобы шейдеры и
    // визуализаторы выглядели одинаково на тихом и громком материале,
    // в отличие от сырых (неограниченных) bass/mid/treble выше, на которые
    // завязаны старые эффекты.
    float level                 = 0.f;   // общая громкость, 0..1
    float bins[kVizBins]        = {};     // лог-спектр, 0..1, от низких к высоким
};

// Счётчик поколений связывает атомарные поля в один снимок.
struct AtomicAudioStats {
    std::atomic<uint32_t> gen{0};  // нечётный во время записи
    static constexpr int kValues = 8 + kVizBins;
    std::atomic<float> values[kValues]{};
    std::atomic<uint32_t> flags{0};

    AtomicAudioStats() noexcept {
        for (auto& value : values) std::atomic_init(&value, 0.f);
    }

    void write(const AudioStats& s) noexcept {
        const float data[] = {s.rms, s.rms_mean, s.bass, s.mid, s.treble,
                              s.flatness, s.trend_slope};
        gen.fetch_add(1);
        for (int i = 0; i < 7; ++i) values[i].store(data[i]);
        values[7].store(s.level);
        for (int i = 0; i < kVizBins; ++i) values[8 + i].store(s.bins[i]);
        flags.store((s.beat ? 1u : 0u) | (s.is_noisy ? 2u : 0u));
        gen.fetch_add(1);
    }

    AudioStats read() const noexcept {
        AudioStats out;
        for (;;) {
            uint32_t g = gen.load();
            if (g & 1) continue;
            out.rms = values[0].load();
            out.rms_mean = values[1].load();
            out.bass = values[2].load();
            out.mid = values[3].load();
            out.treble = values[4].load();
            out.flatness = values[5].load();
            out.trend_slope = values[6].load();
            out.level = values[7].load();
            for (int i = 0; i < kVizBins; ++i) out.bins[i] = values[8 + i].load();
            uint32_t f = flags.load();
            out.beat = (f & 1) != 0;
            out.is_noisy = (f & 2) != 0;
            if (gen.load() == g) return out;
        }
    }
};
