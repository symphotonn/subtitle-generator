#!/bin/bash
# Setup script for subtitle generator

set -e

echo "=== Subtitle Generator Setup ==="

# Create virtual environment
echo "Creating virtual environment..."
python3 -m venv /home/lypp/code/sub/venv

# Install dependencies
echo "Installing dependencies..."
source /home/lypp/code/sub/venv/bin/activate
pip install --upgrade pip
pip install faster-whisper

# Create a global 'subtitle' command
WRAPPER=/home/lypp/.local/bin/subtitle
mkdir -p /home/lypp/.local/bin

cat > "$WRAPPER" << 'SCRIPT'
#!/bin/bash
source /home/lypp/code/sub/venv/bin/activate
python3 /home/lypp/code/sub/subtitle.py "$@"
SCRIPT

chmod +x "$WRAPPER"

echo ""
echo "=== Setup complete! ==="
echo ""
echo "Make sure ~/.local/bin is in your PATH. If not, add this to your ~/.zshrc:"
echo '  export PATH="$HOME/.local/bin:$PATH"'
echo ""
echo "Usage:"
echo "  subtitle video.mp4                    # generate .srt file"
echo "  subtitle video.mp4 --language en      # specify language"
echo "  subtitle video.mp4 --model large-v3   # higher accuracy"
echo "  subtitle video.mp4 --burn             # burn subs into video"
echo "  subtitle *.mp4                        # batch process"
