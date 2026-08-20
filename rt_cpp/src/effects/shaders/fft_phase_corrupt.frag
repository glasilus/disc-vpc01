#version 330 core
in vec2 vUV;
out vec4 fragColor;
uniform sampler2D uTex;
uniform float uIntensity;
uniform float uTime;
uniform vec2 uResolution;

// GPU-аппроксимация FFT Phase Corrupt: мульти-октавное смещение координат
// имитирует разрушение фазы в частотной области с сохранением магнитуды.
// Визуально: шиммер, "жидкое" искажение текстуры, цифровые артефакты.

vec2 phase_warp(vec2 uv, float scale, float t) {
    vec2 d = vec2(0.0);
    float amp = scale;
    for (int i = 0; i < 5; i++) {
        float fi = float(i);
        float freq = (fi + 1.0) * 4.7;
        float phase = t * (0.8 + fi * 0.3) + fi * 2.19;
        d.x += sin(uv.y * freq + phase) * amp;
        d.y += cos(uv.x * freq * 1.13 + phase * 0.7) * amp;
        amp *= 0.6;
    }
    return d;
}

void main() {
    float str = clamp(uIntensity, 0.0, 1.0);
    float scale = str * 0.08;

    vec2 warp = phase_warp(vUV, scale, uTime);
    vec2 uv_r = vUV + warp * 1.0;
    vec2 uv_g = vUV + warp * 0.8;
    vec2 uv_b = vUV + warp * 1.2;

    float r = texture(uTex, uv_r).r;
    float g = texture(uTex, uv_g).g;
    float b = texture(uTex, uv_b).b;

    vec3 original = texture(uTex, vUV).rgb;
    vec3 corrupted = vec3(r, g, b);
    fragColor = vec4(mix(original, corrupted, str), 1.0);
}
