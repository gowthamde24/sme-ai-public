#!/usr/bin/env python3
"""Words that must never reach a customer: the old owl mascot (22 Dec 2026).

The plush-owl mascot is gone (the AI circle replaced it), but its words stayed in some te/hi/kn pack texts: "an OWL team"
where the English says "AI team" (Telugu గుడ్లగూబ, Hindi उल्लू, which also means "fool", Kannada ಗೂಬೆ). This check keeps them out of:

- every text in a language object ({"en": ..., "te": ..., ...}) in the web string store (apps/web/i18n/strings/*.json), the packs
  (packages/packs/**/*.json: pack.json names and labels, landing.json pages) and the generated site copy, and in any JSON under
  services/ai-api/app;
- the Indian-language words anywhere in the web's and the API's source (apps/web app/components/lib/i18n, services/ai-api/app):
  that is where the other customer texts live. English "owl" is not searched in source: code names such as `owl_prop` and the
  landing.json step field `owl` are not shown to anyone.

Standard library only; runs in the CI "hygiene" job on every pull request. Exit 1 with one line per hit.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The mascot's words in each script. Substrings on purpose (they cover the plural and case endings: గుడ్లగూబలు, ಗೂಬೆಗಳು...).
# Hindi is listed word by word: a bare "उल्ल" prefix would also catch उल्लेख ("mention").
INDIC = re.compile(r"గూబ|उल्लू|उल्लुओं|उल्लुओ|ಗೂಬ|ஆந்தை|മൂങ്ങ|घुबड")
# English (and Latin letters inside other languages' texts): whole words only.
LATIN = re.compile(r"\b(owls?|owlets?|hoot(s|ed|ing)?)\b", re.IGNORECASE)

LANG_KEY = re.compile(r"^[a-z]{2}(-[A-Za-z]{2,4})?$")
SKIP_DIRS = {"node_modules", ".next", ".venv", "__pycache__", "dist", "build", "coverage"}


def texts_in(node: object, at: str = ""):
    """Every string of a language object ({"en": str, ...}) with its path."""
    if isinstance(node, list):
        for i, v in enumerate(node):
            yield from texts_in(v, f"{at}[{i}]")
    elif isinstance(node, dict):
        if isinstance(node.get("en"), str):
            for k, v in node.items():
                if LANG_KEY.match(k) and isinstance(v, str):
                    yield f"{at}.{k}", v
        for k, v in node.items():
            if isinstance(v, (dict, list)):
                yield from texts_in(v, f"{at}.{k}")


def hits_in_text(text: str) -> list[str]:
    return [m.group(0) for m in INDIC.finditer(text)] + [m.group(0) for m in LATIN.finditer(text)]


def json_files() -> list[Path]:
    out = sorted((ROOT / "apps/web/i18n/strings").glob("*.json"))
    out += sorted((ROOT / "packages/packs").rglob("*.json"))
    out += [ROOT / "apps/web/lib/site/site-packs.generated.json"]
    out += sorted((ROOT / "services/ai-api/app").rglob("*.json"))
    return [p for p in out if p.is_file() and not SKIP_DIRS.intersection(p.parts)]


def source_files() -> list[Path]:
    out: list[Path] = []
    for base, exts in ((ROOT / "apps/web", (".ts", ".tsx", ".mjs", ".json")), (ROOT / "services/ai-api/app", (".py", ".json", ".txt", ".md"))):
        dirs = [base / d for d in ("app", "components", "lib", "i18n")] if base.name == "web" else [base]
        for d in dirs:
            for p in d.rglob("*"):
                if p.is_file() and p.suffix in exts and not SKIP_DIRS.intersection(p.parts):
                    out.append(p)
    return sorted(set(out))


def scan() -> list[str]:
    found: list[str] = []
    for p in json_files():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError):
            continue
        for at, text in texts_in(data):
            for w in hits_in_text(text):
                found.append(f"{p.relative_to(ROOT)}{at}: {w!r}")
    for p in source_files():
        try:
            body = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for n, line in enumerate(body.splitlines(), 1):
            for m in INDIC.finditer(line):
                found.append(f"{p.relative_to(ROOT)}:{n}: {m.group(0)!r}")
    return sorted(set(found))


def self_test() -> None:
    """The patterns catch what they must and leave ordinary words alone (run on every check, so a bad edit of them fails here)."""
    for bad in ("గుడ్లగూబల టీమ్", "{brand} గుడ్లగూబలు", "उल्लू टीम", "उल्लुओं की", "ಗೂಬೆಗಳ ತಂಡ", "ஆந்தை குழு", "An owl team", "the Owls", "hoot"):
        assert hits_in_text(bad), bad
    for good in ("AI టీమ్", "AI टीम", "उल्लेख", "ಎಐ ಟೀಮ್", "AI team", "bowl", "fowler", "shoot", "know", "owner", "slowly"):
        assert not hits_in_text(good), good
    assert list(texts_in({"a": {"en": "An owl", "te": "x", "status": {"te": "draft"}}})) == [(".a.en", "An owl"), (".a.te", "x")]
    assert list(texts_in({"description": "Owl team slot (code)"})) == []  # not a language object: a developer note


def main() -> int:
    self_test()
    found = scan()
    for line in found:
        print(f"banned mascot word: {line}")
    if found:
        print(f"{len(found)} hit(s). The owl mascot is gone: write the plain words (\"AI team\" is AI టీమ్ / AI टीम / ಎಐ ಟೀಮ್).", file=sys.stderr)
        return 1
    print(f"banned words: none ({len(json_files())} JSON files, {len(source_files())} source files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
