#include "image_source.h"
#include <cstdio>
#include <stb_image.h>

ImageSource::ImageSource(const std::string& path) : path_(path) {
    int channels = 0;
    unsigned char* px = stbi_load(path.c_str(), &w_, &h_, &channels, 3);
    if (!px) {
        fprintf(stderr, "[image] failed to load %s: %s\n",
                path.c_str(), stbi_failure_reason());
        return;
    }
    fprintf(stderr, "[image] loaded %s (%dx%d)\n", path.c_str(), w_, h_);

    glGenTextures(1, &tex_);
    glBindTexture(GL_TEXTURE_2D, tex_);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB, w_, h_, 0,
                 GL_RGB, GL_UNSIGNED_BYTE, px);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 4);
    glBindTexture(GL_TEXTURE_2D, 0);

    stbi_image_free(px);
}

ImageSource::~ImageSource() {
    if (tex_) glDeleteTextures(1, &tex_);
}

GLuint ImageSource::get_random_frame(int, int, int* ow, int* oh) {
    if (ow) *ow = w_;
    if (oh) *oh = h_;
    return tex_;
}

GLuint ImageSource::get_sequential_frame(int, int, int* ow, int* oh) {
    if (ow) *ow = w_;
    if (oh) *oh = h_;
    return tex_;
}
