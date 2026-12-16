"""LEAD_FINDER is OFF unless somebody asks for it (16 Dec 2026): a missing setting must never show invented businesses to a customer, and production refuses `fixture` and never falls back to it."""

# ruff: noqa: E501

from __future__ import annotations

import logging

import pytest

from app.config import Settings
from app.errors import ApiError
from app.lead_finder import packdata
from app.lead_finder.service import LeadFinderService
from app.main import lead_finder_is_production, lead_finder_mode


def settings(**over: object) -> Settings:
    return Settings(_env_file=None, **over)  # type: ignore[call-arg,arg-type]


def test_the_code_default_is_off_and_fixture_must_be_asked_for() -> None:
    assert settings().lead_finder == "off"
    assert settings(lead_finder="fixture").lead_finder == "fixture"
    assert settings(lead_finder="places").lead_finder == "places"


def test_production_refuses_fixture_loudly_and_staging_and_development_keep_it(caplog: pytest.LogCaptureFixture) -> None:
    prod = settings(api_env="production", admin_environment="production", lead_finder="fixture")
    assert lead_finder_is_production(prod)
    with caplog.at_level(logging.ERROR, logger="app.lead_finder"):
        assert lead_finder_mode(prod) == "off"
    assert "refused in production" in caplog.text
    assert lead_finder_mode(settings(api_env="production", admin_environment="production", lead_finder="places")) == "places"
    assert lead_finder_mode(settings(api_env="production", admin_environment="production")) == "off", "a missing setting is off"
    staging = settings(api_env="production", admin_environment="staging", lead_finder="fixture")
    assert not lead_finder_is_production(staging) and lead_finder_mode(staging) == "fixture"
    assert lead_finder_mode(settings(lead_finder="fixture")) == "fixture", "a developer's machine keeps the fixture when it asks"


class _NoRepo:
    pass


def test_in_production_a_workspace_without_google_is_never_given_the_invented_businesses() -> None:
    data = packdata.for_pack("textiles")
    assert data is not None
    prod = LeadFinderService(_NoRepo(), mode="places", fixture_ok=False)  # type: ignore[arg-type]
    for real_data_open in (False, True):   # a closed real-data gate, or an open one with no key
        with pytest.raises(ApiError) as err:
            prod.source_for(data, real_data_open)
        assert err.value.status_code == 409 and err.value.code == "lead_finder_off"
    # staging, demos and tests still get the fixture when they ask for it
    assert LeadFinderService(_NoRepo(), mode="fixture").source_for(data, False).__class__.__name__ == "FixtureSource"  # type: ignore[arg-type]
