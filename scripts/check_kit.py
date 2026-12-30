"""Offline checks for the project brief. Does not connect to a database."""
import json
import os
import re
import subprocess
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


def agent_guides(root):
    # Include local work before it is staged, without scanning ignored directories.
    try:
        names = subprocess.check_output(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard",
             "--", ":(glob)**/AGENTS.md"],
            cwd=root, stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.CalledProcessError):
        errors.append("Неуспешно откриване на AGENTS.md в работното копие на Git")
        return
    excluded = {"generated", "node_modules", ".venv", "__pycache__", "dist", "build", "coverage"}
    for raw in names.split(b"\0"):
        if not raw:
            continue
        relative = Path(os.fsdecode(raw))
        path = root / relative
        if not excluded.intersection(relative.parts) and path.is_file() and not path.is_symlink():
            yield path


def markdown_lines(path):
    """Yield prose only. Examples inside fenced code are not live links."""
    relative = path.relative_to(ROOT)
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeError, OSError):
        errors.append(f"{relative} — неуспешно четене като UTF-8")
        return
    if path.name == "AGENTS.md":
        require(text.strip(), f"{relative} — празни инструкции")
    lines = text.splitlines()
    block = None
    for number, line in enumerate(lines, 1):
        if block:
            start, fence, language = block
            closing = line.strip()
            if closing.startswith(fence) and not closing.strip(fence[0]):
                if language == "json":
                    try:
                        json.loads("\n".join(lines[start:number - 1]))
                    except json.JSONDecodeError as error:
                        errors.append(f"{relative}:{start + error.lineno} — невалиден JSON")
                block = None
            continue
        match = re.match(r" {0,3}(`{3,}|~{3,})(.*)", line)
        if match:
            block = number, match[1], match[2].strip()
        else:
            yield number, line
    if block:
        errors.append(f"{relative}:{block[0]} — незатворен блок")


def heading_ids(lines):
    ids = set()
    for _, line in lines:
        match = re.match(r" {0,3}#{1,6}\s+(.+)", line)
        if match:
            title = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", match[1]).strip()
            base = re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")
            anchor = base
            index = 0
            while anchor in ids:
                index += 1
                anchor = f"{base}-{index}"
            ids.add(anchor)
    return ids


def check_link(path, number, href, headings):
    location = f"{path.relative_to(ROOT)}:{number}"
    try:
        target = urlsplit(href.strip().strip("<>"))
        if target.scheme or target.netloc:
            return
        linked = (path.parent / unquote(target.path)).resolve() if target.path else path
        if not linked.is_relative_to(ROOT) or not linked.exists():
            errors.append(f"{location} — липсващ или външен локален път")
            return
        if path.name == "AGENTS.md" and target.fragment and linked.suffix.lower() == ".md":
            if linked not in headings:
                headings[linked] = heading_ids(markdown_lines(linked))
            require(unquote(target.fragment) in headings[linked], f"{location} — липсващо заглавие")
    except (ValueError, OSError, RuntimeError):
        errors.append(f"{location} — невалидна връзка")


def check_guides(guides):
    documents = {path: list(markdown_lines(path)) for path in guides}
    headings = {path: heading_ids(lines) for path, lines in documents.items()}
    for path, lines in documents.items():
        for number, line in lines:
            prose = re.sub(r"`[^`]*`", "code", line)
            for href, end in re.findall(r"\[[^\]]*\]\(([^)]*)(\)|$)", prose):
                if end:
                    check_link(path, number, href, headings)
                elif path.name == "AGENTS.md":
                    errors.append(f"{path.relative_to(ROOT)}:{number} — незатворена връзка")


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
    guides = sorted(set(guides).union(agent_guides(ROOT)))
    check_guides(guides)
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
    require(len(texts) == 10, "Началният каталог трябва да съдържа 10 текста")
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
