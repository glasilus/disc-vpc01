#version 330 core
in vec2 vUV;
out vec4 fragColor;
uniform sampler2D uTex;
uniform float uIntensity;
uniform float uTime;
uniform vec2 uResolution;

// GPU-аппроксимация FFT Phase Corrupt.
// Оригинал (Python): rfft2 каждого канала → рандомный шум на фазу → irfft2.
// Визуал: голографические помехи, цветные призраки, сломанная матрица.
//
// Подход: мультимасштабный хеш-шум как карта смещений, разный per-channel,
// меняется каждый кадр. Крупные масштабы = сдвиг фич, мелкие = зерно.

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

float hash31(vec3 p) {
    p = fract(p * vec3(0.1031, 0.1030, 0.0973));
    p += dot(p, p.yzx + 33.33);
    return fract((p.x + p.y) * p.z);
}

vec2 block_noise(vec2 uv, float block_size, float seed) {
    vec2 cell = floor(uv * block_size);
    float nx = hash31(vec3(cell, seed));
    float ny = hash31(vec3(cell, seed + 7.77));
    return vec2(nx, ny) * 2.0 - 1.0;
}

void main() {
    float str = clamp(uIntensity, 0.0, 1.0);

    // Фрейм-сид: разный шум каждый ~33мс (30 кадров в секунду шум-обновлений)
    float frame_seed = floor(uTime * 30.0);

    // Мультимасштабное смещение: 4 октавы от крупных блоков до мелких.
    // Крупные октавы двигают целые регионы (как low-freq phase noise).
    // Мелкие — создают зернистость (high-freq phase noise).
    float max_disp = str * 0.12;

    // Каждый канал получает РАЗНЫЙ seed — это создаёт хроматическое разделение,
    // как в оригинале где каждый канал имеет свой рандомный phase noise.
    vec2 disp_r = vec2(0.0);
    vec2 disp_g = vec2(0.0);
    vec2 disp_b = vec2(0.0);

    float amp = max_disp;
    for (int oct = 0; oct < 4; oct++) {
        float bsize = 4.0 * pow(2.0, float(oct));   // 4, 8, 16, 32 блоков
        float seed_base = frame_seed + float(oct) * 100.0;
        disp_r += block_noise(vUV, bsize, seed_base + 0.0) * amp;
        disp_g += block_noise(vUV, bsize, seed_base + 33.0) * amp;
        disp_b += block_noise(vUV, bsize, seed_base + 66.0) * amp;
        amp *= 0.5;
    }

    float r = texture(uTex, vUV + disp_r).r;
    float g = texture(uTex, vUV + disp_g).g;
    float b = texture(uTex, vUV + disp_b).b;

    vec3 original = texture(uTex, vUV).rgb;
    vec3 corrupted = vec3(r, g, b);
    fragColor = vec4(mix(original, corrupted, str), 1.0);
}
