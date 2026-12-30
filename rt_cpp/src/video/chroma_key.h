#pragma once
#include <array>
#include <cstddef>
#include <cstdint>

enum class ChromaMode { None, Dominant, Secondary, Manual };

struct ChromaKeyParams {
    ChromaMode mode = ChromaMode::None;
    float tolerance = 30.f;
    float softness = 5.f;
    float r = 0.f, g = 255.f, b = 0.f;
};

struct FxGateParams {
    bool enabled = false;
    int region = 0;
    ChromaKeyParams key;
};

using KeyColor = std::array<float, 3>;
using KeyColors = std::array<KeyColor, 2>;

inline KeyColors common_colors(const uint8_t* pixels, size_t count, int channels) {
    struct Bin { size_t count = 0; double r = 0, g = 0, b = 0; };
    std::array<Bin, 512> bins{};
    for (size_t i = 0; i < count; ++i, pixels += channels) {
        if (channels == 4 && pixels[3] < 128) continue;
        auto& bin = bins[((pixels[0] >> 5) << 6) | ((pixels[1] >> 5) << 3) | (pixels[2] >> 5)];
        ++bin.count;
        bin.r += pixels[0]; bin.g += pixels[1]; bin.b += pixels[2];
    }
    KeyColors colors{{{0.f, 255.f, 0.f}, {0.f, 255.f, 0.f}}};
    for (auto& color : colors) {
        auto* best = &bins[0];
        for (auto& bin : bins) if (bin.count > best->count) best = &bin;
        if (!best->count) break;
        color = {(float)(best->r / best->count), (float)(best->g / best->count), (float)(best->b / best->count)};
        best->count = 0;
    }
    return colors;
}

inline ChromaKeyParams resolve_key(ChromaKeyParams key, const KeyColors& colors) {
    if (key.mode == ChromaMode::Dominant || key.mode == ChromaMode::Secondary) {
        const auto& color = colors[key.mode == ChromaMode::Dominant ? 0 : 1];
        key.r = color[0]; key.g = color[1]; key.b = color[2];
    }
    return key;
}
