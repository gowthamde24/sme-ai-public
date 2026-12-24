# ruff: noqa: E501
"""packages/contracts/api_routes.txt is what the API registers today. The web's check reads it to find calls that have no route, so a stale list would hide a dead button. No database, no network."""

from __future__ import annotations

import difflib
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("api_routes", ROOT / "scripts/api_routes.py")
assert spec and spec.loader
api_routes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api_routes)


def test_the_committed_list_is_what_the_api_registers() -> None:
    now = api_routes.lines(api_routes.the_app())
    assert len(now) >= 1000, f"only {len(now)} routes: the list has gone blind"
    kept = api_routes.FILE.read_text(encoding="utf-8").splitlines()
    changed = [x for x in difflib.unified_diff(kept, now, "api_routes.txt", "the API", lineterm="", n=0) if not x.startswith("@@")]
    assert not changed, "the API's routes changed: run `make contracts` (or python scripts/api_routes.py) and commit packages/contracts/api_routes.txt\n" + "\n".join(changed)


def test_a_parameter_says_what_it_takes() -> None:
    kept = api_routes.FILE.read_text(encoding="utf-8").splitlines()
    assert "DELETE /v1/tenants/{tenant_id}/employees/{employee_id:uuid}/call-list/people/{person_id:uuid}" in kept
    assert any("/reports/run/{code}" in x for x in kept) and any("{provider:aisensy|gupshup|" in x for x in kept)
