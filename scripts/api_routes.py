#!/usr/bin/env python3
"""The list of every route the API really registers: packages/contracts/api_routes.txt, one `METHOD /path` a line (`make contracts` writes it).

The web's check (apps/web/scripts/api-calls/check.mjs, in CI's `hygiene`) reads this file and fails when a web call has no route. services/ai-api/tests/test_api_routes_list.py keeps the file equal to
the app's own `openapi()` (NOT `app.routes`: included routers are nested objects without a path there). A parameter says what it takes when the API says it: `{tenant_id:uuid}`, `{x:int}`,
`{style:products|services}`; a plain `{x}` is any word. No database, no network, no key."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "packages/contracts/api_routes.txt"
METHODS = ("get", "post", "put", "patch", "delete")


def _kind(schema: dict[str, Any], schemas: dict[str, Any]) -> str:
    if "$ref" in schema:
        schema = schemas.get(str(schema["$ref"]).rsplit("/", 1)[1], {})
    words = schema.get("enum") or ([schema["const"]] if "const" in schema else [])
    if words:
        return ":" + "|".join(sorted(str(w) for w in words))
    if schema.get("format") == "uuid":
        return ":uuid"
    return ":int" if schema.get("type") == "integer" else ""


def lines(app: Any) -> list[str]:
    spec = app.openapi()
    schemas = spec.get("components", {}).get("schemas", {})
    out = []
    for path, item in spec["paths"].items():
        for method in METHODS:
            if method not in item:
                continue
            text = path
            for p in [*item.get("parameters", []), *item[method].get("parameters", [])]:
                if p["in"] == "path":
                    text = text.replace("{" + p["name"] + "}", "{" + p["name"] + _kind(p.get("schema", {}), schemas) + "}")
            out.append(f"{method.upper()} {text}")
    return sorted(out, key=lambda x: (x.split(" ", 1)[1], x))


def text(app: Any) -> str:
    return "\n".join(lines(app)) + "\n"


def the_app() -> Any:
    from app.config import Settings
    from app.main import create_app

    return create_app(Settings(_env_file=None))


def write() -> None:
    FILE.write_text(text(the_app()), encoding="utf-8")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "services/ai-api"))
    write()
    print(f"wrote {FILE.relative_to(ROOT)}")
