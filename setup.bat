@echo off
echo === Subtitle Generator Setup ===

:: Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo Python not found! Download from https://www.python.org/downloads/
    echo Make sure to check "Add Python to PATH" during install.
    pause
    exit /b 1
)

:: Check ffmpeg
ffmpeg -version >nul 2>&1
if errorlevel 1 (
    echo ffmpeg not found! Installing via winget...
    winget install Gyan.FFmpeg
    echo.
    echo Please restart this script after ffmpeg installs.
    pause
    exit /b 1
)

:: Create virtual environment
echo Creating virtual environment...
python -m venv "%~dp0venv"

:: Install dependencies
echo Installing dependencies...
call "%~dp0venv\Scripts\activate.bat"
pip install --upgrade pip
pip install faster-whisper

:: Create subtitle.bat in the same folder
echo Creating subtitle command...
(
echo @echo off
echo call "%~dp0venv\Scripts\activate.bat"
echo python "%~dp0subtitle.py" %%*
) > "%~dp0subtitle.bat"

echo.
echo === Setup complete! ===
echo.
echo Usage (run from this folder, or add it to your PATH):
echo   subtitle video.mp4                    - generate .srt file
echo   subtitle video.mp4 --language en      - specify language
echo   subtitle video.mp4 --model large-v3   - higher accuracy
echo   subtitle video.mp4 --burn             - burn subs into video
echo   subtitle *.mp4                        - batch process
echo.
echo To use "subtitle" from anywhere, add this folder to your PATH:
echo   %~dp0
echo.
pause
