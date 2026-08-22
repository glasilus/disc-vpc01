#pragma once
#include <glad/glad.h>
#include <string>

enum class SourceKind { Video, Image, Camera };

class IFrameSource {
public:
    virtual ~IFrameSource() = default;

    virtual bool        is_open()       const = 0;
    virtual const std::string& label()  const = 0;
    virtual SourceKind  kind()          const = 0;
    virtual int         native_width()  const = 0;
    virtual int         native_height() const = 0;

    virtual void   pump_uploads() = 0;
    virtual GLuint get_random_frame(int w, int h, int* ow = nullptr, int* oh = nullptr) = 0;
    virtual GLuint get_sequential_frame(int w, int h, int* ow = nullptr, int* oh = nullptr) = 0;

    virtual int  loop_count()        const { return 0; }
    virtual void request_seek_random()     {}

    // Scrub mode: CPU-side frame buffer for bidirectional playback.
    virtual int    scrub_frame_count() const { return 0; }
    virtual GLuint upload_scrub_frame(int index, int* ow = nullptr, int* oh = nullptr) { (void)index; (void)ow; (void)oh; return 0; }
};
