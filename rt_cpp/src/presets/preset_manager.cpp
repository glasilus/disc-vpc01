#include "preset_manager.h"
#include "../effects/effect_chain.h"
#include <nlohmann/json.hpp>
#include <filesystem>
#include <fstream>
#include <algorithm>
#include <iterator>
#include <numeric>
#include <cstdio>

namespace fs = std::filesystem;
using json = nlohmann::json;

void PresetManager::scan_folder(const std::string& folder) {
    names_.clear(); paths_.clear();

    // folder приходит в UTF-8. На Windows конструирование fs::path из узкой
    // строки трактует байты как ANSI (CP1251 и т.п.), поэтому путь вроде
    // C:\Users\никитос\... превращался в мусор: fs::exists давал false, папка
    // "не находилась" и список пресетов молча оставался пустым. Отсюда
    // u8path на входе и u8string на выходе - как уже сделано в load/save.
    fs::path dir = fs::u8path(folder);
    std::error_code ec;
    if (!fs::exists(dir, ec) || ec) {
        fprintf(stderr, "[presets] folder not found: %s\n", folder.c_str());
        return;
    }
    for (auto& e : fs::directory_iterator(dir, ec)) {
        if (ec) break;
        if (!e.is_regular_file()) continue;
        std::string p = e.path().u8string();
        std::string n = e.path().stem().u8string();
        if (e.path().extension() == ".json" &&
            n.rfind("rt_", 0) == 0)
        {
            paths_.push_back(p);
            names_.push_back(n);
        }
    }
    fprintf(stderr, "[presets] found %d preset(s) in %s\n",
            (int)names_.size(), folder.c_str());
    // Сортировка по алфавиту
    std::vector<int> idx(names_.size());
    std::iota(idx.begin(), idx.end(), 0);
    std::sort(idx.begin(), idx.end(), [&](int a, int b){return names_[a]<names_[b];});
    std::vector<std::string> sn, sp;
    for (int i : idx) { sn.push_back(names_[i]); sp.push_back(paths_[i]); }
    names_ = sn; paths_ = sp;
}

int PresetManager::blank_index() const {
    for (int i = 0; i < (int)names_.size(); ++i)
        if (names_[i] == "rt_blank") return i;
    return -1;
}

bool PresetManager::load(const std::string& path, EngineSettings& out) {
    std::ifstream f(fs::u8path(path));
    if (!f.is_open()) return false;
    json j;
    try { f >> j; } catch(...) { return false; }

    // Сначала сбрасываем на дефолты, чтобы отсутствующие в этом пресете ключи не
    // наследовали состояние предыдущего загруженного пресета. Без этого загрузка
    // пресета B после A оставляет активными эффекты (и параметры) из A, которые
    // B вообще не упоминает - тот самый баг с "эффектами-призраками", что был в
    // Python-версии.
    out = EngineSettings{};

    if (j.contains("chaos"))            out.chaos            = j["chaos"].get<float>();
    if (j.contains("sensitivity"))      out.sensitivity      = j["sensitivity"].get<float>();
    if (j.contains("master_intensity")) out.master_intensity = j["master_intensity"].get<float>();
    if (j.contains("cut_interval"))     out.cut_interval     = j["cut_interval"].get<float>();
    if (j.contains("overlay_intensity"))out.overlay_intensity= j["overlay_intensity"].get<float>();
    if (j.contains("sequential"))       out.sequential       = j["sequential"].get<bool>();
    if (j.contains("cut_mode"))           out.cut_mode          = std::clamp(j["cut_mode"].get<int>(), 0, 2);
    if (j.contains("aspect_mode"))        out.aspect_mode       = std::clamp(j["aspect_mode"].get<int>(), 0, 3);
    if (j.contains("out_mirror_h"))       out.out_mirror_h      = j["out_mirror_h"].get<bool>();
    if (j.contains("out_mirror_v"))       out.out_mirror_v      = j["out_mirror_v"].get<bool>();
    if (j.contains("out_fade"))           out.out_fade          = j["out_fade"].get<bool>();
    if (j.contains("out_fade_sec"))       out.out_fade_sec      = std::clamp(j["out_fade_sec"].get<float>(), 0.1f, 5.f);
    if (j.contains("overlay_placement"))  out.overlay_placement = std::clamp(j["overlay_placement"].get<int>(), 0, 2);
    if (j.contains("overlay_scale"))      out.overlay_scale     = j["overlay_scale"].get<float>();
    out.camera_device = std::max(-1, j.value("camera_device", -1));
    out.camera_chroma.mode = j.value("camera_key", true) ? ChromaMode::Manual : ChromaMode::None;
    if (j.contains("camera_mode") && j["camera_mode"].is_string()) {
        const auto mode = j["camera_mode"].get<std::string>();
        if (mode == "none") out.camera_chroma.mode = ChromaMode::None;
        else if (mode == "dominant") out.camera_chroma.mode = ChromaMode::Dominant;
        else if (mode == "secondary") out.camera_chroma.mode = ChromaMode::Secondary;
        else if (mode == "manual") out.camera_chroma.mode = ChromaMode::Manual;
    }
    if (j.contains("camera_tolerance")) out.camera_chroma.tolerance = std::clamp(j["camera_tolerance"].get<float>(), 0.f, 90.f);
    if (j.contains("camera_softness")) out.camera_chroma.softness = std::clamp(j["camera_softness"].get<float>(), 0.f, 30.f);
    if (j.contains("camera_color") && j["camera_color"].is_array() && j["camera_color"].size() == 3) {
        auto color = [&](int i) { return std::clamp(j["camera_color"][i].get<float>(), 0.f, 1.f) * 255.f; };
        out.camera_chroma.r = color(0); out.camera_chroma.g = color(1); out.camera_chroma.b = color(2);
    }
    if (j.contains("ck_mode")) {
        std::string m = j["ck_mode"].get<std::string>();
        if      (m == "none")      out.overlay_chroma.mode = ChromaMode::None;
        else if (m == "dominant")  out.overlay_chroma.mode = ChromaMode::Dominant;
        else if (m == "secondary") out.overlay_chroma.mode = ChromaMode::Secondary;
        else if (m == "manual")    out.overlay_chroma.mode = ChromaMode::Manual;
    }
    if (j.contains("ck_tolerance")) out.overlay_chroma.tolerance = j["ck_tolerance"].get<float>();
    if (j.contains("ck_softness"))  out.overlay_chroma.softness = j["ck_softness"].get<float>();
    if (j.contains("ck_r"))         out.overlay_chroma.r = j["ck_r"].get<float>();
    if (j.contains("ck_g"))         out.overlay_chroma.g = j["ck_g"].get<float>();
    if (j.contains("ck_b"))         out.overlay_chroma.b = j["ck_b"].get<float>();
    if (j.contains("ck_gate_fx"))   out.fx_gate.enabled = j["ck_gate_fx"].get<bool>();
    if (j.contains("ck_gate_mode")) out.fx_gate.region = std::clamp(j["ck_gate_mode"].get<int>(), 0, 1);
    if (j.contains("gate_ck_mode")) {
        std::string m = j["gate_ck_mode"].get<std::string>();
        if      (m == "none")      out.fx_gate.key.mode = ChromaMode::None;
        else if (m == "dominant")  out.fx_gate.key.mode = ChromaMode::Dominant;
        else if (m == "secondary") out.fx_gate.key.mode = ChromaMode::Secondary;
        else if (m == "manual")    out.fx_gate.key.mode = ChromaMode::Manual;
    }
    if (j.contains("gate_ck_tolerance")) out.fx_gate.key.tolerance = j["gate_ck_tolerance"].get<float>();
    if (j.contains("gate_ck_softness"))  out.fx_gate.key.softness = j["gate_ck_softness"].get<float>();
    if (j.contains("gate_ck_r"))         out.fx_gate.key.r = j["gate_ck_r"].get<float>();
    if (j.contains("gate_ck_g"))         out.fx_gate.key.g = j["gate_ck_g"].get<float>();
    if (j.contains("gate_ck_b"))         out.fx_gate.key.b = j["gate_ck_b"].get<float>();

    if (j.contains("fx_slots") && j["fx_slots"].is_array() && j["fx_slots"].size() == 10) {
        bool seen[(int)FxId::COUNT] = {};
        int slots[10];
        bool valid = true;
        for (int i = 0; i < 10; ++i) {
            if (!j["fx_slots"][i].is_number_integer()) { valid = false; break; }
            int id = j["fx_slots"][i].get<int>();
            if (id < -1 || id >= (int)FxId::COUNT || (id >= 0 && seen[id])) { valid = false; break; }
            if (id >= 0) seen[id] = true;
            slots[i] = id;
        }
        if (valid) std::copy(std::begin(slots), std::end(slots), std::begin(out.fx_slots));
    }
    if (j.contains("fx_hold") && j["fx_hold"].is_array() && j["fx_hold"].size() == 10)
        for (int i = 0; i < 10; ++i)
            if (j["fx_hold"][i].is_boolean()) out.fx_hold[i] = j["fx_hold"][i].get<bool>();
    if (j.contains("fx_state")) {
        auto& fx = j["fx_state"];
        for (int i = 0; i < (int)FxId::COUNT; ++i) {
            const char* key = fx_key((FxId)i);
            if (!fx.contains(key)) continue;
            auto& e = fx[key];
            // На диске принимаются два формата:
            //   • legacy bool  → только флаг enabled
            //   • object       → {enabled,intensity,chance,mode}
            if (e.is_boolean()) {
                out.fx[i].enabled = e.get<bool>();
            } else if (e.is_object()) {
                if (e.contains("enabled"))   out.fx[i].enabled   = e["enabled"].get<bool>();
                if (e.contains("intensity")) out.fx[i].intensity = e["intensity"].get<float>();
                if (e.contains("chance"))    out.fx[i].chance    = e["chance"].get<float>();
                if (e.contains("mode"))      out.fx[i].mode      = e["mode"].get<int>();
                if (e.contains("variant"))   out.fx[i].variant   = e["variant"].get<int>();
                if (e.contains("palette"))   out.fx[i].palette   = e["palette"].get<int>();
                if (e.contains("delay"))     out.fx[i].delay     = std::clamp(e["delay"].get<float>(), 0.1f, 0.8f);
            }
        }
        // Обратная совместимость: старые пресеты использовали "fx_rgb" → мапим на fx_derivwarp
        if (fx.contains("fx_rgb") && !fx.contains("fx_derivwarp") && fx["fx_rgb"].is_boolean())
            out.fx[(int)FxId::DERIVWARP].enabled = fx["fx_rgb"].get<bool>();
    }
    return true;
}

bool PresetManager::save(const std::string& path, const EngineSettings& s) {
    static const char* ck_modes[] = {"none","dominant","secondary","manual"};
    json j;
    j["chaos"]            = s.chaos;
    j["sensitivity"]      = s.sensitivity;
    j["master_intensity"] = s.master_intensity;
    j["cut_interval"]     = s.cut_interval;
    j["overlay_intensity"]= s.overlay_intensity;
    j["sequential"]       = s.sequential;
    j["cut_mode"]         = s.cut_mode;
    j["aspect_mode"]      = s.aspect_mode;
    j["out_mirror_h"]     = s.out_mirror_h;
    j["out_mirror_v"]     = s.out_mirror_v;
    j["out_fade"]         = s.out_fade;
    j["out_fade_sec"]     = s.out_fade_sec;
    j["overlay_placement"]= s.overlay_placement;
    j["overlay_scale"]    = s.overlay_scale;
    j["camera_device"] = s.camera_device;
    j["camera_key"] = s.camera_chroma.mode != ChromaMode::None;
    j["camera_mode"] = ck_modes[(int)s.camera_chroma.mode];
    j["camera_tolerance"] = s.camera_chroma.tolerance;
    j["camera_softness"] = s.camera_chroma.softness;
    j["camera_color"] = {s.camera_chroma.r / 255.f, s.camera_chroma.g / 255.f, s.camera_chroma.b / 255.f};
    j["ck_mode"]          = ck_modes[(int)s.overlay_chroma.mode];
    j["ck_tolerance"]     = s.overlay_chroma.tolerance;
    j["ck_softness"]      = s.overlay_chroma.softness;
    j["ck_r"]             = s.overlay_chroma.r;
    j["ck_g"]             = s.overlay_chroma.g;
    j["ck_b"]             = s.overlay_chroma.b;
    j["ck_gate_fx"]       = s.fx_gate.enabled;
    j["ck_gate_mode"]     = s.fx_gate.region;
    j["gate_ck_mode"]     = ck_modes[(int)s.fx_gate.key.mode];
    j["gate_ck_tolerance"]= s.fx_gate.key.tolerance;
    j["gate_ck_softness"] = s.fx_gate.key.softness;
    j["gate_ck_r"]        = s.fx_gate.key.r;
    j["gate_ck_g"]        = s.fx_gate.key.g;
    j["gate_ck_b"]        = s.fx_gate.key.b;

    json fx;
    for (int i = 0; i < (int)FxId::COUNT; ++i) {
        json e;
        e["enabled"]   = s.fx[i].enabled;
        e["intensity"] = s.fx[i].intensity;
        e["chance"]    = s.fx[i].chance;
        e["mode"]      = s.fx[i].mode;
        e["variant"]   = s.fx[i].variant;
        e["palette"]   = s.fx[i].palette;
        e["delay"]     = s.fx[i].delay;
        fx[fx_key((FxId)i)] = e;
    }
    j["fx_state"] = fx;
    j["fx_slots"] = s.fx_slots;
    j["fx_hold"] = s.fx_hold;

    // Папка может отсутствовать (свежая распаковка) или быть удалённой уже
    // после старта - создаём её здесь, иначе ofstream просто не откроется.
    fs::path out = fs::u8path(path);
    std::error_code ec;
    if (out.has_parent_path()) fs::create_directories(out.parent_path(), ec);

    std::ofstream f(out);
    if (!f.is_open()) {
        fprintf(stderr, "[presets] cannot open for write: %s\n", path.c_str());
        return false;
    }
    f << j.dump(2);
    f.flush();
    if (!f) {
        fprintf(stderr, "[presets] write failed: %s\n", path.c_str());
        return false;
    }
    fprintf(stderr, "[presets] saved: %s\n", path.c_str());
    return true;
}
