#version 330 core
in vec2 vUV;
out vec4 FragColor;
uniform sampler2D uTex;
uniform sampler2D uAge0;
uniform sampler2D uAge1;
uniform sampler2D uAge2;
uniform sampler2D uAge3;
uniform float uIntensity;

void main() {
    vec3 cur = texture(uTex, vUV).rgb;
    float band = clamp(vUV.y * 4.0, 0.0, 3.999);
    vec3 col;
    if (band < 1.0) col = texture(uAge0, vUV).rgb;
    else if (band < 2.0) col = texture(uAge1, vUV).rgb;
    else if (band < 3.0) col = texture(uAge2, vUV).rgb;
    else col = texture(uAge3, vUV).rgb;
    FragColor = vec4(mix(cur, col, uIntensity), 1.0);
}
