"""Offline checks for the project brief. Does not connect to a database."""
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
errors = []


def require(ok, message):
    if not ok:
        errors.append(message)


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def run():
    for path in [
        "README.md", "AGENTS.md", "PROGRESS.md", "prompts/00-START.md",
        "prompts/01-CONTINUE.md", "prompts/02-ALL.md", "reference/schema.sql",
        "reference/username.py", "reference/test_username.py", "reference/builtin.bg.json", "reference/check.sql", "reference/pilot.json", "infra/README.md",
        "apps/api/audio_worker.py", "apps/api/tests/test_audio.py", "apps/api/Dockerfile.worker",
        "scripts/init_env.py", ".env.example", ".gitignore", "compose.yaml",
    ]:
        require((ROOT / path).is_file(), f"Липсва {path}")
    docs = sorted((ROOT / "docs").glob("*.md"))
    for number in range(1, 10):
        require(any(f.name.startswith(f"{number:02d}-") for f in docs), f"Липсва документ {number}")
    if errors:
        return
    guides = docs + sorted((ROOT / "prompts").glob("*.md")) + sorted(ROOT.glob("*.md"))
    guides += [p for p in (ROOT / "infra/README.md",
                            ROOT / "apps/web/README.md", ROOT / "apps/api/README.md",
                            ROOT / "packages/api-client/README.md") if p.is_file()]
    for path in guides:
        source = path.read_text(encoding="utf-8")
        require(source.count("```") % 2 == 0, f"Незатворен блок в {path.name}")
        for href in re.findall(r"\[[^\]]+\]\(([^)]+)\)", source):
            target = urlsplit(href)
            if not target.scheme and target.path:
                require((path.parent / unquote(target.path)).exists(), f"{path.name} -> {href}")
        for block in re.findall(r"```json\n(.*?)\n```", source, re.S):
            json.loads(block)
    ddl = read("reference/schema.sql")
    for fragment in ("PRIMARY KEY (event_id, user_id)", "UNIQUE (event_id, fortune_id)",
                     "REFERENCES event_participants (event_id, user_id)",
                     "REFERENCES fortunes (event_id, id)"):
        require(fragment in ddl.split("CREATE TABLE draws (")[-1].split(");")[0],
                f"Провери draws и {fragment}")
    voices = {"lora", "vera", "siyana", "yavor", "niki", "ivo"}
    require(all(f"'{v}'" in read("apps/api/migrations/versions/glaslab.sql") for v in voices),
            "Провери гласовете на GlasLab")
    pilot = json.loads(read("reference/pilot.json"))
    event = pilot["event"]
    require(pilot["group"]["default_voice_id"] in voices, "Непознат глас")
    emails = {member["email"] for member in pilot["members"]}
    require(len(emails) == len(pilot["members"]) and all(e.endswith("@example.test") for e in emails),
            "Невалидни тестови профили")
    handles = {member["username"] for member in pilot["members"]}
    require(len(handles)==len(emails) and all(re.fullmatch(r"[a-z]{3}[0-9]{4}", h) for h in handles),
            "Провери @имената")
    require(all(t["author_username"] in handles for t in event["manual"]), "Непознат автор")
    catalog = json.loads(read("reference/builtin.bg.json"))
    texts = set()
    codes = set()
    for entry in catalog:
        text = entry["display_text"]
        key = " ".join(unicodedata.normalize("NFC", text).split()).casefold()
        require(key and key not in texts and 1 <= len(text) <= 400 and not re.search(r"[\[\]]",text), entry["code"])
        require(entry["code"] not in codes, "Повторен код")
        texts.add(key)
        codes.add(entry["code"])
    require(len(texts) == 10, "Каталогът трябва да съдържа 10 текста")
    require(catalog == json.loads(read("apps/api/builtin.bg.json")), "Различни каталози")
    count = pilot["group"]["default_target_count"]
    require(len(event["manual"]) + event["fill_from_catalog"] == count, "Провери броя късмети")
    require(pilot["expected"]["distinct_draws"] == len(emails)
            and pilot["expected"]["unused_fortunes"] == count - len(emails),
            "Провери очакваните резултати")
    deployment = json.loads(read("vercel.json"))
    require(deployment == json.loads(read("infra/vercel.example.json")), "Синхронизирай примера с vercel.json")
    require(deployment.get("git", {}).get("deploymentEnabled") == {"**": False, "main": True},
            "Само main може да стартира внедряване във Vercel")
    require(deployment["rewrites"][0]["destination"]["service"] == "api", "Първо насочи /api/ към FastAPI")
    require(deployment["services"]["api"]["entrypoint"] == "main:app", "Провери Python входа")
    print(f"Проверени са {len(guides)} документа, {len(voices)} гласа и {len(texts)} вградени късмета.")


if __name__ == "__main__":
    run()
    if errors:
        sys.exit("\n".join(errors))
    print("Статичната проверка мина успешно. SQL, Docker и синтезът се изпитват отделно.")
