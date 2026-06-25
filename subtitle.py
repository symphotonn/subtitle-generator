#!/usr/bin/env python3
"""
Auto-generate subtitles for video files.

Usage:
    python subtitle.py video.mp4
    python subtitle.py video.mp4 --language ja
    python subtitle.py video.mp4 --model large-v3
    python subtitle.py video.mp4 --burn    # burn subs into video
    python subtitle.py *.mp4               # batch process multiple files
"""

import argparse
import sys
import subprocess
from pathlib import Path
from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio


def format_timestamp(seconds: float) -> str:
    """Convert seconds to SRT timestamp format (HH:MM:SS,mmm)."""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds - int(seconds)) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def generate_srt(segments) -> str:
    """Convert Whisper segments to SRT format."""
    lines = []
    for i, seg in enumerate(segments, 1):
        lines.append(str(i))
        lines.append(f"{format_timestamp(seg.start)} --> {format_timestamp(seg.end)}")
        lines.append(seg.text.strip())
        lines.append("")
    return "\n".join(lines)


def get_audio_duration(video_path: str) -> float:
    """Get audio duration in seconds."""
    audio = decode_audio(video_path, sampling_rate=16000)
    return len(audio) / 16000


def transcribe(video_path: str, model_name: str, language: str | None, device: str) -> list:
    """Transcribe a video file and return segments."""
    print(f"Loading model '{model_name}' on {device}...")
    model = WhisperModel(model_name, device=device, compute_type="float16" if device == "cuda" else "int8")

    print(f"Transcribing: {video_path}")
    duration = get_audio_duration(video_path)
    dur_m, dur_s = int(duration // 60), int(duration % 60)
    print(f"Duration: {dur_m}m {dur_s}s")

    segments, info = model.transcribe(
        video_path,
        language=language,
        beam_size=5,
        vad_filter=True,
    )
    print(f"Detected language: {info.language} (probability {info.language_probability:.2f})")

    result = []
    for seg in segments:
        result.append(seg)
        pct = min(100, int(seg.end / duration * 100))
        bar = "█" * (pct // 2) + "░" * (50 - pct // 2)
        print(f"\r  [{bar}] {pct:3d}% ({int(seg.end // 60)}m{int(seg.end % 60)}s / {dur_m}m{dur_s}s)", end="", flush=True)
    print()

    return result


def burn_subtitles(video_path: str, srt_path: str, output_path: str):
    """Burn SRT subtitles into the video using ffmpeg."""
    print(f"Burning subtitles into video -> {output_path}")
    # ffmpeg subtitles filter needs special escaping: \ and : on all platforms, ' on unix
    escaped_srt = srt_path.replace("\\", "/").replace(":", r"\:").replace("'", r"\'")
    cmd = [
        "ffmpeg", "-i", video_path,
        "-vf", f"subtitles='{escaped_srt}'",
        "-c:a", "copy",
        "-y", output_path,
    ]
    subprocess.run(cmd, check=True)
    print(f"Done: {output_path}")


def main():
    parser = argparse.ArgumentParser(description="Auto-generate subtitles for videos")
    parser.add_argument("videos", nargs="+", help="Video file(s) to process")
    parser.add_argument("--model", default="medium", help="Whisper model: tiny, base, small, medium, large-v3 (default: medium)")
    parser.add_argument("--language", default=None, help="Language code (e.g. en, ja, zh). Auto-detected if omitted")
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"], help="Device to use (default: auto)")
    parser.add_argument("--burn", action="store_true", help="Burn subtitles into the video")
    parser.add_argument("--output-dir", default=None, help="Output directory for subtitle files (default: same as video)")
    args = parser.parse_args()

    if args.device == "auto":
        try:
            import torch
            device = "cuda" if torch.cuda.is_available() else "cpu"
        except ImportError:
            device = "cpu"
    else:
        device = args.device

    for video in args.videos:
        video_path = Path(video)
        if not video_path.exists():
            print(f"File not found: {video}", file=sys.stderr)
            continue

        out_dir = Path(args.output_dir) if args.output_dir else video_path.parent
        srt_path = out_dir / f"{video_path.stem}.srt"

        segments = transcribe(str(video_path), args.model, args.language, device)
        srt_content = generate_srt(segments)

        srt_path.write_text(srt_content, encoding="utf-8")
        print(f"Saved: {srt_path}")

        if args.burn:
            output_video = out_dir / f"{video_path.stem}_subtitled{video_path.suffix}"
            burn_subtitles(str(video_path), str(srt_path), str(output_video))

    print("\nAll done!")


if __name__ == "__main__":
    main()
