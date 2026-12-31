#!/usr/bin/env python3
"""
prep_audio_assets.py - Deterministic ffmpeg Audio Asset Prep & Loudness Gate

Trims leading/trailing silence, normalizes integrated loudness (LUFS / true peak),
applies click-free micro-fades, validates max clip durations against game-code timing,
and batch-exports game-ready .ogg or .wav assets.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


AUDIO_EXTENSIONS = (".wav", ".mp3", ".ogg", ".flac", ".m4a", ".aac", ".opus")


def probe_audio_file(filepath: Path, ffprobe_bin: Optional[str] = None) -> Dict[str, Any]:
    """Read duration, sample rate, channels, and codec via ffprobe."""
    probe = ffprobe_bin or shutil.which("ffprobe")
    size_bytes = filepath.stat().st_size if filepath.exists() else 0
    base: Dict[str, Any] = {
        "file": str(filepath),
        "name": filepath.name,
        "size_bytes": size_bytes,
        "duration_sec": None,
        "sample_rate": None,
        "channels": None,
        "codec": None,
    }
    if not probe or not filepath.exists():
        return base

    cmd = [
        probe,
        "-v", "error",
        "-show_entries", "format=duration:stream=codec_name,sample_rate,channels",
        "-of", "json",
        str(filepath),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return base
    try:
        data = json.loads(proc.stdout)
        fmt = data.get("format", {})
        if fmt.get("duration") is not None:
            base["duration_sec"] = round(float(fmt["duration"]), 4)
        streams = data.get("streams", [])
        if streams:
            s0 = streams[0]
            base["codec"] = s0.get("codec_name")
            base["sample_rate"] = int(s0["sample_rate"]) if s0.get("sample_rate") else None
            base["channels"] = int(s0["channels"]) if s0.get("channels") else None
    except Exception:
        pass
    return base


def build_ffmpeg_filter_chain(
    trim_silence: bool = True,
    silence_threshold_db: float = -45.0,
    target_lufs: float = -24.0,
    true_peak_db: float = -1.0,
    fade_in_sec: float = 0.005,
    fade_out_sec: float = 0.015,
    is_loop: bool = False,
) -> str:
    """Build deterministic ffmpeg audio filtergraph for game SFX/ambience."""
    filters: List[str] = []
    if trim_silence and not is_loop:
        # Strip leading silence AND trailing silence cleanly via reverse-trim-reverse
        thr = f"{silence_threshold_db}dB"
        filters.append(f"silenceremove=start_periods=1:start_threshold={thr}:detection=peak")
        filters.append("areverse")
        filters.append(f"silenceremove=start_periods=1:start_threshold={thr}:detection=peak")
        filters.append("areverse")

    filters.append(f"loudnorm=I={target_lufs}:TP={true_peak_db}:LRA=11")

    if fade_in_sec > 0 and not is_loop:
        filters.append(f"afade=t=in:st=0:d={fade_in_sec:.4f}")
    if fade_out_sec > 0 and not is_loop:
        filters.append("areverse")
        filters.append(f"afade=t=in:st=0:d={fade_out_sec:.4f}")
        filters.append("areverse")

    return ",".join(filters)


def build_ffmpeg_command(
    ffmpeg_bin: str,
    src: Path,
    dst: Path,
    output_format: str = "ogg",
    sample_rate: int = 44100,
    channels: Optional[int] = None,
    trim_silence: bool = True,
    silence_threshold_db: float = -45.0,
    target_lufs: float = -24.0,
    true_peak_db: float = -1.0,
    fade_in_sec: float = 0.005,
    fade_out_sec: float = 0.015,
    is_loop: bool = False,
) -> List[str]:
    """Assemble ffmpeg CLI command for one audio asset."""
    af = build_ffmpeg_filter_chain(
        trim_silence=trim_silence,
        silence_threshold_db=silence_threshold_db,
        target_lufs=target_lufs,
        true_peak_db=true_peak_db,
        fade_in_sec=fade_in_sec,
        fade_out_sec=fade_out_sec,
        is_loop=is_loop,
    )
    cmd = [ffmpeg_bin, "-y", "-v", "error", "-i", str(src), "-af", af, "-ar", str(sample_rate)]
    if channels is not None:
        cmd.extend(["-ac", str(channels)])

    if output_format == "ogg":
        cmd.extend(["-c:a", "libvorbis", "-q:a", "5"])
    elif output_format == "opus":
        cmd.extend(["-c:a", "libopus", "-b:a", "96k"])
    else:
        cmd.extend(["-c:a", "pcm_s16le"])

    cmd.append(str(dst))
    return cmd


def collect_audio_files(target: Path) -> List[Path]:
    if target.is_file():
        return [target] if target.suffix.lower() in AUDIO_EXTENSIONS else []
    if not target.exists():
        return []
    return sorted(
        p for p in target.rglob("*") if p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS
    )


def prep_audio_batch(
    input_path: Path,
    output_dir: Optional[Path] = None,
    output_format: str = "ogg",
    sample_rate: int = 44100,
    mono: bool = False,
    trim_silence: bool = True,
    silence_threshold_db: float = -45.0,
    target_lufs: float = -24.0,
    true_peak_db: float = -1.0,
    fade_in_sec: float = 0.005,
    fade_out_sec: float = 0.015,
    is_loop: bool = False,
    max_duration_sec: Optional[float] = None,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Process a single file or directory of SFX/music clips with ffmpeg."""
    files = collect_audio_files(input_path)
    if not files:
        return {
            "status": "FAIL",
            "passed": False,
            "error": f"No audio files found at {input_path}",
            "files": [],
        }

    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if not dry_run and not ffmpeg_bin:
        return {
            "status": "FAIL",
            "passed": False,
            "error": "ffmpeg not found on PATH. Install ffmpeg or pass --dry-run.",
            "files": [],
        }

    base_root = input_path.parent if input_path.is_file() else input_path
    out_root = output_dir if output_dir else (base_root / "prepped")
    if not dry_run:
        out_root.mkdir(parents=True, exist_ok=True)

    ext = ".opus" if output_format == "opus" else (".wav" if output_format == "wav" else ".ogg")
    results: List[Dict[str, Any]] = []
    failures: List[str] = []

    for src in files:
        before = probe_audio_file(src, ffprobe_bin)
        rel = src.relative_to(base_root)
        dst = (out_root / rel).with_suffix(ext)
        cmd = build_ffmpeg_command(
            ffmpeg_bin=ffmpeg_bin or "ffmpeg",
            src=src,
            dst=dst,
            output_format=output_format,
            sample_rate=sample_rate,
            channels=1 if mono else None,
            trim_silence=trim_silence,
            silence_threshold_db=silence_threshold_db,
            target_lufs=target_lufs,
            true_peak_db=true_peak_db,
            fade_in_sec=fade_in_sec,
            fade_out_sec=fade_out_sec,
            is_loop=is_loop,
        )

        entry: Dict[str, Any] = {
            "source": str(src),
            "output": str(dst),
            "before": before,
            "command": cmd,
            "status": "DRY_RUN" if dry_run else "PENDING",
        }

        if not dry_run:
            dst.parent.mkdir(parents=True, exist_ok=True)
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if proc.returncode != 0 or not dst.exists():
                entry["status"] = "FAIL"
                entry["stderr"] = (proc.stderr or "").strip()[-500:]
                failures.append(f"{src.name}: ffmpeg failed (rc={proc.returncode})")
            else:
                after = probe_audio_file(dst, ffprobe_bin)
                entry["after"] = after
                if (
                    max_duration_sec is not None
                    and after.get("duration_sec") is not None
                    and after["duration_sec"] > max_duration_sec
                ):
                    entry["status"] = "FAIL"
                    failures.append(
                        f"{dst.name}: duration {after['duration_sec']}s exceeds max {max_duration_sec}s"
                    )
                else:
                    entry["status"] = "PASS"

        results.append(entry)

    passed = len(failures) == 0
    return {
        "status": "PASS" if passed else "FAIL",
        "passed": passed,
        "dry_run": dry_run,
        "output_format": output_format,
        "target_lufs": target_lufs,
        "true_peak_db": true_peak_db,
        "mono": mono,
        "trim_silence": trim_silence,
        "file_count": len(results),
        "failures": failures,
        "files": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Trim silence, normalize LUFS, and batch-convert game audio assets with ffmpeg."
    )
    parser.add_argument("input", help="Audio file or directory")
    parser.add_argument("--out", default=None, help="Output directory")
    parser.add_argument(
        "--format",
        choices=["ogg", "wav", "opus"],
        default="ogg",
        help="Target audio format (default: ogg; use wav for zero-decode short SFX)",
    )
    parser.add_argument("--sample-rate", type=int, default=44100, help="Target sample rate (Hz)")
    parser.add_argument(
        "--mono",
        action="store_true",
        help="Downmix to mono (REQUIRED for true 3D positional/spatialized SFX)",
    )
    parser.add_argument(
        "--no-trim",
        action="store_true",
        help="Disable leading/trailing silence trimming",
    )
    parser.add_argument(
        "--silence-db",
        type=float,
        default=-45.0,
        help="Silence detection threshold in dB (default: -45.0)",
    )
    parser.add_argument(
        "--lufs",
        type=float,
        default=-24.0,
        help="Target integrated loudness in LUFS (-24 PC/console, -18 web/mobile)",
    )
    parser.add_argument(
        "--true-peak",
        type=float,
        default=-1.0,
        help="Maximum true peak in dBTP (default: -1.0)",
    )
    parser.add_argument(
        "--loop",
        action="store_true",
        help="Preserve exact loop boundaries (skips edge silence trim and edge fades)",
    )
    parser.add_argument(
        "--max-duration-sec",
        type=float,
        default=None,
        help="Fail if trimmed clip duration still exceeds game-code retrigger window",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print ffmpeg plan without executing")
    args = parser.parse_args()

    report = prep_audio_batch(
        input_path=Path(args.input),
        output_dir=Path(args.out) if args.out else None,
        output_format=args.format,
        sample_rate=args.sample_rate,
        mono=args.mono,
        trim_silence=not args.no_trim,
        silence_threshold_db=args.silence_db,
        target_lufs=args.lufs,
        true_peak_db=args.true_peak,
        is_loop=args.loop,
        max_duration_sec=args.max_duration_sec,
        dry_run=args.dry_run,
    )
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
