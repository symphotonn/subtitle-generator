#!/usr/bin/env python3
"""
Media tool: download videos from any site and/or generate transcripts.

Usage:
    media <url>                       # download video + transcribe
    media <url> --audio-only          # download audio only + transcribe
    media <file.mp4>                  # transcribe one file
    media <folder>                    # transcribe all videos/audio in folder
    media <url1> <url2> <file.mp4>    # mix and match

Flags:
    --audio-only       Download audio only (faster, smaller)
    --no-download      Only transcribe (for URLs, skip download - doesn't make sense alone)
    --no-transcribe    Only download, skip transcription
    --model NAME       Whisper model: tiny, base, small, medium, large-v3 (default: medium)
    --language CODE    Language code (e.g. en, ja). Auto-detected if omitted
    --device DEVICE    cuda | cpu | auto (default: auto)
    --burn             Burn subtitles into the video (video files only)
    --output-dir DIR   Where to save files (default: ./downloads for URLs, same folder for local files)
    --cookies-browser  Browser name for YouTube auth (chrome, edge, firefox)
"""

import argparse
import os
import sys
import subprocess
from pathlib import Path
from urllib.parse import urlparse

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio
import yt_dlp


VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".flv", ".wmv", ".m4v"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".opus", ".aac"}
MEDIA_EXTS = VIDEO_EXTS | AUDIO_EXTS


class CancelledError(Exception):
    """Raised through a control callback to abort an in-progress job."""


def _run_control(control):
    """Invoke a control callback if provided. It may block (to pause) or raise
    CancelledError (to abort)."""
    if control is not None:
        control()


def is_url(s: str) -> bool:
    try:
        p = urlparse(s)
        return p.scheme in ("http", "https") and bool(p.netloc)
    except Exception:
        return False


def format_timestamp(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds - int(seconds)) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def generate_srt(segments) -> str:
    lines = []
    for i, seg in enumerate(segments, 1):
        lines.append(str(i))
        lines.append(f"{format_timestamp(seg.start)} --> {format_timestamp(seg.end)}")
        lines.append(seg.text.strip())
        lines.append("")
    return "\n".join(lines)


def generate_txt(segments) -> str:
    return "\n".join(seg.text.strip() for seg in segments)


def download(url: str, output_dir: Path, audio_only: bool, cookies_browser: str | None, cookies_file: str | None = None, control=None) -> Path:
    """Download a video/audio from a URL. Returns the downloaded file path.

    `control`, if given, is a no-arg callable checked during download; it may
    block (to pause) or raise CancelledError (to abort the download)."""
    output_dir.mkdir(parents=True, exist_ok=True)

    outtmpl = str(output_dir / "%(title)s.%(ext)s")
    ydl_opts = {
        "outtmpl": outtmpl,
        "noplaylist": True,
        "quiet": False,
        "no_warnings": False,
    }
    if control is not None:
        ydl_opts["progress_hooks"] = [lambda d: _run_control(control)]
    if audio_only:
        ydl_opts.update({
            "format": "bestaudio/best",
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }],
        })
    else:
        ydl_opts["format"] = "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best"
        ydl_opts["merge_output_format"] = "mp4"

    if cookies_file:
        ydl_opts["cookiefile"] = cookies_file
    elif cookies_browser:
        ydl_opts["cookiesfrombrowser"] = (cookies_browser,)

    print(f"Downloading: {url}")
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        filepath = ydl.prepare_filename(info)
        if audio_only:
            filepath = str(Path(filepath).with_suffix(".mp3"))
        else:
            p = Path(filepath)
            if not p.exists():
                filepath = str(p.with_suffix(".mp4"))
        result = Path(filepath)
        print(f"Downloaded: {result}")
        return result


def transcribe(media_path: Path, model: WhisperModel, language: str | None, control=None) -> list:
    """Transcribe a media file, showing a progress bar.

    `control`, if given, is a no-arg callable checked before each segment; it
    may block (to pause) or raise CancelledError (to abort transcription)."""
    print(f"Transcribing: {media_path}")
    try:
        audio = decode_audio(str(media_path), sampling_rate=16000)
        duration = len(audio) / 16000
    except Exception:
        duration = 0

    dur_m, dur_s = int(duration // 60), int(duration % 60)
    if duration:
        print(f"Duration: {dur_m}m {dur_s}s")

    segments_gen, info = model.transcribe(
        str(media_path),
        language=language,
        beam_size=5,
        vad_filter=True,
    )
    print(f"Detected language: {info.language} (probability {info.language_probability:.2f})")

    result = []
    for seg in segments_gen:
        _run_control(control)
        result.append(seg)
        if duration:
            pct = min(100, int(seg.end / duration * 100))
            bar = "█" * (pct // 2) + "░" * (50 - pct // 2)
            print(f"\r  [{bar}] {pct:3d}% ({int(seg.end // 60)}m{int(seg.end % 60)}s / {dur_m}m{dur_s}s)", end="", flush=True)
    print()
    return result


def burn_subtitles(video_path: Path, srt_path: Path, output_path: Path):
    print(f"Burning subtitles -> {output_path}")
    escaped_srt = str(srt_path).replace("\\", "/").replace(":", r"\:").replace("'", r"\'")
    cmd = ["ffmpeg", "-i", str(video_path), "-vf", f"subtitles='{escaped_srt}'", "-c:a", "copy", "-y", str(output_path)]
    subprocess.run(cmd, check=True)
    print(f"Done: {output_path}")


def resolve_device(choice: str) -> str:
    if choice != "auto":
        return choice
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    except ImportError:
        return "cpu"


def collect_media_files(folder: Path) -> list[Path]:
    return sorted(f for f in folder.rglob("*") if f.is_file() and f.suffix.lower() in MEDIA_EXTS)


def main():
    parser = argparse.ArgumentParser(description="Download and/or transcribe media files", formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    parser.add_argument("inputs", nargs="+", help="URLs, files, or folders")
    parser.add_argument("--audio-only", action="store_true", help="Download audio only")
    parser.add_argument("--no-transcribe", action="store_true", help="Skip transcription")
    parser.add_argument("--model", default="medium", help="Whisper model (default: medium)")
    parser.add_argument("--language", default=None, help="Language code (auto-detect if omitted)")
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    parser.add_argument("--burn", action="store_true", help="Burn subtitles into video")
    parser.add_argument("--output-dir", default=None, help="Output directory")
    parser.add_argument("--cookies-browser", default=None, help="Browser for cookies (chrome, edge, firefox)")
    parser.add_argument("--cookies-file", default=None, help="Path to a cookies.txt file (Netscape format)")
    parser.add_argument("--format", choices=["srt", "txt", "both"], default="srt", help="Transcript format")
    args = parser.parse_args()

    # Collect all media files to process
    files_to_transcribe: list[Path] = []

    for item in args.inputs:
        if is_url(item):
            out_dir = Path(args.output_dir) if args.output_dir else Path.cwd() / "downloads"
            try:
                downloaded = download(item, out_dir, args.audio_only, args.cookies_browser, args.cookies_file)
                if not args.no_transcribe:
                    files_to_transcribe.append(downloaded)
            except Exception as e:
                print(f"Download failed for {item}: {e}", file=sys.stderr)
        else:
            path = Path(item)
            if not path.exists():
                print(f"Not found: {item}", file=sys.stderr)
                continue
            if path.is_dir():
                found = collect_media_files(path)
                print(f"Found {len(found)} media files in {path}")
                files_to_transcribe.extend(found)
            else:
                files_to_transcribe.append(path)

    if args.no_transcribe or not files_to_transcribe:
        print("\nDone.")
        return

    # Load model once, reuse across all files
    device = resolve_device(args.device)
    compute_type = "float16" if device == "cuda" else "int8"
    print(f"\nLoading model '{args.model}' on {device}...")
    model = WhisperModel(args.model, device=device, compute_type=compute_type)

    for media_path in files_to_transcribe:
        out_dir = Path(args.output_dir) if args.output_dir else media_path.parent
        try:
            segments = transcribe(media_path, model, args.language)
        except Exception as e:
            print(f"Transcription failed for {media_path}: {e}", file=sys.stderr)
            continue

        if args.format in ("srt", "both"):
            srt_path = out_dir / f"{media_path.stem}.srt"
            srt_path.write_text(generate_srt(segments), encoding="utf-8")
            print(f"Saved: {srt_path}")
        if args.format in ("txt", "both"):
            txt_path = out_dir / f"{media_path.stem}.txt"
            txt_path.write_text(generate_txt(segments), encoding="utf-8")
            print(f"Saved: {txt_path}")

        if args.burn and media_path.suffix.lower() in VIDEO_EXTS:
            srt_path = out_dir / f"{media_path.stem}.srt"
            if not srt_path.exists():
                srt_path.write_text(generate_srt(segments), encoding="utf-8")
            output_video = out_dir / f"{media_path.stem}_subtitled{media_path.suffix}"
            burn_subtitles(media_path, srt_path, output_video)

    print("\nAll done!")


if __name__ == "__main__":
    main()
