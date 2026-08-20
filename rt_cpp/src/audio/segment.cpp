#include "segment.h"
#include <algorithm>
#include <cmath>

Segment classify_segment(const AudioStats& s, float gate_threshold) noexcept {
    Segment seg;

    if (s.rms < gate_threshold) {
        seg.type = SegmentType::SILENCE;
        seg.intensity = 0.f;
        return seg;
    }

    float ref = (s.rms_mean > 1e-9f) ? s.rms_mean : 1e-9f;

    // Спектральная модуляция: даже в ровном SUSTAIN'е тембр музыки меняется,
    // и мы используем это для подвижности intensity. Отношение bass/treble
    // даёт "тёплый-холодный" контраст, который визуально воспринимается
    // как динамика, даже когда RMS стоит на месте.
    float spectral_var = 0.f;
    float band_total = s.bass + s.mid + s.treble + 1e-9f;
    float bass_ratio  = s.bass / band_total;
    float treble_ratio = s.treble / band_total;
    spectral_var = std::abs(bass_ratio - treble_ratio);

    if (s.trend_slope > ref * 0.04f) {
        seg.type = SegmentType::BUILD;
        seg.intensity = std::clamp(s.trend_slope / (ref * 0.2f), 0.f, 1.f);
    } else if (s.trend_slope < -ref * 0.04f && s.rms > ref) {
        seg.type = SegmentType::DROP;
        seg.intensity = std::clamp(-s.trend_slope / (ref * 0.2f), 0.f, 1.f);
    } else if (s.is_noisy) {
        seg.type = SegmentType::NOISE;
        seg.intensity = std::clamp(s.rms / ref, 0.f, 1.f);
    } else if (s.beat) {
        seg.type = SegmentType::IMPACT;
        float peak = std::max({s.bass, s.mid, s.treble});
        seg.intensity = std::clamp(peak / (ref + 1e-9f), 0.f, 1.f);
    } else if (s.rms > ref * 1.1f) {
        seg.type = SegmentType::SUSTAIN;
        float base = std::clamp((s.rms - ref) / ref, 0.f, 1.f);
        seg.intensity = std::clamp(base * 0.7f + spectral_var * 0.3f, 0.f, 1.f);
    } else {
        seg.type = SegmentType::SUSTAIN;
        float base = std::clamp(s.rms / ref * 0.5f, 0.05f, 1.f);
        seg.intensity = std::clamp(base * 0.7f + spectral_var * 0.3f + s.level * 0.1f, 0.05f, 1.f);
    }
    return seg;
}

const char* segment_name(SegmentType t) noexcept {
    switch (t) {
        case SegmentType::SILENCE: return "SILENCE";
        case SegmentType::BUILD:   return "BUILD";
        case SegmentType::DROP:    return "DROP";
        case SegmentType::NOISE:   return "NOISE";
        case SegmentType::IMPACT:  return "IMPACT";
        case SegmentType::SUSTAIN: return "SUSTAIN";
    }
    return "?";
}
