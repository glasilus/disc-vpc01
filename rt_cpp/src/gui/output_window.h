#pragma once
#include <glad/glad.h>
#include <string>

struct GLFWwindow;
struct GLFWmonitor;

// как канвас ложится на монитор
struct OutputView {
    // 0=Contain 1=Cover 2=Stretch 3=Native, как EngineSettings::aspect_mode
    int  aspect_mode = 0;
    bool mirror_h    = false;
    bool mirror_v    = false;
};

// Второе окно без рамки - чистый видеовыход, никакого GUI и контролов.
// Использует общий OpenGL-контекст с окном управления, поэтому текстуру FBO
// канваса можно семплить из обоих окон без копирования.
//
// Типичный жизненный цикл:
//     OutputWindow out;
//     out.init(control_window);
//     ...
//     out.open(monitor_idx, fade);                   // пользователь нажал "Open"
//     out.render(canvas_tex, canvas_w, canvas_h, v);  // каждый кадр
//     out.close(fade);                               // пользователь нажал ESC
class OutputWindow {
public:
    bool init(GLFWwindow* share_context);
    void destroy();

    // Открыть fullscreen без рамки на заданном мониторе (индекс с 0). Если
    // окно уже открыто на другом мониторе, сначала закрывает его. false при
    // ошибке. fade_sec > 0 - картинка всплывает из чёрного за это время.
    bool open(int monitor_index, float fade_sec = 0.f);

    // fade_sec > 0 - окно уходит в чёрное и уничтожается только по достижении
    // нуля; всё это время оно живо и его нужно продолжать рисовать.
    void close(float fade_sec = 0.f);

    bool is_open()    const { return window_ != nullptr; }
    bool is_closing() const { return closing_; }

    // Отрисовать текстуру канваса на мониторе. Переключает GL-контекст на
    // время рендера и возвращает контекст окна управления обратно.
    void render(GLuint canvas_tex, int canvas_w, int canvas_h,
                const OutputView& view = OutputView{});

    // true, если с последнего опроса пользователь запросил закрытие (ESC
    // или крестик).
    bool consume_close_request();

    // Индекс текущего монитора (-1, если окно не открыто).
    int  monitor_index() const { return mon_idx_; }

private:
    void ensure_gl_objects();
    void close_now();   // уничтожить окно, минуя фейд
    void tick_fade();

    GLFWwindow* share_  = nullptr;   // контекст окна управления
    GLFWwindow* window_ = nullptr;
    int         mon_idx_ = -1;

    // alpha_ - множитель яркости, fade_speed_ - её приращение за секунду
    // (знак задаёт направление), closing_ - уничтожить окно на нуле.
    float  alpha_      = 1.f;
    float  fade_speed_ = 0.f;
    bool   closing_    = false;
    double last_time_  = 0.0;

    // GL-объекты созданы в контексте output-окна. VAO не шарятся между
    // GLFW-контекстами, поэтому у каждого окна свои.
    GLuint vao_ = 0, vbo_ = 0, prog_ = 0;
    int    win_w_ = 0, win_h_ = 0;
};
