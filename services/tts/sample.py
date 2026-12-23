"""Generate one WAV. Set TTS_URL and TTS_API_KEY for a remote deployment."""
import io
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen
import wave

base = os.environ.get("TTS_URL", "http://127.0.0.1:7860").rstrip("/")
key = os.getenv("TTS_API_KEY")
if not key:
    key = next(x.split("=", 1)[1] for x in Path(__file__).with_name(".env").read_text().splitlines() if x.startswith("TTS_API_KEY="))
payload = {"voice": "woman2", "speed": 1.0, "melody": 1.2,
           "text": "Късметът ти е пътешествие! Стягай куфарите!"}
req = Request(f"{base}/v1/tts", data=json.dumps(payload).encode(),
              headers={"Content-Type": "application/json", "X-API-Key": key})
with urlopen(req, timeout=60) as response:
    data = response.read()
with wave.open(io.BytesIO(data), "rb") as wav:
    assert wav.getframerate() == 24000 and wav.getnchannels() == 1 and wav.getnframes() > 0
with open("fortune.wav", "xb") as file:
    file.write(data)
print("Готово • fortune.wav")
