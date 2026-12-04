"""A dependency that broke every request (4 Dec 2026): opentelemetry-api 1.46.0, installed by fastapi, changed get_logger() and fastapi's built-in telemetry then raised a TypeError on EVERY request, so a freshly built image never passed its startup check (staging revision 00335). The image installs the newest of anything not pinned, so the pin is checked here, and a plain request is made through the real app."""

# ruff: noqa: E501

from __future__ import annotations

import re
from importlib.metadata import version
from pathlib import Path

from tests.fakes import make_client

ROOT = Path(__file__).resolve().parents[1]


def test_opentelemetry_api_is_pinned_below_the_release_that_broke_fastapi() -> None:
    text = (ROOT / "pyproject.toml").read_text()
    assert re.search(r'"opentelemetry-api>=1\.45,<1\.46"', text), "keep the pin until a request test passes on the newer version"


def test_the_installed_opentelemetry_api_is_inside_the_pin() -> None:
    major, minor = (int(x) for x in version("opentelemetry-api").split(".")[:2])
    assert (major, minor) == (1, 45), "the environment must match the pin, or this suite proves nothing about the image"


def test_a_plain_request_through_the_real_app_is_answered() -> None:
    client, _ = make_client()
    assert client.get("/health").status_code == 200
