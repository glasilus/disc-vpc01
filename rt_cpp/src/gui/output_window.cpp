#include "output_window.h"
#include <GLFW/glfw3.h>
#include <cstdio>

// Полноэкранный текстурированный квад. Канвас уже скомпонован с нужным
// аспектом, вершинному шейдеру остаётся только растянуть его на весь экран.
static const char* k_vert =
    "#version 330 core\n"
    "layout(location=0) in vec2 aPos;\n"
    "layout(location=1) in vec2 aUV;\n"
    "out vec2 vUV;\n"
    "void main(){ vUV=aUV; gl_Position=vec4(aPos,0.0,1.0); }\n";

// Те же четыре режима аспекта, что и в canvas_place: Contain / Cover /
// Stretch / Native. Режим нужно передавать сюда явно - у output-окна свой
// шейдер, независимый от того, как скомпонован сам канвас.
//
// uMirror - отражение по осям (1.0 = отражать), считается до вписывания по
// аспекту, поэтому работает одинаково во всех четырёх режимах.
// uFade - множитель яркости.
static const char* k_frag =
    "#version 330 core\n"
    "in vec2 vUV;\n"
    "out vec4 fragColor;\n"
    "uniform sampler2D uTex;\n"
    "uniform vec2  uCanvasSize;\n"
    "uniform vec2  uWindowSize;\n"
    "uniform int   uMode;\n"
    "uniform vec2  uMirror;\n"
    "uniform float uFade;\n"
    "void main(){\n"
    "  vec2 base = mix(vUV, vec2(1.0) - vUV, step(0.5, uMirror));\n"
    "  vec3 rgb;\n"
    "  if (uMode == 2) {\n"
    "      rgb = texture(uTex, base).rgb;\n"
    "  } else {\n"
    "      float cA = uCanvasSize.x / uCanvasSize.y;\n"
    "      float wA = uWindowSize.x / uWindowSize.y;\n"
    "      vec2 frac;\n"
    "      if (uMode == 3) {\n"
    "          frac = uCanvasSize / uWindowSize;\n"
    "      } else if (uMode == 1) {\n"
    "          // Cover: обрезаем, чтобы заполнить весь экран без чёрных полос.\n"
    "          frac = (cA > wA) ? vec2(cA / wA, 1.0) : vec2(1.0, wA / cA);\n"
    "      } else {\n"
    "          // Contain: letterbox/pillarbox.\n"
    "          frac = (cA > wA) ? vec2(1.0, wA / cA) : vec2(cA / wA, 1.0);\n"
    "      }\n"
    "      vec2 uv = (base - 0.5) / frac + 0.5;\n"
    "      if (any(lessThan(uv, vec2(0.0))) || any(greaterThan(uv, vec2(1.0))))\n"
    "           rgb = vec3(0.0);\n"
    "      else rgb = texture(uTex, uv).rgb;\n"
    "  }\n"
    "  fragColor = vec4(rgb * uFade, 1.0);\n"
    "}\n";

static GLuint compile_shader(GLenum type, const char* src) {
    GLuint s = glCreateShader(type);
    glShaderSource(s, 1, &src, nullptr);
    glCompileShader(s);
    GLint ok = 0; glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
    if (!ok) {
        char log[1024]; glGetShaderInfoLog(s, sizeof(log), nullptr, log);
        fprintf(stderr, "[output] shader compile: %s\n", log);
    }
    return s;
}

static GLuint link_program(const char* vs, const char* fs) {
    GLuint v = compile_shader(GL_VERTEX_SHADER,   vs);
    GLuint f = compile_shader(GL_FRAGMENT_SHADER, fs);
    GLuint p = glCreateProgram();
    glAttachShader(p, v); glAttachShader(p, f); glLinkProgram(p);
    glDeleteShader(v); glDeleteShader(f);
    return p;
}

// Флаг запроса закрытия. Глобальный, потому что GLFW-колбэки - обычные
// C-функции без захвата контекста (лямбды с захватом сюда не передать).
static bool g_close_requested = false;

static void key_cb(GLFWwindow* w, int key, int, int action, int) {
    if (action != GLFW_PRESS) return;
    if (key == GLFW_KEY_ESCAPE) {
        g_close_requested = true;
        glfwSetWindowShouldClose(w, GLFW_TRUE);
    }
}

static void close_cb(GLFWwindow* w) {
    g_close_requested = true;
    glfwSetWindowShouldClose(w, GLFW_TRUE);
}

bool OutputWindow::init(GLFWwindow* share) {
    share_ = share;
    return share_ != nullptr;
}

void OutputWindow::destroy() {
    close_now();
}

void OutputWindow::ensure_gl_objects() {
    if (vao_) return;
    static const float verts[] = {
        -1.f,-1.f, 0.f,0.f,
         1.f,-1.f, 1.f,0.f,
        -1.f, 1.f, 0.f,1.f,
         1.f,-1.f, 1.f,0.f,
         1.f, 1.f, 1.f,1.f,
        -1.f, 1.f, 0.f,1.f,
    };
    glGenVertexArrays(1, &vao_);
    glGenBuffers(1, &vbo_);
    glBindVertexArray(vao_);
    glBindBuffer(GL_ARRAY_BUFFER, vbo_);
    glBufferData(GL_ARRAY_BUFFER, sizeof(verts), verts, GL_STATIC_DRAW);
    glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 4*sizeof(float), (void*)0);
    glEnableVertexAttribArray(0);
    glVertexAttribPointer(1, 2, GL_FLOAT, GL_FALSE, 4*sizeof(float), (void*)(2*sizeof(float)));
    glEnableVertexAttribArray(1);
    glBindVertexArray(0);
    prog_ = link_program(k_vert, k_frag);
}

bool OutputWindow::open(int monitor_index, float fade_sec) {
    int count = 0;
    GLFWmonitor** mons = glfwGetMonitors(&count);
    if (count <= 0) return false;
    if (monitor_index < 0 || monitor_index >= count) monitor_index = 0;

    // повторный Open на том же мониторе разворачивает фейд обратно вверх с
    // текущей яркости, без пересоздания окна. индекс тут уже проверенный.
    if (window_ && monitor_index == mon_idx_) {
        closing_ = false;
        glfwSetWindowShouldClose(window_, GLFW_FALSE);
        g_close_requested = false;
        if (fade_sec > 0.f) {
            fade_speed_ = 1.f / fade_sec;
            last_time_  = glfwGetTime();
        } else {
            alpha_ = 1.f; fade_speed_ = 0.f;
        }
        return true;
    }
    if (window_) close_now();

    GLFWmonitor* mon = mons[monitor_index];
    const GLFWvidmode* mode = glfwGetVideoMode(mon);

    // Fullscreen без рамки: окно ставим в начало координат монитора, без
    // декораций и ресайза. Это не эксклюзивный fullscreen - оконный менеджер
    // и compositor продолжают работать как обычно, поверх можно перетащить
    // другое окно (важно для захвата через OBS во время VJ-сета).
    glfwWindowHint(GLFW_DECORATED, GLFW_FALSE);
    glfwWindowHint(GLFW_RESIZABLE, GLFW_FALSE);
    glfwWindowHint(GLFW_FLOATING,  GLFW_FALSE);
    glfwWindowHint(GLFW_CONTEXT_VERSION_MAJOR, 3);
    glfwWindowHint(GLFW_CONTEXT_VERSION_MINOR, 3);
    glfwWindowHint(GLFW_OPENGL_PROFILE, GLFW_OPENGL_CORE_PROFILE);
#ifdef __APPLE__
    glfwWindowHint(GLFW_OPENGL_FORWARD_COMPAT, GL_TRUE);
#endif

    window_ = glfwCreateWindow(mode->width, mode->height,
                               "Disc VPC 01 - Output", nullptr, share_);
    // Сбрасываем хинты, чтобы они не повлияли на создание следующих окон.
    glfwDefaultWindowHints();
    if (!window_) { fprintf(stderr, "[output] glfwCreateWindow failed\n"); return false; }

    int mx, my;
    glfwGetMonitorPos(mon, &mx, &my);
    glfwSetWindowPos(window_, mx, my);
    glfwSetWindowSize(window_, mode->width, mode->height);

    glfwSetKeyCallback(window_, key_cb);
    glfwSetWindowCloseCallback(window_, close_cb);

    // GL-объекты нужно создавать именно в контексте output-окна.
    GLFWwindow* prev = glfwGetCurrentContext();
    glfwMakeContextCurrent(window_);
    glfwSwapInterval(1);
    ensure_gl_objects();
    glfwMakeContextCurrent(prev);

    mon_idx_  = monitor_index;
    g_close_requested = false;
    win_w_ = mode->width;
    win_h_ = mode->height;

    closing_    = false;
    last_time_  = glfwGetTime();
    if (fade_sec > 0.f) {
        alpha_      = 0.f;
        fade_speed_ = 1.f / fade_sec;
    } else {
        alpha_      = 1.f;
        fade_speed_ = 0.f;
    }
    return true;
}

void OutputWindow::close(float fade_sec) {
    if (!window_) return;
    if (fade_sec <= 0.f) { close_now(); return; }

    // should_close взведён по Esc или крестику; снимаем, иначе render() убьёт
    // окно на первом же кадре. до early-return: повторный Esc взводит снова.
    glfwSetWindowShouldClose(window_, GLFW_FALSE);
    if (closing_) return;

    closing_    = true;
    fade_speed_ = -1.f / fade_sec;
    last_time_  = glfwGetTime();
}

void OutputWindow::tick_fade() {
    if (fade_speed_ == 0.f) return;
    double now = glfwGetTime();
    float  dt  = (float)(now - last_time_);
    last_time_ = now;
    // без потолка один долгий кадр съедает весь фейд целиком
    if (dt < 0.f)  dt = 0.f;
    if (dt > 0.1f) dt = 0.1f;

    alpha_ += fade_speed_ * dt;
    if (alpha_ >= 1.f) { alpha_ = 1.f; fade_speed_ = 0.f; }
    if (alpha_ <= 0.f) { alpha_ = 0.f; fade_speed_ = 0.f; }
}

void OutputWindow::close_now() {
    if (!window_) return;
    GLFWwindow* prev = glfwGetCurrentContext();
    glfwMakeContextCurrent(window_);
    if (vao_)  { glDeleteVertexArrays(1, &vao_); vao_ = 0; }
    if (vbo_)  { glDeleteBuffers(1, &vbo_);      vbo_ = 0; }
    if (prog_) { glDeleteProgram(prog_);         prog_ = 0; }
    // Контекст нужно восстановить ДО уничтожения окна - иначе `prev`
    // становится невалидным, если это было то самое окно, которое мы удаляем.
    glfwMakeContextCurrent(prev == window_ ? nullptr : prev);
    glfwDestroyWindow(window_);
    window_  = nullptr;
    mon_idx_ = -1;
}

void OutputWindow::render(GLuint canvas_tex, int canvas_w, int canvas_h,
                          const OutputView& view) {
    if (!window_) return;
    // во время фейд-аута закрываем сами, по нулю альфы, а не по should_close
    if (!closing_ && glfwWindowShouldClose(window_)) { close_now(); return; }

    tick_fade();
    if (closing_ && alpha_ <= 0.f) { close_now(); return; }

    GLFWwindow* prev = glfwGetCurrentContext();
    glfwMakeContextCurrent(window_);

    int fb_w, fb_h;
    glfwGetFramebufferSize(window_, &fb_w, &fb_h);
    win_w_ = fb_w; win_h_ = fb_h;

    glBindFramebuffer(GL_FRAMEBUFFER, 0);
    glViewport(0, 0, fb_w, fb_h);
    glClearColor(0.f, 0.f, 0.f, 1.f);
    glClear(GL_COLOR_BUFFER_BIT);

    if (canvas_tex) {
        glUseProgram(prog_);
        glActiveTexture(GL_TEXTURE0);
        glBindTexture(GL_TEXTURE_2D, canvas_tex);
        glUniform1i(glGetUniformLocation(prog_, "uTex"), 0);
        glUniform2f(glGetUniformLocation(prog_, "uCanvasSize"),
                    (float)canvas_w, (float)canvas_h);
        glUniform2f(glGetUniformLocation(prog_, "uWindowSize"),
                    (float)fb_w,     (float)fb_h);
        glUniform1i(glGetUniformLocation(prog_, "uMode"), view.aspect_mode);
        glUniform2f(glGetUniformLocation(prog_, "uMirror"),
                    view.mirror_h ? 1.f : 0.f, view.mirror_v ? 1.f : 0.f);
        glUniform1f(glGetUniformLocation(prog_, "uFade"), alpha_);
        glBindVertexArray(vao_);
        glDrawArrays(GL_TRIANGLES, 0, 6);
        glBindVertexArray(0);
    }

    glfwSwapBuffers(window_);
    glfwMakeContextCurrent(prev);
}

bool OutputWindow::consume_close_request() {
    bool r = g_close_requested;
    g_close_requested = false;
    return r;
}
