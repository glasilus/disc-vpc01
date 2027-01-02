#version 330 core
in vec2 vUV;
out vec4 FragColor;
uniform sampler2D uTex;
uniform vec2 uResolution;
uniform float uIntensity;
uniform int uVariant;

void main() {
    vec3 src = texture(uTex, vUV).rgb;
    const float bayer[16] = float[16](
         0,  8,  2, 10, 12, 4, 14, 6,
         3, 11,  1,  9, 15, 7, 13, 5);
    ivec2 p = ivec2(floor(vUV * uResolution)) & ivec2(3);
    float noise = (bayer[p.y * 4 + p.x] + 0.5) / 16.0 - 0.5;
    float levels = mix(32.0, 4.0, uIntensity);
    vec3 col = src;
    if ((uVariant & 1) != 0) {
        float offset = (uVariant & 2) != 0 ? noise : 0.0;
        col = floor(src * (levels - 1.0) + 0.5 + offset) / (levels - 1.0);
        col = mix(src, col, uIntensity);
    } else if ((uVariant & 2) != 0) {
        col += noise * uIntensity / 8.0;
    }
    FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
