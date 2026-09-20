# Third-party notices

Disc VPC 01 is licensed under the GNU General Public License v3.0 or later
(see `LICENSE`). The pre-built bundles embed the third-party components
listed below. Each keeps its own license; the texts are available at the
linked project pages and inside the upstream packages. No component has been
modified - everything ships as published by its authors.

Exact versions of the Python packages are pinned in `requirements.txt`; the
C++ dependencies are pulled by vcpkg as declared in `rt_cpp/vcpkg.json`.

## Disc VPC 01 - offline editor (`DiscVPC01`, PyInstaller bundle)

| Component | License | Source |
|---|---|---|
| Python | PSF License | https://www.python.org |
| Tcl/Tk | Tcl/Tk License (BSD-style) | https://www.tcl.tk |
| PyInstaller bootloader | GPL-2.0 with the bundling exception | https://pyinstaller.org |
| NumPy (bundles OpenBLAS) | BSD-3-Clause | https://numpy.org |
| SciPy | BSD-3-Clause | https://scipy.org |
| librosa | ISC | https://librosa.org |
| resampy | ISC | https://github.com/bmcfee/resampy |
| python-soxr (bundles libsoxr) | LGPL-2.1-or-later | https://github.com/dofuuz/python-soxr |
| audioread | MIT | https://github.com/beetbox/audioread |
| pooch | BSD-3-Clause | https://github.com/fatiando/pooch |
| joblib | BSD-3-Clause | https://joblib.readthedocs.io |
| lazy_loader | BSD-3-Clause | https://github.com/scientific-python/lazy_loader |
| decorator | BSD-2-Clause | https://github.com/micheles/decorator |
| numba | BSD-2-Clause | https://numba.pydata.org |
| llvmlite (bundles LLVM) | BSD-2-Clause / Apache-2.0 with LLVM exception | https://github.com/numba/llvmlite |
| SoundFile (bundles libsndfile) | BSD-3-Clause / LGPL-2.1-or-later | https://github.com/bastibe/python-soundfile |
| sounddevice (bundles PortAudio) | MIT / MIT | https://github.com/spatialaudio/python-sounddevice |
| cffi | MIT | https://cffi.readthedocs.io |
| pycparser | BSD-3-Clause | https://github.com/eliben/pycparser |
| OpenCV (opencv-contrib-python) | Apache-2.0 | https://opencv.org |
| PyAV (bundles FFmpeg libraries) | BSD-3-Clause / LGPL-3.0-or-later | https://github.com/PyAV-Org/PyAV |
| Pillow (bundles libjpeg, zlib, libtiff, freetype, …) | HPND (MIT-CMU) | https://python-pillow.org |
| PySceneDetect | BSD-3-Clause | https://www.scenedetect.com |
| imageio-ffmpeg (wrapper) | BSD-2-Clause | https://github.com/imageio/imageio-ffmpeg |
| FFmpeg executable shipped by imageio-ffmpeg | GPL-3.0-or-later (built with `--enable-gpl --enable-version3`; includes libx264, libx265 and other GPL components) | https://ffmpeg.org · https://www.gyan.dev/ffmpeg/builds/ |
| opensimplex | MIT | https://github.com/lmas/opensimplex |
| tkinterdnd2 (bundles tkdnd) | MIT / BSD-style | https://github.com/pmgagne/tkinterdnd2 |
| packaging | Apache-2.0 / BSD-2-Clause | https://github.com/pypa/packaging |
| platformdirs | MIT | https://github.com/platformdirs/platformdirs |
| requests (pulled in by pooch) | Apache-2.0 | https://requests.readthedocs.io |
| tqdm | MPL-2.0 / MIT | https://github.com/tqdm/tqdm |
| click | BSD-3-Clause | https://click.palletsprojects.com |

The offline editor invokes the FFmpeg executable as a separate process and
links against the FFmpeg libraries that ship inside the PyAV wheel. FFmpeg
source code, including the exact configuration flags, is available from
the upstream projects linked above.

## Disc VPC 01 R-T - realtime (`DiscVPC01-RT`, static C++ build)

| Component | License | Source |
|---|---|---|
| GLFW | zlib/libpng | https://www.glfw.org |
| Dear ImGui | MIT | https://github.com/ocornut/imgui |
| glad | MIT (generated loader) | https://github.com/Dav1dde/glad |
| PortAudio | MIT | http://www.portaudio.com |
| FFTW 3 (single precision) | GPL-2.0-or-later | https://www.fftw.org |
| FFmpeg libraries (avcodec, avformat, avdevice, swscale, swresample) | LGPL-2.1-or-later (built by vcpkg without GPL components) | https://ffmpeg.org |
| nlohmann/json | MIT | https://github.com/nlohmann/json |
| stb (stb_image, stb_image_write) | MIT / public domain | https://github.com/nothings/stb |
| RtMidi | RtMidi License (MIT-style) | https://github.com/thestk/rtmidi |
| Windows: Microsoft Visual C++ runtime (static) | Microsoft Software License Terms | https://learn.microsoft.com/cpp/ |
| Linux: ALSA, JACK, PulseAudio client libraries | LGPL-2.1-or-later | https://www.alsa-project.org · https://jackaudio.org · https://www.freedesktop.org/wiki/Software/PulseAudio/ |

FFTW is statically linked into the realtime binary; its GPL terms are one of
the reasons the whole project is distributed under the GPL.

## Fonts

Neither program bundles fonts. Text effects (subtitles, paint canvas) use
fonts already installed on the user's machine, and fall back to the default
scalable font shipped with Pillow.
