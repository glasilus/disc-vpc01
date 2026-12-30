#pragma once
#include <glad/glad.h>
#include <filesystem>
#include <string>
#include <vector>
#include "chroma_key.h"

struct OverlayEntry {
    GLuint tex    = 0;
    int    width  = 0;
    int    height = 0;
    KeyColors colors{};
};

class OverlayManager {
public:
    ~OverlayManager();

    void load_folder(const std::string& folder_path);
    void clear();
    bool   empty() const { return entries_.empty(); }
    size_t size()  const { return entries_.size(); }
    size_t generation() const { return generation_; }

    // Возвращает случайный оверлей (или nullptr, если пусто)
    const OverlayEntry* random_entry() const;

private:
    bool load_image(const std::filesystem::path& path);

    std::vector<OverlayEntry> entries_;
    size_t generation_ = 0;
};
