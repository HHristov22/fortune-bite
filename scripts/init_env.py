"""Generate development-only secrets once. Never show them on stdout."""
import os
import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1]
template = (root / ".env.example").read_text(encoding="utf-8")
content = "".join(
    line.replace("__GENERATE__", secrets.token_urlsafe(36)) if "__GENERATE__" in line else line
    for line in template.splitlines(keepends=True)
)
try:
    descriptor = os.open(root / ".env", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
except FileExistsError:
    print("Съществуващият .env е запазен.")
else:
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        file.write(content)
    print("Създаден е .env за локална разработка.")
