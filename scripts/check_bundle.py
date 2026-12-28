"""Fail without printing any sensitive values found in the Vite output."""
from pathlib import Path
import json

root = Path(__file__).resolve().parents[1]
dist = root / "apps/web/dist"
assert (dist / "index.html").is_file()
protected = {b"postgresql://", b"postgresql+psycopg://", b"RESEND_API_KEY", b"GMAIL_APP_PASSWORD", b"GMAIL_USER", b"OTP_PEPPER", b"GLASLAB_URL", b"FEEDBACK_TO_EMAIL"}
for line in (root / ".env").read_text().splitlines():
    key, _, value = line.partition("=")
    if (key.endswith(("PASSWORD","PEPPER","API_KEY","SECRET_ACCESS_KEY")) or key == "FEEDBACK_TO_EMAIL") and value:
        protected.add(value.encode())
catalog = json.loads((root / "reference/builtin.bg.json").read_text())
for path in dist.rglob("*"):
    if not path.is_file():
        continue
    content = path.read_bytes()
    if any(item in content for item in protected):
        raise SystemExit(f"Sensitive data in {path.name}")
    if any(entry["display_text"].encode() in content for entry in catalog):
        raise SystemExit(f"Catalog in {path.name}")
print("No local secrets or catalog entries in the built client.")
