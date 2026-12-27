"""27 Dec 2026: FastAPI 0.169.0 came out in the middle of a release, and CI and the image would have taken it untested. Every package now has its exact version and hash in uv.lock; the image and CI install only from there."""

# ruff: noqa: E501

from __future__ import annotations

import re
import subprocess
import tomllib
from pathlib import Path
from typing import Any

import pytest

import install_locked

API = Path(__file__).resolve().parents[1]
ROOT = API.parents[1]
LOCK = install_locked.read((API / "uv.lock").read_text(encoding="utf-8"))
PROJECT: dict[str, Any] = tomllib.loads((API / "pyproject.toml").read_text(encoding="utf-8"))


def names(requirements: list[str]) -> set[str]:
    return {re.sub(r"[-_.]+", "-", re.split(r"[\[<>=!~; ]", r)[0]).lower() for r in requirements}


def test_the_lock_has_every_package_that_pyproject_names() -> None:
    service = LOCK["ai-api"]
    assert {d["name"] for d in service["dependencies"]} == names(PROJECT["project"]["dependencies"])
    for part, there in ((PROJECT["project"]["optional-dependencies"], service["optional-dependencies"]), (PROJECT["dependency-groups"], service["dev-dependencies"])):
        assert {extra: {d["name"] for d in there[extra]} for extra in part} == {extra: names(wanted) for extra, wanted in part.items()}


def test_every_package_has_a_hash_for_each_file_and_comes_from_the_public_index() -> None:
    for name, package in LOCK.items():
        if name != "ai-api":
            assert package["source"] == {"registry": "https://pypi.org/simple"}, name
            assert package["wheels"] and re.fullmatch(rf"{re.escape(name)}==\S+( --hash=sha256:[0-9a-f]{{64}})+", install_locked.line(package)), name


def test_what_the_image_gets_and_what_it_does_not() -> None:
    service = LOCK["ai-api"]
    base = install_locked.needed(LOCK, service["dependencies"])
    assert {"fastapi", "starlette", "uvloop", "cryptography", "opentelemetry-api"} <= set(base), "uvicorn[standard] and pyjwt[crypto] bring theirs"
    assert not {"numpy", "weasyprint", "pytest", "setuptools", "uv"} & set(base)
    assert {"numpy", "onnxruntime", "kaldi-native-fbank"} <= set(install_locked.needed(LOCK, [*service["optional-dependencies"]["audio-turn"], *service["optional-dependencies"]["speaker"]]))
    assert {"weasyprint", "fonttools"} <= set(install_locked.needed(LOCK, service["optional-dependencies"]["pdf"]))


def test_a_package_that_is_missing_or_there_twice_stops_the_installation() -> None:
    with pytest.raises(SystemExit, match="does not have nothing"):
        install_locked.needed(LOCK, [{"name": "nothing"}])
    twice = '[[package]]\nname = "a"\nversion = "1"\n[[package]]\nname = "a"\nversion = "2"\n'
    with pytest.raises(SystemExit, match="two versions of a"):
        install_locked.read(twice)
    with pytest.raises(SystemExit, match="no such extra: pfd"):
        install_locked.main(["pfd"])


def test_pip_is_always_asked_for_hashes_and_wheels_only(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []

    def run(command: list[str], **_: Any) -> Any:
        calls.append(command[3:])
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", run)
    install_locked.main(["--editable", "dev"])
    assert [("--require-hashes" in c, ":all:" in c, "--no-deps" in c) for c in calls] == [(True, True, False), (True, True, False), (False, False, True)]
    assert "-e" in calls[2] and "--no-build-isolation" in calls[2], "the service itself: nothing is fetched for it"
    calls.clear()
    install_locked.main(["--packages-only", "pdf"])
    assert len(calls) == 1


def test_the_image_and_ci_install_python_packages_in_no_other_way() -> None:
    files = [ROOT / "deploy" / "Dockerfile.api", *(ROOT / ".github" / "workflows").glob("*.yml")]
    for file in files:
        code = "\n".join(row for row in file.read_text(encoding="utf-8").splitlines() if not row.lstrip().startswith("#"))
        assert not re.search(r"\b(pip3?|pipx|uv pip|uv tool) (install|run)\b|\buvx\b", code), f"{file.name}: use services/ai-api/install_locked.py"
    assert "uv lock --check" in (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
