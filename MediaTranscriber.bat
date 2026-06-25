@echo off
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
start "" "%~dp0venv\Scripts\pythonw.exe" "%~dp0media_gui.py"
