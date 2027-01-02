#version 330 core
in vec2 vUV;
out vec4 FragColor;
uniform sampler2D uTex;
uniform sampler2D uPast;
uniform sampler2D uOlder;
uniform float uIntensity;

void main() {
    vec3 cur = texture(uTex, vUV).rgb;
    vec3 past = texture(uPast, vUV).rgb;
    vec3 older = texture(uOlder, vUV).rgb;
    float a = smoothstep(0.03, 0.22, length(cur - past));
    float b = smoothstep(0.04, 0.28, length(cur - older));
    vec3 echo = mix(cur, older, b * 0.45);
    echo = mix(echo, past, a * 0.65);
    FragColor = vec4(mix(cur, echo, uIntensity), 1.0);
}
