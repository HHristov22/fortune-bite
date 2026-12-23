"""One-time, pinned model download. No user text or credentials are sent."""
import json
import shutil
import time
from pathlib import Path
from urllib.request import Request, urlopen

REVISION = "0aaccbe5fecad26040336184acaf0697d750bde0"
BASE = f"https://huggingface.co/monydochev/bgmtts3/resolve/{REVISION}/"
DIR = Path(__file__).resolve().parent / "model"
FILES = ["LICENSE", "model.json", "voices.json", "stress_small.onnx",
         "text.onnx", "decoder.onnx", "prosody.onnx",
         "text.fp16.onnx", "decoder.mix.onnx", "prosody.fp16.onnx"]


def fetch(name):
    target = DIR / name
    temp = DIR / (name + ".part")
    for attempt in range(3):
        try:
            print("Downloading", name, flush=True)
            with urlopen(Request(BASE + name, headers={"User-Agent": "Bgmtts3-API/1.0"}), timeout=120) as r:
                with temp.open("wb") as stream:
                    shutil.copyfileobj(r, stream)
                length = r.headers.get("Content-Length")
                if length and temp.stat().st_size != int(length):
                    raise ValueError(f"Incomplete file: {name}")
            if name.endswith(".json"):
                json.loads(temp.read_text(encoding="utf-8"))
            if name.endswith(".onnx") and temp.stat().st_size < 1_000_000:
                raise ValueError(f"Not a complete model: {name}")
            if name == "LICENSE" and "MIT" not in temp.read_text(encoding="utf-8"):
                raise ValueError("Check upstream license before use")
            temp.replace(target)
            return
        except (OSError, ValueError):
            temp.unlink(missing_ok=True)
            if attempt == 2:
                raise
            time.sleep(2**attempt)


if __name__ == "__main__":
    DIR.mkdir(exist_ok=True)
    for filename in FILES:
        fetch(filename)
    (DIR / "REVISION").write_text(REVISION + "\n")
