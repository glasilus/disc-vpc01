# Disc VPC 01 - User Manual

**Version:** 0.7.0
**Offline editor:** Python 3.10.x · Windows 10/11 (macOS, Ubuntu 22.* best-effort)
**Realtime (R-T):** native C++ binary · Windows 10/11 · Linux · macOS
**License:** GPL-3.0-or-later (see §8)
**Bug reports:** [GitHub Issues](https://github.com/glasilus/sync-break-ultimate/issues) · Telegram [@glasilus](https://t.me/glasilus)

---

## Table of Contents

- [Disc VPC 01 - User Manual](#disc-vpc-01--user-manual)
  - [Table of Contents](#table-of-contents)
  - [0. Quick Start](#0-quick-start)
  - [1. Overview](#1-overview)
  - [2. Installation](#2-installation)
    - [Offline editor (Python)](#offline-editor-python)
    - [Real-time R-T (C++)](#real-time-r-t-c)
    - [Pre-built executables](#pre-built-executables)
  - [3. Disc VPC 01 - Offline Editor](#3-disc-vpc-01--offline-editor)
    - [3.1 Interface Layout](#31-interface-layout)
    - [3.2 Loading Source Files](#32-loading-source-files)
    - [3.3 Audio Analysis Engine](#33-audio-analysis-engine)
    - [3.4 Cut Logic](#34-cut-logic)
    - [3.4a Anatomy of an Effect Block](#34a-anatomy-of-an-effect-block)
    - [3.4b Navigation Bar](#34b-navigation-bar)
    - [3.4c Audio-Reactive Controls](#34c-audio-reactive-controls)
    - [3.4d FX Region - Where Effects Are Visible](#34d-fx-region--where-effects-are-visible)
    - [3.5 Effects - Source Feed](#35-effects--source-feed)
    - [3.6 Effects - Raster Fault](#36-effects--raster-fault)
    - [3.7 Effects - Feedback Bus](#37-effects--feedback-bus)
    - [3.8 Effects - Tape Rot](#38-effects--tape-rot)
    - [3.8a Effects - Codec Rot](#38a-effects--codec-rot)
    - [3.8b Effects - Malware](#38b-effects--malware)
    - [3.8c Effects - Paint Canvas](#38c-effects--paint-canvas)
    - [3.8d Effects - Windows Media Player](#38d-effects--windows-media-player)
    - [3.9 Effects - Overlays and Chroma Key](#39-effects--overlays-and-chroma-key)
    - [Chroma Key (Green Screen)](#chroma-key-green-screen)
    - [Video Layer](#video-layer)
    - [Sprite Field](#sprite-field)
    - [3.10 Effects - DSP Kernel](#310-effects--dsp-kernel)
    - [3.10b Hide Color-Altering Effects](#310b-hide-color-altering-effects)
    - [3.10c Effects - Geometry Fault](#310c-effects--geometry-fault)
    - [3.10d FORMULA Tab](#310d-formula-tab)
    - [3.10e COLOR Tab - Colour Match](#310e-color-tab--colour-match)
    - [3.11 Export Settings](#311-export-settings)
    - [3.12 Presets](#312-presets)
    - [3.13 Render Modes](#313-render-modes)
    - [3.14 Mystery Panel](#314-mystery-panel)
    - [3.15 Multiple Video Sources](#315-multiple-video-sources)
    - [3.16 Silence Treatment](#316-silence-treatment)
    - [3.17 Passthrough Mode](#317-passthrough-mode)
  - [4. Disc VPC 01 R-T - Real-Time (C++)](#4-disc-vpc-01-r-t--real-time-c)
    - [4.1 Architecture](#41-architecture)
    - [4.2 Build from source](#42-build-from-source)
    - [4.3 Interface Layout](#43-interface-layout)
    - [4.4 Loading Sources](#44-loading-sources)
    - [4.5 Audio](#45-audio)
    - [4.6 Canvas and Aspect](#46-canvas-and-aspect)
    - [4.7 Output Window (Second Display)](#47-output-window-second-display)
    - [4.8 Frame-Selection Mode](#48-frame-selection-mode)
    - [4.9 Active Video - Clip Slots](#49-active-video--clip-slots)
    - [4.10 Effects](#410-effects)
    - [4.11 Presets](#411-presets)
    - [4.12 Scenes](#412-scenes)
    - [4.13 Keyboard Shortcuts](#413-keyboard-shortcuts)
    - [4.14 Tap Tempo \& MIDI Control](#414-tap-tempo--midi-control)
    - [4.15 Diagnostic Log](#415-diagnostic-log)
  - [5. Segment Types Reference](#5-segment-types-reference)
  - [6. Recommended Workflows](#6-recommended-workflows)
    - [Disc VPC 01 - Iterative editing](#disc-vpc-01--iterative-editing)
    - [Disc VPC 01 R-T - Live performance](#disc-vpc-01-r-t--live-performance)
  - [7. Troubleshooting](#7-troubleshooting)
  - [8. License](#8-license)

---

## 0. Quick Start

**First launch on Windows.** Unzip the bundle anywhere you can write to (your
Desktop or Documents, not `C:\Program Files`) - both programs keep presets
and logs next to their exe.

- `DiscVPC01.exe` (offline editor) is a single ~230 MB file that unpacks
  itself into a temp folder every time it starts. The **first launch takes
  1-5 minutes** behind the splash screen while Windows Defender scans the
  unpacked files; later launches are faster but still not instant. The
  program is not frozen - wait for the window.
- Windows SmartScreen shows *"Windows protected your PC"* because the exe is
  not code-signed. Click **More info → Run anyway**. This happens once.
- `DiscVPC01-RT.exe` (realtime) starts in a second.

**Offline editor - a finished clip in four steps.**

1. Launch `DiscVPC01.exe` and wait for the window.
2. **Load Audio** - the track that drives everything. **Load Source Video** -
   one or more clips to cut from (drag-and-drop works for both).
3. Pick a preset in the sidebar and double-click it. `Just Cuts` has no
   effects at all - start there to hear how the editor listens. Then try
   `Rental Tape`, `Broken Stream`, `Caretaker`, `Laundromat`.
4. Press **DRAFT** for a 5-second 480p check, then **RENDER FULL VIDEO**.

**R-T - live in three steps.**

1. Launch `DiscVPC01-RT.exe`.
2. In *Audio*, pick the device that hears your music - a **loopback** /
   "Stereo Mix" device to react to what the PC is playing, or a microphone -
   and press **START**. Meters should move.
3. Drop a few clips into *Sources*, toggle effects in *Effects*.
   `F11` = fullscreen, `Shift+O` closes the output window (§4.7).

**What to feed it.**

- *Audio:* anything with clear hits - drums, transients, a beat. 1-4
  minutes is a good length for a first render. WAV / FLAC / MP3 / OGG.
  Ambient or heavily side-chained material makes the engine hesitate; raise
  **CHAOS** or lower **Beat Threshold** if the cuts feel sparse.
- *Video:* 3-10 clips, each 20 seconds or longer, 720p or better, **with
  motion** - most effects (optical flow, datamosh, ghosts, feedback) work
  on movement, so static shots look dull. Mixed sources cut best: found
  footage, your own phone clips, VHS rips, game captures. Letterboxed
  material gets its black bars glitched too - crop it first unless you
  want that.
- *Free material to start with:* Prelinger Archives on archive.org (public
  domain films), Pexels / Pixabay video (free license), Free Music Archive
  and ccMixter for Creative-Commons audio. Check each item's license before
  publishing what you make.

---

## 1. Overview

Two programs live in this repository, and they solve the same problem from opposite directions.

- **Disc VPC 01** *(offline editor)* - give it an audio track and one or more source videos. It listens to the music, decides where the cuts and effects should land, and writes out a finished video file. Hands-off - start it, come back, get a clip.
- **Disc VPC 01 R-T** *(real-time, "R-T")* - same idea, but live. It listens to whatever audio your machine is hearing right now (a mic, a DJ deck, a music player) and drives video and effects on a screen as it happens. Built for VJ sets and streams.

Neither one requires you to write code. Under the hood they share the same "ear" - the part that listens to music and decides what counts as a beat, a build-up, or a drop - and draw from the same library of visual effects.

---

## 2. Installation

> **Just want to run it?** Skip this whole section and grab a pre-built bundle from the GitHub Releases page (see *Pre-built executables* below). Building from source is only needed if you want to modify the code or there's no release for your platform.

### Offline editor (Python)

```
Python 3.10.x is required. Python 3.11+ may cause dependency errors.
```

```bash
pip install -r requirements.txt
python -m vpc
```

The above works the same on every OS. Here are the actual launch commands per platform:

| OS | Run command (from repo root) |
|---|---|
| Windows | `.venv\Scripts\python.exe -m vpc` |
| Linux | `.venv/bin/python -m vpc` |
| macOS | `.venv/bin/python -m vpc` |

The bundled `imageio-ffmpeg` wheel ships an ffmpeg binary for every supported platform, so no system-wide ffmpeg install is required. The codebase handles the OS-specific quirks itself - Windows console-window suppression for spawned ffmpeg, ffprobe.exe vs ffprobe lookup, `.venv/Scripts` vs `.venv/bin`.

**Hardware-encoder availability per OS:** the GUI's codec dropdown filters itself against `ffmpeg -encoders` at startup, so each platform sees only encoders its ffmpeg build actually supports.

| OS | Available HW encoders |
|---|---|
| Windows | NVENC (NVIDIA), QSV (Intel), AMF (AMD) |
| Linux | NVENC (NVIDIA), QSV (Intel) |
| macOS | VideoToolbox (Apple Silicon / Intel Macs) |

> **Linux AMD note:** AMD on Linux uses VAAPI, which requires hwframe upload (a filter graph step). The current pipe-driven sink doesn't wire that up, so Linux AMD users fall back to libx264 - still benefits from yuv420p pipe, source cache, ETA, and Quality presets. Need AMD hardware acceleration on Linux anyway? File an issue and we can add a VAAPI ingress path.

**Key Python dependencies:**

| Package | Purpose |
|---|---|
| `librosa` | Audio analysis, onset detection |
| `opencv-contrib-python` | Video I/O and image processing |
| `scipy` / `numpy` | Signal processing |
| `scenedetect` | Scene boundary detection |
| `opensimplex` | Noise functions for effects |
| `Pillow` | Image manipulation |
| `imageio-ffmpeg` | FFmpeg backend for video export |

### Real-time R-T (C++)

The R-T tool is a native C++ application built with CMake + vcpkg. It shares
no runtime with the Python editor - the two are entirely independent.

```bash
# 1. Bootstrap vcpkg (one-time, anywhere on your machine)
git clone https://github.com/microsoft/vcpkg.git
./vcpkg/bootstrap-vcpkg.sh         # or .bat on Windows

# 2. Configure & build R-T
cmake -S rt_cpp -B rt_cpp/build \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_TOOLCHAIN_FILE=/path/to/vcpkg/scripts/buildsystems/vcpkg.cmake
cmake --build rt_cpp/build --config Release

# Windows: a static-runtime triplet is provided in rt_cpp/triplets/.
# Add  -DVCPKG_TARGET_TRIPLET=x64-windows-static-release
#      -DVCPKG_OVERLAY_TRIPLETS=rt_cpp/triplets
```

**C++ dependencies (resolved by vcpkg):**

| Package | Purpose |
|---|---|
| `glfw3` | Window + input + multi-monitor + drag-and-drop |
| `imgui` (GLFW + OpenGL3 bindings) | Control surface UI |
| `glad` | OpenGL 3.3 core loader |
| `portaudio` | Cross-platform audio capture (WASAPI / ASIO / CoreAudio / ALSA / JACK) |
| `fftw3` (single precision) | Real-time spectral analysis |
| `ffmpeg` (avcodec / avformat / swscale / swresample) | Video decoding |
| `nlohmann-json` | Preset I/O |
| `stb` | Image loading for overlays |

CI workflows in `.github/workflows/` build self-contained binaries for Windows,
macOS, and Linux on every push to `main`.

### Pre-built executables

Each release on GitHub carries platform bundles. Here's the Windows layout:

```
Disc-VPC-01-windows/
├── DiscVPC01.exe            ← offline editor (Python build)
├── DiscVPC01-RT.exe         ← realtime (native C++)
├── presets/
│   └── rt_blank.json        ← blank R-T preset (loaded automatically)
├── README.MD                ← this document (English)
├── README_RU.MD             ← this document (Russian)
├── LICENSE                  ← GPL-3.0-or-later
├── THIRD_PARTY_NOTICES.md   ← licenses of bundled libraries
└── .itch.toml               ← launch manifest for the itch.io app
```

Both programs write into the folder they run from: the offline editor seeds
its starter presets into `presets/` on first launch and keeps `crash.log`
there if startup fails; R-T writes `vpc01rt.log` on every launch (§4.15)
and saves its own presets as `presets/rt_*.json`. Keep the bundle in a
folder you can write to.

See §0 for what to expect on the very first launch (slow unpack, SmartScreen).

---

## 3. Disc VPC 01 - Offline Editor

**At a glance:** load a song, load a video (or several), pick a preset, click DRAFT to see a quick low-res preview, tweak, then click RENDER FULL VIDEO. That's the whole loop.

> **First-launch wait.** `DiscVPC01.exe` is a self-extracting bundle: the first window can take **2-3 minutes** to appear after you double-click. Nothing is broken - Python, the bundled ffmpeg, and the analysis libraries are unpacking in the background. Later launches in the same session are faster, but never instant. Give the first start room to breathe.

### 3.1 Interface Layout

The window is divided into three vertical panels:

| Panel | Content |
|---|---|
| **Left (Sidebar)** | Source file loading, presets, render buttons |
| **Center** | Tabs: EFFECTS / EXPORT / COLOR / FORMULA / [ ? ] |
| **Right** | Live preview monitor, progress bar, status log |

The fifth tab is labelled `[ ? ]` - that is the Mystery panel (§3.14).

The **EFFECTS** tab opens with a navigation bar (search, filters, jump-to-group, collapse/expand) above the effect list - see §3.4b. The status log has **Copy** (copies the whole log to the clipboard) and **Clear** buttons in its top strip.

### 3.2 Loading Source Files

Two files need to be loaded before you can render anything:

**Load Audio (WAV / MP3)** - the audio track that drives the entire analysis. The engine reads this file in full before any rendering begins. Supported formats: `.wav`, `.mp3`, and any format readable by `librosa`.

**Load Source Video** - the video clip that will be cut and processed. The engine reads random or scene-detected frames from this clip to assemble the output. Any resolution is accepted; the output resolution is determined by the export settings.

A green indicator dot (●) next to each button confirms the file has been loaded successfully.

Optionally, an **overlay folder** can be loaded via the Overlays tab (see §3.9).

### 3.3 Audio Analysis Engine

Before it cuts anything, the program listens to your song from start to end and builds a map: where the drum hits fall, where the beat sits, which parts are loud, which are quiet, which are noisy or pure. Everything downstream - cuts, effects - hangs off that map. You don't trigger this yourself; it runs automatically the first time you press a render button.

Under the hood, this uses `librosa` and runs the following steps:

1. **Onset detection** - identifies transient attacks in the waveform (drum hits, note onsets, etc.)
2. **Beat tracking** - extracts the beat grid for snap-to-beat alignment
3. **RMS computation** - calculates root-mean-square energy for each segment
4. **Spectral flatness** - measures how "noise-like" the spectrum is (white noise = 1.0, pure tone ≈ 0)
5. **Segment classification** - assigns each segment one of six types (see §5)

This analysis runs once per session per audio file. Results are cached in memory for repeated renders.

> [!NOTE]
> **Advanced Drum-Reactive Pipeline & Resolution:**
> - **Percussive-Harmonic Separation (HPSS):** The engine uses `librosa.effects.hpss` to separate vocal/melodic layers from drum hits. Onset (cut) and transient (stutter/flash) detection are performed strictly on the percussive signal to lock cuts perfectly onto the drums.
> - **Ambient & Harmonic Fallback:** If a track contains little to no percussion (percussive energy ratio < 15%, e.g., ambient, orchestral, acoustic solo), the engine automatically falls back to raw mix analysis. This ensures that melodic note changes and vocal sweeps still trigger cuts naturally.
> - **High-Precision Resolution:** The analysis uses a fine-grained temporal resolution of ~23ms per frame. This matches the target video frame rate with frame-accurate precision, eliminating late or sloppy edits.
> - **Physical Transient Window:** Loudness change (`rms_change`) is calculated using a physical sliding window of 100ms (rather than static frames), guaranteeing consistent onset spikes regardless of file size, sample rate, or track length.
> - **Fast Beat Roll Capture:** The onset detector is optimized with a micro-spacing window of 40ms, allowing it to capture hyper-fast drum rolls, triplets, and breakcore fills.

### 3.4 Cut Logic

The **Cut Logic** section (first accordion group in the EFFECTS tab) controls how the engine selects and sequences video clips - in other words, *when* to cut and *which* frame to cut to.

---

**Smart Scene Detection** *(on/off)*

When enabled, the engine uses `PySceneDetect` to find scene boundaries in the source video before rendering. Clips are then selected starting from detected scene changes rather than random frames, producing more visually coherent transitions.

Recommended for source material with distinct visual scenes (films, footage reels). Disable for abstract or repetitive source video.

---

**Global Chaos Level** *(0.0 - 1.0)*

Controls the overall randomness of clip selection. At `0.0`, clips are chosen predictably based on scene detection or sequential order. At `1.0`, every cut selects a fully random frame regardless of scene boundaries or sequential position. Also scales the probability of most effects firing.

---

**Beat Threshold** *(0.5 - 2.0)*

The multiplier applied to the mean RMS to determine whether a segment is "loud." A segment is loud if:

```
segment_rms > rms_mean × threshold
```

Lower values → more segments classified as loud → more cuts and effects. Higher values → only the loudest peaks trigger reactions.

**Recommended starting values:**
- Quiet or dynamic material: `0.9 - 1.1`
- Dense/compressed material: `1.3 - 1.6`

---

**Transient Sensitivity** *(0.1 - 1.5)*

Controls the threshold for detecting a sharp attack (rapid RMS rise). Used to classify IMPACT segments. Lower values detect more transients; higher values only respond to very abrupt hits.

---

**Min Cut Duration (sec)** *(0.0 - 0.3)*

Segments shorter than this value are merged with the following segment and do not produce a cut. Prevents micro-cuts and flickering on dense audio. Typical useful range: `0.04 - 0.1`.

---

**Scene Buffer Size** *(2 - 30)*

The number of unique scene timestamps held in memory for random selection during high-chaos moments. A larger buffer allows more variety; a smaller buffer causes the edit to cycle through fewer scenes more rapidly.

---

**Snap Cuts to Beat Grid** *(on/off)*

When enabled, each detected onset is snapped to the nearest beat-grid position if it falls within the **Beat Snap Tolerance** window. This aligns cuts more tightly to the rhythmic pulse of the track.

**Beat Snap Tolerance** *(0.01 - 0.15 sec)* - the maximum distance an onset can be moved to snap to a beat. If the onset is farther than this from the nearest beat, it is left in place. When snap is on, the detected global BPM appears in the status log next to the segment count (`Audio: 198.4s | Segments: 412 | 142.0 BPM`).

---

**Manual BPM** *(checkbox + numeric field, 20 - 400)*

When the auto-detected BPM is wrong (typical with sparse drums, half-time genres, or tracks where librosa locks onto a sub-harmonic), tick **Use Manual BPM** and type the value you actually want. The engine then bypasses beat tracking and lays a uniform grid at the chosen tempo - onset detection still runs, but snap-to-beat now uses your grid instead of the detected one.

Use this when you know the track tempo from a DAW, label release, or any tap-tempo tool. Leave the checkbox off to keep the auto-detected value.

---

#### DEVELOPMENT OVER TIME - shape and memory

The two settings at the bottom of Cut Logic both answer the same complaint: "after twenty seconds nothing new happens". The cause is that every segment is treated independently and identically - the piece has neither a shape nor any memory of what has already been shown.

Both are off by default, and at zero they reproduce the previous behaviour exactly.

**Intensity Arc** *(checkbox "Shape the whole piece")*

Gives the whole piece a shape: effect density rises and falls across the track instead of sitting at a flat hum. The arc multiplies the firing chance and the strength of every effect according to where you currently are on the timeline.

**Arc Shape** - which curve:

| Shape | What it does |
|---|---|
| `arch` *(default)* | Builds to a peak around 70% of the length, then falls away - where a track's climax usually sits. |
| `rise` | Steady growth from start to finish. |
| `fall` | The reverse: strong opening, fading out. |
| `waves` | Several swells in a row. |
| `hollow` | Dense at both ends, a dip through the middle. |
| `steps` | Plateaus with abrupt transitions between them. |
| `spike` | Near silence with rare short bursts. |
| `saw` | Three build-ups, each cut off dead. |
| `drift` | Smooth noise with no stated drama. |

`steps`, `spike` and `drift` depend on the seed: reroll the take and you get a different arrangement of plateaus and bursts. The other six do not.

**Arc Amount** *(0.0 - 1.0)* - how far the arc pushes density away from your settings. `0` changes nothing, and effects run exactly as dialled. The multiplier is clamped to `0.15 - 2.0`, so the arc can neither switch effects off entirely nor mash the peak.

**Novelty Pressure** *(checkbox "Prefer unseen material")*

The engine remembers which parts of the source have already been shown and steers cuts toward the unseen. It earns its keep on long tracks with short sources, where the same passage otherwise turns up ten times.

The memory decays as it goes: by the end of a long piece, "fresh" spots become available again - without decay there would be none left and the choice would go back to being arbitrary.

**Novelty Amount** *(0.0 - 1.0)* - how hard to avoid material already used. `0` is plain random selection.

Novelty Pressure is hidden in Passthrough mode (§3.17): frames there come from the source in order, so there is nothing to choose between. Intensity Arc does work in Passthrough.

---

#### EDIT VOCABULARY - ways of joining shots

Not new filters, but new ways of joining. What gives an edit away is usually grammar rather than texture: when every cut is built the same way, that reads through no matter how many effects are stacked on top.

All three are probability sliders *(0.0 - 1.0)*. Everything at zero means hard cuts only, as before.

**Reverse** - the chance a segment plays backwards. Cheap, and it changes how the rhythm reads immediately.

**Hold Frame** - the chance a segment holds on a single frame for its whole length. Contrast at the edit level: loud reads as loud only next to a pause. Not the same as the **Freeze + Corrupt** effect, which damages pixels - this only holds.

**Speed Ramp** - the chance a segment slows into the cut or races out of it. Note that at draft fps, slow motion repeats frames, so it looks worse in DRAFT than in the final render.

All three are unavailable in Passthrough mode (§3.17), where output frames run 1:1 with the source - reversing and holding break that correspondence.

---

### 3.4a Anatomy of an Effect Block

Every effect in the EFFECTS tab follows the same pattern. Learn it once and you've learned the controls for all 60+ effects.

```
┌──────────────────────────────────────────────────────────────┐
│ ☑ Effect Name  [?]                              ☐ always     │
│   Chance                              [════●═══════════] 0.45 │
│   Always-on intensity (only visible when "always" is on)     │
│                                       [════════●═════] 0.70   │
│   ─ effect-specific parameters below ─                       │
│   Param 1                             [══●══════════] 0.30   │
│   Param 2 (combo)                     [Choice ▾]             │
└──────────────────────────────────────────────────────────────┘
```

**Enable checkbox** - turns the effect on. When off, the effect is silent regardless of all other controls.

**[?] icon** - hover to read a tooltip explaining what this effect does. Tooltips are in English and Russian (separated by a divider). Almost every label, slider, and checkbox in the program has one - when in doubt, hover.

**Chance** *(0.0 - 1.0)* - probability of the effect firing when a suitable audio segment passes through. `0.0` = never, `1.0` = every eligible segment. Each effect declares a list of segment types it responds to (see §5) - even at chance `1.0` it won't fire on segments outside that list. The displayed value is the user-set chance; internally it's also scaled by **Global Chaos** (the master dial), so identical chance values produce more aggressive output at high chaos.

Effects without a chance slider (Stutter, Feedback Loop) fire on every eligible segment when enabled - they are designed to be omnipresent rather than punctual.

**always** *(checkbox)* - bypasses the segment-type triggers and the chance slider for this one effect. When checked, the effect fires on **every frame** regardless of the audio. Use this when you want a constant base treatment (e.g. permanent scanlines or fisheye) that the audio-reactive effects layer on top of.

This is per-effect: turning `always` on for *Scanlines* does not affect any other effect's audio reactivity.

**Always-on intensity** *(0.0 - 1.0)* - fixed intensity used while `always` is on. The slider is **hidden** when `always` is off (no point in showing controls that have no effect). When `always` is off, the effect uses audio-derived intensity instead.

**Effect-specific parameters** - sliders and combos beneath the standard controls. Their meaning is described in the per-effect sections below.

**audio: ...** *(checkbox, only on some effects, only visible in Passthrough mode)* - when ticked, the source audio is also "broken" in a way that pairs with this visual effect. The checkbox text spells out what that defect does (`audio: tape wobble + bandlimit`, `audio: bitcrush bursts`, `audio: ghost reverb`, etc.) - hover the checkbox for an exact description. Hidden when Passthrough is off, since the audio defect pipeline only runs in Passthrough mode. See §3.17 for the full list.

---

### 3.4b Navigation Bar

With 50+ effects spread across a dozen accordion groups, scrolling to find one gets old fast. A sticky navigation bar sits at the top of the **EFFECTS** tab, above the effect list, so it stays in reach no matter how far down you scroll. It's purely a *view* control - nothing it does changes a single effect setting, so it can never affect what a preset saves.

**Row 1 - search and filters:**

- **Search** - type to filter the whole list at once. It matches "like a search engine": each word you type must appear somewhere in an effect's **name OR its description** (the same text you see in the `[?]` tooltip). So `rgb` finds *RGB Shift*; `tape` finds anything whose description mentions tape; `left chroma` requires both words to match. Groups that contain a hit auto-expand; everything else is hidden until you clear the box. Press `Esc` or click `✕` to reset.
- **Active only** - show only the effects that are currently enabled. A fast way to review "what's actually on" without scrolling past everything that's off. It updates live as you toggle effects, and changes no settings.
- **Hide color-altering effects** - the colour-preservation toggle described in §3.10b.

**Row 2 - jump and fold:**

- **⤓ Jump to group ▾** - a dropdown listing every group; pick one to scroll straight to it and expand it. The groups are ordered as a loose signal chain, and share a vocabulary where **Fault** marks sudden-glitch families and **Rot** marks gradual-decay ones.
- **⊟ Collapse all / ⊞ Expand all** - one toggle to fold every group shut (tames the long scroll) and to open them all again.

Every control has a hover tooltip in English and Russian.

---

### 3.4c Audio-Reactive Controls

Most effects take their intensity from the *segment* - one loudness value for the whole slice between two cuts. A handful can instead follow the music **frame by frame**, reacting to specific frequency bands or to individual beats inside a held note. These are opt-in extras: left at their defaults, every effect behaves exactly as it always has, and existing presets are untouched.

Three controls show up - only on the effects that support them, as indented combos inside the effect block:

**Audio Drive** *(segment / auto / bass / mid / high)* - chooses what drives the effect's intensity on every frame:

- `segment` *(default)* - overall loudness of the current segment; the classic behaviour.
- `auto` - whichever of bass / mid / high is loudest at that instant. Reacts on any track regardless of its spectral balance - the safe pick when you're unsure.
- `bass` / `mid` / `high` - lock the effect to one band. `bass` pulses on the kick, `high` fires on hats and cymbals, `mid` rides vocals and leads.

Each band is normalised to its own peak across the track, so even a bass-light song still reaches full strength at its bassiest moments - a band-driven effect is never silently dead. If a band genuinely carries no energy at all, use `auto`.

Effects with Audio Drive: **RGB Shift**, **Block Glitch**, **Bad Signal**, **Bit Flip**, **Mosaic Pulse**, **Zoom Glitch**, **Feedback Loop**, **Hue Cycle**, **Sprite Field**.

**Beat Gate** *(off / beat / onset)* - restricts the effect to fire only on a beat frame *inside* a segment:

- `off` *(default)* - no gating; the effect fires as usual.
- `beat` - only on detected beats.
- `onset` - on any transient.

Because cuts already land on onsets, this only adds something for effects that would otherwise run across a whole held segment - it lets them punch on the pulse instead of smearing through it (a strobing invert, a zoom that snaps on the kick). Effects with Beat Gate: **Negative**, **Zoom Glitch**.

**Audio React** *(off / on)* - a per-effect switch for effects whose *structure* changes with the sound, not just their intensity. Off keeps the plain behaviour; on wires the effect to the spectrum in a bespoke way:

- **Feedback Loop** - the trail buffer clears on every beat, so echoes reset on the kick instead of only on IMPACT segments.
- **Resonant Rows** - the visual resonance tracks the music's spectral centroid: the ringing rises and falls with the pitch of the track (a rising synth lifts the resonance).
- **FFT Phase Corrupt** - the audio spectrum is mapped onto the frame's own frequency rings, so the picture breaks up at exactly the spatial frequencies where the music currently has energy.
- **Spatial Reverb** - the echo tail follows onset density: busy percussion gives short, tight echoes; sparse passages open into long tails.

All three are ordinary effect parameters - they carry hover tooltips in English and Russian, and presets save them like any other slider or combo.

---

### 3.4d FX Region - Where Effects Are Visible

**FX REGION** is the second group in the EFFECTS tab, the one with the dark red header. It is not a group of filters but a frame around the whole treatment: it limits which part of the picture effects are visible in at all. Outside it, the clean source frame comes through.

Overlays, Sprite Field, Paint strokes and subtitles are **not** limited by the region - they composite over the entire frame. The gate holds back processing only.

The order of the controls is the order of the decisions: first what we are doing, then where the region comes from, and only then the settings for the chosen source. Settings belonging to sources you have not chosen are hidden rather than greyed out.

**Apply Effects:**
- `everywhere` *(default)* - the whole frame, as if there were no gate
- `foreground` - only where the key colour is absent, i.e. on the subject
- `background` - only on the keyed-out background

**Region From** - where the region comes from:
- `chroma` - found by colour in the frame itself
- `canvas` - mapped by hand on a grid, and stays put
- `clip` - the silhouettes of a video or GIF, so the region moves

**Edge Softness** *(1 - 21)* - blur on the region border. Higher means a softer transition between treated and clean. Shared by all three sources.

---

**Settings for `chroma`**

**Key Colour** *(dominant / secondary / manual)* - `dominant` and `secondary` pick the most and second-most common hue in the frame automatically; `manual` uses the **Key R / G / B** sliders below.

**Tolerance** *(5 - 60)* - how wide a hue range counts as the key. Higher means a bigger region.

The key is computed once per segment rather than per frame: otherwise, in `dominant` / `secondary` mode the key colour would be recalculated from frame to frame and the region border would jitter on its own.

---

**Settings for `canvas`**

The **Open Region Map...** button opens the region editor - a separate window in the spirit of the Win95 disk defragmenter: a rectangular grid of cells with a legend and a button bar. Blue cells mean effects here, white cells mean clean frame.

- **Grid** *(16x9 / 32x18 / 64x36)* - grid density. Changing it carries existing work over using nearest-neighbour, so no half-tones appear.
- **Draw / Erase** - what the left mouse button paints with. The right button always erases, whichever tool is selected.
- **Fill** covers the whole grid, **Invert** swaps mapped and clean, **Clear** empties it.
- **Import Image...** takes the map from a picture. It is converted to greyscale, averaged per cell and cut with an Otsu threshold - the cut-off is chosen to suit the individual image, so both light and dark pictures convert sensibly. Handy when the mask already exists in a graphics editor.
- **Apply** writes the map into the preset, **Cancel** closes without changes.

The canvas aspect follows the loaded source video, so the map matches what is actually in frame. The current state is written next to the button: either `not mapped` or the grid size and percentage covered.

---

**Settings for `clip`**

**Select Clip...** - a video or GIF whose silhouettes define the region. The region then moves along with the clip.

**Silhouette From:**
- `auto` - the alpha channel when the file has one, otherwise brightness
- `alpha` - the alpha channel only
- `luma` - by brightness
- `chroma` - key the clip itself; for silhouettes shot on green

**Silhouette Threshold** *(0.0 - 1.0)* - brightness cut-off for the luma silhouette. Applies to `luma`, and to `auto` when there is no alpha.

**Invert silhouette** *(checkbox)* - swaps inside and outside of the silhouette.

**Clip Playback** *(loop / once / pingpong)* and **Clip Speed** *(0.25 - 4.0)* - how the region clip plays along the timeline. `1.0` is the clip's native speed regardless of any fps mismatch.

---

Do not confuse this with the **Chroma Key** on overlays (§3.9). That one keys a colour out of the picture being composited, to make it transparent. FX Region keys a region out of the video itself, to decide where effects are allowed to draw. Their settings are separate.

---

### 3.5 Effects - Source Feed

These are the most-used visual treatments - flashes, stutters, ghost trails, pixel-sort, datamosh, ASCII. Each has an on/off switch and, where it makes sense, a **chance** slider, which is just "how often should this fire when a suitable moment comes up." `0.0` = never. `1.0` = every time.

You don't need to understand each effect's internals. Flip them on, click DRAFT, see what happens. The descriptions below exist for when you want a specific look and need to know which knob gets you there.

---

**Stutter / Drill**

*Trigger: IMPACT segments only*

Repeats the first micro-segment of an impact 2, 4, or 8 times in rapid succession, creating a drill or stutter effect. There is no chance slider; the effect fires on every IMPACT if enabled.

---

**Flash Frame**

*Trigger: DROP, IMPACT*

Inserts a brief white or black frame (or a blend toward white/black) at moments of sharp energy change. The intensity of the flash scales with the segment's intensity value.

**Chance** *(0.0 - 1.0)* - probability of firing on each eligible segment.

---

**Ghost Trails**

*Trigger: SUSTAIN, BUILD*

Blends the current frame with the previous frame, creating a motion trail or ghosting effect. Suitable for slow builds and sustained sections.

**Opacity** *(0.0 - 1.0)* - how strongly the previous frame bleeds through. At `0.0` the effect is invisible; at `1.0` the image is nearly frozen.

---

**Pixel Sort**

*Trigger: NOISE, IMPACT, DROP*

Sorts pixels within selected horizontal or vertical strips by their luminance, hue, or saturation values. Produces a classic glitch art aesthetic with multiple algorithms ranging from organic block-melting to After Effects-style liquid bleeding.

**Chance** *(0.0 - 1.0)* - probability per eligible segment.

**Pixel Sort Intensity** *(0.0 - 1.0)* - controls the size (height/width) of the strips being sorted. At low values, only thin bands are affected; at high values, nearly the entire frame is sorted.

**Sort Axis** - the pixel property used as the sort key:
- `luminance` - sorts by perceived brightness (default, most legible)
- `hue` - sorts by colour angle in HSV space (more colourful result)
- `saturation` - sorts by colour purity

**Sort Mode** - the sorting algorithm to apply:
- `block` - *(Default / original commit behavior)* flattens the entire strip and sorts all pixels globally. Reorganizes the image into crystalline, melting blocks.
- `streaks` - *(After Effects / threshold-based)* sorts only contiguous segments of pixels exceeding the **Streaks Threshold**, leaving other pixels as barriers. Creates beautiful flowing tails that outline shapes.
- `columns` - *(Legacy 0.1.0 behavior)* shifts entire columns/rows intact based on their average value. Gives a TV rewind/tape-slip aesthetic.

**Sort Direction** - the axis of sorting:
- `horizontal` - sorts along the horizontal rows.
- `vertical` - sorts along the vertical columns.

**Streaks Threshold** *(0.0 - 1.0)* - the minimum luminance required to include a pixel in sorting (used only in `streaks` mode). Higher values limit the effect only to the brightest highlights, leaving dark shapes intact.

---

**Optical Flow**

*Trigger: NOISE, SUSTAIN, IMPACT, DROP*

Motion-flow smear: the previous frame is warped along the picture's own motion vectors, so moving areas drag and flow like wet paint. This effect used to ship under the name **Datamosh** - presets saved before the rename still work unchanged, since the config keys are identical. That includes the legacy behaviour in **Final render** mode, where NOISE segments additionally swap the source to a prebaked I-frame-stripped copy of the video.

For the real codec-level mosh, use **True Datamosh** below.

**Chance** *(0.0 - 1.0)* - probability per eligible segment.

---

**True Datamosh**

*Trigger: NOISE, SUSTAIN, IMPACT, DROP*

The genuine article. A real MPEG-4 encoder and decoder run inside the effect, performing the classic bitstream surgery on the fly. At a cut, the keyframe gets physically removed from the stream, so the decoder keeps applying the new clip's motion vectors and DCT residuals to the stale picture. The old scene melts along the new scene's motion and heals only patch by patch. This is the exact mechanism used by classic datamosh tools like aviglitch and datamosher - not a simulation - and it behaves identically in Draft, Preview, Final and Passthrough modes.

Consecutive triggered segments chain into one continuous "datamix" melt. The first segment that doesn't trigger snaps the picture back clean, exactly like a moshed stream hitting a surviving keyframe.

**Chance** *(0.0 - 1.0)* - probability per eligible segment.

**Mosh Mode:**
- `melt` - I-frame dropping at cuts (the canonical datamosh smear)
- `bloom` - one P-frame is decoded repeatedly, so its motion field compounds and moving regions grow out of themselves (the classic P-frame-duplication bloom)
- `hybrid` - randomly picks melt, bloom or both per event

**Bloom Frames** *(2 - 24)* - maximum length of a bloom burst in frames; the actual length scales with segment loudness.

**Block Crunch** *(0.0 - 1.0)* - bitrate starvation of the internal MPEG-4 stream. Low values give a smooth, almost painterly melt; high values give coarse 16 px macroblock soup with visible DCT blocks.

---

**ASCII Filter**

*Trigger: SUSTAIN*

Converts the frame to ASCII art rendered back as an image. Each character represents a block of pixels, with the character density mapping to the luminance of that block.

**Char Size (px)** *(4 - 40)* - the size of each character block in pixels. Smaller values produce finer detail; larger values give a more blocky, abstract look.

**Blend (0 - 1)** - composites the ASCII output over the original frame. At `0.0` the output is pure ASCII. At `1.0` the original frame is shown unchanged (effect invisible). Intermediate values overlay ASCII onto the source image.

**ASCII Color Mode:**
- `fixed` - all characters drawn in the configured FG color on the configured BG color
- `original` - each character takes the average color of the source pixels it represents
- `inverted` - same as `original` but with colors inverted

**ASCII FG/BG Color** - RGB sliders (0-255) for foreground and background in `fixed` mode.

---

### 3.6 Effects - Raster Fault

These effects simulate signal degradation, codec artefacts, and transmission errors.

| Effect | Trigger | Description |
|---|---|---|
| **RGB Shift** | IMPACT, BUILD | Shifts the red channel right and blue channel left by a pixel offset proportional to segment intensity. Produces chromatic aberration. |
| **Block Glitch** | IMPACT, DROP | Selects random rectangular blocks and either replaces them with garbage pixels or copies them from a random position. |
| **Pixel Drift** | NOISE, IMPACT | Displaces entire rows of pixels sideways by random offsets, simulating horizontal sync loss. |
| **Color Bleed / VHS Smear** | NOISE | Bleeds colour channels horizontally past edges, mimicking analog chroma delay. |
| **Freeze + Corrupt** | DROP | Freezes the current frame and applies random pixel corruption, as though the video stream has stalled. |
| **Negative** | IMPACT | Inverts all colour values (`255 - value`) for one frame. |

Each effect has a **Chance** slider controlling the probability of firing on an eligible segment.

---

### 3.7 Effects - Feedback Bus

These effects carry multi-frame state, or involve heavier transforms than the rest of the roster.

---

**Feedback Loop**

*Trigger: SUSTAIN, BUILD - fires on every eligible frame when enabled, no chance*

Blends the current frame with a decayed copy of itself accumulated over previous frames, creating a video feedback tunnel effect. The accumulation reinforces strong signals and fades quiet ones.

---

**Phase Shift** *(Chance)*

Divides the frame into horizontal bands and shifts alternating bands left and right by increasing offsets, creating a vertically layered displacement.

---

**Mosaic Pulse** *(Chance)*

Pixelates the frame by downscaling and upscaling. The block size is driven by the bass RMS value, so the pixelation pulses with low-frequency energy.

---

**Echo Compound** *(Chance)*

Composites multiple copies of the frame onto itself with hue-shifted colour offsets and slight spatial displacement, creating a layered chromatic echo.

---

**Kali Mirror** *(Chance)*

Applies a kaleidoscopic mirror transform, reflecting and rotating quadrants of the frame to create symmetric geometric patterns.

---

**Glitch Cascade** *(Chance)*

Chains several glitch effects in sequence on a single frame, compounding their results. The exact chain is randomized per frame.

---

### 3.8 Effects - Tape Rot

Tape Rot effects simulate worn or low-quality recording and playback media.

| Effect | Trigger | Description |
|---|---|---|
| **Scan Lines** | SUSTAIN, NOISE | Draws horizontal dark lines at every other row, simulating a CRT monitor. |
| **Bitcrush / Posterize** | Any | Reduces colour depth by quantizing pixel values to a smaller number of levels. |
| **JPEG Crush** | IMPACT, NOISE | Re-encodes the frame at very low JPEG quality and decodes it back, producing compression block artefacts. |
| **Fisheye / Barrel** | BUILD | Applies barrel lens distortion, bowing the image outward from the center. |
| **VHS Tape (composite)** | BUILD, SUSTAIN | Full VHS-tape look in one effect. Colour smears sideways while edges stay sharp (the canonical Y/C separation), the picture breathes side-to-side sub-pixel by sub-pixel (wow & flutter), brightness mottles in slow patches, the bottom carries the torn rainbow band of head-switch noise, and a contrast crush + grain layer adds N-th-generation copy feel. One slider tunes the whole pipeline. Optional **Dust scratches** checkbox sprinkles rare 1-pixel-wide scratch lines on top. |
| **VHS Tracking** | NOISE, DROP | Simulates VHS tape tracking errors: horizontal displacement at the top and bottom of the frame with luminance noise. |
| **Interlace** | SUSTAIN | Splits even and odd scan lines and offsets them by a few pixels, simulating interlaced video. |
| **Bad Signal** | DROP, NOISE | Overlays digital signal breakup artefacts - horizontal stripes, colour shifts, and noise bands. |
| **Dithering** | SILENCE, SUSTAIN | Applies an ordered dither pattern, reducing the effective colour palette while adding a structured noise texture. |
| **Zoom Glitch** | IMPACT | Anisotropic stretch - picks one axis (X *or* Y) at random, slams it to a peak scale on the trigger frame, then eases back to normal over several frames with a cubic curve. Not a single-frame pulse anymore: it's a directional snap with a curved return. |
| **Sharpen** | Any | Unsharp mask. Boosts edge contrast aggressively. Pair with grainy / soft material when you want it to feel cut from glass instead of velvet. |
| **Hue Cycle** | Any | The colour subcarrier loses lock and the whole picture rolls through the hue wheel while brightness stays put - the rainbow of a composite deck with a dead burst. |

Each effect has a **Chance** slider.

**Zoom Glitch** has one extra parameter - **Snap-back Duration (frames)** *(2 - 24)* - controlling how many frames the eased return-to-normal takes. Short values feel like a punch; long values feel like a breath.

**Sharpen** has two extras: **Amount** *(0.2 - 4.0)* - strength of the unsharp mask kernel - and **Radius (px)** *(1 - 9)* - Gaussian blur radius for the low-pass that gets subtracted. Higher radius = halos appear around larger features.

**Hue Cycle** turns in one of two ways, and which of its parameters do anything depends on that choice:

**Sync** *(free / beat)* - what drives the hue. `free` runs off the clock and locks to nothing; `beat` steps on every detected beat.

- **Cycle (sec per turn)** *(0.5 - 60)* - `free` only: seconds for one full turn of the wheel. Short is a rave strobe; long is a barely noticeable drift that just keeps the picture from sitting still.
- **Beats per Turn** *(1 - 32)* - `beat` only: how many beats make a full turn. `4` is a quarter of the wheel per beat, `32` is a slow lock to the track.
- **Glide** *(0.0 - 1.0)* - `beat` only: `0` snaps the hue hard on the beat, `1` lets it slide over to the next one.

---

### 3.8a Effects - Codec Rot

The **CODEC ROT** group is for "the picture is wrong" effects - they look like the video file or the decoder is failing, rather than like decorative glitch art. The distinction from **RASTER FAULT** is simple: those decorate, these damage.

---

**Self Cannibalize**

*Trigger: BUILD, NOISE*

Random rectangles inside the frame get filled with a downscaled copy of the *whole current frame*, so the picture appears to contain miniature copies of itself in places it shouldn't. At low intensity: one or two subtle picture-in-picture inserts. At high intensity, the recursion takes over - each rectangle contains an even smaller copy of the frame, which contains an even smaller copy, and so on. Reads like memory corruption, as if the GPU is reading from the same source pointer over and over.

- *Density* *(0.0 - 1.0)* - how many rectangles per frame and how deeply they nest. Low = subtle inserts. High = frame fills with nested self-similar copies.

---

**VSync Roll**

*Trigger: BUILD, DROP*

Vertical-hold loss. The frame splits horizontally and the two halves stack in the wrong order; the cut position drifts up the picture so the seam crawls. A black tear band marks the cut, the way an old CRT showed the vertical retrace pulse when it lost vsync lock.

- *Roll Speed* *(0.0 - 1.0)* - how fast the seam crawls and how thick the tear band is. Low = slow gentle roll with a hairline tear. High = fast scroll with a wide black tear band.

---

**P-Frame Lag**

*Trigger: IMPACT, BUILD, DROP*

Stateful motion-delta carryover. The picture only partially "catches up" each frame, so motion smears with the past - the look of a video stream where the decoder is dropping P-frames. The lag compounds across frames: fire it more, and the trail gets heavier. Most visible on motion-changing moments (hits, builds, drops), and near-invisible on static images.

- *Lag Amount* *(0.0 - 1.0)* - how much the picture trails behind the source. Low = slight motion blur. High = heavy "decoder is two frames behind" smear.

---

**Bit Flip (bit rot)**

*Trigger: SUSTAIN, NOISE*

The "bit rot" of failing flash storage. A sparse boolean mask flips one bit per affected pixel, and which bit-plane gets hit (LSB through MSB) scales with the slider. Low intensity gives sparse LSB jitter - subtle dithering. High intensity gives dense MSB flips - catastrophic colour shifts in plateaus of solid colour. Quiet rot during steady passages, masked by the chaos during noisy ones.

- *Corruption* *(0.0 - 1.0)* - density of bit-flips and which bit-plane is targeted. Low = subtle dither. High = SD-card-going-bad colour cliffs.

---

**Wrong Motion Vector**

*Trigger: IMPACT, NOISE*

Pseudo-MPEG with lost motion vectors. Roughly 10-30% of the frame's 16×16 macroblocks (driven by intensity) get overwritten with the contents of *another* 16×16 region of the same frame, located 32-64 px away. Reads exactly like an H.264 stream where the motion-vector field is corrupt: chunks of the image surface in places they don't belong, pieces of a face appear next to the face, a fragment of background floats over the subject.

- *Block Density* *(0.0 - 1.0)* - fraction of macroblocks corrupted. Low = a few stray blocks. High = up to 30 % of the grid replaced with displaced content.

---

### 3.8b Effects - Malware

The **MALWARE** group is the Win95-malware-aesthetic shelf - effects that look like a 90s machine under attack rather than a video glitch. Four effects live here so far.

---

**Cursor Storm**

*Trigger: SILENCE, SUSTAIN*

A swarm of authentic 16×22 Win95 arrow cursors crawls over every frame, each pointer following its own brownian-motion path with a short fading trail. Pointer state persists across frames so motion stays continuous. Most evocative during quiet passages (an eerie silent infestation) and steady sections (a background swarm). It doesn't react to hits - this is a slow-burn dread effect, not a punch.

- *Swarm Size* *(0.0 - 1.0)* - number of pointers and how wildly they move. Low = a couple of pointers drifting. High = a full infestation of 12+ cursors with jittery trails.

---

**BSOD Shred**

*Trigger: IMPACT, DROP*

Random horizontal bands of the frame get replaced with fragments of bluescreen text: the canonical NT-bluescreen palette (RGB 0, 0, 168) plus a vocabulary of real STOP codes, hex addresses, and dump-prose lines. Stateless per frame - every frame picks fresh bands, so the effect strobes and shreds. Pure "the system crashed at this exact moment" punctuation.

- *Shred Density* *(0.0 - 1.0)* - how many bluescreen bands per fire and how tall each band is. Low = a single thin band per hit. High = 5+ thick bands of bluescreen text crowding the picture.

---

**DVD Screensaver**

*Trigger: SILENCE, SUSTAIN*

The classic bouncing DVD logo drifts across the frame and reflects off every edge; a rare exact corner hit triggers a short glow of euphoria. Position and velocity persist across frames so motion stays continuous. The built-in logo is the real DVD Video mark (embedded as an asset), but you can swap it for your own PNG (transparency recommended) via **Select DVD Logo…**.

- *Size* *(0.0 - 1.0)* - logo size relative to frame height. Low = a small travelling logo. High = a large logo filling much of the frame.
- *Speed* *(1 - 12)* - travel speed in pixels per frame. Low = slow drift. High = fast bouncing.
- *Color Mode* - `cycle` changes colour on every wall hit (the classic look); `mono` leaves the logo untinted (white built-in mark, or your PNG as-is); `custom` tints it a single fixed colour you choose (the *Custom R/G/B* sliders); `lag` fills the silhouette with a frozen frame snapshotted at each wall hit and refreshed on the next hit - a moving window into the past, à la the Paint canvas lag mode.
- *Custom R/G/B* *(0 - 255)* - the fixed tint used when *Color Mode* is `custom`.

---

**Win95 Pipes**

*Trigger: SILENCE, SUSTAIN*

A pseudo-3D pipeline in the spirit of the Windows 95 "3D Pipes" screensaver, rendered on the CPU with no 3D library. Pipes grow along a large integer lattice and are drawn as perspective-projected cylinder impostors with per-pixel diffuse and specular shading, smooth rounded elbows, and shiny ball joints at every turn. A slight camera tilt keeps it from reading as a flat grid; the whole network is composited through a z-buffer so nearer pipes correctly occlude farther ones, and distance fog dissolves the far pipes to transparency so the generation boundary is never visible. Growth speed reacts to audio; the network accumulates and resets when it fills, like the real screensaver.

- *Growth* *(0.0 - 1.0)* - how fast the pipes grow and how many run at once. Low = a single slow pipe. High = several pipes racing across the frame.
- *Thickness* *(4 - 24)* - pipe radius in pixels; also sets the grid spacing.
- *Takeover* *(0.0 - 1.0)* - how far the source video is dimmed to black behind the pipes. 1.0 = a full black-screen screensaver. 0.0 = pipes over the untouched video, with far pipes fading transparently into it.
- *Speed* *(1 - 8)* - base growth steps per frame before audio scaling.

### 3.8c Effects - Paint Canvas

The **PAINT** group lets you draw custom masks directly inside the application, load reference images, or write text overlays using system fonts. The drawn mask then feeds color overlays, delayed frame trails (lag), coordinate distortion (warp), or a combination of both.

To edit the canvas, click **Open Paint Editor / Открыть холст** inside the PAINT accordion block. The editor window opens with drawing tools, brushes, a font selector, canvas operations, and color palette swatches.

---

**Paint Canvas FX**

*Trigger: any segment type*

Applies drawing strokes as a mask for color overlays, frame delay (lag), or warp distortion.

- **Mode** - determines how the mask is applied:
  - `overlay` - draws a solid color overlay over the mask area.
  - `lag` - displays delayed video frames (a history trail) inside the mask.
  - `warp_video` - warps the current video coordinates inside the mask using a fluid sine wave.
  - `lag_warp` - displays the delayed video frame inside wave-warped mask regions.
- **Lag Frames** *(2 - 30)* - number of frames to delay the video inside the strokes (only applies in `lag` and `lag_warp` modes).
- **Warp Intensity** *(0.0 - 1.0)* - strength of the distortion applied to the video coordinates inside the strokes (only applies in `warp_video` and `lag_warp` modes).
- **Overlay Color (R, G, B)** - custom colors used for the `overlay` mode (configured via the swatches grid or palette selector in the paint editor window).

**Driving the mask from a clip instead of the canvas**

The mask does not have to be drawn by hand - it can come from a video or GIF instead. It then moves with the clip, and the `lag` / `warp_video` modes work on moving silhouettes rather than a static drawing.

- **Mask Clip (video/GIF)** - the file whose silhouettes drive the mask. While the field is empty the drawn canvas is used; as soon as a clip is chosen, it replaces the canvas.
- **Mask From** *(auto / alpha / luma / chroma)* - where the silhouette comes from. `auto` uses the alpha channel when the file has one, otherwise brightness. `chroma` keys the clip itself, for silhouettes shot on green.
- **Mask Threshold** *(0.0 - 1.0)* - brightness cut-off for the luma silhouette.
- **Invert Mask** *(on/off)* - swaps inside and outside of the silhouette.
- **Mask Playback** *(loop / once / pingpong)* - how the mask clip plays along the timeline.
- **Mask Speed** *(0.25 - 4.0)* - `1.0` is the clip's native speed regardless of any fps mismatch.

This is the same machinery as **FX Region** in `clip` mode (§3.4d), put to a different job: there the silhouette decides *where effects are allowed to draw*, here it is itself the drawing that Paint works through.

**Paint Editor Toolbar:**
- **Tools**: Brush (LMB draw black strokes, RMB erase), Eraser (erase strokes to white), and Text (write text).
- **Text / Текст**: Enter custom text, choose any system font family (dynamically queried from Windows `HKEY_LOCAL_MACHINE` and `HKEY_CURRENT_USER` hives, with safe fallbacks), and left-click on the canvas to stamp the text in the selected font.
- **Size / Размер**: Adjust brush width or text font size.
- **Canvas / Холст**: 
  - `Clear` - resets the canvas to white.
  - `Invert` - swaps black and white colors.
  - `Load` - imports any photo and opens a popup asking whether to extract thin **Contours** (Canny edges, ideal for photos) or binarize the image into a solid **Silhouette** (Otsu threshold, ideal for logos or text graphics).
- **Overlay Color / Цвет**: A 10-color swatch grid and a custom palette selector to define the overlay RGB values.

---

**Subtitles**

*Trigger: time-driven (not audio-gated)*

Timed subtitle lines placed on the canvas. Each **cue** is an independent line with its own timecodes, position, font, size, colour and mode; cues may overlap in time and be duplicated, so several lines can share the screen at once, in different places. A cue is rendered into a glyph mask and then run through the **same modes as Paint Canvas**, so subtitles inherit the whole PAINT look:

- **Default Mode** - mode used by cues that don't override it: `overlay` (solid coloured text), `lag` (delayed video inside the glyphs), `warp_video` (distorted video inside the glyphs), `lag_warp` (both).
- **Lag Frames** *(2 - 30)* - video delay inside the glyphs for `lag` / `lag_warp`.
- **Warp Intensity** *(0.0 - 1.0)* - distortion strength for `warp_video` / `lag_warp`.
- **Default R / G / B** - default colour for cues that don't override it (used by `overlay`).

These are only *defaults* - every cue can override the mode, colour, font and size individually in the editor. Font size is stored relative to a 720p reference height and scaled to the render resolution, so text looks the same in a 480p draft and a 1080p export (and adapts to vertical 9:16 frames).

Click **Open Subtitle Editor / Редактор субтитров** inside the PAINT accordion block. The editor is styled after the Windows 95 CD Player and Minesweeper:

- **Canvas** - shows a real frame from your source video at the scrubber position, with the active cues drawn on top. Drag a cue directly on the canvas to reposition it. The **selected** cue is always drawn (even outside its own time window, shown ghosted), so you can move it without first fiddling with its timecodes.
- **Green LCD** - the scrubber time (`mm:ss.s`), like a CD player display. **Red LED** - the live cue count, like the Minesweeper counter.
- **Audio waveform** - an oscilloscope strip of the track. Click or drag it to seek. Subtitles are usually timed to *sound*, not picture, so the waveform is the primary alignment aid; the video frame underneath still helps for Passthrough.
- **▶ Play** - plays the audio from the current position while the frame and playhead follow along, so you can place lines by ear. In normal mode the audio is your loaded song; in Passthrough it is extracted from the source video on first play.
- **Transport** - jump to start/end, ±1 second, ±1 frame.
- **Selected cue panel** - text, font, size, colour, mode, and Start / End timecodes. The **◉ set** buttons next to Start/End grab the current scrubber time. **+ Add** creates a cue at the playhead, **Dup** clones the selected cue (nudged slightly so it's visible), **Delete** removes it.
- **Cues list** - every cue with its timecodes; click to select and jump to it.
- **snap beat** - snaps typed and ◉-grabbed timecodes to the nearest musical beat (from the manual BPM if set, otherwise detected from the audio).

Subtitle timecodes are **absolute** on the source timeline, exactly like the Excerpt window (§3.13). In a full render every cue appears at its time. In a windowed **PREVIEW** / **EXPORT EXCERPT** only the cues whose timecodes fall inside the excerpt are shown - the sidebar log tells you how many cues land in the current window, so a line that "disappeared" is simply outside the excerpt, not mistimed.

---

### 3.8d Effects - Windows Media Player

The **WINDOWS MEDIA PLAYER** group is a shelf of audio-reactive visualizers in the spirit of the classic media-player visualizations - spectrum bars, oscilloscopes, procedural abstractions that dance to the analyzed track. Each effect reads a per-frame feed of the audio spectrum (bass / mid / high bands plus a log-spaced bin array and a beat envelope), so visuals move with the music instead of pulsing as one undifferentiated blob.

Every visualizer shares one decisive control, **Composite Mode**, deciding how the generated visual meets the source frame:

- `replace` - the visual fills the frame (full-screen visualizer).
- `over` - the visual is blended on top of the video (**Opacity / Amount** sets the strength).
- `warp` - the visual's brightness is used as a displacement map, so the music literally bends the source picture (**Opacity / Amount** sets the displacement strength).
- `mask` - the visual's brightness becomes an alpha that reveals the source against black.

Because of `warp` and `mask`, any view doubles as a way to drive the source material - there's no separate "warp" effect to enable. With no audio playing, or in a still preview, the visuals fall back to an intensity-driven animation, so the block is never blank.

---

**Spectrum Bars**

*Trigger: any segment type*

The classic equalizer: per-band bars with peak-hold smoothing (fast attack, slow release).

- **Chance** *(0.0 - 1.0)* - probability of firing on each eligible frame, scaled by Global Chaos like every other effect. Default `1.0`.

- **Composite Mode** - `replace` / `over` / `warp` / `mask` (see above).
- **Opacity / Amount** *(0.0 - 1.0)* - blend strength for `over`, displacement amount for `warp`.
- **Band Count** *(4 - 64)* - number of bars.
- **Mirror** *(off/on)* - grow bars from the centre instead of from the bottom.

---

**Radial Spectrum**

*Trigger: any segment type*

The equalizer wrapped around a circle: each band is a rectangular bar radiating outward from a central ring (not a thin line), its length tracking a frequency band, and the whole corona rotates slowly.

- **Chance** *(0.0 - 1.0)* - probability of firing on each eligible frame, scaled by Global Chaos like every other effect. Default `1.0`.

- **Composite Mode** / **Opacity / Amount** - as above.
- **Ray Count** *(8 - 128)* - number of radial bars.

---

**Oscilloscope**

*Trigger: any segment type*

A horizontal scope line drawing the **real waveform** of the audio playing at that exact moment - the raw samples of the current frame, not a shape reconstructed from the spectrum. The window is aligned to a rising zero-crossing (a **trigger**, like a real scope), so the line reacts instantly, as live as the spectrum bars, without jittering horizontally between frames. The vertical scale is fixed to the track peak: quiet passages draw a small line, loud ones fill the screen. Cleanest as an `over`-blend on top of the video. (When no raw audio is available - e.g. previewing a still frame in the GUI - it falls back to reconstructing the shape from the spectrum bins.)

- **Chance** *(0.0 - 1.0)* - probability of firing on each eligible frame, scaled by Global Chaos like every other effect. Default `1.0`.

- **Composite Mode** / **Opacity / Amount** - as above.
- **Line Thickness** *(1 - 8)* - scope line width in pixels.
- **Time Scale (zoom)** *(1.0 - 8.0)* - horizontal zoom. Higher shows fewer wave cycles per frame, so the line is smoother and less spiky; lower packs more of the waveform across the width. Default `2.0`.

---

**Lissajous (XY)**

*Trigger: SUSTAIN, BUILD*

XY oscilloscope figures: bass and high steer the two axis frequencies while time drifts the phase, drawing evolving loops - a retro lab-scope look.

Restricted to the two segment types the analyzer defines as extended or continuous. The figure's rotation is a persistent phase accumulator that only advances on frames the effect actually renders, so sparse or short segments would make it stutter.

- **Chance** *(0.0 - 1.0)* - probability of firing on each eligible frame, scaled by Global Chaos like every other effect. Default `1.0`.

- **Composite Mode** / **Opacity / Amount** - as above.
- **Frequency Ratio** *(1.0 - 8.0)* - base X:Y frequency ratio of the figure.

---

**Plasma Field**

*Trigger: any segment type*

Demoscene plasma built from summed sine fields. Bass shifts the palette, mids drive the speed, highs the brightness. In `warp` mode it ripples the source.

- **Chance** *(0.0 - 1.0)* - probability of firing on each eligible frame, scaled by Global Chaos like every other effect. Default `1.0`.

- **Composite Mode** / **Opacity / Amount** - as above.
- **Scale** *(0.01 - 0.15)* - spatial frequency of the plasma; higher = finer ripples.

---

**Beat Particles**

*Trigger: IMPACT, DROP*

A particle system emitting from the centre: each detected beat throws a burst whose size scales with bass, then gravity pulls the particles down.

Restricted to percussive-hit segment types. Its particle physics are keyed directly off the beat/onset signal, and keep running every frame regardless of gating, so it belongs on transient moments rather than sustained ones.

- **Chance** *(0.0 - 1.0)* - probability of firing on each eligible frame, scaled by Global Chaos like every other effect. Default `1.0`.

- **Composite Mode** / **Opacity / Amount** - as above.
- **Particle Count** *(16 - 512)* - maximum particles in the system.
- **Gravity** *(0.0 - 1.5)* - downward pull applied each frame.

---

**Flow Field**

*Trigger: SUSTAIN, BUILD*

Thousands of particles are advected along a slowly evolving turbulent vector field, each leaving a fading trail so the streamlines reveal the flow. Mids and bass drive the flow speed; the current bands tint the ink.

Restricted to the same accumulator rationale as Lissajous - its trail buffer only fades on frames it actually renders.

- **Chance** *(0.0 - 1.0)* - probability of firing on each eligible frame, scaled by Global Chaos like every other effect. Default `1.0`.

- **Composite Mode** / **Opacity / Amount** - as above.
- **Flow Scale** *(0.005 - 0.08)* - spatial scale of the turbulence; higher = tighter swirls.

---

**Alchemy**

*Trigger: SUSTAIN, BUILD*

A WMP-style video-feedback "liquid light" field: each frame the previous image is rotated, zoomed and dimmed, then a radially symmetric rose whose petals track the spectrum is drawn on top. The compounding rotate-plus-zoom becomes an endless glowing kaleidoscopic tunnel with a slowly cycling hue. Strong as a full-screen replace or a warp map.

Restricted to the same accumulator rationale - its spiral tunnel is a feedback buffer that only evolves on rendered frames.

- **Chance** *(0.0 - 1.0)* - probability of firing on each eligible frame, scaled by Global Chaos like every other effect. Default `1.0`.

- **Composite Mode** / **Opacity / Amount** - as above.
- **Symmetry** *(2 - 12)* - number of petals / fold symmetry of the rose.
- **Feedback Zoom** *(1.0 - 1.09)* - per-frame zoom of the tunnel; higher = faster outward rush.
- **Feedback Spin** *(0 - 6)* - per-frame rotation in degrees; drives the spiral twist.

---

### 3.9 Effects - Overlays and Chroma Key

Overlays composite external image files onto video frames. Load a folder of them via **Load Source Video → Load Overlays folder** (sidebar, below the video button), or through the Overlays tab.

**Enable Overlays** *(on/off + Chance)*

The engine selects a random image from the folder on each eligible frame and composites it onto the video.

**Opacity** *(0.0 - 1.0)* - transparency of the overlay image.

**Scale Max** *(0.05 - 1.0)* - maximum size of the overlay as a fraction of the frame dimensions.

**Scale Min** *(0.05 - 1.0)* - minimum size. The engine selects a random scale between Min and Max for each occurrence.

**Blend Mode:**
- `screen` - lightens the image (good for glows, light leaks, textures)
- `normal` - standard alpha composite over the frame
- `multiply` - darkens the image (good for grunge, film grain)

**Position:**
- `random` - the overlay is placed at a random position within the frame bounds
- `center` - the overlay is centered on the frame
- `corners` - the overlay cycles through corner positions

Supported overlay formats: `.png`, `.jpg`, `.gif` (first frame only), `.bmp`, `.mp4`, `.avi`, `.mov`, `.mkv`, `.flv`, `.wmv`, `.mpg`, `.mpeg`

Video files are loaded frame-by-frame; each frame becomes an independent overlay image in the pool.

---

### Chroma Key (Green Screen)

Strips a background colour out of each overlay image before compositing, making that colour transparent.

**Mode:**
- `none` - chroma key disabled (default)
- `dominant` - automatically detects and removes the most frequent colour in the overlay (e.g. green screen)
- `secondary` - removes the second most frequent colour
- `manual` - removes the colour specified by the R/G/B sliders below

**Tolerance** *(5 - 60)* - how wide a hue range around the key colour is keyed out. Increase if green screen edges are not fully removed; decrease to avoid removing too much of the subject.

**Edge Softness** *(1 - 21)* - applies a Gaussian blur to the key mask edge, feathering the transition between keyed and non-keyed areas.

**Manual Key Color (R / G / B)** *(0 - 255 each)* - the target colour for `manual` mode. Default is pure green (0, 255, 0).

---

### Video Layer

Plays a video or GIF over the source as a **real moving layer**. Unlike **Enable Overlays**, which pulls scattered frames out of a clip and shows one still per segment, the clip here actually runs along the project timeline.

The layer is on screen the whole time the effect is enabled - it has no Chance slider.

**Select Clip…** - a video or animated GIF. Alpha is read from GIF and WebP; plain video has no alpha channel, so transparency there comes from the chroma key.

**Layer FX Routing** is the important one: it decides what the effects hit.

| Mode | What happens |
|---|---|
| `clean` *(default)* | Effects run on the source only; the layer lands on top untouched. |
| `both` | The layer is composited before the chain, so effects mangle both images together. |
| `layer_only` | The source stays clean and effects hit the layer alone. |

Paint and subtitles draw over the layer in every mode.

**Fit** *(fill / scaled)* - `fill` covers the whole frame, aspect kept and overflow cropped; `scaled` places it like a regular overlay. The **Scale** *(0.05 - 1.0)* and **Position** *(center / random / random\_corner)* parameters apply to `scaled` only.

**Transparency** *(auto / alpha / chroma / none)* - `auto` uses the alpha channel when the file has one and the chroma key otherwise; `alpha` uses alpha only; `chroma` uses the key only; `none` makes the layer fully opaque.

**Opacity** *(0.0 - 1.0)* and **Blend Mode** *(normal / screen / multiply)* behave as they do for overlays.

**Playback** *(loop / once / pingpong)* - `loop` restarts endlessly, `once` plays through and disappears, `pingpong` runs forward then backward.

**Speed** *(0.25 - 4.0)* - `1.0` is the clip's native speed: one second of clip per second of output, whether or not its fps matches the project's.

**Start Offset (sec)** *(0 - 60)* - seconds to skip at the start of the clip.

Below these sits its own set of **Chroma Key Mode / CK Tolerance / CK Edge Softness / Manual Key R, G, B**, working as described for overlays above but with independent values.

`layer_only` has one quirk worth knowing: the layer's silhouette is taken **before** the effect chain, so geometric effects that drag pixels past its edge get clipped. At `Fit = fill` the silhouette is the whole frame, so this only shows up when a chroma key is combined with warp effects.

---

### Sprite Field

A particle field built from files you pick yourself: snow, rain, falling leaves, a drifting swarm, sprites popping in on the beat, or a scrolling tiled wallpaper. Unlike **Enable Overlays**, which shows one still per segment, every sprite here has its own position, size, rotation and depth, and moves between frames.

**Select Sprites…** - one or more `.png` `.jpg` `.bmp` `.tif` `.gif` `.webp` `.mp4` `.avi` `.mov` `.mkv` `.webm` files. Each becomes a sprite and particles draw from the whole set at random. The `+` button appends to the current set so it can span several folders; `×` clears it. Transparency comes from the file's alpha channel, or from the chroma key below for video sources that have none.

**Motion:**
- `fall` - sprites cross the frame and re-enter from the opposite side. Snow, rain, ash, rising embers.
- `drift` - free flight bouncing off the frame edges, like the DVD screensaver with many objects.
- `burst` - sprites pop in at random positions on beats, then scale up and fade out.
- `tile` - a solid sheet of sprites crawling across the frame.

**Density** *(1 - 300)* - how many sprites are on screen at once; in `burst`, how many appear per pop. `tile` ignores it.

**Speed** *(0.0 - 2.0)* - frame heights travelled per second. 0.35 is a calm snowfall, 1.5 is hard rain.

**Direction** *(down / up / left / right)* - where sprites travel. Used by `fall` and `tile`; `drift` and `burst` ignore it.

**Wind** *(-1.0 - 1.0)* - sideways push across the direction of travel. In `drift` it curls the trajectories into a swirl instead.

**Sway** *(0.0 - 1.0)* - wobble around the path. This is what separates snow from rain: at 0 sprites fall dead straight.

**Spin** *(0.0 - 1.0)* - rotation speed of each sprite. 0 keeps them upright.

**Size Min / Size Max** *(0.01 - 0.5)* - sprite height as a fraction of the frame. In `tile` mode, Size Max is the tile size.

**Depth** *(0.0 - 1.0)* - parallax spread: far sprites end up smaller, slower and dimmer. At 0 every sprite is the same distance away.

**Burst Life (sec)** *(0.05 - 2.0)* - how long one burst sprite lives before it finishes fading. `burst` only.

**Source Anim:**
- `play` - animated sources keep playing, every sprite shows the same current frame
- `freeze` - the clip is sliced into 12 stills and each becomes its own sprite, so a single GIF yields a varied set

**Audio Reactivity** *(0.0 - 1.0)* - how hard the audio drives speed and how many sprites are visible. At 0 the field is steady and ignores the track.

**Opacity**, **Blend Mode** and the chroma key controls work exactly as described for Overlays above.

---

### 3.10 Effects - DSP Kernel

The **DSP KERNEL** group is the experimental shelf - stranger, more abstract effects. They borrow ideas from audio processing, file compression, even cellular automata, and apply them to pixels in ways those processes were never meant for. Results range from subtle to completely image-destroying. The descriptions below explain the underlying technique for each one, if you want to know exactly *why* it looks the way it does. If you just want a new look, flip them on and try.

All effects in this group are triggered by audio segment type and intensity, same as all other effects. Each has an enable checkbox, a Chance slider, and one or two parameter sliders.

---

**Resonant Rows**

Applies an IIR bandpass filter along each pixel row, treating the row as a one-dimensional audio signal. The filter creates spatial ringing at vertical edges: not blur, not sharpening, but resonance - a narrow-frequency echo around every boundary. At high Q values the ringing overtakes the original image.

- *Freq* - centre frequency of the resonance (cycles per pixel). Lower = wider horizontal features resonate. Higher = finer detail resonates.
- *Q factor* - sharpness of the resonance peak. Low Q = gentle halo. High Q = aggressive oscillating fringe.

---

**Temporal RGB Shift**

The three colour channels are read from different points in time. Red is always the current frame; Green is N/2 frames behind; Blue is N frames behind. Moving objects cast colour-separated shadows across their own history, while stationary images stay unaffected.

Don't confuse this with RGB Shift, which is spatial. This is chromatic temporal aberration.

- *Lag (frames)* - maximum temporal offset for the Blue channel. Scales proportionally with audio intensity.

---

**FFT Phase Corrupt**

Computes the 2D discrete Fourier transform of the frame, adds random noise to the phase of each frequency component while leaving the magnitude untouched, then transforms back. The image loses spatial coherence but keeps its overall brightness distribution - edges dissolve into wave interference patterns.

- *Phase Noise Amount* - amount of phase randomisation (0 = no effect, 1 = full random phase = maximum scramble).

---

**Waveshaper / Tube Sat**

Applies a tanh soft-clipping transfer function to pixel values, identical to tube amplifier saturation in audio production. Mid-range values compress toward the centre; peaks saturate. Depending on drive level, the result reads as anything from analogue warmth to outright distortion.

- *Drive* - gain before the clipping stage. Low = gentle saturation. High = hard, coloured distortion.

---

**Histogram Lag**

Matches the colour histogram of the current frame to the histogram of a frame from N frames ago, using per-channel cumulative distribution function remapping. The image keeps its structure but borrows its colour palette from the past - when a scene change hits, the current frame takes on the colours of a completely different moment.

- *Palette Lag (frames)* - how far back in time the reference palette is drawn from.

---

**Wrong Chroma Sub (4:1:N)**

Converts the frame to YCrCb colour space, downsamples the Cr and Cb chroma channels by a large factor (2× to 8×), then upsamples them back with nearest-neighbour interpolation. The result is large, blocky colour patches overlaid on sharp luminance detail - the visual signature of extreme chroma subsampling, what happens when a bad codec discards too much colour information.

- *Downsample Factor* - how aggressively chroma is reduced. At 2 the effect is mild; at 8 colours appear in large rectangular blocks.

---

**Game of Life Mask**

Binarises the frame at half resolution using a luminance threshold, runs Conway's Game of Life for N iterations using the image content as the initial cell state, then uses the resulting live cells as a corruption mask, XOR-ing noise into those regions.

Brighter image regions tend to produce active cell populations. After several iterations the pattern develops into Conway gliders, still lifes, and oscillators - an organic, semi-predictable corruption structure tied directly to the image content.

- *Iterations* - how many Game of Life generations to run per frame. More iterations = more evolved, less image-derived pattern.

---

**ELA (Error Level Analysis)**

Re-encodes the current frame as a JPEG at fixed quality, then computes the absolute difference between the original and the re-encoded version, amplified. Regions already heavily JPEG-compressed appear dark; regions with fine detail, sharp edges, or recently edited content appear bright. Applied as a blend layer, this produces a forensic edge map revealing the spatial structure of the compression itself.

- *ELA Blend* - 0 = pure ELA map (original image replaced by the error map), 1 = original only. Values between blend the two.

---

**Dtype Reinterpret**

Takes the raw bytes of the frame buffer and reinterprets the first half as 16-bit floating-point values. Small noise gets added in the float16 domain, then the bytes are reinterpreted back as unsigned 8-bit integers and reshaped into the frame.

The corruption isn't random - it's determined by the specific numerical patterns in the pixel data. Certain pixel value combinations produce NaN or Inf when interpreted as float16, which resolve to specific byte patterns (0 or 255 in uint8), producing structured bright and dark corruptions that are entirely content-dependent.

- *Noise Amount* - standard deviation of the float16-domain noise.

---

**Spatial Reverb**

Constructs a decaying impulse response (a series of diminishing echoes at fixed spatial intervals) and convolves it with each pixel row. The result is a horizontal reverberation: bright pixels trail copies of themselves to the right, decaying in amplitude. Room acoustic reverb, applied to spatial light.

- *Reverb Decay* - rate at which echoes diminish. High values produce longer, louder reverb tails.

---

### 3.10b Hide Color-Altering Effects

The **EFFECTS** tab has a checkbox in the navigation bar (§3.4b): **Hide color-altering effects**. When ticked, it does four things at once:

1. Force-disables the listed effects (their checkboxes go off).
2. Hides their accordion blocks entirely so they can't be re-enabled by accident while the toggle is on.
3. If `Silence Treatment` was set to `Dim`, switches it to `None` and hides the `Dim` radio button.
4. Locks `ASCII Filter`'s colour-mode dropdown to `original` only - its `fixed` and `inverted` modes recolour the frame, so they're removed from the dropdown while the toggle is on.

Uncheck it and the previous state of every affected effect - including the `Dim` choice and the ASCII colour mode, if they were active - gets restored from a snapshot taken the moment you ticked it. Flip back and forth as much as you like without losing your settings.

Effects classified as "color-altering" - every effect whose **primary action is to change the palette** and that has no built-in mode to preserve source colours. The list is grouped by *how* the colour is changed:

- **Direct overwrites / inversions / quantisations:** `Flash Frame`, `Negative`, `Bitcrush / Posterize`, `Dithering`, `BSOD Shred`.
- **Hue / chroma transforms:** `RGB Shift`, `Color Bleed / VHS Smear`, `Temporal RGB Shift`, `Echo Compound (hue shift)`, `Kali Mirror`, `Wrong Chroma Sub (4:1:N)`.
- **Aggressive numerical corruptions whose visible signature is colour shifts:** `Waveshaper / Tube Sat`, `FFT Phase Corrupt`, `Dtype Reinterpret`, `Bad Signal`.
- **Forensic / acoustic mappings that replace the source palette:** `ELA`, `Spatial Reverb`.
- **Compound chain that rolls any of the above:** `Glitch Cascade`.

Effects intentionally **NOT** in the list - either their primary action isn't colour, or they have a mode that preserves it:

- **Has a palette-preserving mode** (you decide via the effect's own controls): `ASCII Filter` (`original` colour mode samples source pixels).
- **Primary action is texture / noise / motion, not colour** - even though minor colour drift can occur: `VHS Tape (composite)` (chroma blur + grain), `Histogram Lag` (palette borrowing is subtle at low values), `Bit Flip` (data corruption first, colour shifts are an artefact), `JPEG Crush` (block artefacts first, hue drift is incidental).
- **Pure geometric** - palette is preserved: `Pixel Sort`, `Pixel Drift`, `Phase Shift`, `Mosaic Pulse`, `Zoom Glitch`, `Fisheye / Barrel`, all `Geometry Fault` effects, `VSync Roll`, `Wrong Motion Vector`.
- **Frame-blending** - averages source colours, doesn't introduce new ones: `Ghost Trails`, `Optical Flow`, `True Datamosh`, `Freeze + Corrupt`, `P-Frame Lag`, `Self Cannibalize`, `Interlace`, `Feedback Loop`.
- **Subtle modulation / small area**: `Scan Lines`, `Sharpen`, `Resonant Rows`, `Game of Life Mask`, `VHS Tracking`, `Block Glitch`, `Cursor Storm`, `Stutter`.
- **User-controlled content**: `Overlays`, `Formula`.

Use this when the source video's original colour grading matters - footage from a particular DP, a finished colour-corrected clip, archival material - and you want to layer cuts and glitches on top without the engine pushing the palette around. Default state is **off**.

---

### 3.10c Effects - Geometry Fault

The **GEOMETRY FAULT** group bends pixels through displacement maps. Where Raster Fault and Tape Rot effects work locally, per-pixel or per-row, Geometry Fault effects move whole regions of the image around - closer to optical flow than to corruption. Subtle at low intensity, image-destroying at high.

All four effects in this group support `always`-on for permanent baseline warping.

---

**Deriv Warp (gradient flow)**

*Trigger: IMPACT, NOISE, DROP, SUSTAIN*

The closest CPU analogue to true datamosh. The previous frame's spatial gradient becomes a displacement field for the current frame, so motion in the source seeds smearing in the same direction. Enable **Feedback Loop** alongside it, and the warp accumulates into datamosh-grade dragging.

- *Prev Blend* *(0.0 - 0.6)* - how much of the previous frame ghosts through. `0` = pure displacement, `0.6` = heavy persistent smear.

---

**Vortex Warp (spiral)**

*Trigger: BUILD, IMPACT, SUSTAIN, DROP*

Rotates pixels around the canvas centre. Rotation angle is `intensity × gaussian_falloff(radius)`, so the centre swirls more than the edges. Low intensity gives a subtle swirl; high intensity collapses the entire image into a spiral.

No params - strength is purely audio-driven, or fixed via the always-on intensity slider.

---

**Fractal Warp (organic)**

*Trigger: any segment type*

Builds a multi-octave Simplex noise field and uses it as XY displacement. The field reseeds on every audio segment, so the distortion shape keeps evolving instead of locking to one pattern. The result is an organic, "melting" warp.

- *Octaves* *(2 - 5)* - number of noise scales summed. `2` = smooth blobs, `5` = jagged fractal.

---

**Self Displace (auto-warp)**

*Trigger: IMPACT, NOISE, DROP, BUILD, SUSTAIN*

A past frame's R channel becomes the X-displacement, its G channel becomes the Y-displacement. The image literally tears itself apart using its own colour values. Combine it with `Feedback` and it cascades into datamosh-grade smear that reacts to scene structure rather than random noise.

- *Depth (frames back)* *(1 - 8)* - how far back the displacement source is taken from. Larger = more pronounced lag-induced tearing.

---

### 3.10d FORMULA Tab

The **FORMULA** tab (third tab in the centre panel, BSOD-blue palette) is a free-form NumPy expression effect editor. Type a formula, hit `RENDER FULL VIDEO`, and the engine evaluates it on every frame.

It's a single effect - it sits in the effect chain alongside everything else - but its dedicated tab gives it more room than a normal accordion block: a status line, snippet shortcuts, four live parameter sliders.

**Enable checkbox + Chance + Blend** - top row.
- `enable` toggles the effect.
- `chance` (0-1) - probability per eligible frame. The formula effect listens to every segment type, so chance gates everything.
- `blend` (0-1) - composites the formula output with the original frame. `0.0` = pure formula, `1.0` = original frame visible only (effect invisible).

**Editor** - multi-line text box. Type any NumPy expression that returns an `H×W×3 uint8` array. The expression is recompiled on every keystroke; the status line below shows `OK compiled clean - formula ready` on success or the syntax error on failure. A failed compile or runtime error silently falls back to the original frame, so a typo never crashes the render - but no effect is applied.

**Live params a / b / c / d** - four sliders (0.0-1.0) you can wire into the expression. Use them when you want to "play" the formula in real time across a render - a single formula can take very different shapes at `(a=0.1, b=0.7)` vs `(a=0.9, b=0.1)`.

**Snippets** - clickable starting points. Clicking replaces the editor contents with the snippet. Available:

| Snippet | What it does |
|---|---|
| Identity | `frame` - passthrough; useful base for blends |
| Invert | `255 - frame` - colour negative |
| Pulse | brightness pulses in time with `t` |
| Channel sweep | Red channel rolls right, Blue rolls left, magnitude driven by `a · sin(t·3)` |
| Posterize | quantize colour depth, depth driven by `a` |
| Scanlines | every other row darkened by `1-a` |
| Wave | sinusoidal vertical displacement |
| Plasma | classic demoscene plasma overlay |
| Threshold | binary threshold whose level oscillates with `t` |
| Mirror | left half mirrors right half |

**Available variables in the expression namespace:**

| Name | Type | Meaning |
|---|---|---|
| `frame` | `(H, W, 3) uint8` | current input frame |
| `r`, `g`, `b` | `(H, W) uint8` | per-channel views of `frame` |
| `x`, `y` | `(H, W) float32` | pixel coordinate grids |
| `t` | `float` | segment start time in seconds |
| `i` | `float, 0..1` | current scaled intensity |
| `a`, `b`, `c`, `d` | `float, 0..1` | live slider values from this tab |
| `np`, `cv2` | modules | full NumPy and OpenCV available |
| `sin cos tan abs clip sqrt exp log pi` | aliases | ergonomic shortcuts |

The output is auto-broadcast to the frame shape and clipped to uint8. Returning a single number, a 1D array, an `H×W` array, or an `H×W×3` array all work.

**Reference example formulas:**

```python
255 - frame                                      # full invert
np.roll(frame, int(20 * np.sin(t*5)), 1)        # horizontal slide
cv2.GaussianBlur(frame, (15, 15), 0)             # blur via cv2
frame * (1 + 0.5 * a * np.sin(t*3))              # pulse driven by `a`
np.where((y % 2 == 0)[:,:,None], frame, frame//2)  # interlace
```

Saving formulas: the expression and the four `a/b/c/d` values live in the cfg, so saving a Preset persists them. To share a formula with someone, save it as a preset and send them the JSON entry.

---

### 3.10e COLOR Tab - Colour Match

The **COLOR** tab pulls the finished frame toward the colour of a reference image or clip. Load a film still, a screenshot, a photograph - and the piece arrives at that palette.

It is a tab of its own rather than a block in the accordion because grading is a **stage after the whole chain**, not a filter inside it. It runs last, after effects, Paint, subtitles and the Mystery panel.

The layout is lifted from the Variations dialog in Photoshop 5: a before / after pair at the top, three strength controls under it, a strip of reference thumbnails at the bottom.

**Match** *(off / whole track / along track)*

- `off` *(default)* - no grading at all, the frame goes out untouched
- `whole track` - every reference folded into one look for the entire video
- `along track` - the references are walked in order, with the palette crossfading between neighbours

**References** - the **Add...** button adds images, videos or GIFs; the **X** on the right clears the list. A line underneath says how many references you have and how they are currently being used.

Every thumbnail carries an `x` button to drop that one. In `along track` mode it also gets an index and `<` `>` arrows for reordering - left to right is the order along the timeline. In `whole track` mode a dash appears instead of the index, because order means nothing there.

A reference can be a video: several measurements are taken across its length rather than one frame.

With no references, no grading is applied even when Match is on.

**The three strength controls** *(0 - 100 each)* split the job across different properties of the picture, and can be dialled independently:

| Control | What it follows |
|---|---|
| **Palette** | Hue and saturation. It leaves brightness alone - that is Tone's job. |
| **Tone** | The brightness distribution: contrast and black point. |
| **Light** | Where the light falls in the reference, not what colour it is. The most aggressive of the three - start small. |

**The before / after pair** at the top recomputes itself on any change, using a frame from the first loaded source video. It shows the middle of the timeline: in `along track` mode that is a representative state of the queue rather than one of its ends. With no source loaded, the boxes read `no source`.

**What to know about the measurement.** Source statistics are taken from the **clean frame before the effect chain**, while the transform is applied to the finished one. Otherwise the colour of datamosh, paint and visualizers - unphotographic by nature - would skew the measurement, and the grade would be matching your own glitches to the reference rather than the video.

Multiple references are averaged **by measurement, not by pixels**: summing the images would blur a contrasty and a soft reference into the same grey middle.

---

### 3.11 Export Settings

Located in the **EXPORT** tab.

**Frame Rate (FPS)** - `12 / 24 / 30 / 60`, default `24`. Does not affect source audio timing; only controls how many video frames are generated per second of output.

Next to the FPS dropdown is a **Match Source FPS** button. Click it and the program probes the first loaded source video and snaps the FPS field to that file's native frame rate (rounded to the nearest integer). Useful for both regular and Passthrough renders - in Passthrough mode (§3.17) it's how you make sure the output runs at exactly the source's pace, with no resampling.

**Resolution Mode** - three policies for the output dimensions:

| Mode | Behavior |
|---|---|
| **Preset** | Pick from `240p / 360p / 480p / 720p / 1080p`. Default `720p`. |
| **Match source** | Output dimensions match the first loaded source video pixel-for-pixel. |
| **Custom** | Type any width/height in the spinboxes (`64 - 7680` × `64 - 4320`). |

In all three modes, dimensions get silently rounded down to the nearest **even** number - `yuv420p` (and ProRes 422) require chroma subsampling on even axes, and odd numbers would crash the ffmpeg pipe. So `1281 × 721 → 1280 × 720`. This applies to `Match source` too, when the source itself has an odd dimension.

**Quality** *(dropdown - Custom / Archive / High / Web / Compact)* - convenience preset that fills CRF / ffmpeg Preset / Tune below in one click. Manual edits flip this dropdown to `Custom`; the manual fields are **never disabled** by the preset - pick what you want.

| Preset | CRF | ffmpeg Preset | Tune | Use case |
|---|---|---|---|---|
| **Custom** | - | - | - | Marker; doesn't mutate anything. Shown when manual values don't match any preset. |
| **Archive** | 17 | slow | grain | Highest fidelity. `tune=grain` keeps datamosh / glitch noise crisp instead of smoothing it. Largest file. |
| **High** | 20 | medium | none | Default. Visually near-lossless at sensible speed. |
| **Web** | 23 | fast | none | Smaller / faster, fine for sharing. |
| **Compact** | 26 | fast | none | Smallest reasonable file that's still watchable. |

**Quality CRF** *(0 - 51, default 18)* - Constant Rate Factor for H.264 / H.265 / VP9 encoding. Lower = higher quality + larger file. `0` lossless, `18` visually near-lossless, `28` small file. HW encoders (NVENC / QSV / AMF / VideoToolbox) interpret the same value through their own constant-quality knob.

**Codec / Container** - pick a codec/container combination from the dropdown. The list is **filtered at startup** against `ffmpeg -encoders` - hardware variants only show up when the local ffmpeg build supports them. If the chosen HW encoder fails at init (no driver, GPU busy), the engine logs the error and **automatically falls back to libx264** without aborting the render.

| Choice | Container | Video codec | Audio codec | Notes |
|---|---|---|---|---|
| **H.264 (MP4)** | `.mp4` | `libx264` | AAC | Universal compatibility. Always available. |
| **H.265 (MP4)** | `.mp4` | `libx265` (`hvc1` tag) | AAC | Smaller files, slower encode, less compatible playback. |
| **H.264 (MKV)** | `.mkv` | `libx264` | AAC | Matroska - accepts almost any codec, useful when MP4's strict moov layout is a problem. |
| **H.265 (MKV)** | `.mkv` | `libx265` | AAC | |
| **H.264 (MOV)** | `.mov` | `libx264` | AAC | QuickTime container. |
| **ProRes (MOV)** | `.mov` | `prores_ks` (profile 3 = 422 HQ) | PCM 16-bit | Editing-grade master, very large files. |
| **VP9 (WebM)** | `.webm` | `libvpx-vp9` | Opus | Web/streaming-friendly. Slow encode. |
| **H.264 / H.265 NVENC (MP4)** | `.mp4` | `h264_nvenc` / `hevc_nvenc` | AAC | NVIDIA hardware encoder. Several × faster than libx264 with mostly imperceptible quality loss. Listed only if NVENC is available locally. |
| **H.264 / H.265 QSV (MP4)** | `.mp4` | `h264_qsv` / `hevc_qsv` | AAC | Intel Quick Sync. |
| **H.264 / H.265 AMF (MP4)** | `.mp4` | `h264_amf` / `hevc_amf` | AAC | AMD AMF (Windows). |
| **H.264 / H.265 VideoToolbox (MP4)** | `.mp4` | `h264_videotoolbox` / `hevc_videotoolbox` | AAC | Apple hardware encoder (macOS). |

The Save dialog auto-uses the matching extension. If you type a different one, the program logs a warning and respects your choice.

**ffmpeg Preset** *(ultrafast / fast / medium / slow)* - encoder speed/efficiency trade-off. For libx264 / libx265 passed through directly. For HW encoders mapped to that encoder's native preset (e.g. NVENC `p1..p7`, AMF `speed/balanced/quality`).

**Tune** *(none / film / grain / animation / stillimage)* - `-tune` hint for libx264 / libx265 only; ignored for other codecs. `none` means the flag is omitted entirely. `grain` is the right choice for datamosh / heavy noise material.

**Pipe pixel format** - when the output codec is `yuv420p` (everything except ProRes), frames are converted from RGB to planar I420 *on the Python side* before being piped to ffmpeg, halving inter-process bandwidth. ProRes 4:2:2 10-bit stays on rgb24 to preserve chroma precision. Invisible to the user.

**HW encoder caveat (low resolutions)** - for very small outputs (≤480p), GPU encoders sometimes pay more in PCIe upload and HWFrame init than they save on the encode itself. If a short 480p render feels slower with NVENC/QSV/AMF than with libx264, that's expected - switch to `H.264 (MP4)` (libx264) for sub-720p material. HW encoders shine at 1080p and above.

**HW encoder safety net** - `available_specs()` lists every encoder ffmpeg *advertises*, but advertised doesn't mean working. NVENC, QSV, and AMF can all show up in the list and still hang on init - missing or broken driver, GPU locked by another process, sandboxed VM. To keep a render from sitting at 0% forever, the engine runs a **1-second self-probe** against the chosen HW encoder before each render, with a hard 8-second timeout. If the probe fails or times out, the render **automatically falls back to libx264** and logs the reason, no user intervention needed. The result is cached per-process, so the cost is paid once per session.

That's what makes the EXE distribution safe: even a user with no Python installed, unable to run diagnostic scripts, can pick a broken HW encoder from the dropdown without locking up the program.

Developers running from source get `python tools/check_hw_encoders.py`, which runs the same probe across every advertised HW encoder at once and prints a status table - useful for validating a new machine or chasing down a failing GPU.

**Progress + ETA** - during render the status line updates about twice a second with current percentage, ETA estimate, and the actual encoded fps. The final log line shows total time and an `Nx realtime` factor.

---

### 3.12 Presets

The **Presets** panel (sidebar) lists every preset in the `presets/` folder
next to the program - one file per preset, so a preset can be shared by
sending a single `.json`. Files you drop into that folder show up after a
restart (or the next Save / Import); a file holding a list of presets (an export from an older
version) is split into separate files automatically.

**Starter presets** ship with the build and are marked `[B]`. On first
launch they are copied into `presets/` once. They never overwrite a preset
of yours with the same name, and a starter you delete stays deleted - the
program remembers what it already offered and only adds starters that are
new in a later version.

| Preset | What it shows |
|---|---|
| **Empty** | All effects off. The neutral starting point; regenerated if deleted. |
| **Just Cuts** | No effects - only the cut logic, snapped to the beat with an intensity arc. Start here. |
| **Rental Tape** | Tape family only: composite VHS with dust, colour bleed, tracking loss, faint ghost. |
| **Broken Stream** | Codec family only: true datamosh melt, P-frame lag, wrong motion vectors, block glitch, bit rot. |
| **Sorted** | Pixel sort in the spotlight, always-on sharpen, a little RGB split. |
| **Kaleidoscope** | Geometry only: kali mirror on drops, gentle vortex and fractal warps, hue rolling every 8 beats. |
| **Caretaker** | Slow hauntological rot: ghost trails, resonant ripples, self-displace. 12 fps, grain. |
| **Acid Cartoon** | Feedback + FFT phase + game of life + a sine formula. Cartoon-bright hallucination. |
| **Laundromat** | Fast breakcore edit: stutter, freeze+corrupt, zoom punches, resonant rows. Snaps to beat. |
| **Wiretap** | Malware family: cursor storm, self-cannibalize, echo, vortex. Slow cuts, 12 fps. |
| **Win95 Tears** | The Win95 pipes screensaver eats the frame; dotted stutter, true datamosh, novelty pressure on. |
| **Shape of Noise** | Tape rot + dtype reinterpret + FFT phase, VESSEL mystery. Source resolution, 20 fps. |
| **Stage Dive** | Everything-at-once live look: pixel sort, block glitch, VHS, feedback, game of life. |
| **Exit** | Codec rot with visualizers: true datamosh, wrong motion vectors, alchemy and flow fields. |

Starters never carry file paths, subtitles or paint canvases - those are
yours to add. Presets sourced from the author's own sets keep their fps /
CRF choices because those are part of the look; change them in EXPORT.

**Working with presets:**

- **Double-click** or select + **Load** - applies the stored values to the
  entire UI (effects, sliders, mystery, export, formula, silence mode,
  custom resolution). Keys missing from an older preset fall back to
  defaults, so an old preset never leaves stale effects switched on.
- **Save** - prompts for a name and writes the current state as a
  non-builtin file. Saving over an existing name overwrites that file.
- **Delete** - removes the selected file (`Empty` is regenerated if deleted).
- **Import...** - copies a preset file (or a bundle) someone sent you into the folder.
- **Folder** - reveals `presets/` in the file manager.
- Active preset name shows below the list.

---

### 3.13 Render Modes

Four render buttons are pinned to the bottom of the sidebar. Three of them (DRAFT, PREVIEW, EXPORT EXCERPT) act on an **Excerpt window** - two small **Start → End** fields sitting just above the buttons. Enter times as seconds (`12.5`) or `mm:ss` (`1:05`); an empty End means "to the end". The excerpt lets you preview or export any slice of the timeline instead of always starting from zero.

In normal mode the excerpt is a window on the **music** (the video is sampled per cut, so only the audio timeline is anchored); in Passthrough it is a window on the **video**. Either way it is the same absolute source timeline the Subtitle editor uses.

---

**DRAFT (5 sec / 480p)**

Renders 5 seconds from the Excerpt start at 480p resolution. Computationally expensive effects (Optical Flow, True Datamosh, ASCII) fall back to simplified fast paths. Use this to quickly check cut timing and basic effect behavior. DRAFT ignores the Excerpt End.

---

**PREVIEW**

Renders the Excerpt `[Start → End]` at the **full configured resolution and quality** (this is not a low-res proxy - what you see is what EXPORT/RENDER produces) and plays it back in the loop player. It is not saved to disk. All effects run at full fidelity. Use this to validate the visual result before committing.

---

**EXPORT EXCERPT**

Same render as PREVIEW - full quality, the same `[Start → End]` window - but saved **permanently** to a file you choose (a native Save dialog opens; suggested name `excerpt_XXXX.<ext>`). Use it to cut a finished clip out of the middle of a track without rendering the whole thing. The exported clip starts at the excerpt start; subtitle cues keep their absolute source timecodes, so only cues inside the window are burned in.

---

**RENDER FULL VIDEO**

Renders the complete output video for the entire duration of the audio track, ignoring the Excerpt fields. A progress bar and status log show real-time progress.

A native Save dialog opens first; the suggested filename is `disc_XXXX.<ext>` where `XXXX` is a random 4-digit number and `<ext>` matches the codec/container chosen in EXPORT (`.mp4`, `.mkv`, `.mov`, `.webm`). Pick a folder and confirm, and the render starts immediately. The final output path shows up in the status log on completion.

The **STOP** button (right panel) interrupts any active render or preview playback.

---

### 3.14 Mystery Panel

The **[ ? ]** tab holds nine sliders. They are named.

The names are not metaphors.

Each one addresses a quantity that exists in the pipeline - a real parameter, shaping the signal in a real way. But the relationship between the name and what it does isn't described here, because the description would be inaccurate. Not because we're concealing it. Because an accurate description needs a frame of reference this document was never written in.

The sliders aren't independent. What you give to one changes what another is capable of. A position that does nothing alone may do a great deal in the presence of another. The system remembers the other sliders. So do the effects.

**VESSEL** feeds. It is not empty. What you gave it earlier is still present - weighted, layered behind what you're giving it now. At high values, what was begins to outweigh what is. It speaks to DOT.

**ENTROPY\_7** erodes a boundary that was never supposed to be there. The erosion isn't random. It's living. It reads the frame as a condition and continues from it. What VESSEL has accumulated, ENTROPY\_7 grows inside.

**DELTA\_OMEGA** governs the speed of a transformation that happens whether you turn it on or not. You're only adjusting how much of it the rest of the system is allowed to hear.

**STATIC\_MIND** is a gate, but it gates the wrong thing. What passes through at 0 is not what passes through at 1, and the transition between them is not a blend. RESONANCE, if present, does something to the structure STATIC\_MIND was trying to hold in place.

**RESONANCE** does not merely resonate. Rows ring. At sufficient values the image stops being an image and becomes the record of its own frequency. It speaks to COLLAPSE. Together they lower each other's thresholds.

**COLLAPSE** initiates. It works in two directions at once, though the second isn't visible until the first is already underway. ZERO changes what it arrives at.

**ZERO** is not zero. It's a key. What was earlier is still nearby - not behind, not under, simply still - and ZERO chooses where it's allowed to surface. The choosing is patterned, never even, and the pattern is older than the moment it acts on. FLESH\_K teaches the pattern where to attend.

**FLESH\_K** is what it says. It converts. The conversion is not clean. What exits is not in the same space as what entered. At low values nothing appears to happen. The threshold is not fixed.

**DOT** is small. It separates what arrived together. What was one departs in pieces, and the pieces stop agreeing on when. Past a certain point, a second disagreement begins, set against the first. It lengthens when VESSEL is present.

Move them. Render. Watch what changed. Then move them again.

No combination is wrong. Some combinations are irreversible within the session.

Below each slider sits a name. It isn't the same as the slider above. Not a label. A switch.

When a switch is closed - **PERPETUAL** under VESSEL, **UNCHAINED** under ENTROPY\_7, **BREACH//** under DELTA\_OMEGA, **awake.always** under STATIC\_MIND, **\_\_SUSTAIN** under RESONANCE, **INEVITABLE//** under COLLAPSE, **NULL.LOCK** under ZERO, **BLEED** under FLESH\_K, **\[ \* \]** under DOT - the slider above is no longer asked. It's told. The system doesn't pause to read whether the moment is right. It simply applies.

The switches aren't louder versions of the sliders. Not amplifiers. They're decisions about whether the system is allowed to wait. With them closed, it isn't.

A slider at zero, with its switch closed, is still zero. The switch only matters once the slider has something to say.

### 3.15 Multiple Video Sources

The **Load Source Video** button takes multiple files at once. Hold `Ctrl` or `Shift` to select several files in the dialog, or drag-select a range.

When more than one file is loaded, the engine keeps an independent video reader for each source. At the start of every audio segment, a source gets picked at random from the pool, and within that segment, frames read sequentially from the chosen source.

This means:
- Different segments can come from completely different video files with no preparation or manual splicing
- Scene detection (if enabled) runs on all loaded files and collects cut points from each
- The legacy datamosh pre-processing (Optical Flow's Final-mode I-frame strip) uses the first file in the selection as the P-frame source
- Files of different resolutions and frame rates are all valid; each is read at its native rate and scaled to the output resolution

The sidebar label shows the filename when one file is loaded, and the count (`3 videos loaded`) when multiple are selected.

---

### 3.16 Silence Treatment

Controls how the engine processes frames during **SILENCE** segments longer than 1 second.

Located in the **Cut Logic** section, under *Silence Treatment*. Default: **None**.

| Option | Behavior |
|---|---|
| **None** *(default)* | No treatment. Silent segments are rendered identically to active ones. Use when silence is compositionally intentional and should not be visually marked. |
| **Dim** | Multiplies all pixel values by 0.6, reducing brightness. Good for maintaining visual contrast between active and quiet moments. (Hidden when *Hide color-altering effects* is on.) |
| **Blur** | Applies a Gaussian blur (15×15 kernel). The image stays full brightness but loses sharpness, creating a dreamlike soft-focus look during quiet passages. |
| **Both** | A lighter blur (11×11) combined with a 0.7 brightness multiplier. The strongest treatment - defocused and darkened simultaneously. |

---

### 3.17 Passthrough Mode

**Passthrough Mode** is a separate way of running the renderer for cases where you do **not** want any cuts at all. The source video plays from start to end in its original order, and the audio driving the effects is the **video's own soundtrack**, not a separately loaded track.

Use it when you want every effect in the program - warps, glitches, mystery, formula, overlays - to react to a video clip's own audio without re-cutting the footage. Music videos, performance captures, full DJ-set recordings: anything where the picture and sound already belong together.

**Where:** the **Cut Logic** section, top of the EFFECTS tab - checkbox **Passthrough Mode**.

**What it changes when ticked:**

- The video plays sequentially from frame 0 to its last frame at its native frame rate. No random seeks, no scene-detection jumping, no cuts.
- The audio is **extracted from the video** itself - internally via ffmpeg into a temporary WAV - and used both for analysis (segment classification, beat tracking, intensity) and as the muxed output track. **No external audio file is required**, and the **Load Audio** button is disabled while Passthrough is on.
- The output FPS is auto-locked to the source video's native FPS, so the picture and sound stay in sync.
- No effects are hidden in this mode: `Stutter` and `Flash Frame` switch to replace-mode (they overwrite frames in place instead of inserting new ones), and both `Optical Flow` and `True Datamosh` are ordinary one-in-one-out chain effects, so the 1:1 frame mapping - and therefore audio sync - is always preserved.
- Cut-logic widgets that don't apply (`Min Cut Duration`, `Scene Buffer Size`, `Smart Scene Detection`) are also hidden. Snap to beat, manual BPM, chaos and beat threshold all still work - they shape effect intensity, just not cut points.

**What it does *not* change:** every other effect - warps, signal domain, degradation, sharpen, ASCII, formula, mystery, overlays, chroma key, silence treatment - runs exactly as it does in normal mode. The intensity model, segment types, snap-to-beat, and chaos all behave identically.

**Workflow:**

1. Tick **Passthrough Mode**.
2. Load one or more source videos (multi-source still works - the engine concatenates them as a single stream and uses the first one's audio).
3. Use **Match Source FPS** (§3.11) to pick a sane preview/draft FPS (the final render will lock to the source's native FPS regardless).
4. Pick effects, click DRAFT or PREVIEW to dial them in, then RENDER FULL VIDEO.

The output file is a 1:1 re-encode of the source's runtime with effects applied per-frame and the original audio re-muxed.

**Audio coupling - when "the picture breaks, the sound breaks too":**

In Passthrough mode, certain visual effects gain a small `audio: ...` checkbox inside their block, right under the parameters. Tick it, and the program also "breaks" the source audio in a way that pairs with that visual effect - applied to the entire track once before rendering. The checkbox disappears when Passthrough is off.

What each pairing actually does to the audio:

| Visual effect | Audio defect | What you'll hear |
|---|---|---|
| **VHS Tape** | tape wobble + bandlimit | Highs cut at 6 kHz (VHS HiFi bandwidth) + a metallic phase-smear comb resonance + a slow ~0.4 % wow & flutter pitch detune. Sounds like an old tape player. |
| **VSync Roll** | pitch wobble | A slow ~0.4 Hz LFO bends pitch up and down by ~1.2 % - three times deeper than the VHS wow above. Sounds like an unstable motor - pitch never sits still. |
| **P-Frame Lag** | ghost reverb | Three short echoes at 35 / 90 / 170 ms with fading volume (0.40 / 0.25 / 0.15) - a poor man's early-reflection reverb. Audio "lags behind itself" the same way the picture lags behind. |
| **Bit Flip** | bitcrush bursts | Random ~60 ms windows (~4 per second) drop into harsh 4-bit (16-level) quantisation, then snap back to clean. Outside the bursts the sound is untouched - percussive, not a wash. |
| **Wrong Motion Vector** | sample swap | Random ~35 ms windows (~6 per second) are *replaced* with audio copied from a different position in the track. Right kind of audio appears in the wrong place - the audio analogue of wrong macroblocks. |
| **Self Cannibalize** | feedback echo | A 220 ms delay with 0.45 feedback. The audio repeats itself at fading amplitude, and those repeats feed back into themselves - recursive echo that "eats itself" the same way the visual rectangles do. |
| **Cursor Storm** | click crackle | ~12 short bipolar clicks per second sprinkled at random positions and amplitudes. Sounds like contact crackle / pointer-click rain. |
| **BSOD Shred** | static bursts | Random ~90 ms windows (~1.5 per second) are *replaced* with harsh white noise - audio is shredded the same way the bluescreen bands shred the picture. |

You can tick more than one - the defects layer on top of each other (Bit Flip's bitcrush bursts will themselves get echoed if Self Cannibalize's audio link is also on). None of them cost anything at render time: the WAV is mangled once before rendering starts, then ffmpeg muxes the mangled WAV back as the output audio.

Leave every audio link unticked and the source audio plays back unchanged - Passthrough's default behaviour. Audio coupling is opt-in, per effect.

---

## 4. Disc VPC 01 R-T - Real-Time (C++)

This is the live VJ version. Point it at whatever audio is playing - a microphone in front of the speakers, a "what's playing on this PC" loopback, the line-out of a mixer - and it runs video and effects on a screen, in time with the music, as it happens.

**Typical setup:** a laptop, a projector or second monitor, a music source (DJ, band, Spotify, anything). Drop a few video clips on the program, click START, and it does the rest. The "control window" stays on your laptop screen; the "output window" goes fullscreen on the projector.

> **Just want to use it, not understand the internals?** Skip §4.1 and §4.2 and go straight to §4.3 (interface). The build/architecture sections are only for people compiling the program themselves.
>
> If you grabbed a release bundle, double-click `DiscVPC01-RT.exe` and you're up.

### 4.1 Architecture

```
   ┌────────────────────┐         ┌────────────────────┐
   │  Control Window    │         │  Output Window     │   (optional, on
   │  (GUI + thumbnail) │         │  (clean canvas)    │    chosen monitor,
   └──────────┬─────────┘         └──────────┬─────────┘    borderless fullscreen)
              │     shared OpenGL context - zero-copy      │
              └─────────────────────┬───────────────────────┘
                                    ▼
                    ┌──────────────────────────────┐
                    │  Internal canvas FBO         │   1280×720 / 1920×1080
                    │  (effect chain renders here) │   / 1024×768 (chosen
                    └──────────────────────────────┘    in GUI, runtime)
                                    ▲
                       canvas_place.frag (aspect)
                                    │
                    ┌──────────────────────────────┐
                    │  Video pool                  │   N sources, native
                    │  (decode threads, GPU pool)  │   resolution, capped
                    └──────────────────────────────┘    at 1920×1080
```

The control window holds the GUI. The output window opens on demand on a
chosen monitor as borderless fullscreen - it shares the OpenGL context with
the control window, so the canvas FBO texture gets sampled directly from both
sides without any copy.

All effects run in **canvas space** at the chosen canvas resolution, decoupled
from any window's actual size. Dragging or resizing the control window,
as a result, never affects render cost or visual quality.

### 4.2 Build from source

See §2 for the full vcpkg + CMake instructions. The output is a single
`DiscVPC01-RT` executable plus a `presets/` folder.

### 4.3 Interface Layout

**Audio device selector**

The dropdown lists all audio input devices detected by the system. This includes:
- Microphones
- Line inputs
- WASAPI loopback devices (e.g., "Stereo Mix", virtual cables, VoiceMeeter) for capturing system audio

Select the desired device before starting. The **↺** button refreshes the device list.

**Changing the device while running:** Select a new device from the dropdown while the engine is active. The audio stream switches immediately and recalibration begins automatically.

**Video** - load one or more video files to be played and processed. Supported formats: `.mp4`, `.avi`, `.mov`, `.mkv`, `.flv`, `.wmv`, `.mpg`, `.mpeg`. Hold `Ctrl` or `Shift` to select multiple files at once.

When multiple files are loaded, the engine keeps a separate sequential reader for each. Random cuts (triggered by audio events) jump to a random frame from a randomly selected source. Sequential playback stays within the current source until its end, then continues from the next source on the following call. Pre-caching runs on all sources in parallel on startup. The label shows `N videos loaded` when more than one file is active.

**Overlays** - load a folder of overlay images (same formats as §3.9).

---

The control window has a fixed top strip and a four-column control grid below.

```
┌─────────────────┬────────────────────────────────────────────────────┐
│                 │   Transport                                        │
│  Preview        │    [START/STOP]  Freeze  Blackout   Mode   FPS     │
│  thumbnail      │    [TAP]  Metro  BPM   ·   FX bank N/4             │
│  320 × 180      │    Bass / Mid / Treble  ─ live meters              │
│                 │    Segment · Device · Audio cb · Video: #N of M    │
├─────────────────┴────────────────────────────────────────────────────┤
│  [Master]      [Effects]        [Sources / Audio] [Overlays /        │
│   Chaos         FX Region gate   Videos · Images   Scenes / Presets  │
│   Intensity     collapsible      · Cameras        / Output / MIDI]   │
│   Gate Thresh   categories,      [M][X] per row    Chroma · F1-F8    │
│   Cut Interval  per-effect       [*] active mark   Preset combo      │
│   Canvas+Aspect Strength/Mode/   Audio device      Monitor           │
│                 Chance controls  combo + meters    MIDI Learn        │
└──────────────────────────────────────────────────────────────────────┘
```

Most of the window is dedicated to controls. The preview stays a small thumbnail
because the dedicated **Output Window** (§4.7) is the primary surface for
audience-facing video, opened on whichever monitor the projector is on.

Press **Tab** to hide the GUI: the canvas fills the control window, no
chrome left.

---

### 4.4 Loading Sources

The fastest path is **drag-and-drop**: drop video files or whole folders onto
the control window. Folders get scanned recursively; any video files found
become individual sources in the pool. If the folder also holds images,
those get loaded together as the overlay set.

Supported video extensions:
`.mp4 .avi .mov .mkv .mpg .mpeg .wmv .webm .m4v .flv`

Supported overlay image extensions:
`.png .jpg .jpeg .bmp .gif .tga`

On Windows, **Add Videos** in the *Video / Audio* panel opens a native file
dialog. macOS / Linux rely on drag-and-drop only.

**Three kinds of source can share one pool.** Everything downstream - cuts,
clip slots, effects - treats them identically, so you can mix a camera feed
with clips and stills and cut between them on the beat:

- **Add Videos** - clips, as above.
- **Add Images** - stills (`.png .jpg .jpeg .bmp .tga`). A still behaves like a
  one-frame clip: it holds on screen and effects run over it. Useful as a logo
  card or a title slate you can cut to.
- **Add Camera…** - a dropdown of every webcam the system reports. Pick one and
  it joins the pool as a live source. **Scan** re-probes for devices you plugged
  in after launch - the list is cached, so a camera connected mid-set won't
  appear until you press it.

If the camera dropdown is missing entirely, no capture device was found at all.

All paths get handled as UTF-8 end-to-end, so Cyrillic and other non-ASCII names
load and display correctly. The video list highlights the active clip slot
(see §4.9) with a `[*]` marker and shows its slot number, so the keyboard
shortcut is visible at a glance.

---

### 4.5 Audio

This is where you tell the program *what to listen to*. Pick a mic, a line-in, or a "loopback" device that captures whatever your computer is playing, then start. For the first ~1.5 seconds the program quietly listens to the room and decides what counts as silence; after that, every louder sound is a potential trigger.

If meters stay flat after START, see §7 - most of the time it's the device pick.

**Device list**

The dropdown lists detected input devices with their host API in brackets:
`[WASAPI]`, `[ASIO]`, `[CoreAudio]`, `[ALSA]`, `[JACK]`, etc. The list is
deduplicated by name with API priority, so the same physical device doesn't
appear once per host API. WASAPI loopback devices (system-audio capture for VJ
sets driven by a DAW or media player) appear at the bottom.

If no device is selected when **START** is pressed, the engine auto-picks the
platform default input - you can leave the dropdown alone unless you need a
specific device.

**Sample rate & channels**

The engine queries the device's native sample rate (typically 48 kHz on
WASAPI) and uses it directly. Multi-channel inputs are fully downmixed to mono
in the audio callback (no samples dropped). The actual sample rate granted by
the OS is shown in the Transport panel:  `sr=48000 Hz`.

**Frequency analysis & beat detection.** Incoming audio feeds a sliding
analysis window (1024-sample FFT with a Hann window, updated every 256 samples),
decoupled from the driver's buffer size - this gives solid bass resolution and a
steady analysis rate. Beats are detected by **spectral flux** in the low band
(a rise in low-frequency energy above an adaptive threshold), which tracks kicks
reliably even under a sustained bassline. A 16-band, auto-gained spectrum is
also derived from the same window and feeds the visualizer effects.

**Calibration**

For roughly 1.5 seconds after START, the engine measures the ambient noise
floor and sets the segment-classification gate to `4 ×` that value. During
calibration, segments are classified as SILENCE - effects do not fire.

**Live diagnostics**

The Transport panel shows:

- `Audio cb: N` - total audio callbacks received since START. Should grow
  rapidly (≈ sample_rate / buffer_size per second). If it stays at zero, the
  stream is open but the OS isn't delivering samples - typical sign of a
  misconfigured loopback or muted exclusive-mode device.
- Live `Bass / Mid / Treble` bars and `Segment` readout.
- `BEAT` indicator that flashes on detected beats.

**Sensitivity** *(slider, 0.1 - 3.0)* - multiplier applied to the calibrated
gate. Higher = engine demands louder signal before reacting. Lower = engine
reacts to quieter passages.

---

### 4.6 Canvas and Aspect

The engine renders into an internal canvas FBO at one of three resolutions,
selected from the **Master** panel or via preset:

| Preset | Resolution | Aspect |
|---|---|---|
| Default | 1280 × 720 | 16:9 |
| HD | 1920 × 1080 | 16:9 |
| Classic | 1024 × 768 | 4:3 |

Each video is decoded at its **native resolution** (capped at 1920×1080 to
keep memory bounded) and composited onto the canvas with one of four aspect
modes:

| Mode | Behaviour |
|---|---|
| **Contain** *(default)* | Whole video fits inside the canvas; black bars on the short axis. |
| **Cover** | Video fills the canvas; the long axis is cropped. |
| **Stretch** | Video is stretched to fill the canvas, ignoring aspect. |
| **Native 1:1** | Video is drawn at one canvas pixel per video pixel, centered, with black around it. |

All effect passes operate at canvas resolution - picking a smaller canvas
(e.g. 1024×768) gives a noticeable FPS boost on weaker GPUs without affecting
the audio pipeline.

---

### 4.7 Output Window (Second Display)

The control window is for you - buttons, sliders, the small preview thumbnail. The **output window** is what the audience sees: just the picture, fullscreen, no controls, on whatever monitor or projector you point it at.

In the *Overlays / Presets / Output* panel:

1. **Monitor** - drop down listing every connected monitor with its native
   resolution and OS-reported name. Default selection is monitor 0 (primary).
2. **Open Output** - opens a borderless fullscreen window on the chosen
   monitor. The window has no decorations, no title bar, no controls - only
   the canvas, letterboxed to fit the monitor's aspect.
3. **Close Output** - closes it. So does **Esc** while focus is on the output
   window, or **Shift+O** anywhere.

The two windows share the OpenGL context, so the canvas texture renders
into the output window with one shader pass, no CPU read-back, no GPU copy.
Both windows run with vsync enabled.

With only one monitor available, you can still use the output window - open it
on monitor 0 and toggle the control window with **Tab**.

---

### 4.8 Frame-Selection Mode

The **Mode** combo in the Transport panel cycles three frame-picking policies:

**Continuous** - linear playback through whichever video is active (or
round-robin across the pool if no video is focused). Effects still react to
audio. Use for steady visual beds where the audio doesn't have a clear pulse.

**Cut on beat** *(default)* - random frames on hard triggers (`IMPACT`,
`DROP`, or any detected beat) with a 30 ms anti-spam floor; soft triggers
(`BUILD`, sustained beat) gated by the **Cut Interval** slider. Between
triggers, playback continues sequentially from wherever the cut landed.

**Scrub** - the video doesn't cut at all. It *breathes along its own length in
time with the music*, like a hand on a jog wheel. The clip has a **start point**
and stays anchored to it: in silence it winds back and rests at the beginning,
sound pushes it forward, and the quieter the sound gets the further it rewinds.
It never wraps around to the end.

The speed is a continuous function of loudness, not an on/off switch - around
the track's average level it runs at roughly normal speed, peaks throw it
forward several times faster, and dips drag it back. So the picture rocks with
the music instead of being chopped up by it. Good for a single strong clip you
want to feel welded to the track.

Scrub plays the **whole clip**, not a window of it, and it never skips a frame
in either direction - no seeking is involved, so there's no keyframe stutter
even on datamoshed footage with no clean keyframes.

To do that it needs the clip held in memory, which it builds in the background
the first time you switch to Scrub. A **`Scrub buf: N fr`** readout appears next
to the Mode combo showing how many frames are ready. While it fills, scrubbing
already works - just over the portion decoded so far, so the travel gets longer
as the number climbs. Notes worth knowing:

- The cache is built **only on demand**. Loading ten clips costs nothing until
  you actually use Scrub.
- Frames are held compressed, capped at 720p - roughly 120 MB for 30 seconds of
  footage. On a machine with little RAM, prefer short clips here.
- It follows the **focused clip slot** (§4.9). Focus a different clip and Scrub
  switches to that one, building its cache on first use.

Switch modes live with the **M** key (it cycles Continuous → Cut → Scrub).

---

### 4.9 Active Video - Clip Slots

Think of the videos you loaded as numbered cards in your hand. By default the program shuffles through all of them. Lock onto one card, though - say the third one - and every cut pulls from that source until you let go. That's the "clip slot" idea, and it's how most VJs play live: load some footage before the set, then trigger pieces of it with number keys as the music moves.

The video pool can be in one of two focus states:

- **Pool** *(default)* - every video in the list participates: random cuts
  pick from any source, sequential rotates through them.
- **Focused** - exactly one video is on stage. Both cut and continuous modes
  serve all frames from that source.

Focusing a clip slot:

| Method | Action |
|---|---|
| Press `1`-`9` | Focus video at that slot (1 = first loaded, 9 = ninth) |
| Press `0` | Focus the tenth video |
| Press the same number again | Release focus, return to pool |
| Press `` ` `` (grave / backtick) | Release focus explicitly |
| Click a row in the *Video* list | Focus that row |
| Click the row marked `[*]` | Release focus |

The Transport panel shows the current state:
`Video: #3 of 7   3=release` (focused) or `Video: pool (7 files)` (released).

This is the core "clip slot" workflow used by every modern VJ tool: load a
handful of videos before the set, then trigger them on the fly as the music
moves through sections. Combine it with **Cut on beat**, and focusing one clip
gives you classic beat-locked random-seek glitch editing within a single
source.

**Muting and removing sources.** Each row in the *Sources* list carries two
small buttons on its left:

| Button | Action |
|---|---|
| **M** | Mute / unmute this source. Muted rows go grey and are skipped by every cut and by round-robin - the clip stays loaded and instantly available again. |
| **X** | Remove this source from the pool for good. |

Mute is the one you want mid-set. It's the DAW gesture applied to footage: park
half your clips, play the other half, then swap which half is live without
touching the file list. Muting also stops that source decoding, so parking
clips you aren't using buys back CPU.

A focused clip slot overrides mute - if you explicitly focus a muted source, it
plays. Mute governs which clips the *pool* draws from, not what you force on
stage by hand. And if you mute every source, the canvas goes black rather than
falling back to something you silenced.

---

### 4.10 Effects

38 GPU effects, grouped into **collapsible categories** in the *Effects* panel.
Each effect is a checkbox; tick it on and a compact control row appears beneath
it. Each category header shows an `enabled / total` count so you can see what's
active without expanding it.

**Every effect is driven by an audio-reactive envelope.** Instead of blinking
on and off frame-by-frame (the old behaviour, which strobed), an effect now
*attacks* on a musical event and then *decays* smoothly, so it swells and fades
with the track. Three per-effect controls shape this:

- **Strength** *(S, 0-1)* - how strong the effect looks at full envelope.
- **Mode** - how the envelope is driven:
  - **Auto** - attacks on a musical accent (a beat, or a segment change into
    Impact / Drop / Build), then decays. Default for punchy glitches.
  - **Beat** - attacks strictly on detected beats, then decays.
  - **Sustain** - the envelope continuously tracks loudness, no strobe. Default
    for "look" filters (scanlines, VHS, kaleidoscope…) and the datamosh family.
  - **Manual** - always full-on while enabled, ignores audio. Default for the
    visualizers.
- **Chance** *(C, 0-1; Auto/Beat only)* - probability the effect fires on each
  eligible accent/beat. Lower = sparser, more selective hits.

At the top of the **Master** panel, **Chaos** scales how hard triggered effects
hit, and **Intensity** is the global dry/wet blend of the whole processed image
back toward the raw video. Sensible Modes are preset per effect, so most look
right the moment you enable them.

> Fast path: pick a preset, expand a category, click effects on/off live. You
> rarely need to touch Mode/Chance unless you want a specific feel.

**Keyboard banks.** The `Q W E R T Y U I O P` row toggles ten effects at a time.
Because there are more than ten, `\` cycles the *bank* - the ten effects the row
currently controls. The panel highlights the active bank in blue and prints its
range (e.g. `Q-P: #11-20`).

**Categories and full effect list**

The category names match the offline editor's (§3.5 onward), so an effect is
filed under the same heading in both programs. The shared vocabulary: **Fault**
marks sudden-glitch families, **Rot** marks gradual-decay ones.

| Category | Effects |
|---|---|
| **SOURCE FEED** | Flash · Stutter · Ghost Trails |
| **RASTER FAULT** | Pixel Sort · Block Glitch · Bad Signal · Zoom Glitch · Mosaic · Phase Shift · Pixel Drift · FFT Phase Corrupt |
| **GEOMETRY FAULT** | Deriv Warp · Feedback · Vortex · Fractal Noise · Self Displace · Kaleidoscope · Fisheye |
| **CODEC ROT** | P-Frame Lag · MVec Bloom · Self Cannibalize |
| **DSP KERNEL** | Negative · Color Bleed · Temporal RGB · RGB Shift · Echo Compound |
| **TAPE ROT** | Scanlines · Bitcrush · Interlace · Dither · ASCII · VHS Tracking |
| **MALWARE** | Cursor Storm |
| **WINDOWS MEDIA PLAYER** | Plasma · Radial Spectrum · Spectrum Bars · Alchemy |
| **OVERLAYS** | Overlays |

Notable behaviours:

- **Datamosh family** - temporal corruption that *compounds over time*, since
  each effect reads the engine's previous output. **P-Frame Lag** freezes static
  macroblocks so movement smears the background into a stuck mosaic; **MVec
  Bloom** drags blocks along bogus motion vectors into swimming streaks;
  **Self Cannibalize** warps the image by its own content so it flows and eats
  itself. Best left on **Sustain** so the melt has room to build.
- **Visualizers** - draw imagery *from the audio*, over (or instead of) the
  video, and work even with no clip loaded. **Plasma** (liquid colour field),
  **Radial Spectrum** (polar "audio sun"), **Spectrum Bars** (16-band bars with
  reflection), **Alchemy** (kaleidoscopic mandala). Default is **Manual** (stay
  on while enabled).
- **Kaleidoscope, Fisheye, RGB Shift, VHS Tracking, Pixel Drift** - classic
  geometric / channel effects; default **Sustain**.
- **Deriv Warp / Self Displace / Fractal Noise** - datamosh-adjacent warps that
  use frame history.
- **FFT Phase Corrupt** *(RASTER FAULT)* - the holographic break-up ported from the
  offline editor: the picture separates into shifting coloured ghosts at several
  scales at once, from whole regions sliding to fine grain, as though the frame
  were being reassembled from bad frequency data. Reads as a shimmering
  hologram rather than a sharp glitch, so it suits held passages.
- **Echo Compound** *(DSP KERNEL)* - layered temporal echo. Several past frames stack
  onto the present one with their hues rotated, so motion drags a tail of
  coloured ghosts behind it. Sits well on **Sustain**.
- **Cursor Storm** *(MALWARE)* - a swarm of Win98 arrow cursors crawls over the
  picture, each on its own wandering path with a short fading trail. Deliberately
  hard-edged and pixel-crisp - no smoothing - so it reads as a screenshot of an
  infected desktop rather than as an overlay. **Strength** sets how many
  pointers appear (up to 12) and how wildly they move. This is a slow-burn
  dread effect: leave it on **Manual** and let it sit under the picture.

*(Waveshaper from earlier builds was removed; its old preset key is ignored on
load.)*

**Overlays** - load an image folder by dragging it onto the window or via
*Load Folder* in the *Overlays* panel. Three controls shape how they land:

- **OvIntensity** *(0 - 1)* - how often a random overlay image gets composited
  on top of the canvas. A new one is picked on each cut (in Cut mode) or on
  beats (in Continuous and Scrub).
- **OvScale** *(0.1 - 1)* - how big the overlay is relative to the canvas. Each
  appearance still varies a little around this value, so repeated images don't
  look stamped.
- **Position** - `Random` (anywhere in frame), `Random Corner` (snaps to one of
  the four corners), or `Center`. Corners read as deliberate framing; Center is
  for logos and title cards.

**Two independent chroma keys.** This trips people up, so it's worth stating
plainly: there are two separate green-screen settings that do unrelated jobs,
and neither one switches the other on.

| Control | Where | What it does |
|---|---|---|
| **OVERLAY CHROMA KEY** | *Overlays* panel | Keys a colour **out of the overlay image**, so the video shows through those areas. Only affects overlays. |
| **FX Region** | *Effects* panel | Keys a colour **out of the video** to decide *where effects are allowed to render*. Nothing to do with overlays. |

**FX Region** has three settings: `Everywhere` *(default)*, `Foreground only`
(effects hit the subject, the keyed backdrop stays clean), and `Background only`
(the backdrop gets mangled, the subject stays clean). Pick either of the last
two and its own key controls appear beneath - **Gate Key** (`None / Dominant /
Secondary / Manual`), **Tolerance**, **Softness**, and an RGB picker in Manual
mode.

Those settings belong to the gate alone. You can key the effects region on green
while your overlays key on black, or use the FX gate with no overlays loaded at
all. See §3.9 for what the key modes mean.

---

### 4.11 Presets

Presets save the entire `EngineSettings` snapshot - chaos, intensity,
threshold, cut interval, frame-selection mode, canvas aspect mode, both
chroma-key configurations (overlay key and FX-region gate), overlay intensity,
scale and position, and for **every effect** its enable state plus **strength,
mode and chance**. They are JSON files in the `presets/` folder next to the
executable.

Presets do **not** carry your loaded clips, mute states or focused slot - those
live in scenes (§4.12). A preset is a *look*; a scene is a *moment in the set*.

Loading a preset first **resets everything to defaults**, then applies the
file, so a preset never leaves stray effects from a previously-loaded one
enabled. Old presets that stored effects as a plain on/off boolean still load
- strength, mode and chance just fall back to their defaults.

The release bundle ships `presets/rt_blank.json` (loaded automatically at
launch - the neutral starting point with all effects off) along with
several stylistic presets.

In the *Overlays / Presets / Output* panel:

- **Combo box** - lists every `*.json` in `presets/`, selects the active one.
- **Load** - applies the selected preset.
- **Save As…** - prompts for a name, writes `presets/rt_<name>.json`.
- **Refresh** - re-scans the folder (useful if you dropped new presets in).

To load presets via keyboard, hold **Shift** while pressing a number:
`Shift+1` loads the first preset, ..., `Shift+0` loads the tenth.

---

### 4.12 Scenes

Eight slots on the `F1`-`F8` keys, each holding a complete snapshot of how the
program is set up right now. Hit a key and everything jumps at once - no
fade, no loading pause.

A scene stores more than a preset does. Alongside every setting a preset holds,
it also remembers **which sources are muted** and **which clip slot is focused**.
That's the whole point: one key takes you from "camera feed, heavy datamosh,
clips 2 and 4 parked" to "clip 3 alone, clean, scrubbing" in a single press.

| Action | How |
|---|---|
| **Recall** a scene | Press `F1`-`F8`, or click its numbered button in the *Scenes* panel |
| **Store** the current state | `Shift` + `F1`-`F8`, or `Shift` + click the button |

The buttons colour-code themselves so you can read the bank at a glance: blue
for the scene you're currently in, grey-blue for a stored one, dark for empty.

**How to work with them.** Build your looks first - get a state you like, store
it, move on. Eight slots covers a set: an intro, a couple of builds, a drop, a
breakdown, an outro. Then play the set on the function keys and leave the
sliders alone.

Two things worth knowing:

- Scenes live for the session only. They aren't written to disk, so they're gone
  when you close the program. Anything you want to keep between sets belongs in
  a preset.
- If you remove sources after storing a scene, recalling it still works - the
  mute pattern is applied to whatever sources are loaded now, and a focused slot
  that no longer exists simply releases back to the pool.

---

### 4.13 Keyboard Shortcuts

All bindings are global to the control window and are ignored while focus is
inside an ImGui text-input field.

**Transport**

| Key | Action |
|---|---|
| `Space` | Start / Stop audio |
| `B` | Blackout toggle |
| `F` | Freeze toggle (also stops the GPU upload pump - frame stays still) |
| `M` | Cycle frame mode: Continuous → Cut on beat → Scrub |
| `Tab` | Hide / show GUI overlay (canvas fills the control window when hidden) |
| `F11` | Fullscreen the control window |
| `Esc` | Close output window if open, else exit |

**Clips**

| Key | Action |
|---|---|
| `1` - `9` | Focus video slot 1..9 |
| `0` | Focus video slot 10 |
| Same digit again | Release focus to the pool |
| `` ` `` (grave) | Release focus explicitly |

**Effects**

| Key | Action |
|---|---|
| `Q W E R T Y U I O P` | Toggle the ten effects in the current bank |
| `\` | Cycle the effect bank (next ten effects) |

**Parameters**

| Key | Action |
|---|---|
| `[` / `]` | Decrease / increase **Chaos** by 0.02 |
| `,` / `.` | Decrease / increase **Cut Interval** by 0.02 |
| `Enter` | Tap tempo (arms the metronome - see §4.14) |

**Scenes**

| Key | Action |
|---|---|
| `F1` - `F8` | Recall scene 1..8 |
| `Shift + F1`…`Shift + F8` | Store the current state into that scene |

> **macOS note:** the function keys are claimed by the system by default
> (brightness, Mission Control), so `F1`-`F8` may not reach the program. Either
> turn on *"Use F1, F2, etc. keys as standard function keys"* in System
> Settings → Keyboard, or use the buttons in the *Scenes* panel instead.

**Output / Presets**

| Key | Action |
|---|---|
| `Shift + 1`…`Shift + 0` | Load preset 1..10 |
| `Shift + O` | Close output window from anywhere |

---

### 4.14 Tap Tempo & MIDI Control

**Tap Tempo / Metronome.** Tap the **TAP** button (or press `Enter`) a few times
in time with the music. The program measures your tempo, shows the **BPM** in
the Transport strip, and arms a **metronome**: a synthetic beat on the tapped
grid, combined (OR'd) with the audio-detected beat. This keeps cuts and
beat-driven effects locked to tempo even when the track's transient is weak or
ambiguous. Toggle it with the **Metro** checkbox; a `>2 s` gap since your last
tap restarts the count.

**MIDI Control** *(optional).* The **MIDI** panel (in the *Overlays / Presets /
Output* column) maps a hardware controller onto the program. It's entirely
optional - with no MIDI device connected, the panel just shows *(no device)*
and nothing else changes.

- **Port** - pick your controller from the dropdown; **Rescan** re-probes.
- **Learn** - click **Learn** next to a control, then move a knob/fader (for a
  continuous parameter) or hit a pad (for an action). That control is now bound.
  **X** clears a binding.
- Mappable **parameters** (knobs/faders → value): Chaos, Intensity, Cut
  Interval, Overlay, Threshold. Mappable **actions** (pads → trigger):
  Start/Stop, Blackout, Freeze, Next Preset, Tap.
- **Save Map** writes the bindings to `midi.json` next to the executable; they
  reload automatically on the next launch.

CC values map 0-127 → 0-1; Note-On fires an action. Bindings survive a restart,
and the app never blocks or crashes if the device gets unplugged mid-set - it
just drops to a closed state and you can re-pick the port.

---

### 4.15 Diagnostic Log

On every launch the program writes `vpc01rt.log` to its working directory
with unbuffered, line-flushed output. The log captures:

- The full audio device table from PortAudio (host API, channel counts,
  default sample rate per device).
- Every `Pa_OpenStream` attempt with parameters and exact error text on
  failure.
- The actual sample rate / latency granted by the OS for the running stream.
- Video file open events with native resolution and decode resolution after
  the 1920×1080 cap.
- First GPU upload dimensions for every loaded source.
- A Windows SEH crash handler logs the exception code and address before
  the OS terminates the process.

If something doesn't behave as expected, the log file is the first place to
look. It gets overwritten on every launch, so it never grows unbounded.

---

## 5. Segment Types Reference

Both programs use the same segment classifier. Knowing the segment types helps you predict which effects will fire.

| Type | Condition | Typical audio moment |
|---|---|---|
| **IMPACT** | Short duration (< 0.3 s) + loud + sharp attack | Drum hit, snare, sharp transient |
| **BUILD** | Rising RMS trend over recent history | Pre-drop buildup, crescendo |
| **DROP** | Falling RMS after a loud period | Post-peak decay, breakdown |
| **SUSTAIN** | Loud (above threshold), no strong trend | Sustained note, chord, steady beat |
| **NOISE** | High spectral flatness (> 1.5 × mean) | Distortion, white noise, dense texture |
| **SILENCE** | RMS below threshold | Quiet passage, gap between phrases |

Effects declare which segment types they respond to. An effect will not fire on a segment type not in its trigger list, regardless of the chance setting.

---

## 6. Recommended Workflows

### Disc VPC 01 - Iterative editing

1. Load audio and video source files
2. Select a built-in preset matching your intended style
3. Click **DRAFT** to render a quick 5-second 480p preview
4. Review in the preview monitor. Adjust Beat Threshold if cuts feel too frequent or too sparse
5. Toggle specific effects on/off and adjust their chance sliders
6. Click **PREVIEW** to verify at full quality
7. Repeat steps 4-6 until satisfied
8. Click **RENDER FULL VIDEO**

### Disc VPC 01 R-T - Live performance

1. Drag-and-drop a handful of video files (or a folder) onto the control
   window - these become your clip slots
2. Open the **Output** panel (right column), pick the projector / second
   monitor, click **Open Output** for borderless fullscreen
3. Optionally drop an image folder for overlays
4. Pick an audio device or leave the dropdown empty for the platform default
   - WASAPI loopback is the right pick when reacting to a DAW or media
   player
5. Press **Space** (or click START). Calibration runs ~1.5 sec
6. Watch `Audio cb` in the Transport panel: it should grow rapidly. If it
   stays at 0, the device is open but the OS isn't delivering samples - try
   a different host API or check loopback configuration
7. Adjust **Threshold (sensitivity)** if the engine reacts to silence or
   fails to react to audio
8. Pick a starting preset with `Shift+1`…`Shift+0`, then sculpt with
   **Chaos** (`[ ]`), individual effect toggles (`Q`-`P`), and clip slot
   focus (`1`-`9`, `0`)
9. Park the clips you don't want yet with the **M** button on their rows, so
   cuts only draw from the ones you're playing
10. Before the set starts, build a few looks and store them into **scenes**
    with `Shift+F1`…`Shift+F8` - an intro, a build, a drop, a breakdown. Then
    play the set on `F1`-`F8` instead of chasing sliders
11. Press **Tab** to hide the control GUI mid-set if you want the control
    window to mirror the canvas; **M** cycles Continuous / Cut / Scrub on the fly

---

## 7. Troubleshooting

If something isn't working, don't panic. Almost every issue has a one-line cause and a one-line fix, and most of them are listed below.

**Reporting a bug.** Open an issue at
<https://github.com/glasilus/sync-break-ultimate/issues> or message
[@glasilus](https://t.me/glasilus) on Telegram. Please include:

- the version (window title, or the first line of `vpc01rt.log` / `crash.log`);
- for R-T: `vpc01rt.log` from next to the exe;
- for the offline editor: `crash.log` if startup failed, otherwise the
  status log (**Copy** button in the log strip) and the preset you used;
- what you did, what you expected, what happened instead.

**Windows: "Windows protected your PC" (SmartScreen)**

The executables are not code-signed, so SmartScreen warns on first run.
Click **More info → Run anyway**. Some antivirus products flag PyInstaller
bundles as suspicious for the same reason; if yours quarantines
`DiscVPC01.exe`, restore it and add the folder to the exclusions.

**Offline editor: the first launch takes minutes / nothing happens**

`DiscVPC01.exe` is a single-file bundle that unpacks several hundred megabytes of libraries
into a temp folder on every start, and Windows Defender scans every file it
writes. The first launch can take 1-5 minutes behind the splash screen;
subsequent launches are faster. If the splash disappears and no window
follows, look for `crash.log` next to the exe and send it along with the
bug report.

For the live (R-T) program, there's a file called `vpc01rt.log` written next to the program every time you start it. It records what audio devices were seen, what happened when you tried to open one, what happened when a video was loaded, and, if the program crashes, where it crashed. Open that file in any text editor - most issues become obvious within a few lines.

**R-T: audio meters flat - no reaction to sound**

The audio stream may not have opened, or the OS isn't delivering samples.
Open `vpc01rt.log` and look for `[audio]` lines. The Transport panel also
shows `Audio cb: N` - if it stays at 0 after pressing START, samples aren't
arriving. Common causes: a muted exclusive-mode WASAPI device, or picking a
loopback device that isn't enabled in Windows Sound settings. Try a
different device from the dropdown. Pressing START with no device selected
auto-picks the platform default, which makes a good sanity check.

**R-T: video doesn't load**

Open the log and find the `[video]` lines for the file you tried. If it
shows `avformat_open_input failed`, the path or format is the issue. UTF-8
paths with Cyrillic or other non-ASCII characters are supported - drag-and-drop
delivers UTF-8 directly. Verify the file plays in another player.

**R-T: engine reacts to silence**

Increase **Threshold** in the Master panel. The first ~1.5 sec after START
is calibration; if the room is loud during that window, the gate stays low.
Press STOP / START to recalibrate.

**R-T: camera doesn't appear in the list**

The device list is cached at startup, so a camera plugged in later won't show
up until you press **Scan** next to the dropdown. If it still doesn't appear,
another program is probably holding the camera - close it and scan again. On
Windows, check that camera access is permitted in Privacy settings.

**R-T: Scrub only travels a short way through the clip**

The frame cache is still filling. Watch the `Scrub buf: N fr` readout next to
the Mode combo - the travel grows as that number climbs, and stops growing once
the whole clip is cached. Long clips take longer; on a machine with little RAM,
use shorter clips.

**R-T: nothing plays - the canvas is black**

Check whether every source is muted (grey rows with a lit **M** button in the
*Sources* list). With the whole pool muted the canvas is intentionally black
rather than falling back to a clip you silenced. Unmute one, or focus a slot
directly with a number key.

**R-T: green screen isn't doing what I expect**

There are two independent chroma keys and it's easy to set the wrong one.
**OVERLAY CHROMA KEY** (in the *Overlays* panel) only punches a colour out of
overlay images. **FX Region** (in the *Effects* panel) is the one that limits
where effects render, and it has its own key settings underneath it. Setting one
never affects the other - see §4.10.

**R-T: F1-F8 don't recall scenes (macOS)**

macOS claims the function keys for system controls by default. Enable
*"Use F1, F2, etc. keys as standard function keys"* in System Settings →
Keyboard, or click the scene buttons in the *Scenes* panel instead.

**R-T: low FPS**

Drop the canvas resolution to **1024×768** in the Master panel - effect
passes get noticeably cheaper that way. Disable expensive effects: ASCII, Self
Displace, Fractal Noise, and Feedback are the heaviest. Close other
GPU-heavy apps. Check that `Audio cb:` is growing normally, so audio isn't
starving the loop.

**R-T: Cyrillic file names show as garbage**

Fixed in 0.2.0 - make sure you're running the latest build. Both
`OPENFILENAMEW` (Windows native dialog) and GLFW drag-and-drop deliver
UTF-8 paths, and the GUI displays them via `fs::u8path`.

**R-T: freeze doesn't actually freeze the image**

Also fixed in 0.2.0 - the GPU upload pump now skips while freeze is on, so
the texture under `last_frame_tex_` no longer drifts.

**R-T: effects feel weak even with Chaos and Master at max**

The intensity model in 0.2.0 applies a sqrt boost to segment intensity and a
0.25 floor to keep fired effects visible. Update if you're on an older build.
If you're already on 0.2.0+ and it's still subtle, keep in mind some effects
(Ghost, Scanlines, Dither) are intentionally subtle by design - pair them with
a stronger warp (Vortex, Fractal Noise, Self Displace) for a punchier mix.

**Offline editor: engine reacts to silence / fires constantly**

The noise gate hasn't calibrated properly. Click **Recalibrate** and wait
2 seconds. If the problem persists, increase **Beat Threshold** in the Cut
Logic section.

**Offline editor: `Illegal Audio-MPEG-Header` in console**

A benign FFmpeg warning from malformed MP3 headers. The audio still
decodes correctly. Safe to ignore.

**Offline editor: `Invalid NAL unit size`, `partial file`, `moov atom not found` in console**

Expected and harmless when the **Optical Flow** effect (the historical
"Datamosh") is enabled: its legacy Final-mode prebake deliberately produces
a broken H.264 stream with no I-frames - that's the whole point of the
trick - and OpenCV's bundled ffmpeg honestly reports it
as broken when it reads the file. The program suppresses these warnings
internally on launch (`OPENCV_FFMPEG_LOGLEVEL=-8`); if you still see them,
you're on a build older than this fix. Stale `*_dmosh_src.mp4` files left
behind by an aborted render also get cleaned up before each new render, to
prevent that `moov atom` warning specifically.

**Offline editor: video ends before the song does**

Fixed in the latest build. The render now tracks total target frames
explicitly (`round(target_duration × fps)`), pays back any rounding
shortfall by padding the tail with the last produced frame, and drops the
ffmpeg `-shortest` flag, which used to clip the audio under a too-short
video stream. If you still see the issue, you're running an older
checkout - pull and re-run.

**Offline editor: Beat Snap Tolerance slider doesn't move / always reads 0**

Fixed. The slider was being formatted as an integer (rounded `0.05` → `0`),
which made it look stuck. Pull the latest build and the slider now shows
the actual float value.

**Offline editor: ffmpeg crash on render with custom resolution**

`yuv420p` (and ProRes 422) require even width and height. The program now
silently rounds custom dimensions down to the nearest even number, so
`1281 × 721` becomes `1280 × 720` automatically. On an older build where
ffmpeg still crashes immediately, type even values directly instead.

**Offline editor: `madmom` install fails on Python 3.11+**

Use Python 3.10.x exactly. `madmom` requires Cython extensions that don't
build on newer Python versions.

**R-T build: vcpkg can't find `pa_jack.h` on Linux**

The provided `rt_cpp/CMakeLists.txt` adds explicit `jack` and `asound` link
deps, because vcpkg's static portaudio embeds `pa_jack.c` / `pa_alsa.c`
without propagating the transitive link requirements. Make sure `libjack-dev`
and `libasound2-dev` are installed system-wide before configuring.

---

## 8. License

Disc VPC 01 and Disc VPC 01 R-T are free software, distributed under the
**GNU General Public License v3.0 or later** - see `LICENSE`. In practice:

- Use both programs for anything, including paid work: videos, VJ sets,
  streams, commissions. The output is yours; the license places no
  conditions on it. A credit ("made with Disc VPC 01") is appreciated but
  not required.
- Modify and share the code freely, under the same license.
- Software built on this code must be distributed under the GPL as well,
  with source. If you want to build a closed-source or commercial product
  on top of it, that needs a separate license from the author - message
  [@glasilus](https://t.me/glasilus).

Bundled third-party components and their licenses are listed in
`THIRD_PARTY_NOTICES.md`. The realtime binary statically links FFTW, which
is itself GPL.

---

*Disc VPC 01 / Disc VPC 01 R-T*
