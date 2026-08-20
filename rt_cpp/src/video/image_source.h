#pragma once
#include "frame_source.h"
#include <string>

class ImageSource : public IFrameSource {
public:
    explicit ImageSource(const std::string& path);
    ~ImageSource() override;

    bool               is_open()       const override { return tex_ != 0; }
    const std::string& label()         const override { return path_; }
    SourceKind         kind()          const override { return SourceKind::Image; }
    int                native_width()  const override { return w_; }
    int                native_height() const override { return h_; }

    void   pump_uploads() override {}
    GLuint get_random_frame(int, int, int* ow = nullptr, int* oh = nullptr) override;
    GLuint get_sequential_frame(int, int, int* ow = nullptr, int* oh = nullptr) override;

private:
    std::string path_;
    GLuint      tex_ = 0;
    int         w_   = 0;
    int         h_   = 0;
};
