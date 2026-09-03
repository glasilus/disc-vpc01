#include "preset_manager.h"
#include "../effects/effect_chain.h"
#include <nlohmann/json.hpp>
#include <filesystem>
#include <fstream>
#include <algorithm>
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
    if (j.contains("ck_mode")) {
        std::string m = j["ck_mode"].get<std::string>();
        if      (m == "none")      out.ck_mode = 0;
        else if (m == "dominant")  out.ck_mode = 1;
        else if (m == "secondary") out.ck_mode = 2;
        else if (m == "manual")    out.ck_mode = 3;
    }
    if (j.contains("ck_tolerance")) out.ck_tolerance = j["ck_tolerance"].get<float>();
    if (j.contains("ck_softness"))  out.ck_softness  = j["ck_softness"].get<float>();
    if (j.contains("ck_r"))         out.ck_r         = j["ck_r"].get<float>();
    if (j.contains("ck_g"))         out.ck_g         = j["ck_g"].get<float>();
    if (j.contains("ck_b"))         out.ck_b         = j["ck_b"].get<float>();
    if (j.contains("ck_gate_fx"))   out.ck_gate_fx   = j["ck_gate_fx"].get<bool>();
    if (j.contains("ck_gate_mode")) out.ck_gate_mode = j["ck_gate_mode"].get<int>();
    if (j.contains("gate_ck_mode")) {
        std::string m = j["gate_ck_mode"].get<std::string>();
        if      (m == "none")      out.gate_ck_mode = 0;
        else if (m == "dominant")  out.gate_ck_mode = 1;
        else if (m == "secondary") out.gate_ck_mode = 2;
        else if (m == "manual")    out.gate_ck_mode = 3;
    }
    if (j.contains("gate_ck_tolerance")) out.gate_ck_tolerance = j["gate_ck_tolerance"].get<float>();
    if (j.contains("gate_ck_softness"))  out.gate_ck_softness  = j["gate_ck_softness"].get<float>();
    if (j.contains("gate_ck_r"))         out.gate_ck_r         = j["gate_ck_r"].get<float>();
    if (j.contains("gate_ck_g"))         out.gate_ck_g         = j["gate_ck_g"].get<float>();
    if (j.contains("gate_ck_b"))         out.gate_ck_b         = j["gate_ck_b"].get<float>();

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
    j["ck_mode"]          = ck_modes[std::clamp(s.ck_mode, 0, 3)];
    j["ck_tolerance"]     = s.ck_tolerance;
    j["ck_softness"]      = s.ck_softness;
    j["ck_r"]             = s.ck_r;
    j["ck_g"]             = s.ck_g;
    j["ck_b"]             = s.ck_b;
    j["ck_gate_fx"]       = s.ck_gate_fx;
    j["ck_gate_mode"]     = s.ck_gate_mode;
    j["gate_ck_mode"]     = ck_modes[std::clamp(s.gate_ck_mode, 0, 3)];
    j["gate_ck_tolerance"]= s.gate_ck_tolerance;
    j["gate_ck_softness"] = s.gate_ck_softness;
    j["gate_ck_r"]        = s.gate_ck_r;
    j["gate_ck_g"]        = s.gate_ck_g;
    j["gate_ck_b"]        = s.gate_ck_b;

    json fx;
    for (int i = 0; i < (int)FxId::COUNT; ++i) {
        json e;
        e["enabled"]   = s.fx[i].enabled;
        e["intensity"] = s.fx[i].intensity;
        e["chance"]    = s.fx[i].chance;
        e["mode"]      = s.fx[i].mode;
        fx[fx_key((FxId)i)] = e;
    }
    j["fx_state"] = fx;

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
