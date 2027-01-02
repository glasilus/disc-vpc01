#version 330 core
in vec2 vUV;
out vec4 FragColor;
uniform sampler2D uTex;
uniform float uIntensity;
uniform float uBins[16];
uniform vec2 uResolution;
uniform int uShape;
uniform int uPalette;

void main() {
    vec3 base = texture(uTex, vUV).rgb;
    vec2 p = (vUV - 0.5) * vec2(uResolution.x / uResolution.y, 1.0);
    float pos = uShape == 0 ? vUV.x : fract(atan(p.y, p.x) / 6.2831853 + 0.5);
    int bin = clamp(int(pos * 16.0), 0, 15);
    float value = clamp(uBins[bin], 0.0, 1.0);
    float cell = fract(pos * 16.0);
    float edge = smoothstep(0.04, 0.10, cell) * (1.0 - smoothstep(0.90, 0.96, cell));
    float mask;
    if (uShape == 0) {
        float y = (vUV.y - 0.08) / 0.55;
        mask = step(0.0, y) * (1.0 - smoothstep(value - 0.005, value + 0.005, y));
    } else {
        float r = length(p);
        mask = step(0.13, r) * (1.0 - smoothstep(0.13 + value * 0.30,
                                                     0.14 + value * 0.30, r));
    }
    vec3 tint = uPalette == 1 ? vec3(1.0, 0.55, 0.25)
              : uPalette == 2 ? vec3(0.30, 0.70, 1.0) : vec3(0.90);
    FragColor = vec4(mix(base, tint, mask * edge * uIntensity * 0.8), 1.0);
}
