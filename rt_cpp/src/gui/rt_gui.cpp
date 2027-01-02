#include "rt_gui.h"
#include "theme.h"
#include "font_loader.h"
#include "win95.h"
#include "../control/midi_control.h"
#include "../video/camera_source.h"
#include "../control/tablet.h"
#include <imgui.h>
#include <cfloat>
#include <imgui_impl_glfw.h>
#include <imgui_impl_opengl3.h>
#include <GLFW/glfw3.h>
#include <cstdio>
#include <cstring>
#include <algorithm>
#include <filesystem>

namespace fs = std::filesystem;

// ── Диалог выбора файлов (нативный Windows, UTF-8) ───────────────────────────
// На Linux/macOS основной способ загрузки - drag-and-drop в окно (drop-колбэк
// GLFW сам отдаёт UTF-8 пути на всех платформах).
#ifdef _WIN32
#define NOMINMAX
#include <windows.h>
#include <commdlg.h>
#include <shlobj.h>

static std::string wide_to_utf8(const wchar_t* w, int wlen = -1) {
    if (!w) return {};
    int len = WideCharToMultiByte(CP_UTF8, 0, w, wlen, nullptr, 0, nullptr, nullptr);
    if (len <= 0) return {};
    std::string s(wlen < 0 ? len - 1 : len, '\0');
    WideCharToMultiByte(CP_UTF8, 0, w, wlen, s.data(), len, nullptr, nullptr);
    return s;
}

static std::vector<std::string> open_file_dialog_multi(const wchar_t* filter) {
    std::vector<std::string> result;
    wchar_t buf[8192] = {};
    OPENFILENAMEW ofn{};
    ofn.lStructSize = sizeof(ofn);
    ofn.lpstrFilter = filter;
    ofn.lpstrFile   = buf;
    ofn.nMaxFile    = sizeof(buf) / sizeof(wchar_t);
    ofn.Flags       = OFN_FILEMUSTEXIST | OFN_ALLOWMULTISELECT | OFN_EXPLORER;
    if (!GetOpenFileNameW(&ofn)) return result;
    // Результат мультивыбора: dir\0file1\0file2\0\0
    wchar_t* p = buf;
    std::wstring wdir = p; p += wdir.size() + 1;
    std::string dir = wide_to_utf8(wdir.c_str(), (int)wdir.size());
    if (*p == L'\0') { result.push_back(dir); return result; }
    while (*p) {
        std::wstring wf = p; p += wf.size() + 1;
        std::string f = wide_to_utf8(wf.c_str(), (int)wf.size());
        result.push_back(dir + "\\" + f);
    }
    return result;
}

static std::string open_folder_dialog() {
    wchar_t buf[MAX_PATH] = {};
    BROWSEINFOW bi{};
    bi.lpszTitle = L"Select Folder";
    bi.ulFlags   = BIF_RETURNONLYFSDIRS | BIF_NEWDIALOGSTYLE;
    LPITEMIDLIST pidl = SHBrowseForFolderW(&bi);
    if (!pidl) return {};
    SHGetPathFromIDListW(pidl, buf);
    CoTaskMemFree(pidl);
    return wide_to_utf8(buf);
}
#elif defined(__APPLE__)
// Переадресация в реализацию на Cocoa NSOpenPanel (mac_dialogs.mm).
#include "native_dialogs.h"
static std::vector<std::string> open_file_dialog_multi(const wchar_t*) { return native_open_files(); }
static std::string open_folder_dialog() { return native_open_folder(); }
#else
static std::vector<std::string> open_file_dialog_multi(const wchar_t*) { return {}; }
static std::string open_folder_dialog() { return {}; }
#endif

// ── Мост для drop-колбэка (GLFW отдаёт указатель на окно, а не `this`) ───────
static RtGui* g_drop_owner = nullptr;
static void drop_callback(GLFWwindow* /*w*/, int count, const char** paths) {
    if (!g_drop_owner) return;
    g_drop_owner->handle_drop(count, paths);
}

bool RtGui::init(GLFWwindow* window, RtEngine* engine, const std::string& presets_folder) {
    window_         = window;
    engine_         = engine;
    presets_folder_ = presets_folder;

    IMGUI_CHECKVERSION();
    ImGui::CreateContext();
    ImGuiIO& io = ImGui::GetIO();
    io.IniFilename = nullptr;

    // Шрифт с кириллицей нужно загрузить ДО того, как GL-бэкенд соберёт атлас -
    // иначе кириллица отрисуется как '?'.
    FontLoader::load_default(14.f);

    ImGui_ImplGlfw_InitForOpenGL(window, true);
    ImGui_ImplOpenGL3_Init("#version 330");

    Theme::apply_win95();

    // Основной способ загрузки файлов кроссплатформенный - drag-and-drop. GLFW
    // сам отдаёт UTF-8 пути на Win/macOS/Linux, поэтому для базового сценария
    // платформенные диалоги не нужны.
    g_drop_owner = this;
    glfwSetDropCallback(window, drop_callback);

    presets_.scan_folder(presets_folder_);
    int bi = presets_.blank_index();
    if (bi >= 0) preset_idx_ = bi;

    return true;
}

void RtGui::shutdown() {
    if (g_drop_owner == this) g_drop_owner = nullptr;
    ImGui_ImplOpenGL3_Shutdown();
    ImGui_ImplGlfw_Shutdown();
    ImGui::DestroyContext();
}

static bool has_ext(const std::string& s, std::initializer_list<const char*> exts) {
    auto pos = s.find_last_of('.');
    if (pos == std::string::npos) return false;
    std::string e = s.substr(pos);
    for (char& c : e) c = (char)std::tolower((unsigned char)c);
    for (auto* x : exts) if (e == x) return true;
    return false;
}

void RtGui::handle_drop(int count, const char** paths) {
    static const std::initializer_list<const char*> kVideoExts =
        {".mp4",".avi",".mov",".mkv",".mpg",".mpeg",".wmv",".webm",".m4v",".flv"};
    static const std::initializer_list<const char*> kImageExts =
        {".png",".jpg",".jpeg",".bmp",".gif",".tga"};

    try {
        bool any_image_folder = false;
        for (int i = 0; i < count; ++i) {
            std::error_code ec;
            fs::path p = fs::u8path(paths[i]);
            if (fs::is_directory(p, ec)) {
                bool has_image = false;
                try {
                    for (auto it = fs::recursive_directory_iterator(p, ec);
                         it != fs::recursive_directory_iterator();
                         it.increment(ec)) {
                        if (ec) break;
                        if (!it->is_regular_file(ec)) continue;
                        auto u8 = it->path().u8string();
                        std::string sp(u8.begin(), u8.end());
                        if (has_ext(sp, kVideoExts))      engine_->video().add_source(sp);
                        else if (has_ext(sp, kImageExts)) has_image = true;
                    }
                } catch (const std::exception& e) {
                    fprintf(stderr, "[drop] scan error: %s\n", e.what());
                }
                if (has_image && !any_image_folder) {
                    auto u8 = p.u8string();
                    engine_->overlays().load_folder(std::string(u8.begin(), u8.end()));
                    any_image_folder = true;
                }
            } else if (fs::is_regular_file(p, ec)) {
                auto u8 = p.u8string();
                std::string sp(u8.begin(), u8.end());
                if (has_ext(sp, kVideoExts))      engine_->video().add_source(sp);
                else if (has_ext(sp, kImageExts)) engine_->video().add_image(sp);
            }
        }
    } catch (const std::exception& e) {
        fprintf(stderr, "[drop] fatal: %s\n", e.what());
    }
}

void RtGui::render(EngineSettings& settings, float fps, GLuint display_tex) {
    ImGui_ImplOpenGL3_NewFrame();
    ImGui_ImplGlfw_NewFrame();
    ImGui::NewFrame();

    int win_w, win_h;
    glfwGetWindowSize(window_, &win_w, &win_h);

    // Layout на всё окно в стиле dockspace
    ImGui::SetNextWindowPos({0, 0});
    ImGui::SetNextWindowSize({(float)win_w, (float)win_h});
    ImGui::Begin("##root", nullptr,
        ImGuiWindowFlags_NoTitleBar | ImGuiWindowFlags_NoResize |
        ImGuiWindowFlags_NoMove     | ImGuiWindowFlags_NoBringToFrontOnFocus |
        ImGuiWindowFlags_NoScrollbar);

    // ── Верхняя полоса: превью + аудио-метры + транспорт ──────────────────────
    // Превью здесь - просто МИНИАТЮРА, реальный вывод идёт через отдельное
    // OutputWindow на выбранном мониторе. Это освобождает основную площадь
    // control-окна под элементы управления, что и нужно VJ на рабочей поверхности.
    const float kPrevH = 180.f;
    const float kPrevW = 320.f;
    ImGui::BeginChild("##prev", {kPrevW, kPrevH}, false);
    draw_video_preview(display_tex, (int)kPrevW, (int)kPrevH);
    ImGui::EndChild();

    ImGui::SameLine();
    ImGui::BeginChild("##topbar", {win_w - kPrevW - 16.f, kPrevH}, false);
    draw_transport(settings, fps);
    ImGui::EndChild();

    ImGui::Separator();

    // ── Панели управления (4 колонки) ─────────────────────────────────────────
    // Контент распределён по колонкам так, чтобы ни одна не пустовала:
    //   1 Master   : мастер-слайдеры + канвас + аудиоустройство/метры
    //   2 Effects  : гейт FX-региона + сгруппированный список эффектов (самая
    //                длинная колонка, поэтому ей отдаём чуть больше ширины)
    //   3 Sources  : видеофайлы + оверлеи + chroma-key композитинг
    //   4 Session  : пресеты + output + MIDI learn
    const float kGap = 8.f;
    float avail_w = win_w - kGap * 3.f - 8.f;
    float narrow  = avail_w * 0.225f;   // колонки 1,3,4
    float wide    = avail_w - narrow * 3.f; // колонке 2 (эффекты) достаётся остаток
    float ctrl_h  = win_h - kPrevH - 40.f;

    ImGui::BeginChild("##master",  {narrow, ctrl_h}, true);
    Win95::title_bar("Master");
    draw_master_panel(settings);
    ImGui::Separator();
    draw_audio_panel(settings);
    ImGui::EndChild();

    ImGui::SameLine(0.f, kGap);
    ImGui::BeginChild("##effects", {wide, ctrl_h}, true);
    Win95::title_bar("Effects");
    draw_effects_panel(settings);
    ImGui::EndChild();

    ImGui::SameLine(0.f, kGap);
    ImGui::BeginChild("##sources", {narrow, ctrl_h}, true);
    Win95::title_bar("Video / Overlays");
    draw_video_panel(settings);
    ImGui::Separator();
    draw_overlay_panel(settings);
    ImGui::Separator();
    draw_chroma_panel(settings);
    ImGui::EndChild();

    ImGui::SameLine(0.f, kGap);
    ImGui::BeginChild("##session", {narrow, ctrl_h}, true);
    Win95::title_bar("Presets / Output / MIDI");
    draw_scenes_panel(settings);
    ImGui::Separator();
    draw_presets_panel(settings);
    ImGui::Separator();
    draw_output_panel(settings);
    ImGui::Separator();
    draw_midi_panel();
    if (tablet_) {
        ImGui::Separator();
        ImGui::TextUnformatted("TABLET CONTROL");
        if (tablet_->running()) {
            if (ImGui::Button("Stop tablet control")) tablet_->stop();
            for (const auto& address : tablet_->addresses()) {
                ImGui::TextWrapped("%s", address.c_str());
                ImGui::PushID(address.c_str());
                if (ImGui::SmallButton("Copy address")) ImGui::SetClipboardText(address.c_str());
                ImGui::PopID();
            }
        } else {
            if (ImGui::Button("Start tablet control")) tablet_->start();
            if (!tablet_->error().empty()) ImGui::TextWrapped("%s", tablet_->error().c_str());
        }
    }
    ImGui::EndChild();

    ImGui::End();

    ImGui::Render();
    ImGui_ImplOpenGL3_RenderDrawData(ImGui::GetDrawData());
}

void RtGui::draw_video_preview(GLuint tex, int win_w, int win_h,
                               bool mirror_h, bool mirror_v) {
    // Сохраняем аспект канваса внутри выделенного прямоугольника превью
    // (letterbox / pillarbox с чёрными полосами).
    int cw = engine_->canvas_width();
    int ch = engine_->canvas_height();
    float cA = (cw > 0 && ch > 0) ? (float)cw / (float)ch : 16.f / 9.f;
    float winA = (float)win_w / (float)std::max(1, win_h);

    float img_w, img_h;
    if (winA > cA) { img_h = (float)win_h;          img_w = img_h * cA; }
    else           { img_w = (float)win_w;          img_h = img_w / cA; }

    ImVec2 origin = ImGui::GetCursorScreenPos();
    ImGui::Dummy({(float)win_w, (float)win_h});
    ImDrawList* dl = ImGui::GetWindowDrawList();
    dl->AddRectFilled(origin, {origin.x + win_w, origin.y + win_h}, IM_COL32(0,0,0,255));

    ImVec2 img_pos = {origin.x + (win_w - img_w) * 0.5f,
                      origin.y + (win_h - img_h) * 0.5f};
    if (tex != 0) {
        // база перевёрнута по вертикали под GL-FBO; зеркало - обмен концов оси
        ImVec2 uv0 = { mirror_h ? 1.f : 0.f, mirror_v ? 0.f : 1.f };
        ImVec2 uv1 = { mirror_h ? 0.f : 1.f, mirror_v ? 1.f : 0.f };
        dl->AddImage((ImTextureID)(intptr_t)tex,
                     img_pos, {img_pos.x + img_w, img_pos.y + img_h},
                     uv0, uv1);
    } else {
        dl->AddText({origin.x + win_w * 0.5f - 40, origin.y + win_h * 0.5f},
                    IM_COL32(128,128,128,255), "No video loaded");
    }
}

void RtGui::draw_transport(EngineSettings& s, float fps) {
    // Слева: большая кнопка START/STOP + переключатели.
    if (!engine_->audio().is_running()) {
        if (Win95::button("START", 110.f, 32.f)) want_start_ = true;
    } else {
        if (Win95::button("STOP",  110.f, 32.f)) want_stop_ = true;
    }
    ImGui::SameLine();
    ImGui::BeginGroup();
    ImGui::Checkbox("Freeze##tr",     &engine_->freeze);
    ImGui::Checkbox("Blackout##tr",   &engine_->blackout);
    ImGui::EndGroup();
    ImGui::SameLine();
    ImGui::BeginGroup();
    static const char* kCutLabels[] = {"Continuous", "Cut on beat", "Scrub"};
    ImGui::SetNextItemWidth(120.f);
    ImGui::Combo("Mode##tr", &s.cut_mode, kCutLabels, 3);
    if (s.cut_mode == 2) {
        // Кеш строится в фоне; пока он неполный, скраб ходит по уже готовому
        // отрезку. Показываем прогресс, иначе поведение выглядит необъяснимым.
        int n = engine_->video().scrub_frame_count();
        ImGui::TextDisabled("Scrub buf: %d fr", n);
    }
    ImGui::Text("FPS: %.0f", fps);
    ImGui::EndGroup();

    ImGui::SameLine();
    ImGui::BeginGroup();
    // Метроном tap-tempo: несколько нажатий TAP взводят синтетическую сетку
    // битов, которая ИЛИ-ится с аудиодетектором (держит каты/эффекты в темпе,
    // даже если бит в сигнале слабый). Управляется также с клавиатуры (Enter)
    // и с MIDI.
    if (Win95::button("TAP", 60.f, 22.f)) gui_tap();
    ImGui::SameLine();
    ImGui::Checkbox("Metro##tr", &engine_->metronome);
    if (engine_->bpm() > 1.f) ImGui::Text("BPM: %.0f", engine_->bpm());
    else                      ImGui::TextDisabled("BPM: --");
    ImGui::TextDisabled("FX bank %d/%d", fx_bank_ + 1, ((int)FxId::COUNT + 9) / 10);
    ImGui::EndGroup();

    ImGui::Separator();

    // Справа: живые аудио-метры, текущий сегмент, строка устройства.
    AudioStats st = engine_->audio().get_stats();
    float vals[3]     = { st.bass, st.mid, st.treble };
    const char* lbl[3]= {"Bass", "Mid ", "Treb"};
    for (int i = 0; i < 3; ++i) {
        float v = std::min(vals[i] / 0.3f, 1.f);
        ImGui::TextUnformatted(lbl[i]); ImGui::SameLine();
        ImGui::ProgressBar(v, {-FLT_MIN, 10}, "");
    }
    ImGui::Text("Segment: %s   %s",
        segment_name(engine_->current_segment().type),
        st.beat ? "BEAT" : "----");

    const char* dev_label = (selected_device_ >= 0 &&
                             selected_device_ < (int)devices_.size())
                          ? devices_[selected_device_].name.c_str()
                          : "(устройство не выбрано - подберётся автоматически при Start)";
    ImGui::TextDisabled("Device: %s", dev_label);

    // Диагностика: счётчик вызовов аудио-колбэка. Если running_, но счётчик
    // стоит на 0 - поток открыт, но ОС не отдаёт сэмплы.
    if (engine_->audio().is_running()) {
        ImGui::TextDisabled("Audio cb: %u   sr=%d Hz",
            engine_->audio().callback_count(),
            engine_->audio().sample_rate());
    }

    // Индикатор активного видео. Показывает номер клавиатурного слота, чтобы
    // биндинг был понятен без подсказок прямо во время сета.
    int act = engine_->video().active();
    int total = engine_->video().size();
    if (total == 0) {
        ImGui::TextDisabled("Video: (none loaded)");
    } else if (act < 0) {
        ImGui::TextDisabled("Video: pool (%d files)   1..0 = focus", total);
    } else {
        ImGui::Text("Video: #%d of %d   %d=release",
                    act + 1, total, (act + 1) % 10);
    }
}

void RtGui::draw_master_panel(EngineSettings& s) {
    ImGui::TextUnformatted("MASTER");
    ImGui::Separator();
    ImGui::SliderFloat("Chaos##m",     &s.chaos,            0.f, 1.f, "%.2f");
    ImGui::SliderFloat("Intensity##m", &s.master_intensity, 0.f, 1.f, "%.2f");
    // Чем выше значение, тем выше порог аудио-гейта: сегменты/эффекты
    // реагируют только на более громкие места (это порог шумоподавления,
    // а не усиление).
    ImGui::SliderFloat("Gate Thresh##m", &s.sensitivity,    0.1f,3.f, "%.2f");
    if (ImGui::IsItemHovered())
        ImGui::SetTooltip("Audio gate level: higher = only louder material reacts.");
    ImGui::SliderFloat("Cut Interval", &s.cut_interval,     0.05f,2.f,"%.2f");

    ImGui::Separator();
    ImGui::TextUnformatted("CANVAS");

    // Пресет разрешения канваса
    int cur_preset = canvas_preset_;
    const char* cur_label = kCanvasPresets[cur_preset].label;
    if (ImGui::BeginCombo("Resolution", cur_label)) {
        for (int i = 0; i < kCanvasPresetCount; ++i) {
            bool sel = (i == cur_preset);
            if (ImGui::Selectable(kCanvasPresets[i].label, sel)) {
                canvas_preset_ = i;
                engine_->set_canvas_size(kCanvasPresets[i].width,
                                         kCanvasPresets[i].height);
            }
        }
        ImGui::EndCombo();
    }

    // Режим вписывания по аспекту
    static const char* kAspectLabels[] = {"Contain", "Cover", "Stretch", "Native 1:1"};
    ImGui::Combo("Scale Mode", &s.aspect_mode, kAspectLabels, 4);
}

// Рисует строку одного эффекта: цветной чекбокс (синий, если эффект в
// активном банке клавиш) и, если включен, компактную строку настроек с отступом.
void RtGui::draw_effect_row(EngineSettings& s, int i, int b0, int b1) {
    static const char* modes[] = {"Auto", "Beat", "Sustain", "Manual"};
    // Ряд клавиш клавиатуры, переключающий текущий банк, по порядку слотов.
    static const char* kBankKeys[10] = {"Q","W","E","R","T","Y","U","I","O","P"};
    ImGui::PushID(i);
    int  slot    = fx_id_to_slot(i);
    bool in_bank = (slot >= b0 && slot <= b1);
    // Тот же тёмно-синий, что у заголовков и выделения в теме (ImGuiCol_Header).
    // Светло-голубой, который стоял тут раньше, давал контраст ~1.2:1 на сером
    // фоне Win95 и практически не читался; этот даёт ~8.7:1.
    if (in_bank) ImGui::PushStyleColor(ImGuiCol_Text, IM_COL32(0, 0, 128, 255));
    if (in_bank) {
        // Добавляем в начало строки физическую клавишу-переключатель, чтобы
        // биндинг был понятен прямо в интерфейсе (например "[E] Stutter").
        char label[96];
        std::snprintf(label, sizeof(label), "[%s] %s", kBankKeys[slot - b0], fx_label((FxId)i));
        ImGui::Checkbox(label, &s.fx[i].enabled);
    } else {
        ImGui::Checkbox(fx_label((FxId)i), &s.fx[i].enabled);
    }
    if (in_bank) ImGui::PopStyleColor();
    if (ImGui::IsItemHovered()) ImGui::SetTooltip("%s", fx_tip((FxId)i));

    // Настройки показываются только пока эффект включен - так список легче
    // просматривать. Strength масштабирует шейдер; Mode задаёт, как эффектом
    // управляет аудио-огибающая; Chance ограничивает, как часто режимы
    // Auto/Beat срабатывают на подходящем музыкальном событии.
    if (s.fx[i].enabled) {
        ImGui::Indent(16.f);
        ImGui::SetNextItemWidth(78.f);
        ImGui::SliderFloat("##str", &s.fx[i].intensity, 0.f, 1.f, "S %.2f");
        if (ImGui::IsItemHovered()) ImGui::SetTooltip("Strength");
        ImGui::SameLine();
        ImGui::SetNextItemWidth(80.f);
        ImGui::Combo("##mode", &s.fx[i].mode, modes, 4);
        if (s.fx[i].mode == (int)TriggerMode::Auto ||
            s.fx[i].mode == (int)TriggerMode::Beat) {
            ImGui::SameLine();
            ImGui::SetNextItemWidth(78.f);
            ImGui::SliderFloat("##chc", &s.fx[i].chance, 0.f, 1.f, "C %.2f");
            if (ImGui::IsItemHovered()) ImGui::SetTooltip("Chance to fire on a beat/accent");
        }
        ImGui::Unindent(16.f);
    }
    ImGui::PopID();
}

void RtGui::draw_effects_panel(EngineSettings& s) {
    ImGui::TextUnformatted("EFFECTS");
    ImGui::SameLine();
    // Синие строки [Q]..[P] ниже - это те, что сейчас переключаются
    // клавиатурой; \ переключает на следующий банк. Слоты идут в порядке
    // сгруппированного списка, поэтому банк всегда непрерывный диапазон.
    int b0 = fx_bank_ * 10;
    int b1 = std::min(b0 + 9, (int)FxId::COUNT - 1);
    ImGui::TextDisabled("(keys Q..P  \\ = bank %d/%d)",
                        fx_bank_ + 1, ((int)FxId::COUNT + 9) / 10);

    // Гейт FX-региона: собственный chroma key, не зависит от overlay chroma.
    int gate = s.fx_gate.enabled ? (s.fx_gate.region == 1 ? 2 : 1) : 0;
    static const char* kGateLabels[] = {"Everywhere", "Foreground only", "Background only"};
    ImGui::SetNextItemWidth(150.f);
    if (ImGui::Combo("FX Region", &gate, kGateLabels, 3)) {
        s.fx_gate.enabled = (gate != 0);
        s.fx_gate.region = (gate == 2) ? 1 : 0;
    }
    if (ImGui::IsItemHovered())
        ImGui::SetTooltip("Limit effects to the keyed foreground or background.\nUses its own chroma key settings below.");
    if (gate != 0) {
        static const char* ck_modes[] = {"None","Dominant","Secondary","Manual"};
        ImGui::SetNextItemWidth(120.f);
        auto& key = s.fx_gate.key;
        int mode = (int)key.mode;
        if (ImGui::Combo("Gate Key##gck", &mode, ck_modes, 4)) key.mode = (ChromaMode)mode;
        if (mode != 0) {
            ImGui::SliderFloat("Tolerance##gck",  &key.tolerance, 0.f, 90.f, "%.1f");
            ImGui::SliderFloat("Softness##gck",   &key.softness,  0.f, 30.f, "%.1f");
            if (mode == 3) {
                float color[] = {key.r / 255.f, key.g / 255.f, key.b / 255.f};
                if (ImGui::ColorEdit3("Key Color##gck", color)) {
                    key.r = color[0] * 255.f; key.g = color[1] * 255.f; key.b = color[2] * 255.f;
                }
            }
        }
    }
    ImGui::Separator();

    bool shown[(int)FxId::COUNT] = {};

    // Сворачиваемые секции категорий в каноническом порядке. В заголовке
    // видно счётчик включено/всего - активные эффекты видны без разворачивания.
    for (int g = 0; g < kFxGroupOrderCount; ++g) {
        const char* grp = kFxGroupOrder[g];
        int total = 0, on = 0;
        for (int i = 0; i < (int)FxId::COUNT; ++i)
            if (std::strcmp(fx_group((FxId)i), grp) == 0) { total++; if (s.fx[i].enabled) on++; }
        if (total == 0) continue;
        char hdr[80];
        std::snprintf(hdr, sizeof(hdr), "%s  (%d/%d)###grp_%s", grp, on, total, grp);
        if (ImGui::CollapsingHeader(hdr, ImGuiTreeNodeFlags_DefaultOpen)) {
            for (int i = 0; i < (int)FxId::COUNT; ++i) {
                if (std::strcmp(fx_group((FxId)i), grp) != 0) continue;
                shown[i] = true;
                draw_effect_row(s, i, b0, b1);
            }
        } else {
            for (int i = 0; i < (int)FxId::COUNT; ++i)
                if (std::strcmp(fx_group((FxId)i), grp) == 0) shown[i] = true;
        }
    }

    // Подстраховка: эффект из группы, не входящей в канонический порядок,
    // всё равно показывается (новая группа не может стать недоступной в UI).
    bool any_other = false;
    for (int i = 0; i < (int)FxId::COUNT; ++i) if (!shown[i]) { any_other = true; break; }
    if (any_other && ImGui::CollapsingHeader("OTHER###grp_other", ImGuiTreeNodeFlags_DefaultOpen)) {
        for (int i = 0; i < (int)FxId::COUNT; ++i)
            if (!shown[i]) draw_effect_row(s, i, b0, b1);
    }
}

void RtGui::draw_video_panel(EngineSettings& settings) {
    ImGui::TextUnformatted("SOURCES");
    ImGui::Separator();

    if (ImGui::Button("Add Videos")) {
        auto files = open_file_dialog_multi(
            L"Video Files\0*.mp4;*.avi;*.mov;*.mkv;*.mpg;*.mpeg;*.wmv;*.webm\0All\0*.*\0\0");
        for (auto& f : files)
            engine_->video().add_source(f);
    }
    ImGui::SameLine();
    if (ImGui::Button("Add Images")) {
        auto files = open_file_dialog_multi(
            L"Images\0*.png;*.jpg;*.jpeg;*.bmp;*.tga\0All\0*.*\0\0");
        for (auto& f : files)
            engine_->video().add_image(f);
    }

    // Камеры (кэшируем список, обновляем по кнопке)
    static std::vector<CameraInfo> cached_cams;
    static bool cams_scanned = false;
    if (!cams_scanned) {
        cached_cams = enumerate_cameras();
        cams_scanned = true;
    }
    // Раньше при пустом списке не рисовалось вообще ничего - выглядело так,
    // будто камер в программе нет как функции. Теперь состояние всегда видно,
    // а неудачное открытие устройства сообщается, а не молчит.
    if (cached_cams.empty()) {
        ImGui::TextDisabled("(no cameras found)");
    } else {
        ImGui::SetNextItemWidth(180.f);
        if (ImGui::BeginCombo("##cam_combo", "Add Camera...")) {
            for (auto& c : cached_cams) {
                if (ImGui::Selectable(c.name.c_str())) {
                    int before = engine_->video().size();
                    engine_->video().add_camera(c.index);
                    cam_err_ = (engine_->video().size() > before)
                             ? std::string()
                             : "Cannot open \"" + c.name + "\" - see vpc01rt.log";
                }
            }
            ImGui::EndCombo();
        }
    }
    ImGui::SameLine();
    if (ImGui::SmallButton("Scan##cam")) {
        cached_cams = enumerate_cameras();
        cam_err_.clear();
    }
    if (!cam_err_.empty()) {
        ImGui::PushStyleColor(ImGuiCol_Text, IM_COL32(128, 0, 0, 255));
        ImGui::TextWrapped("%s", cam_err_.c_str());
        ImGui::PopStyleColor();
    }

    const char* camera_label = "Off";
    for (const auto& c : cached_cams)
        if (c.index == engine_->camera_overlay()) camera_label = c.name.c_str();
    if (ImGui::BeginCombo("Camera overlay", camera_label)) {
        if (ImGui::Selectable("Off", engine_->camera_overlay() < 0)) {
            engine_->set_camera_overlay(-1);
            settings.camera_device = -1;
        }
        for (const auto& c : cached_cams) {
            if (ImGui::Selectable(c.name.c_str(), engine_->camera_overlay() == c.index)) {
                if (engine_->set_camera_overlay(c.index)) {
                    settings.camera_device = c.index;
                    cam_err_.clear();
                } else {
                    cam_err_ = "Cannot open \"" + c.name + "\" - see vpc01rt.log";
                }
            }
        }
        ImGui::EndCombo();
    }

    ImGui::SameLine();
    if (ImGui::Button("Clear")) engine_->video().clear();
    ImGui::TextDisabled("(drag files/folders into window)");

    auto& pool = engine_->video();
    const auto& paths = pool.paths();
    int active = pool.active();

    if (active >= 0 && active < (int)paths.size()) {
        ImGui::TextDisabled("Active: #%d (click again or 0 to release)", active + 1);
    } else {
        ImGui::TextDisabled("Active: pool (click row to focus, 1..0 = pick)");
    }

    ImGui::BeginChild("##vlist", {0, 140}, true);
    int to_remove = -1;
    int move_from = -1, move_to = -1;
    for (int i = 0; i < (int)paths.size(); ++i) {
        ImGui::PushID(i);
        bool muted = pool.is_muted(i);

        // Mute
        if (muted) ImGui::PushStyleColor(ImGuiCol_Button, {0.6f,0.2f,0.2f,1.f});
        if (ImGui::SmallButton(muted ? "M##m" : " ##m")) pool.set_muted(i, !muted);
        if (muted) ImGui::PopStyleColor();
        if (ImGui::IsItemHovered()) ImGui::SetTooltip(muted ? "Unmute" : "Mute");

        ImGui::SameLine();
        // Delete
        if (ImGui::SmallButton("X##d")) to_remove = i;
        if (ImGui::IsItemHovered()) ImGui::SetTooltip("Remove");

        ImGui::SameLine();
        ImGui::BeginDisabled(i == 0);
        if (ImGui::SmallButton("^##up")) { move_from = i; move_to = i - 1; }
        ImGui::EndDisabled();
        ImGui::SameLine();
        ImGui::BeginDisabled(i + 1 == pool.size());
        if (ImGui::SmallButton("v##down")) { move_from = i; move_to = i + 1; }
        ImGui::EndDisabled();
        ImGui::SameLine();
        // Source name + solo
        std::string name;
        if (paths[i].size() > 0 && paths[i][0] == '[') {
            name = paths[i];
        } else {
            auto u8 = fs::u8path(paths[i]).filename().u8string();
            name.assign(u8.begin(), u8.end());
        }
        char label[512];
        const char* prefix = (i == active) ? "[S] " : muted ? "[M] " : "    ";
        std::snprintf(label, sizeof(label), "%s%d. %s##v",
                      prefix,
                      (i + 1) % 10,
                      name.c_str());
        bool selected = (i == active);
        if (muted) ImGui::PushStyleColor(ImGuiCol_Text, {0.5f,0.5f,0.5f,1.f});
        if (ImGui::Selectable(label, selected)) {
            pool.set_active(selected ? -1 : i);
        }
        if (muted) ImGui::PopStyleColor();
        ImGui::PopID();
    }
    if (to_remove >= 0) pool.remove(to_remove);
    else if (move_from >= 0) pool.move(move_from, move_to);
    ImGui::EndChild();
}

const std::vector<AudioDevice>& RtGui::audio_devices() {
    if (devices_dirty_) {
        devices_ = engine_->audio().enumerate_devices();
        devices_dirty_ = false;
    }
    return devices_;
}

void RtGui::select_audio_device(int index) {
    const auto& devices = audio_devices();
    int selected = -1;
    if (index >= 0) {
        for (int i = 0; i < (int)devices.size(); ++i)
            if (devices[i].index == index) { selected = i; break; }
        if (selected < 0) return;
    }
    if (selected == selected_device_) return;
    selected_device_ = selected;
    if (engine_->audio().is_running()) want_start_ = true;
}

void RtGui::refresh_audio_devices() {
    if (engine_->audio().is_running()) return;
    selected_device_ = -1;
    engine_->audio().refresh_devices();
    devices_dirty_ = true;
}

void RtGui::draw_audio_panel(EngineSettings& s) {
    ImGui::TextUnformatted("AUDIO");
    ImGui::Separator();

    if (devices_dirty_) {
        devices_ = engine_->audio().enumerate_devices();
        devices_dirty_ = false;
    }

    ImGui::BeginDisabled(engine_->audio().is_running());
    if (ImGui::Button("Refresh##dev")) {
        selected_device_ = -1;
        engine_->audio().refresh_devices();
        devices_dirty_ = true;
    }
    ImGui::EndDisabled();
    if (!engine_->audio().error().empty())
        ImGui::TextWrapped("Audio: %s", engine_->audio().error().c_str());
    if (devices_.empty())
        ImGui::TextDisabled("No audio inputs found. Refresh to rescan.");

    // Выпадающий список устройств
    const char* preview = (selected_device_ >= 0 && selected_device_ < (int)devices_.size())
        ? devices_[selected_device_].name.c_str() : "Default";
    if (ImGui::BeginCombo("Device", preview)) {
        if (ImGui::Selectable("Default", selected_device_ < 0) && selected_device_ >= 0) {
            selected_device_ = -1;
            if (engine_->audio().is_running()) want_start_ = true;
        }
        for (int i = 0; i < (int)devices_.size(); ++i) {
            bool sel = (selected_device_ == i);
            if (ImGui::Selectable(devices_[i].name.c_str(), sel) && !sel) {
                selected_device_ = i;
                if (engine_->audio().is_running()) want_start_ = true;
            }
        }
        ImGui::EndCombo();
    }

    // Аудио-метры
    AudioStats st = engine_->audio().get_stats();
    float vals[3] = { st.bass, st.mid, st.treble };
    const char* labels[3] = {"B","M","T"};
    for (int i = 0; i < 3; ++i) {
        float v = std::min(vals[i] / 0.3f, 1.f);
        ImGui::ProgressBar(v, {30, 12}, ""); ImGui::SameLine();
        ImGui::TextUnformatted(labels[i]);   ImGui::SameLine();
    }
    ImGui::NewLine();
    if (st.beat) ImGui::TextColored({1,0.8f,0,1}, "BEAT");
    else         ImGui::TextDisabled("----");
}

void RtGui::draw_overlay_panel(EngineSettings& s) {
    ImGui::TextUnformatted("OVERLAYS");
    ImGui::Separator();

    if (ImGui::Button("Load Folder##ov")) {
        std::string folder = open_folder_dialog();
        if (!folder.empty()) engine_->overlays().load_folder(folder);
    }
    int n_overlays = (int)engine_->overlays().size();
    ImGui::Text("Loaded: %d image(s)", n_overlays);

    if (ImGui::SliderFloat("OvIntensity", &s.overlay_intensity, 0.f, 1.f, "%.2f")) {
        if (s.overlay_intensity > 0.01f)
            s.fx[(int)FxId::OVERLAYS].enabled = true;
    }
    ImGui::SliderFloat("OvScale", &s.overlay_scale, 0.1f, 1.f, "%.2f");
    static const char* kPlacement[] = {"Random", "Random Corner", "Center"};
    ImGui::Combo("Position##ov", &s.overlay_placement, kPlacement, 3);
}

// Chroma key относится к композиту OVERLAY: он выбивает выбранный цвет из
// оверлейного изображения, чтобы в этих местах просвечивало видео (см.
// chroma_key.frag). Поэтому элемент стоит прямо под контролами оверлея.
// Отдельная опция "гейтить эффекты по этой маске" живёт в панели Effects,
// т.к. она про область применения эффектов, а не про сам ключ оверлея.
void RtGui::draw_chroma_panel(EngineSettings& s) {
    ImGui::TextUnformatted("CAMERA CHROMA KEY");
    static const char* ck_modes[] = {"None","Dominant","Secondary","Manual"};
    auto& key = s.camera_chroma;
    int camera_mode = (int)key.mode;
    if (ImGui::Combo("Key##cam", &camera_mode, ck_modes, 4)) key.mode = (ChromaMode)camera_mode;
    if (camera_mode != 0) {
        if (camera_mode == 3) {
            float color[] = {key.r / 255.f, key.g / 255.f, key.b / 255.f};
            if (ImGui::ColorEdit3("Key color##cam", color)) {
                key.r = color[0] * 255.f; key.g = color[1] * 255.f; key.b = color[2] * 255.f;
            }
        }
        ImGui::SliderFloat("Tolerance##cam", &key.tolerance, 0.f, 90.f, "%.1f");
        ImGui::SliderFloat("Softness##cam", &key.softness, 0.f, 30.f, "%.1f");
    }
    ImGui::Separator();
    ImGui::TextUnformatted("OVERLAY CHROMA KEY");
    ImGui::Separator();
    auto& overlay = s.overlay_chroma;
    int mode = (int)overlay.mode;
    if (ImGui::Combo("Key##ck", &mode, ck_modes, 4)) overlay.mode = (ChromaMode)mode;
    if (ImGui::IsItemHovered())
        ImGui::SetTooltip("Keys a colour OUT of the overlay image so the video shows through there.");
    if (mode != 0) {
        ImGui::SliderFloat("Tolerance",   &overlay.tolerance, 0.f, 90.f, "%.1f");
        ImGui::SliderFloat("Softness##ck",&overlay.softness,  0.f, 30.f, "%.1f");
        if (mode == 3) {
            float color[] = {overlay.r / 255.f, overlay.g / 255.f, overlay.b / 255.f};
            if (ImGui::ColorEdit3("Key Color", color)) {
                overlay.r = color[0] * 255.f; overlay.g = color[1] * 255.f; overlay.b = color[2] * 255.f;
            }
        }
    }
}

// кнопка-переключатель; активная заливается тем же тёмно-синим, что и title bar
static void mirror_toggle(const char* label, bool* value) {
    const bool on = *value;
    if (on) {
        ImGui::PushStyleColor(ImGuiCol_Button,        IM_COL32(  0,   0, 128, 255));
        ImGui::PushStyleColor(ImGuiCol_ButtonHovered, IM_COL32(  0,   0, 160, 255));
        ImGui::PushStyleColor(ImGuiCol_ButtonActive,  IM_COL32(  0,   0, 192, 255));
        ImGui::PushStyleColor(ImGuiCol_Text,          IM_COL32(255, 255, 255, 255));
    }
    bool clicked = ImGui::Button(label, {30.f, 0.f});
    if (on) ImGui::PopStyleColor(4);
    if (clicked) *value = !on;
}

void RtGui::draw_output_panel(EngineSettings& s) {
    ImGui::TextUnformatted("OUTPUT");
    ImGui::Separator();

    // до проверки мониторов: зеркало работает и в bare-режиме, без output-окна
    ImGui::TextUnformatted("Mirror");
    ImGui::SameLine();
    mirror_toggle("H##mirror", &s.out_mirror_h);
    if (ImGui::IsItemHovered()) ImGui::SetTooltip("Flip output horizontally (key: H)");
    ImGui::SameLine();
    mirror_toggle("V##mirror", &s.out_mirror_v);
    if (ImGui::IsItemHovered()) ImGui::SetTooltip("Flip output vertically (key: V)");

    ImGui::Checkbox("Fade on open/close##ow", &s.out_fade);
    if (ImGui::IsItemHovered())
        ImGui::SetTooltip("Output window fades up from black, and fades out before closing.");
    if (s.out_fade) {
        ImGui::SetNextItemWidth(110.f);
        ImGui::SliderFloat("Fade##ow", &s.out_fade_sec, 0.1f, 5.f, "%.2f s");
    }

    int mon_count = 0;
    GLFWmonitor** monitors = glfwGetMonitors(&mon_count);
    if (mon_count <= 0) {
        ImGui::TextDisabled("(no monitors)");
        return;
    }

    // Ограничиваем сохранённый выбор количеством мониторов
    if (requested_monitor_ >= mon_count) requested_monitor_ = 0;

    // Формируем читаемую подпись для каждого монитора
    char preview[128];
    const GLFWvidmode* mode = glfwGetVideoMode(monitors[requested_monitor_]);
    const char* mname = glfwGetMonitorName(monitors[requested_monitor_]);
    std::snprintf(preview, sizeof(preview), "%d: %s %dx%d",
                  requested_monitor_,
                  mname ? mname : "?",
                  mode ? mode->width  : 0,
                  mode ? mode->height : 0);
    if (ImGui::BeginCombo("Monitor", preview)) {
        for (int i = 0; i < mon_count; ++i) {
            char label[128];
            const GLFWvidmode* m = glfwGetVideoMode(monitors[i]);
            const char* n = glfwGetMonitorName(monitors[i]);
            std::snprintf(label, sizeof(label), "%d: %s %dx%d",
                          i, n ? n : "?",
                          m ? m->width : 0, m ? m->height : 0);
            bool sel = (i == requested_monitor_);
            if (ImGui::Selectable(label, sel)) requested_monitor_ = i;
        }
        ImGui::EndCombo();
    }

    if (ImGui::Button("Open Output##ow"))  want_out_open_  = true;
    ImGui::SameLine();
    if (ImGui::Button("Close Output##ow")) want_out_close_ = true;
    ImGui::TextDisabled("(Tab=hide GUI  F11=fs  Esc=close  H/V=mirror)");
}

void RtGui::apply_pending_preset(EngineSettings& s) {
    if (pending_preset_idx_ < 0) return;
    const auto& paths = presets_.paths();
    if (pending_preset_idx_ < (int)paths.size()) {
        presets_.load(paths[pending_preset_idx_], s);
        preset_idx_ = pending_preset_idx_;
    }
    pending_preset_idx_ = -1;
}

void RtGui::request_next_preset() {
    const auto& paths = presets_.paths();
    if (paths.empty()) return;
    pending_preset_idx_ = (preset_idx_ + 1) % (int)paths.size();
}

void RtGui::gui_tap() {
    double now = ImGui::GetTime();
    if (tap_n_ > 0 && now - tap_times_[(tap_n_ - 1) % 8] > 2.0) tap_n_ = 0;
    tap_times_[tap_n_ % 8] = now;
    tap_n_++;
    int have = tap_n_ < 8 ? tap_n_ : 8;
    if (have >= 2) {
        double first = tap_times_[(tap_n_ - have) % 8];
        double last  = tap_times_[(tap_n_ - 1) % 8];
        double interval = (last - first) / (have - 1);
        if (interval > 0.001) {
            engine_->set_bpm((float)(60.0 / interval));
            engine_->metronome = true;
        }
    }
}

void RtGui::draw_midi_panel() {
    if (!midi_) return;
    ImGui::TextUnformatted("MIDI CONTROL");
    ImGui::Separator();

    auto ports = midi_->list_ports();
    int  cur   = midi_->current_port();
    const char* preview = (cur >= 0 && cur < (int)ports.size())
        ? ports[cur].c_str()
        : (midi_->is_open() ? "(open)" : "(no device)");
    ImGui::SetNextItemWidth(160.f);
    if (ImGui::BeginCombo("Port", preview)) {
        for (int i = 0; i < (int)ports.size(); ++i) {
            bool sel = (i == cur);
            if (ImGui::Selectable(ports[i].c_str(), sel)) midi_->init(i);
        }
        if (ports.empty()) ImGui::TextDisabled("(none found)");
        ImGui::EndCombo();
    }
    ImGui::SameLine();
    if (ImGui::SmallButton("Rescan")) midi_->init(cur < 0 ? 0 : cur);

    struct Row { const char* name; const char* label; bool action; };
    static const Row rows[] = {
        {"chaos",        "Chaos",        false},
        {"intensity",    "Intensity",    false},
        {"cut_interval", "Cut Interval", false},
        {"overlay",      "Overlay",      false},
        {"threshold",    "Threshold",    false},
        {"audio_toggle", "Start/Stop",   true},
        {"blackout",     "Blackout",     true},
        {"freeze",       "Freeze",       true},
        {"next_preset",  "Next Preset",  true},
        {"tap",          "Tap",          true},
    };
    for (auto& r : rows) {
        ImGui::PushID(r.name);
        bool learning = midi_->is_learning() && midi_->learning_target() == r.name;
        if (ImGui::SmallButton(learning ? "wait.." : "Learn")) {
            if (r.action) midi_->begin_learn_action(r.name);
            else          midi_->begin_learn_param(r.name);
        }
        ImGui::SameLine();
        if (ImGui::SmallButton("X")) midi_->clear_binding(r.name);
        ImGui::SameLine();
        ImGui::Text("%s: %s", r.label, midi_->binding_label(r.name).c_str());
        ImGui::PopID();
    }
    if (ImGui::Button("Save Map##midi")) midi_->save("midi.json");
}

void RtGui::render_bare(GLuint display_tex, int win_w, int win_h,
                        bool mirror_h, bool mirror_v) {
    // Even in bare mode we need to run an ImGui frame (otherwise the GLFW
    // callbacks installed by imgui_impl_glfw can assert on missing state).
    // We draw a transparent fullscreen window whose sole content is the
    // canvas image - no chrome, no buttons.
    ImGui_ImplOpenGL3_NewFrame();
    ImGui_ImplGlfw_NewFrame();
    ImGui::NewFrame();
    ImGui::SetNextWindowPos({0, 0});
    ImGui::SetNextWindowSize({(float)win_w, (float)win_h});
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, {0,0});
    ImGui::PushStyleColor(ImGuiCol_WindowBg, {0,0,0,1});
    ImGui::Begin("##bare", nullptr,
        ImGuiWindowFlags_NoTitleBar | ImGuiWindowFlags_NoResize |
        ImGuiWindowFlags_NoMove     | ImGuiWindowFlags_NoBringToFrontOnFocus |
        ImGuiWindowFlags_NoScrollbar| ImGuiWindowFlags_NoDecoration);
    draw_video_preview(display_tex, win_w, win_h, mirror_h, mirror_v);
    ImGui::End();
    ImGui::PopStyleColor();
    ImGui::PopStyleVar();
    ImGui::Render();
    ImGui_ImplOpenGL3_RenderDrawData(ImGui::GetDrawData());
}

void RtGui::draw_presets_panel(EngineSettings& s) {
    ImGui::TextUnformatted("PRESETS");
    ImGui::Separator();

    if (ImGui::Button("Refresh##pr")) presets_.scan_folder(presets_folder_);

    const auto& names = presets_.names();
    const char* preview = (preset_idx_ >= 0 && preset_idx_ < (int)names.size())
        ? names[preset_idx_].c_str() : "(none)";
    if (ImGui::BeginCombo("##preset_combo", preview)) {
        for (int i = 0; i < (int)names.size(); ++i) {
            bool sel = (preset_idx_ == i);
            if (ImGui::Selectable(names[i].c_str(), sel)) preset_idx_ = i;
        }
        ImGui::EndCombo();
    }

    if (ImGui::Button("Load") && preset_idx_ >= 0 && preset_idx_ < (int)presets_.paths().size())
        presets_.load(presets_.paths()[preset_idx_], s);

    ImGui::SameLine();
    if (ImGui::Button("Save As...")) show_save_dlg_ = !show_save_dlg_;

    if (show_save_dlg_) {
        ImGui::InputText("Name", save_name_, sizeof(save_name_));
        if (ImGui::Button("Save##confirm") && save_name_[0]) {
            std::string p = presets_folder_ + "/rt_" + save_name_ + ".json";
            // Результат save() раньше игнорировался: если файл не создавался,
            // диалог просто закрывался, и выглядело это как "сохранил, но
            // пресета нигде нет". Теперь ошибка видна прямо в панели.
            if (presets_.save(p, s)) {
                presets_.scan_folder(presets_folder_);
                // Сразу выбираем только что сохранённый пресет в комбо.
                const auto& n = presets_.names();
                std::string saved = std::string("rt_") + save_name_;
                for (int i = 0; i < (int)n.size(); ++i)
                    if (n[i] == saved) { preset_idx_ = i; break; }
                save_err_.clear();
                show_save_dlg_ = false;
            } else {
                save_err_ = "Cannot write " + p;
                fprintf(stderr, "[presets] save failed: %s\n", p.c_str());
            }
        }
        if (!save_err_.empty()) {
            ImGui::PushStyleColor(ImGuiCol_Text, IM_COL32(128, 0, 0, 255));
            ImGui::TextWrapped("%s", save_err_.c_str());
            ImGui::PopStyleColor();
        }
    }

    if (presets_.names().empty())
        ImGui::TextDisabled("(no presets in %s)", presets_folder_.c_str());
}

void RtGui::recall_scene(int idx, EngineSettings& s) {
    if (idx < 0 || idx >= kMaxScenes || !scenes_[idx].occupied) return;
    const Scene& sc = scenes_[idx];
    s = sc.settings;
    auto& pool = engine_->video();
    int position = 0;
    for (uint64_t id : sc.source_order) {
        int index = pool.index_of(id);
        if (index >= 0) pool.move(index, position++);
    }
    for (int i = 0; i < pool.size(); i++) {
        pool.set_muted(i, false);
        for (const auto& entry : sc.source_muted)
            if (entry.first == pool.source_id(i)) pool.set_muted(i, entry.second);
    }
    pool.set_active(pool.index_of(sc.active_source));
    current_scene_ = idx;
}

void RtGui::store_scene(int idx, const EngineSettings& s) {
    if (idx < 0 || idx >= kMaxScenes) return;
    Scene& sc = scenes_[idx];
    sc.settings = s;
    auto& pool = engine_->video();
    sc.source_muted.clear();
    sc.source_order.clear();
    for (int i = 0; i < pool.size(); i++) {
        sc.source_muted.emplace_back(pool.source_id(i), pool.is_muted(i));
        sc.source_order.push_back(pool.source_id(i));
    }
    sc.active_source = pool.source_id(pool.active());
    sc.name = "Scene " + std::to_string(idx + 1);
    sc.occupied = true;
    current_scene_ = idx;
}

void RtGui::apply_pending_scene(EngineSettings& s) {
    if (pending_scene_idx_ < 0) return;
    recall_scene(pending_scene_idx_, s);
    pending_scene_idx_ = -1;
}

void RtGui::draw_scenes_panel(EngineSettings& s) {
    ImGui::TextUnformatted("SCENES (F1-F8)");
    ImGui::Separator();
    ImGui::TextDisabled("Click=recall  Shift+Click=store");

    for (int i = 0; i < kMaxScenes; i++) {
        if (i > 0) ImGui::SameLine();
        bool active   = (current_scene_ == i);
        bool occupied = scenes_[i].occupied;

        // Цифра на кнопке рисуется штатным чёрным текстом темы, поэтому фон
        // обязан быть светлым. Раньше пустые слоты были почти чёрными
        // ({0.2,0.2,0.2}) - контраст ~1.7:1, цифра не читалась вовсе.
        // Текущая сцена берёт тёмно-синий выделения Win95 и белый текст.
        int pushed = 0;
        if (active) {
            ImGui::PushStyleColor(ImGuiCol_Button,        {0.000f, 0.000f, 0.502f, 1.f});
            ImGui::PushStyleColor(ImGuiCol_ButtonHovered, {0.100f, 0.100f, 0.600f, 1.f});
            ImGui::PushStyleColor(ImGuiCol_Text,          {1.000f, 1.000f, 1.000f, 1.f});
            pushed = 3;
        } else if (occupied) {
            ImGui::PushStyleColor(ImGuiCol_Button,        {0.600f, 0.700f, 0.800f, 1.f});
            pushed = 1;
        }
        // Пустой слот - обычная серая кнопка темы.

        char lbl[8];
        std::snprintf(lbl, sizeof(lbl), "%d##sc", i + 1);
        if (ImGui::SmallButton(lbl)) {
            if (ImGui::GetIO().KeyShift)
                store_scene(i, s);
            else
                recall_scene(i, s);
        }
        if (pushed) ImGui::PopStyleColor(pushed);
    }
}
