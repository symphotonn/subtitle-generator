@echo off
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
"%~dp0venv\Scripts\python.exe" "%~dp0subtitle.py" %*
