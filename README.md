# subtitle-generator

Download media from almost any site and generate subtitles/transcripts locally
using [faster-whisper](https://github.com/SYSTRAN/faster-whisper). Includes a CLI,
a desktop GUI, and ready-made launchers for Windows and Linux.

## Features

- **Download** video or audio from any site supported by
  [yt-dlp](https://github.com/yt-dlp/yt-dlp) (YouTube, Vimeo, etc.).
- **Transcribe** local files or whole folders with Whisper (`tiny` → `large-v3`).
- Output as `.srt`, `.txt`, or both — or **burn** subtitles directly into the video.
- Automatic GPU (CUDA) detection with CPU fallback.
- Mix URLs, files, and folders in a single run; the model is loaded once and reused.
- Cross-platform GUI built with customtkinter.

## Requirements

- Python 3.10+
- [ffmpeg](https://ffmpeg.org/) on your `PATH` (required for downloading and burning subtitles)
- A CUDA-capable GPU is optional but greatly speeds up transcription

## Setup

**Linux / macOS**

```bash
./setup.sh
source venv/bin/activate
pip install -r requirements.txt
```

**Windows**

```bat
setup.bat
venv\Scripts\activate
pip install -r requirements.txt
```

> `setup.sh` / `setup.bat` create the virtualenv and install `faster-whisper`.
> Run `pip install -r requirements.txt` to also get `yt-dlp` (downloads) and
> `customtkinter` (GUI).

## Usage

### CLI (`media.py`)

```bash
media <url>                    # download video + transcribe
media <url> --audio-only       # download audio only + transcribe
media <file.mp4>               # transcribe one file
media <folder>                 # transcribe all media in a folder
media <url1> <url2> <file.mp4> # mix and match
```

Common flags:

| Flag | Description |
| --- | --- |
| `--audio-only` | Download audio only (faster, smaller) |
| `--no-transcribe` | Download only, skip transcription |
| `--model NAME` | Whisper model: `tiny`, `base`, `small`, `medium` (default), `large-v3` |
| `--language CODE` | Language code (e.g. `en`, `ja`); auto-detected if omitted |
| `--device DEVICE` | `cuda`, `cpu`, or `auto` (default) |
| `--burn` | Burn subtitles into the video |
| `--format` | `srt` (default), `txt`, or `both` |
| `--output-dir DIR` | Where to save files |
| `--cookies-browser` | Browser to pull cookies from (e.g. `chrome`) for auth-gated sites |
| `--cookies-file` | Path to a `cookies.txt` (Netscape format) |

On Windows you can use the `media.bat` launcher instead of activating the venv.

### GUI (`media_gui.py`)

```bash
python media_gui.py        # or run MediaTranscriber.bat on Windows
```

Add URLs/files/folders to the queue, choose model/language/output settings, and click **Start**.

### Legacy transcribe-only tool (`subtitle.py`)

```bash
python subtitle.py video.mp4 --model large-v3 --burn
```

`subtitle.py` is the original transcribe-only script (no downloading). Prefer `media.py` for new use.

## License

MIT
