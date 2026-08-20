#version 330 core
in vec2 vUV;
out vec4 fragColor;
uniform sampler2D uTex;
uniform sampler2D uPrev;
uniform sampler2D uPrev2;
uniform float uIntensity;

vec3 rgb2hsv(vec3 c) {
    vec4 K = vec4(0.0, -1.0/3.0, 2.0/3.0, -1.0);
    vec4 p = mix(vec4(c.bg, K.wz), vec4(c.gb, K.xy), step(c.b, c.g));
    vec4 q = mix(vec4(p.xyw, c.r), vec4(c.r, p.yzx), step(p.x, c.r));
    float d = q.x - min(q.w, q.y);
    float e = 1.0e-10;
    return vec3(abs(q.z + (q.w - q.y) / (6.0 * d + e)), d / (q.x + e), q.x);
}

vec3 hsv2rgb(vec3 c) {
    vec4 K = vec4(1.0, 2.0/3.0, 1.0/3.0, 3.0);
    vec3 p = abs(fract(c.xxx + K.xyz) * 6.0 - K.www);
    return c.z * mix(K.xxx, clamp(p - K.xxx, 0.0, 1.0), c.y);
}

void main() {
    vec3 cur   = texture(uTex,   vUV).rgb;
    vec3 past1 = texture(uPrev,  vUV).rgb;
    vec3 past2 = texture(uPrev2, vUV).rgb;

    // Hue shift на старейшем эхе: +60 градусов (30/180 в OpenCV HSV = 1/6 в 0..1)
    vec3 hsv = rgb2hsv(past2);
    hsv.x = fract(hsv.x + 1.0 / 6.0);
    vec3 past2_shifted = hsv2rgb(hsv);

    vec3 compound = cur * 0.5 + past1 * 0.3 + past2_shifted * 0.2;
    fragColor = vec4(mix(cur, compound, uIntensity), 1.0);
}
