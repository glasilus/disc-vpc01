#include <glad/glad.h>
#include <GLFW/glfw3.h>
#include <imgui.h>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <algorithm>
#include <filesystem>
#include <charconv>
#include <string>
#if defined(__APPLE__)
#  include <unistd.h>       // chdir
#  include <mach-o/dyld.h>  // _NSGetExecutablePath
#elif defined(_WIN32)
// NOMINMAX обязателен: windows.h иначе определяет макросы min/max, и они
// ломают std::min/std::max, которые тут используются.
#  ifndef NOMINMAX
#    define NOMINMAX
#  endif
#  ifndef WIN32_LEAN_AND_MEAN
#    define WIN32_LEAN_AND_MEAN
#  endif
#  include <windows.h>
#else
#  include <unistd.h>       // readlink
#endif

#define STB_IMAGE_IMPLEMENTATION_NOT_NEEDED  // маркер - stb_image.h уже
// реализован в другом месте сборки (overlay manager собирается с
// STB_IMAGE_IMPLEMENTATION). Подключение stb_image.h здесь без макроса
// реализации - осознанное решение: нам нужны только объявления декодера,
// чтобы вызвать stbi_load_from_memory() и превратить встроенные байты
// AUDIO.png в сырой RGBA для glfwSetWindowIcon().
#include <stb_image.h>



#include "engine/rt_engine.h"
#include "gui/rt_gui.h"
#include "gui/output_window.h"
#include "presets/preset_manager.h"
#include "control/midi_control.h"
#include "control/tablet.h"
#include "core/log.h"

// Встроенные байты AUDIO.png (генерируются cmake/embed_binary.cmake во
// время сборки). Заголовок лежит в `generated/` внутри build-директории
// и попадает в include path через target_include_directories.
#include "audio_icon_png.h"

#ifndef DISCVPC_VERSION
#define DISCVPC_VERSION "0.0.0-dev"
#endif

static constexpr int kDefaultW = 1280;
static constexpr int kDefaultH = 720;

// Папка с пресетами лежит РЯДОМ С ИСПОЛНЯЕМЫМ ФАЙЛОМ, а не в рабочей директории
// процесса. Раньше сюда передавалась относительная строка "presets", и она
// резолвилась от CWD: при запуске из ярлыка, из другой папки или из IDE
// программа искала пресеты не там, сохранение молча падало (ofstream не мог
// создать файл в несуществующей папке), а список оставался пустым.
static std::filesystem::path exe_dir() {
    namespace fs = std::filesystem;
#if defined(_WIN32)
    std::wstring buf(1024, L'\0');
    DWORD n = GetModuleFileNameW(nullptr, buf.data(), (DWORD)buf.size());
    if (n == 0) return fs::current_path();
    buf.resize(n);
    return fs::path(buf).parent_path();
#elif defined(__APPLE__)
    uint32_t sz = 0;
    _NSGetExecutablePath(nullptr, &sz);
    std::string buf(sz, '\0');
    if (_NSGetExecutablePath(buf.data(), &sz) != 0) return fs::current_path();
    buf.resize(std::strlen(buf.c_str()));
    std::error_code ec;
    fs::path p = fs::canonical(fs::path(buf), ec);
    return (ec ? fs::path(buf) : p).parent_path();
#else
    std::error_code ec;
    fs::path p = fs::read_symlink("/proc/self/exe", ec);
    if (ec) return fs::current_path();
    return p.parent_path();
#endif
}

// Абсолютный путь к папке пресетов; создаётся, если её ещё нет, чтобы
// "Save As..." работал на свежей распаковке без ручного создания папки.
static std::string presets_dir() {
    namespace fs = std::filesystem;
    fs::path dir = exe_dir() / "presets";
    std::error_code ec;
    fs::create_directories(dir, ec);
    if (ec) fprintf(stderr, "[presets] cannot create %s: %s\n",
                    dir.u8string().c_str(), ec.message().c_str());
    return dir.u8string();
}

// Всё состояние, нужное key-колбэку. Привязываем это к GLFW-окну через
// glfwSetWindowUserPointer, чтобы колбэк мог до него достучаться без глобалов.
struct App {
    RtEngine*       engine   = nullptr;
    RtGui*          gui      = nullptr;
    OutputWindow*   output   = nullptr;
    EngineSettings* settings = nullptr;
    GLFWwindow*     control  = nullptr;

    bool  show_gui       = true;  // переключается по Tab
    bool  fullscreen_ctl = false; // переключается по F11 (на control-окне)
    int   windowed_x = 100, windowed_y = 100, windowed_w = kDefaultW, windowed_h = kDefaultH;

    bool held_fx[10] = {};
    bool held_prev[10] = {};
    int held_id[10] = {};
    int held_mode[10] = {};

    // Состояние tap-tempo (кольцевой буфер меток времени последних тапов).
    double tap_times[8] = {};
    int    tap_n        = 0;

    MidiControl* midi = nullptr;
};


// Регистрирует тап; когда набирается ≥2 тапов в окне, выводим BPM и включаем
// метроном движка. Пауза >2 сек с последнего тапа сбрасывает счётчик.
static void register_tap(App* app) {
    double now = glfwGetTime();
    if (app->tap_n > 0 && now - app->tap_times[(app->tap_n - 1) % 8] > 2.0)
        app->tap_n = 0;
    app->tap_times[app->tap_n % 8] = now;
    app->tap_n++;
    int have = app->tap_n < 8 ? app->tap_n : 8;
    if (have >= 2) {
        double first = app->tap_times[(app->tap_n - have) % 8];
        double last  = app->tap_times[(app->tap_n - 1) % 8];
        double interval = (last - first) / (have - 1);
        if (interval > 0.001) {
            app->engine->set_bpm((float)(60.0 / interval));
            app->engine->metronome = true;
        }
    }
}

static void glfw_error_cb(int code, const char* msg) {
    fprintf(stderr, "GLFW error %d: %s\n", code, msg);
}

// Декодирует встроенные байты AUDIO.png (k_audio_icon_png[]) и ставит их
// иконкой заданному GLFW-окну. Best-effort: ошибка декодирования логируется,
// но не прерывает запуск. macOS игнорирует glfwSetWindowIcon (иконка в доке
// берётся из .app-бандла), так что это в основном для тайтлбара Windows и
// декораций оконных менеджеров Linux.
static void install_window_icon(GLFWwindow* w) {
    int width = 0, height = 0, channels = 0;
    unsigned char* px = stbi_load_from_memory(
        k_audio_icon_png, (int)k_audio_icon_png_len,
        &width, &height, &channels, 4);
    if (!px) {
        fprintf(stderr, "[icon] stbi_load_from_memory failed: %s\n",
                stbi_failure_reason());
        return;
    }
    GLFWimage img{ width, height, px };
    glfwSetWindowIcon(w, 1, &img);
    stbi_image_free(px);
}

static void toggle_fullscreen_control(App* app) {
    GLFWmonitor* mon = glfwGetWindowMonitor(app->control);
    if (mon) {
        glfwSetWindowMonitor(app->control, nullptr,
            app->windowed_x, app->windowed_y,
            app->windowed_w, app->windowed_h, 0);
        app->fullscreen_ctl = false;
    } else {
        glfwGetWindowPos(app->control, &app->windowed_x, &app->windowed_y);
        glfwGetWindowSize(app->control, &app->windowed_w, &app->windowed_h);
        GLFWmonitor* primary = glfwGetPrimaryMonitor();
        const GLFWvidmode* mode = glfwGetVideoMode(primary);
        glfwSetWindowMonitor(app->control, primary, 0, 0,
            mode->width, mode->height, mode->refreshRate);
        app->fullscreen_ctl = true;
    }
}

static constexpr int fx_keys[10] = {
    GLFW_KEY_Q, GLFW_KEY_W, GLFW_KEY_E, GLFW_KEY_R, GLFW_KEY_T,
    GLFW_KEY_Y, GLFW_KEY_U, GLFW_KEY_I, GLFW_KEY_O, GLFW_KEY_P
};

static int fx_key_slot(int key) {
    for (int i = 0; i < 10; ++i) if (fx_keys[i] == key) return i;
    return -1;
}

// 0, если фейд выключен - тогда output открывается и закрывается мгновенно
static float output_fade_sec(const EngineSettings* s) {
    return (s && s->out_fade) ? s->out_fade_sec : 0.f;
}

// ── Раскладка клавиш ──────────────────────────────────────────────────────────
//  Space    Старт/стоп аудио           Tab    Показать/скрыть GUI-оверлей
//  B        Blackout                   F11    Полный экран control-окна
//  F        Freeze                     Esc    Закрыть output / иначе выход
//  1..9, 0  Загрузить пресет по индексу   Q W E R T Y U I O P   переключить fx 0..9
//  [   ]    Chaos    -/+               ,   .  Cut interval  -/+
//  O        Открыть output на выбранном мониторе
//  Shift+O  Закрыть output
//  H   V    Зеркало вывода по горизонтали / вертикали
static void key_callback(GLFWwindow* w, int key, int /*sc*/, int action, int mods) {
    App* app = static_cast<App*>(glfwGetWindowUserPointer(w));
    if (!app) return;

    int slot = fx_key_slot(key);
    if (slot >= 0 && action == GLFW_RELEASE && app->held_fx[slot]) {
        auto& effect = app->settings->fx[app->held_id[slot]];
        effect.enabled = app->held_prev[slot];
        effect.mode = app->held_mode[slot];
        app->held_fx[slot] = false;
        return;
    }

    // Игнорируем клавиши, пока клавиатурный фокус у ImGui (текстовые поля и
    // т.п.) - кроме Tab (переключение GUI) и Esc (универсальный выход/закрытие).
    // Замечание: ImGui WantCaptureKeyboard валиден только после NewFrame. Мы
    // читаем сырое GLFW-событие, но сверяемся с ImGui. Для Tab/Esc проверку
    // обходим, чтобы они работали всегда.
    bool is_meta_key = (key == GLFW_KEY_TAB || key == GLFW_KEY_ESCAPE);
    if (!is_meta_key) {
        ImGuiIO* io = ImGui::GetCurrentContext() ? &ImGui::GetIO() : nullptr;
        if (io && io->WantCaptureKeyboard && io->WantTextInput) return;
    }

    if (action != GLFW_PRESS && action != GLFW_REPEAT) return;

    if (action == GLFW_PRESS && slot >= 0 && !(key == GLFW_KEY_O && (mods & GLFW_MOD_SHIFT))) {
        int id = app->settings->fx_slots[slot];
        if (id >= 0 && id < (int)FxId::COUNT) {
            auto& effect = app->settings->fx[id];
            if (app->settings->fx_hold[slot]) {
                app->held_fx[slot] = true;
                app->held_id[slot] = id;
                app->held_prev[slot] = effect.enabled;
                app->held_mode[slot] = effect.mode;
                effect.enabled = true;
                effect.mode = (int)TriggerMode::Manual;
            } else {
                effect.enabled = !effect.enabled;
            }
        }
        return;
    }

    // Дискретные действия только на нажатие
    if (action == GLFW_PRESS) {
        switch (key) {
            case GLFW_KEY_ESCAPE:
                // пока output гаснет, он формально открыт; второй Esc должен
                // выходить из приложения, а не втыкаться в идущий фейд
                if (app->output && app->output->is_open() && !app->output->is_closing()) {
                    app->output->close(output_fade_sec(app->settings));
                } else {
                    glfwSetWindowShouldClose(w, GLFW_TRUE);
                }
                return;
            case GLFW_KEY_SPACE: {
                auto& a = app->engine->audio();
                if (a.is_running()) a.stop();
                else a.start(app->gui->selected_device());  // -1 ⇒ автовыбор устройства
                return;
            }
            case GLFW_KEY_B: app->engine->blackout = !app->engine->blackout; return;
            case GLFW_KEY_F: app->engine->freeze   = !app->engine->freeze;   return;
            // зеркало вывода; GLFW отдаёт физическую клавишу, раскладка неважна
            case GLFW_KEY_H:
                app->settings->out_mirror_h = !app->settings->out_mirror_h;
                return;
            case GLFW_KEY_V:
                app->settings->out_mirror_v = !app->settings->out_mirror_v;
                return;
            case GLFW_KEY_M:
                // Циклом по всем режимам: Continuous → Cut → Scrub → Continuous
                app->settings->cut_mode = (app->settings->cut_mode + 1) % 3;
                return;
            case GLFW_KEY_TAB: app->show_gui = !app->show_gui; return;
            case GLFW_KEY_F11: toggle_fullscreen_control(app); return;
            // F1-F8: сцены. Click=recall, Shift=store.
            case GLFW_KEY_F1: case GLFW_KEY_F2: case GLFW_KEY_F3: case GLFW_KEY_F4:
            case GLFW_KEY_F5: case GLFW_KEY_F6: case GLFW_KEY_F7: case GLFW_KEY_F8: {
                int si = key - GLFW_KEY_F1;
                if (mods & GLFW_MOD_SHIFT)
                    app->gui->store_scene(si, *app->settings);
                else
                    app->gui->request_scene(si);
                return;
            }
            // Цифровой ряд: выбор активного видео (1..9 → слот 0..8, 0 → слот 9).
            // Shift+цифра вместо этого грузит пресет. Повторное нажатие цифры
            // текущего активного видео возвращает фокус на "все видео".
            case GLFW_KEY_1: case GLFW_KEY_2: case GLFW_KEY_3:
            case GLFW_KEY_4: case GLFW_KEY_5: case GLFW_KEY_6:
            case GLFW_KEY_7: case GLFW_KEY_8: case GLFW_KEY_9: {
                int idx = key - GLFW_KEY_1;
                if (mods & GLFW_MOD_SHIFT) {
                    app->gui->request_preset_by_index(idx);
                } else {
                    auto& pool = app->engine->video();
                    pool.set_active(pool.active() == idx ? -1 : idx);
                }
                return;
            }
            case GLFW_KEY_0: {
                if (mods & GLFW_MOD_SHIFT) {
                    app->gui->request_preset_by_index(9);
                } else {
                    auto& pool = app->engine->video();
                    pool.set_active(pool.active() == 9 ? -1 : 9);
                }
                return;
            }
            // Backtick / grave: явный сброс "отпустить активное видео".
            case GLFW_KEY_GRAVE_ACCENT:
                app->engine->video().set_active(-1);
                return;
            case GLFW_KEY_O:
                if (mods & GLFW_MOD_SHIFT) {
                    if (app->output) app->output->close(output_fade_sec(app->settings));
                    return;
                }
                break;
            // Tap tempo (включает метроном по сетке настуканного BPM).
            case GLFW_KEY_ENTER:
                register_tap(app);
                return;
        }
    }

    // Настройки, работающие при удержании / повторе
    switch (key) {
        case GLFW_KEY_LEFT_BRACKET:
            app->settings->chaos = std::max(0.f, app->settings->chaos - 0.02f); break;
        case GLFW_KEY_RIGHT_BRACKET:
            app->settings->chaos = std::min(1.f, app->settings->chaos + 0.02f); break;
        case GLFW_KEY_COMMA:
            app->settings->cut_interval = std::max(0.05f, app->settings->cut_interval - 0.02f); break;
        case GLFW_KEY_PERIOD:
            app->settings->cut_interval = std::min(2.f, app->settings->cut_interval + 0.02f); break;
    }
}

static void tablet_command(const nlohmann::json& cmd, App& app) {
    try {
        auto op = cmd.value("op", std::string());
        auto& s = *app.settings;
        auto& engine = *app.engine;
        if (op == "freeze") engine.freeze = !engine.freeze;
        else if (op == "blackout") engine.blackout = !engine.blackout;
        else if (op == "tap") register_tap(&app);
        else if (op == "mode") {
            int mode = cmd.at("id").get<int>();
            if (mode >= 0 && mode <= 2) s.cut_mode = mode;
        }
        else if (op == "source_auto") engine.video().set_active(-1);
        else if (op == "source_mute" || op == "source_solo" || op == "source_move" || op == "source_remove") {
            auto& pool = engine.video();
            int i = pool.index_of(cmd.at("id").get<uint64_t>());
            if (i < 0) return;
            if (op == "source_mute") pool.set_muted(i, !pool.is_muted(i));
            else if (op == "source_solo") pool.set_active(pool.active() == i ? -1 : i);
            else if (op == "source_move") {
                int direction = cmd.at("value").get<int>();
                if (direction == -1 || direction == 1) pool.move(i, i + direction);
            } else pool.remove(i);
        } else if (op == "audio_device") app.gui->select_audio_device(cmd.at("id").get<int>());
        else if (op == "audio_refresh") app.gui->refresh_audio_devices();
        else if (op == "audio_run") app.gui->request_audio(cmd.at("value").get<bool>());
        else if (op == "output_monitor" || op == "output_open") {
            int count = 0;
            glfwGetMonitors(&count);
            int monitor = cmd.at("id").get<int>();
            if (monitor >= 0 && monitor < count) {
                if (op == "output_open") app.gui->request_output(monitor);
                else app.gui->select_output_monitor(monitor);
            }
        } else if (op == "output_close") app.gui->request_output_close();
        else if (op == "mirror_h") s.out_mirror_h = cmd.at("value").get<bool>();
        else if (op == "mirror_v") s.out_mirror_v = cmd.at("value").get<bool>();
        else if (op == "scene") {
            int i = cmd.at("id").get<int>();
            if (i >= 0 && i < kMaxScenes && *app.gui->scene_name(i)) app.gui->request_scene(i);
        } else if (op == "preset") {
            int i = cmd.at("id").get<int>();
            if (i >= 0 && i < (int)app.gui->preset_names().size()) app.gui->request_preset_by_index(i);
        } else if (op == "fx" || op == "fx_level" || op == "fx_variant" || op == "fx_palette" || op == "fx_delay") {
            int i = cmd.at("id").get<int>();
            if (i < 0 || i >= (int)FxId::COUNT) return;
            if (op == "fx") s.fx[i].enabled = cmd.at("value").get<bool>();
            else if (op == "fx_level") s.fx[i].intensity = std::clamp(cmd.at("value").get<float>(), 0.f, 1.f);
            else if (op == "fx_variant" && i == (int)FxId::POSTERIZE)
                s.fx[i].variant = std::clamp(cmd.at("value").get<int>(), 0, 3);
            else if (op == "fx_variant" && i == (int)FxId::SPECTRUM)
                s.fx[i].variant = std::clamp(cmd.at("value").get<int>(), 0, 1);
            else if (op == "fx_palette" && i == (int)FxId::SPECTRUM)
                s.fx[i].palette = std::clamp(cmd.at("value").get<int>(), 0, 2);
            else if (op == "fx_delay" && (i == (int)FxId::MOTION_ECHO || i == (int)FxId::SLIT_SCAN))
                s.fx[i].delay = std::clamp(cmd.at("value").get<float>(), 0.1f, 0.8f);
        } else if (op == "camera_mode") {
            int mode = cmd.at("id").get<int>();
            if (mode >= 0 && mode <= 3) s.camera_chroma.mode = (ChromaMode)mode;
        } else if (op == "camera_device") {
            int i = cmd.at("id").get<int>();
            if (i >= -1) s.camera_device = i;
        } else if (op == "camera_color") {
            auto color = cmd.at("value").get<std::string>();
            if (color.size() != 7 || color[0] != '#') return;
            unsigned rgb = 0;
            const char* end = color.data() + color.size();
            auto result = std::from_chars(color.data() + 1, end, rgb, 16);
            if (result.ec == std::errc{} && result.ptr == end) {
                s.camera_chroma.r = (float)((rgb >> 16) & 255);
                s.camera_chroma.g = (float)((rgb >> 8) & 255);
                s.camera_chroma.b = (float)(rgb & 255);
            }
        } else if (op == "param") {
            auto id = cmd.at("id").get<std::string>();
            float v = cmd.at("value").get<float>();
            if (id == "chaos") s.chaos = std::clamp(v, 0.f, 1.f);
            else if (id == "intensity") s.master_intensity = std::clamp(v, 0.f, 1.f);
            else if (id == "cut") s.cut_interval = std::clamp(v, 0.05f, 2.f);
            else if (id == "threshold") s.sensitivity = std::clamp(v, 0.1f, 3.f);
            else if (id == "camera_tolerance") s.camera_chroma.tolerance = std::clamp(v, 0.f, 90.f);
            else if (id == "camera_softness") s.camera_chroma.softness = std::clamp(v, 0.f, 30.f);
        }
    } catch (const nlohmann::json::exception&) {}
}

static nlohmann::json tablet_state(const App& app, const std::vector<CameraInfo>& cameras) {
    const auto& s = *app.settings;
    auto& pool = app.engine->video();
    nlohmann::json state;
    state["freeze"] = app.engine->freeze;
    state["blackout"] = app.engine->blackout;
    state["cut_mode"] = s.cut_mode;
    state["params"] = {s.chaos, s.master_intensity, s.cut_interval, s.sensitivity};
    state["active"] = pool.active();
    state["sources"] = nlohmann::json::array();
    for (int i = 0; i < pool.size(); ++i) {
        const auto& path = pool.paths()[i];
        std::string name = path;
        if (path.empty() || path[0] != '[') {
            auto u8 = std::filesystem::u8path(path).filename().u8string();
            name.assign(u8.begin(), u8.end());
        }
        state["sources"].push_back({{"id", pool.source_id(i)}, {"name", name},
                                    {"muted", pool.is_muted(i)}, {"solo", pool.active() == i}});
    }
    state["presets"] = app.gui->preset_names();
    state["audio_running"] = app.engine->audio().is_running();
    state["audio_error"] = app.engine->audio().error();
    state["audio_device"] = app.gui->selected_device();
    state["audio_devices"] = nlohmann::json::array();
    for (const auto& device : app.gui->audio_devices())
        state["audio_devices"].push_back({device.index, device.name});
    state["output_open"] = app.output->is_open();
    state["monitor"] = app.gui->requested_output_monitor();
    state["monitors"] = nlohmann::json::array();
    int monitor_count = 0;
    GLFWmonitor** monitors = glfwGetMonitors(&monitor_count);
    for (int i = 0; i < monitor_count; ++i) {
        const char* name = glfwGetMonitorName(monitors[i]);
        state["monitors"].push_back({i, name ? name : "Monitor"});
    }
    state["mirror_h"] = s.out_mirror_h;
    state["mirror_v"] = s.out_mirror_v;
    state["scene"] = app.gui->current_scene();
    state["scenes"] = nlohmann::json::array();
    for (int i = 0; i < kMaxScenes; ++i) state["scenes"].push_back(app.gui->scene_name(i));
    state["effects"] = nlohmann::json::array();
    for (int i = 0; i < (int)FxId::COUNT; ++i)
        state["effects"].push_back({{"name", fx_label((FxId)i)}, {"key", fx_key((FxId)i)},
            {"enabled", s.fx[i].enabled}, {"intensity", s.fx[i].intensity},
            {"variant", s.fx[i].variant}, {"palette", s.fx[i].palette}, {"delay", s.fx[i].delay}});
    state["camera_mode"] = (int)s.camera_chroma.mode;
    state["camera_device"] = s.camera_device;
    state["cameras"] = nlohmann::json::array();
    for (const auto& camera : cameras) state["cameras"].push_back({camera.index, camera.name});
    state["camera_tolerance"] = s.camera_chroma.tolerance;
    state["camera_softness"] = s.camera_chroma.softness;
    char color[8];
    std::snprintf(color, sizeof(color), "#%02x%02x%02x", (unsigned)s.camera_chroma.r,
                  (unsigned)s.camera_chroma.g, (unsigned)s.camera_chroma.b);
    state["camera_color"] = color;
    return state;
}

int main() {
#if defined(__APPLE__)
    // .app, запущенный из Finder/Dock, наследует рабочую директорию "/", которая
    // доступна только на чтение. Все наши относительные пути (presets/, midi.json,
    // лог) тогда не смогут ни загрузиться, ни сохраниться. Переходим в доступную
    // на запись per-user директорию, чтобы приложение вело себя так же, как
    // бинарники под Windows/Linux (у них CWD рядом с исполняемым файлом).
    // Best-effort - если что-то не получится, просто остаёмся в исходной CWD.
    {
        const char* home = std::getenv("HOME");
        if (home && *home) {
            std::string dir = std::string(home) +
                              "/Library/Application Support/DiscVPC01-RT";
            std::error_code ec;
            std::filesystem::create_directories(dir + "/presets", ec);
            if (!ec) (void)chdir(dir.c_str());
        }
    }
#endif

    // Первым делом перенаправляем stderr/stdout в vpc01rt.log, чтобы после краша
    // можно было восстановить всю диагностику (включая записанную до того, как
    // подключилась хоть какая-то консоль). Логи пишутся рядом с рабочей директорией.
    Log::init();
    fprintf(stderr, "Disc VPC 01 - Realtime  v%s  (C++ edition)\n", DISCVPC_VERSION);
    fprintf(stderr, "Keybindings: Space=start/stop  B=blackout  F=freeze  M=mode  Tab=gui  F11=fullscreen\n");
    fprintf(stderr, "  1..9,0 = active video (` = release)   Shift+1..0 = load preset\n");
    fprintf(stderr, "  Q..P = assigned fx   Enter = tap tempo\n");
    fprintf(stderr, "  [ ] = chaos   , . = cut interval   Shift+O = close output   Esc = exit\n\n");

    glfwSetErrorCallback(glfw_error_cb);
    if (!glfwInit()) { fprintf(stderr, "GLFW init failed\n"); return 1; }

    glfwWindowHint(GLFW_CONTEXT_VERSION_MAJOR, 3);
    glfwWindowHint(GLFW_CONTEXT_VERSION_MINOR, 3);
    glfwWindowHint(GLFW_OPENGL_PROFILE, GLFW_OPENGL_CORE_PROFILE);
#ifdef __APPLE__
    glfwWindowHint(GLFW_OPENGL_FORWARD_COMPAT, GL_TRUE);
#endif

    GLFWwindow* window = glfwCreateWindow(kDefaultW, kDefaultH,
        "Disc VPC 01 - RT  v" DISCVPC_VERSION, nullptr, nullptr);
    if (!window) { fprintf(stderr, "Window creation failed\n"); glfwTerminate(); return 1; }

    install_window_icon(window);

    glfwMakeContextCurrent(window);
    glfwSwapInterval(1);

    if (!gladLoadGLLoader((GLADloadproc)glfwGetProcAddress)) {
        fprintf(stderr, "GLAD init failed\n"); return 1;
    }

    RtEngine engine;
    if (!engine.init(kDefaultW, kDefaultH)) {
        fprintf(stderr, "Engine init failed\n"); return 1;
    }

    const std::string kPresetsDir = presets_dir();
    fprintf(stderr, "[presets] folder: %s\n", kPresetsDir.c_str());

    EngineSettings settings;
    {
        PresetManager pm;
        pm.scan_folder(kPresetsDir);
        int bi = pm.blank_index();
        if (bi >= 0) pm.load(pm.paths()[bi], settings);
    }

    OutputWindow output;
    output.init(window);

    // Ставим свой key-колбэк ДО RtGui::init(), чтобы GLFW-бэкенд ImGui выстроил
    // его в цепочку, а не перезаписал. Указатели app заполняем до установки
    // колбэка, чтобы клавиатурное событие, случившееся прямо во время
    // инициализации ImGui (это реально происходит - ImGui опрашивает состояние),
    // не попало на нулевые поля. RtGui конструируется по умолчанию → &gui валиден
    // ещё до init; методы, вызываемые до init, просто возвращают безопасные дефолты.
    RtGui gui;
    App   app;
    app.engine   = &engine;
    app.gui      = &gui;
    app.output   = &output;
    app.settings = &settings;
    app.control  = window;
    glfwSetWindowUserPointer(window, &app);
    glfwSetKeyCallback(window, key_callback);

    if (!gui.init(window, &engine, kPresetsDir)) {
        fprintf(stderr, "GUI init failed\n"); return 1;
    }

    // ── MIDI control (опционально) ────────────────────────────────────────────
    // Полностью опционально: если нет MIDI-бэкенда/устройства, все вызовы
    // становятся no-op. Мапит физические ручки → параметры (0..1), а пэды →
    // разовые действия, с рантайм-режимом Learn, управляемым из GUI. Биндинги
    // сохраняются в midi.json.
    MidiControl midi;
    midi.load("midi.json");
    midi.init();
    midi.register_param("chaos",        [&](float v){ settings.chaos = v; });
    midi.register_param("intensity",    [&](float v){ settings.master_intensity = v; });
    midi.register_param("cut_interval", [&](float v){ settings.cut_interval = 0.05f + v * (2.f - 0.05f); });
    midi.register_param("overlay",      [&](float v){ settings.overlay_intensity = v;
                                                      if (v > 0.01f) settings.fx[(int)FxId::OVERLAYS].enabled = true; });
    midi.register_param("threshold",    [&](float v){ settings.sensitivity = 0.1f + v * (3.f - 0.1f); });
    midi.register_action("audio_toggle",[&](){ auto& a = engine.audio();
                                               if (a.is_running()) a.stop(); else a.start(gui.selected_device()); });
    midi.register_action("blackout",    [&](){ engine.blackout = !engine.blackout; });
    midi.register_action("freeze",      [&](){ engine.freeze   = !engine.freeze;   });
    midi.register_action("next_preset", [&](){ gui.request_next_preset(); });
    midi.register_action("tap",         [&](){ register_tap(&app); });
    app.midi = &midi;
    gui.set_midi(&midi);
    TabletControl tablet;
    gui.set_tablet(&tablet);
    double next_tablet_state = 0;
    bool tablet_was_running = false;
    std::vector<CameraInfo> tablet_cameras;

    // ── Основной цикл ─────────────────────────────────────────────────────────
    double prev_time = glfwGetTime();
    GLuint display_tex = 0;
    float  fps_accum   = 0.f;
    int    fps_frames  = 0;
    float  fps         = 0.f;
    bool   prev_out_open = false;

    while (!glfwWindowShouldClose(window)) {
        glfwPollEvents();
        midi.poll();
        if (tablet.running()) {
            if (!tablet_was_running) tablet_cameras = enumerate_cameras();
            for (const auto& cmd : tablet.commands()) tablet_command(cmd, app);
            double time = glfwGetTime();
            if (time >= next_tablet_state) {
                tablet.publish(tablet_state(app, tablet_cameras));
                next_tablet_state = time + 0.2;
            }
        }
        tablet_was_running = tablet.running();

        // Закрытие output-окна через его собственные ESC / X - детектим здесь,
        // чтобы освободить окно из главного потока.
        if (output.consume_close_request()) output.close(output_fade_sec(&settings));

        // Политика единственного vsync: когда output-окно открыто, оно является
        // vsync-мастером (его видит зритель); control-окно тогда свапится БЕЗ
        // vsync, чтобы они не блокировали друг друга и не создавали лишнюю
        // задержку из-за биений. Когда output закрыт, темп задаёт control-окно.
        bool out_open = output.is_open();
        if (out_open != prev_out_open) {
            glfwMakeContextCurrent(window);
            glfwSwapInterval(out_open ? 0 : 1);
            prev_out_open = out_open;
        }

        double now = glfwGetTime();
        float  dt  = (float)(now - prev_time);
        prev_time  = now;

        fps_accum  += dt;
        fps_frames++;
        if (fps_accum >= 0.5f) {
            fps        = fps_frames / fps_accum;
            fps_accum  = 0.f;
            fps_frames = 0;
        }

        // Старт/стоп аудио из GUI (кнопкой) - клавиатурный путь через Space
        // бьёт напрямую в engine.audio().
        if (gui.want_start()) {
            // Пробрасываем -1, чтобы AudioAnalyzer::start сам выбрал дефолтное
            // устройство платформы (WASAPI на Windows). Лучше для UX, чем молча
            // ничего не делать, если пользователь не выбрал устройство.
            engine.audio().start(gui.selected_device());
        }
        if (gui.want_stop()) engine.audio().stop();

        // Запросы на открытие output-окна из GUI
        if (gui.want_output_open()) {
            output.open(gui.requested_output_monitor(), output_fade_sec(&settings));
        }
        if (gui.want_output_close()) output.close(output_fade_sec(&settings));

        // Применяем отложенную загрузку пресета / сцены (по клавиатуре)
        gui.apply_pending_preset(settings);
        gui.apply_pending_scene(settings);

        // Прогоняем цепочку эффектов → текстуру канваса.
        display_tex = engine.process_frame(dt, settings);



        // Рендер control-окна.
        int fb_w, fb_h;
        glfwGetFramebufferSize(window, &fb_w, &fb_h);
        glBindFramebuffer(GL_FRAMEBUFFER, 0);
        glViewport(0, 0, fb_w, fb_h);
        glClearColor(0.f, 0.f, 0.f, 1.f);
        glClear(GL_COLOR_BUFFER_BIT);
        if (app.show_gui) {
            gui.render(settings, fps, display_tex);
        } else {
            // GUI скрыт: рисуем канвас на весь control-window тоже (для VJ
            // с одним монитором, которые используют control-окно как output).
            // тут control-окно и есть вывод, поэтому зеркало применяем
            gui.render_bare(display_tex, fb_w, fb_h,
                            settings.out_mirror_h, settings.out_mirror_v);
        }
        glfwSwapBuffers(window);

        // Рендер output-окна (второй монитор). Передаём общий aspect mode,
        // чтобы вписывание canvas→монитор шло по тому же правилу, что и
        // source→canvas; иначе output молча всё letterbox'ит.
        if (output.is_open()) {
            OutputView view;
            view.aspect_mode = settings.aspect_mode;
            view.mirror_h    = settings.out_mirror_h;
            view.mirror_v    = settings.out_mirror_v;
            output.render(display_tex, engine.canvas_width(), engine.canvas_height(), view);
        }
    }



    midi.save("midi.json");
    tablet.stop();
    output.destroy();
    gui.shutdown();
    engine.destroy();
    glfwDestroyWindow(window);
    glfwTerminate();
    Log::shutdown();
    return 0;
}
