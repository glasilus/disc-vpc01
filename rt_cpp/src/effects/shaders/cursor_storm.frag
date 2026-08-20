#version 330 core
in vec2 vUV;
out vec4 fragColor;
uniform sampler2D uTex;
uniform vec2 uResolution;
uniform float uIntensity;

// До 12 курсоров, каждый — позиция (x, y) в пикселях.
// Первые uCount элементов — текущие позиции.
// Следующие uCount * 6 — позиции трейлов (6 точек на курсор).
#define MAX_CURSORS 12
#define MAX_TRAIL   6
uniform int  uCount;
uniform vec2 uPos[MAX_CURSORS];
uniform vec2 uTrail[MAX_CURSORS * MAX_TRAIL];
uniform int  uTrailLen[MAX_CURSORS];

// Процедурный Win95 курсор: белая стрелка с чёрным контуром.
// Hotspot в (0, 0), размер ~12x18 пикселей.
float cursor_shape(vec2 p) {
    // Стрелка: треугольник вниз-вправо
    if (p.x < 0.0 || p.y < 0.0 || p.x > 12.0 || p.y > 18.0) return 0.0;

    // Основная стрелка (контур)
    float h = p.y;
    float half_w = h * 0.45 + 0.5;
    if (p.x < half_w && p.y < 14.0) return 1.0;

    // Хвост стрелки (стик внизу)
    if (p.y >= 10.0 && p.y < 18.0 && p.x >= 2.0 && p.x < 6.0) return 1.0;

    return 0.0;
}

float cursor_inner(vec2 p) {
    if (p.x < 1.0 || p.y < 1.0 || p.x > 11.0 || p.y > 17.0) return 0.0;
    vec2 q = p - vec2(1.0);
    float h = q.y;
    float half_w = h * 0.38;
    if (q.x < half_w && q.y < 12.0) return 1.0;
    if (q.y >= 9.0 && q.y < 16.0 && q.x >= 1.5 && q.x < 4.5) return 1.0;
    return 0.0;
}

void main() {
    vec3 col = texture(uTex, vUV).rgb;
    vec2 px = vUV * uResolution;

    for (int c = 0; c < MAX_CURSORS; c++) {
        if (c >= uCount) break;

        // Трейлы
        int tlen = uTrailLen[c];
        for (int t = 0; t < MAX_TRAIL; t++) {
            if (t >= tlen) break;
            vec2 tp = px - uTrail[c * MAX_TRAIL + t];
            float outer = cursor_shape(tp);
            if (outer > 0.0) {
                float inner = cursor_inner(tp);
                float fade = 0.25 + float(t + 1) / float(tlen + 1) * 0.35;
                fade *= uIntensity;
                vec3 cursor_col = mix(vec3(0.0), vec3(1.0), inner);
                col = mix(col, cursor_col, outer * fade);
            }
        }

        // Текущий курсор
        vec2 dp = px - uPos[c];
        float outer = cursor_shape(dp);
        if (outer > 0.0) {
            float inner = cursor_inner(dp);
            vec3 cursor_col = mix(vec3(0.0), vec3(1.0), inner);
            col = mix(col, cursor_col, outer * uIntensity);
        }
    }

    fragColor = vec4(col, 1.0);
}
