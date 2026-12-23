from pathlib import Path
import os
import secrets

path = Path(__file__).resolve().with_name(".env")
try:
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
        f.write("TTS_API_KEY=" + secrets.token_urlsafe(36) + "\nSMALL=1\n")
    print("Ключът е записан в .env с достъп само за потребителя.")
except FileExistsError:
    print("Съществуващият .env е запазен.")
