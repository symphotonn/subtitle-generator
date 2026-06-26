#!/usr/bin/env python3
"""
GUI for media downloader + transcriber.
"""

import os
import sys
import subprocess
import threading
import time
import queue
from pathlib import Path
from tkinter import filedialog, messagebox

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

import customtkinter as ctk

import media as core


APP_TITLE = "Media Transcriber"
DEFAULT_OUTPUT = str(Path.home() / "Videos" / "MediaTranscriber")


class StdoutRedirector:
    """Redirect stdout/stderr to a queue for GUI display."""
    def __init__(self, q):
        self.q = q

    def write(self, text):
        if text:
            self.q.put(text)

    def flush(self):
        pass


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("system")
        ctk.set_default_color_theme("blue")

        self.title(APP_TITLE)
        self.geometry("900x720")
        self.minsize(700, 600)

        self.log_queue = queue.Queue()
        self.worker_thread = None
        self.items = []

        # Process control: pause_event set => paused; cancel_event set => abort.
        self.pause_event = threading.Event()
        self.cancel_event = threading.Event()

        self._build_ui()
        self._poll_log()

    # --- UI construction ---
    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # Header
        header = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 10))
        ctk.CTkLabel(header, text=APP_TITLE, font=ctk.CTkFont(size=22, weight="bold")).pack(side="left")

        # Input section
        input_frame = ctk.CTkFrame(self)
        input_frame.grid(row=1, column=0, sticky="ew", padx=20, pady=10)
        input_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(input_frame, text="Add sources (URLs, files, or folders):",
                     font=ctk.CTkFont(size=13, weight="bold")).grid(row=0, column=0, columnspan=4, sticky="w", padx=12, pady=(10, 6))

        self.url_entry = ctk.CTkEntry(input_frame, placeholder_text="Paste URL here (YouTube, Vimeo, etc.) and press Enter or click Add URL")
        self.url_entry.grid(row=1, column=0, sticky="ew", padx=(12, 6), pady=6)
        self.url_entry.bind("<Return>", lambda e: self._add_url())

        ctk.CTkButton(input_frame, text="Add URL", width=90, command=self._add_url).grid(row=1, column=1, padx=3, pady=6)
        ctk.CTkButton(input_frame, text="Add File", width=90, command=self._add_file).grid(row=1, column=2, padx=3, pady=6)
        ctk.CTkButton(input_frame, text="Add Folder", width=90, command=self._add_folder).grid(row=1, column=3, padx=(3, 12), pady=6)

        # Queue list
        queue_frame = ctk.CTkFrame(self)
        queue_frame.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 10))
        queue_frame.grid_columnconfigure(0, weight=1)
        queue_frame.grid_rowconfigure(1, weight=1)

        queue_header = ctk.CTkFrame(queue_frame, fg_color="transparent")
        queue_header.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 0))
        queue_header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(queue_header, text="Queue:", font=ctk.CTkFont(size=13, weight="bold")).grid(row=0, column=0, sticky="w")
        ctk.CTkButton(queue_header, text="Clear", width=80, fg_color="#8a2a2a", hover_color="#6a1a1a", command=self._clear_items).grid(row=0, column=1, sticky="e")

        self.items_box = ctk.CTkTextbox(queue_frame, height=100)
        self.items_box.grid(row=1, column=0, sticky="nsew", padx=12, pady=10)
        self.items_box.configure(state="disabled")

        # Settings section (two columns)
        settings = ctk.CTkFrame(self)
        settings.grid(row=3, column=0, sticky="ew", padx=20, pady=10)
        for c in range(4):
            settings.grid_columnconfigure(c, weight=1)

        ctk.CTkLabel(settings, text="Settings", font=ctk.CTkFont(size=13, weight="bold")).grid(row=0, column=0, columnspan=4, sticky="w", padx=12, pady=(10, 6))

        # Row 1
        ctk.CTkLabel(settings, text="Model:").grid(row=1, column=0, sticky="e", padx=(12, 6), pady=4)
        self.model_var = ctk.StringVar(value="medium")
        ctk.CTkOptionMenu(settings, variable=self.model_var,
                          values=["tiny", "base", "small", "medium", "large-v3"]).grid(row=1, column=1, sticky="ew", padx=6, pady=4)

        ctk.CTkLabel(settings, text="Language:").grid(row=1, column=2, sticky="e", padx=6, pady=4)
        self.lang_var = ctk.StringVar(value="auto")
        ctk.CTkOptionMenu(settings, variable=self.lang_var,
                          values=["auto", "en", "zh", "ja", "ko", "es", "fr", "de", "ru", "pt", "it", "ar", "hi"]).grid(row=1, column=3, sticky="ew", padx=(6, 12), pady=4)

        # Row 2
        ctk.CTkLabel(settings, text="Device:").grid(row=2, column=0, sticky="e", padx=(12, 6), pady=4)
        self.device_var = ctk.StringVar(value="auto")
        ctk.CTkOptionMenu(settings, variable=self.device_var, values=["auto", "cuda", "cpu"]).grid(row=2, column=1, sticky="ew", padx=6, pady=4)

        ctk.CTkLabel(settings, text="Output:").grid(row=2, column=2, sticky="e", padx=6, pady=4)
        self.format_var = ctk.StringVar(value="srt")
        ctk.CTkOptionMenu(settings, variable=self.format_var, values=["srt", "txt", "both"]).grid(row=2, column=3, sticky="ew", padx=(6, 12), pady=4)

        # Row 3
        ctk.CTkLabel(settings, text="Browser cookies:").grid(row=3, column=0, sticky="e", padx=(12, 6), pady=4)
        self.cookies_var = ctk.StringVar(value="none")
        ctk.CTkOptionMenu(settings, variable=self.cookies_var, values=["none", "chrome", "edge", "firefox", "brave"]).grid(row=3, column=1, sticky="ew", padx=6, pady=4)

        ctk.CTkLabel(settings, text="Cookies file:").grid(row=5, column=0, sticky="e", padx=(12, 6), pady=4)
        cookie_frame = ctk.CTkFrame(settings, fg_color="transparent")
        cookie_frame.grid(row=5, column=1, columnspan=3, sticky="ew", padx=(6, 12), pady=4)
        cookie_frame.grid_columnconfigure(0, weight=1)
        self.cookies_file_var = ctk.StringVar(value="")
        ctk.CTkEntry(cookie_frame, textvariable=self.cookies_file_var, placeholder_text="(optional) path to cookies.txt").grid(row=0, column=0, sticky="ew")
        ctk.CTkButton(cookie_frame, text="...", width=30, command=self._pick_cookies_file).grid(row=0, column=1, padx=(4, 0))

        ctk.CTkLabel(settings, text="Output folder:").grid(row=3, column=2, sticky="e", padx=6, pady=4)
        out_frame = ctk.CTkFrame(settings, fg_color="transparent")
        out_frame.grid(row=3, column=3, sticky="ew", padx=(6, 12), pady=4)
        out_frame.grid_columnconfigure(0, weight=1)
        self.output_var = ctk.StringVar(value=DEFAULT_OUTPUT)
        ctk.CTkEntry(out_frame, textvariable=self.output_var).grid(row=0, column=0, sticky="ew")
        ctk.CTkButton(out_frame, text="...", width=30, command=self._pick_output_dir).grid(row=0, column=1, padx=(4, 0))

        # Row 4 - checkboxes
        checks = ctk.CTkFrame(settings, fg_color="transparent")
        checks.grid(row=4, column=0, columnspan=4, sticky="ew", padx=12, pady=(4, 10))
        self.audio_only_var = ctk.BooleanVar(value=False)
        self.no_transcribe_var = ctk.BooleanVar(value=False)
        self.burn_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(checks, text="Audio only (download)", variable=self.audio_only_var).pack(side="left", padx=6)
        ctk.CTkCheckBox(checks, text="Don't transcribe (download only)", variable=self.no_transcribe_var).pack(side="left", padx=6)
        ctk.CTkCheckBox(checks, text="Burn subtitles into video", variable=self.burn_var).pack(side="left", padx=6)

        # Progress + log
        log_frame = ctk.CTkFrame(self)
        log_frame.grid(row=4, column=0, sticky="nsew", padx=20, pady=(0, 10))
        log_frame.grid_columnconfigure(0, weight=1)
        log_frame.grid_rowconfigure(2, weight=1)
        self.grid_rowconfigure(4, weight=2)

        ctk.CTkLabel(log_frame, text="Log:", font=ctk.CTkFont(size=13, weight="bold")).grid(row=0, column=0, sticky="w", padx=12, pady=(10, 4))
        self.progress = ctk.CTkProgressBar(log_frame, mode="determinate")
        self.progress.set(0)
        self.progress.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 6))
        self.log_box = ctk.CTkTextbox(log_frame, font=ctk.CTkFont(family="Consolas", size=11))
        self.log_box.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 10))
        self.log_box.configure(state="disabled")

        # Action buttons
        action = ctk.CTkFrame(self, fg_color="transparent")
        action.grid(row=5, column=0, sticky="ew", padx=20, pady=(0, 16))
        action.grid_columnconfigure(0, weight=1)
        self.status_label = ctk.CTkLabel(action, text="Ready.", text_color="gray")
        self.status_label.grid(row=0, column=0, sticky="w")

        self.open_folder_btn = ctk.CTkButton(action, text="Open Output Folder", width=150, height=36,
                                             fg_color="#3a3a3a", hover_color="#2a2a2a", command=self._open_output)
        self.open_folder_btn.grid(row=0, column=1, sticky="e", padx=(0, 8))

        self.pause_btn = ctk.CTkButton(action, text="Pause", width=100, height=36,
                                       fg_color="#8a6a2a", hover_color="#6a4a1a",
                                       state="disabled", command=self._toggle_pause)
        self.pause_btn.grid(row=0, column=2, sticky="e", padx=(0, 8))

        self.cancel_btn = ctk.CTkButton(action, text="Cancel", width=100, height=36,
                                        fg_color="#8a2a2a", hover_color="#6a1a1a",
                                        state="disabled", command=self._cancel)
        self.cancel_btn.grid(row=0, column=3, sticky="e", padx=(0, 8))

        self.start_btn = ctk.CTkButton(action, text="Start", width=140, height=36,
                                        font=ctk.CTkFont(size=14, weight="bold"), command=self._start)
        self.start_btn.grid(row=0, column=4, sticky="e")

    # --- Actions ---
    def _add_url(self):
        url = self.url_entry.get().strip()
        if not url:
            return
        if not core.is_url(url):
            messagebox.showwarning("Not a URL", f"Doesn't look like a URL: {url}")
            return
        self.items.append(url)
        self.url_entry.delete(0, "end")
        self._refresh_items()

    def _add_file(self):
        paths = filedialog.askopenfilenames(title="Select media file(s)",
                                            filetypes=[("Media files", "*.mp4 *.mkv *.webm *.mov *.avi *.mp3 *.wav *.m4a *.flac"), ("All files", "*.*")])
        for p in paths:
            self.items.append(p)
        self._refresh_items()

    def _add_folder(self):
        folder = filedialog.askdirectory(title="Select folder with media files")
        if folder:
            self.items.append(folder)
            self._refresh_items()

    def _clear_items(self):
        self.items.clear()
        self._refresh_items()

    def _open_output(self):
        out_dir = self.output_var.get().strip() or DEFAULT_OUTPUT
        path = Path(out_dir)
        try:
            path.mkdir(parents=True, exist_ok=True)
            if sys.platform.startswith("win"):
                os.startfile(str(path))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception as e:
            messagebox.showerror("Couldn't open folder", f"{path}\n\n{e}")

    def _toggle_pause(self):
        if not (self.worker_thread and self.worker_thread.is_alive()):
            return
        if self.pause_event.is_set():
            self.pause_event.clear()
            self.pause_btn.configure(text="Pause")
            self.status_label.configure(text="Running...", text_color="orange")
            self.progress.start()
        else:
            self.pause_event.set()
            self.pause_btn.configure(text="Resume")
            self.status_label.configure(text="Paused.", text_color="gray")
            self.progress.stop()

    def _cancel(self):
        if not (self.worker_thread and self.worker_thread.is_alive()):
            return
        self.cancel_event.set()
        self.pause_event.clear()  # unblock a paused worker so it can see the cancel
        self.cancel_btn.configure(state="disabled")
        self.pause_btn.configure(state="disabled")
        self.status_label.configure(text="Cancelling...", text_color="red")

    def _control_check(self):
        """Called from the worker thread between steps: blocks while paused and
        raises CancelledError when cancellation is requested."""
        if self.cancel_event.is_set():
            raise core.CancelledError()
        while self.pause_event.is_set():
            if self.cancel_event.is_set():
                raise core.CancelledError()
            time.sleep(0.1)

    def _pick_output_dir(self):
        folder = filedialog.askdirectory(title="Select output folder", initialdir=self.output_var.get())
        if folder:
            self.output_var.set(folder)

    def _pick_cookies_file(self):
        path = filedialog.askopenfilename(title="Select cookies.txt file",
                                           filetypes=[("Cookie files", "*.txt"), ("All files", "*.*")])
        if path:
            self.cookies_file_var.set(path)

    def _refresh_items(self):
        self.items_box.configure(state="normal")
        self.items_box.delete("1.0", "end")
        for i, item in enumerate(self.items, 1):
            self.items_box.insert("end", f"{i}. {item}\n")
        self.items_box.configure(state="disabled")

    def _append_log(self, text):
        self.log_box.configure(state="normal")
        # Handle \r for progress bars
        if "\r" in text:
            # Delete last line and rewrite
            parts = text.split("\r")
            for part in parts[:-1]:
                self.log_box.insert("end", part)
            # Replace last line
            last_line_start = self.log_box.index("end-1c linestart")
            self.log_box.delete(last_line_start, "end-1c")
            self.log_box.insert("end", parts[-1])
        else:
            self.log_box.insert("end", text)
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _poll_log(self):
        try:
            while True:
                text = self.log_queue.get_nowait()
                self._append_log(text)
        except queue.Empty:
            pass
        self.after(80, self._poll_log)

    def _start(self):
        if self.worker_thread and self.worker_thread.is_alive():
            return
        if not self.items:
            messagebox.showwarning("Nothing to do", "Add at least one URL, file, or folder.")
            return

        self.pause_event.clear()
        self.cancel_event.clear()

        self.start_btn.configure(state="disabled", text="Running...")
        self.pause_btn.configure(state="normal", text="Pause")
        self.cancel_btn.configure(state="normal")
        self.status_label.configure(text="Running...", text_color="orange")
        self.progress.configure(mode="indeterminate")
        self.progress.start()

        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

        self.worker_thread = threading.Thread(target=self._run_job, daemon=True)
        self.worker_thread.start()

    def _run_job(self):
        old_stdout, old_stderr = sys.stdout, sys.stderr
        sys.stdout = sys.stderr = StdoutRedirector(self.log_queue)
        try:
            self._do_work()
            self.log_queue.put("\n\n=== All done! ===\n")
            self.after(0, lambda: self.status_label.configure(text="Done.", text_color="green"))
        except core.CancelledError:
            self.log_queue.put("\n\n=== Cancelled. ===\n")
            self.after(0, lambda: self.status_label.configure(text="Cancelled.", text_color="red"))
        except Exception as e:
            self.log_queue.put(f"\nERROR: {e}\n")
            self.after(0, lambda: self.status_label.configure(text=f"Error: {e}", text_color="red"))
        finally:
            sys.stdout, sys.stderr = old_stdout, old_stderr
            self.after(0, self._finish)

    def _do_work(self):
        from faster_whisper import WhisperModel

        files_to_transcribe = []
        out_dir = Path(self.output_var.get()) if self.output_var.get() else Path.cwd() / "downloads"
        out_dir.mkdir(parents=True, exist_ok=True)

        cookies_browser = None if self.cookies_var.get() == "none" else self.cookies_var.get()
        cookies_file = self.cookies_file_var.get().strip() or None
        lang = None if self.lang_var.get() == "auto" else self.lang_var.get()

        for item in self.items:
            self._control_check()
            if core.is_url(item):
                try:
                    downloaded = core.download(item, out_dir, self.audio_only_var.get(), cookies_browser, cookies_file, control=self._control_check)
                    if not self.no_transcribe_var.get():
                        files_to_transcribe.append(downloaded)
                except core.CancelledError:
                    raise
                except Exception as e:
                    print(f"Download failed for {item}: {e}")
            else:
                path = Path(item)
                if not path.exists():
                    print(f"Not found: {item}")
                    continue
                if path.is_dir():
                    found = core.collect_media_files(path)
                    print(f"Found {len(found)} media files in {path}")
                    files_to_transcribe.extend(found)
                else:
                    files_to_transcribe.append(path)

        if self.no_transcribe_var.get() or not files_to_transcribe:
            return

        device = core.resolve_device(self.device_var.get())
        compute_type = "float16" if device == "cuda" else "int8"
        print(f"\nLoading model '{self.model_var.get()}' on {device}...")
        model = WhisperModel(self.model_var.get(), device=device, compute_type=compute_type)

        for media_path in files_to_transcribe:
            self._control_check()
            target_dir = media_path.parent
            try:
                segments = core.transcribe(media_path, model, lang, control=self._control_check)
            except core.CancelledError:
                raise
            except Exception as e:
                print(f"Transcription failed for {media_path}: {e}")
                continue

            fmt = self.format_var.get()
            if fmt in ("srt", "both"):
                srt_path = target_dir / f"{media_path.stem}.srt"
                srt_path.write_text(core.generate_srt(segments), encoding="utf-8")
                print(f"Saved: {srt_path}")
            if fmt in ("txt", "both"):
                txt_path = target_dir / f"{media_path.stem}.txt"
                txt_path.write_text(core.generate_txt(segments), encoding="utf-8")
                print(f"Saved: {txt_path}")

            if self.burn_var.get() and media_path.suffix.lower() in core.VIDEO_EXTS:
                srt_path = target_dir / f"{media_path.stem}.srt"
                if not srt_path.exists():
                    srt_path.write_text(core.generate_srt(segments), encoding="utf-8")
                output_video = target_dir / f"{media_path.stem}_subtitled{media_path.suffix}"
                core.burn_subtitles(media_path, srt_path, output_video)

    def _finish(self):
        self.progress.stop()
        self.progress.configure(mode="determinate")
        self.progress.set(1)
        self.start_btn.configure(state="normal", text="Start")
        self.pause_btn.configure(state="disabled", text="Pause")
        self.cancel_btn.configure(state="disabled")
        self.pause_event.clear()
        self.cancel_event.clear()


def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
