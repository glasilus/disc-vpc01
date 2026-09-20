"""Ролик-витрина: один и тот же отрывок через каждый стартовый пресет.

Нужен для страницы на itch.io / трейлера: берёт трек и клипы, рендерит
одинаковое окно (например, 30-42 с) каждым пресетом из presets/starters и,
по желанию, склеивает результат в сетку (все пресеты на одном экране) и в
последовательность с подписями.

Usage (Windows):
    .venv\\Scripts\\python.exe tools\\render_showcase.py ^
        --audio track.wav --video a.mp4 b.mp4 c.mp4 ^
        --start 30 --duration 12 --out showcase ^
        [--presets "Just Cuts" "Rental Tape"] [--seed 1234] ^
        [--grid 3x3] [--sequence] [--no-labels]

Usage (Linux / macOS): то же самое через .venv/bin/python.

Результат: showcase/<preset>.mp4 на каждый пресет, showcase/grid.mp4 при
--grid и showcase/sequence.mp4 при --sequence. Клипы в сетке и
последовательности приводятся к 1280x720 / 24 fps, чтобы ffmpeg мог их
сложить; сами пресеты рендерятся со своими fps и разрешением.

Подписи рисуются фильтром drawtext; если сборка ffmpeg его не поддерживает,
скрипт повторяет склейку без подписей.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vpc.registry import default_cfg  # noqa: E402
from vpc.render import BreakcoreEngine, RENDER_FINAL  # noqa: E402
from vpc.render.sink import ffmpeg_bin  # noqa: E402

STARTERS = ROOT / 'presets' / 'starters'

# ключи вне реестра эффектов, значения как у пресета Empty в GUI
BASE = {
    'chaos_level': 0.6, 'threshold': 1.2, 'transient_thresh': 0.5,
    'min_cut_duration': 0.05, 'scene_buffer_size': 10,
    'arc_enabled': False, 'arc_amount': 0.5, 'arc_shape': 'arch',
    'novelty_enabled': False, 'novelty_amount': 0.5,
    'verb_reverse': 0.0, 'verb_hold': 0.0, 'verb_ramp': 0.0,
    'use_scene_detect': False, 'snap_to_beat': False, 'snap_tolerance': 0.05,
    'use_manual_bpm': False, 'manual_bpm': 120.0, 'passthrough_mode': False,
    'fps': 24, 'crf': 22, 'custom_w': 1280, 'custom_h': 720,
    'resolution': '720p', 'resolution_mode': 'preset',
    'export_preset': 'medium', 'video_codec': 'H.264 (MP4)', 'tune': 'none',
    'quality_preset': 'Custom', 'silence_mode': 'none',
}


def load_starters(names: list[str] | None) -> list[tuple[str, dict]]:
    out = []
    for f in sorted(STARTERS.glob('*.json')):
        d = json.loads(f.read_text(encoding='utf-8'))
        if names and d['name'] not in names:
            continue
        out.append((d['name'], d['config']))
    if names:
        missing = set(names) - {n for n, _ in out}
        if missing:
            sys.exit(f'unknown preset(s): {sorted(missing)}')
    return out


def build_cfg(preset_cfg: dict, *, video, audio, output, start, duration, seed):
    cfg = default_cfg()
    cfg.update(BASE)
    cfg.update(preset_cfg)
    cfg.update({
        'video_paths': [str(v) for v in video],
        'audio_path': str(audio),
        'output_path': str(output),
        'preview_start': float(start),
        'preview_end': float(start) + float(duration),
        'video_codec': 'H.264 (MP4)',
    })
    if seed is not None:
        cfg['render_seed'] = int(seed)
    return cfg


def render_one(name, preset_cfg, args, out_dir: Path) -> Path | None:
    output = out_dir / f'{name}.mp4'
    if output.exists() and not args.force:
        print(f'[skip] {name} - exists')
        return output
    cfg = build_cfg(preset_cfg, video=args.video, audio=args.audio,
                    output=output, start=args.start, duration=args.duration,
                    seed=args.seed)

    def _progress(msg, value=None):
        if value is not None and value % 25 == 0:
            print(f'    [{value:3d}%] {msg}')

    print(f'[render] {name}')
    t0 = time.perf_counter()
    ok = BreakcoreEngine(cfg, progress_callback=_progress).run(
        render_mode=RENDER_FINAL)
    if not ok or not output.exists():
        print(f'[FAIL] {name}')
        return None
    print(f'    done in {time.perf_counter() - t0:.1f}s -> {output.name}')
    return output


def _drawtext(label: str) -> str:
    safe = label.replace('\\', '\\\\').replace(':', '\\:').replace("'", "\\'")
    return (f"drawtext=text='{safe}':x=16:y=h-th-16:fontsize=28:"
            f"fontcolor=white:borderw=2:bordercolor=black")


def _run_ffmpeg(cmd: list[str]) -> bool:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        tail = (r.stderr or '').strip().splitlines()[-3:]
        print('    ffmpeg failed: ' + ' | '.join(tail))
    return r.returncode == 0


def make_grid(clips: list[tuple[str, Path]], cols: int, rows: int,
              out: Path, labels: bool) -> bool:
    """сетка cols x rows; лишние клипы отбрасываются, недостающие ячейки чёрные."""
    n = cols * rows
    clips = clips[:n]
    cw, ch = 1280 // cols, 720 // rows
    inputs, chain, tags = [], [], []
    for i, (name, path) in enumerate(clips):
        inputs += ['-i', str(path)]
        f = (f'[{i}:v]scale={cw}:{ch}:force_original_aspect_ratio=decrease,'
             f'pad={cw}:{ch}:(ow-iw)/2:(oh-ih)/2,fps=24,setsar=1')
        if labels:
            f += ',' + _drawtext(name)
        chain.append(f + f'[v{i}]')
        tags.append(f'[v{i}]')
    for i in range(len(clips), n):
        chain.append(f'color=black:s={cw}x{ch}:r=24:d=1[v{i}]')
        tags.append(f'[v{i}]')
    layout = '|'.join(f'{(i % cols) * cw}_{(i // cols) * ch}' for i in range(n))
    chain.append(''.join(tags) + f'xstack=inputs={n}:layout={layout}[out]')
    cmd = [ffmpeg_bin(), '-y', '-hide_banner', '-loglevel', 'error', *inputs,
           '-filter_complex', ';'.join(chain), '-map', '[out]',
           '-map', '0:a?', '-shortest',
           '-c:v', 'libx264', '-preset', 'medium', '-crf', '20',
           '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', str(out)]
    return _run_ffmpeg(cmd)


def make_sequence(clips: list[tuple[str, Path]], out: Path, labels: bool) -> bool:
    inputs, chain, tags = [], [], []
    for i, (name, path) in enumerate(clips):
        inputs += ['-i', str(path)]
        f = (f'[{i}:v]scale=1280:720:force_original_aspect_ratio=decrease,'
             f'pad=1280:720:(ow-iw)/2:(oh-ih)/2,fps=24,setsar=1')
        if labels:
            f += ',' + _drawtext(name)
        chain.append(f + f'[v{i}]')
        chain.append(f'[{i}:a]aformat=sample_rates=48000:channel_layouts=stereo[a{i}]')
        tags.append(f'[v{i}][a{i}]')
    chain.append(''.join(tags) + f'concat=n={len(clips)}:v=1:a=1[v][a]')
    cmd = [ffmpeg_bin(), '-y', '-hide_banner', '-loglevel', 'error', *inputs,
           '-filter_complex', ';'.join(chain), '-map', '[v]', '-map', '[a]',
           '-c:v', 'libx264', '-preset', 'medium', '-crf', '20',
           '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', str(out)]
    return _run_ffmpeg(cmd)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--audio', required=True)
    ap.add_argument('--video', nargs='+', required=True)
    ap.add_argument('--start', type=float, default=0.0,
                    help='Excerpt start in the track, seconds.')
    ap.add_argument('--duration', type=float, default=12.0)
    ap.add_argument('--out', default='showcase')
    ap.add_argument('--presets', nargs='*', default=None,
                    help='Starter preset names; default = all of them.')
    ap.add_argument('--seed', type=int, default=None,
                    help='Master seed so every preset cuts the same way.')
    ap.add_argument('--grid', default=None, help='e.g. 3x3, 2x2, 4x3')
    ap.add_argument('--sequence', action='store_true')
    ap.add_argument('--no-labels', action='store_true')
    ap.add_argument('--force', action='store_true',
                    help='Re-render clips that already exist.')
    args = ap.parse_args()

    for p in [args.audio, *args.video]:
        if not os.path.exists(p):
            sys.exit(f'not found: {p}')
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    presets = load_starters(args.presets)
    clips = []
    for name, cfg in presets:
        r = render_one(name, cfg, args, out_dir)
        if r is not None:
            clips.append((name, r))
    if not clips:
        return 1

    labels = not args.no_labels
    if args.grid:
        cols, rows = (int(x) for x in args.grid.lower().split('x'))
        target = out_dir / 'grid.mp4'
        print(f'[grid] {cols}x{rows} -> {target.name}')
        if not make_grid(clips, cols, rows, target, labels) and labels:
            print('    retrying without labels')
            make_grid(clips, cols, rows, target, False)
    if args.sequence:
        target = out_dir / 'sequence.mp4'
        print(f'[sequence] {len(clips)} clips -> {target.name}')
        if not make_sequence(clips, target, labels) and labels:
            print('    retrying without labels')
            make_sequence(clips, target, False)
    return 0


if __name__ == '__main__':
    sys.exit(main())
