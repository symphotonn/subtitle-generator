import os
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
from faster_whisper import WhisperModel
print("Downloading medium model with CUDA...")
m = WhisperModel("medium", device="cuda", compute_type="float16")
print("Model ready!")
