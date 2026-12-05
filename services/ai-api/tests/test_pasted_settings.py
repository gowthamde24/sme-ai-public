"""A business pastes the ADDRESS of its page instead of typing a name or an id (connectors v2, 5 Dec 2026): the pure helpers, each adapter's tidy step, and the connect route end to end."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any

import pytest

from app.crm_push.adapters.airtable import Airtable
from app.crm_push.adapters.freshsales import Freshsales
from app.crm_push.adapters.notion import Notion
from app.crm_push.adapters.pipedrive import Pipedrive
from app.crm_push.adapters.selldo import SellDo
from app.crm_push.pasted import airtable_base_id, first_label_under, host_of, notion_database_id
from tests.fakes import auth
from tests.test_crm_push import BASE, KEY, world

BASE_ID = "appABCDEFGHIJKLMN"
DB = "0123456789abcdef0123456789abcdef"


def test_a_pasted_address_gives_its_host_and_nothing_else() -> None:
    assert host_of("https://Acme.myfreshworks.com/crm/sales/deals?x=1#top") == "acme.myfreshworks.com"
    assert host_of("acme.myfreshworks.com") == "acme.myfreshworks.com"
    for bad in ("", "   ", "two words", "user@host.com", "x" * 400):
        assert host_of(bad) is None, bad


def test_the_company_name_comes_from_a_pasted_pipedrive_address_or_stays_as_typed() -> None:
    assert first_label_under("https://acme.pipedrive.com/deals/list", "pipedrive.com") == "acme"
    assert first_label_under("acme.pipedrive.com", "pipedrive.com") == "acme"
    assert first_label_under("acme", "pipedrive.com") == "acme"
    assert first_label_under("https://evil.example.com/x", "pipedrive.com") is None
    assert first_label_under("a.b.pipedrive.com", "pipedrive.com") is None


def test_the_ids_come_from_pasted_airtable_and_notion_addresses() -> None:
    assert airtable_base_id(f"https://airtable.com/{BASE_ID}/tblABCDEFGHIJKLMN/viwABCDEFGHIJKLMN?blocks=hide") == BASE_ID
    assert airtable_base_id(BASE_ID) == BASE_ID and airtable_base_id("https://airtable.com/tblNOTABASEATALL") is None
    assert notion_database_id(f"https://www.notion.so/acme/Leads-{DB}?v=abc") == DB
    assert notion_database_id(f"https://www.notion.so/{DB}") == DB
    assert notion_database_id("0123456789ABCDEF0123456789ABCDEF") == DB
    assert notion_database_id("https://www.notion.so/acme/Leads") is None


@pytest.mark.parametrize(("adapter", "typed", "tidy"), [
    (Pipedrive(), {"domain": "https://acme.pipedrive.com/pipeline"}, {"domain": "acme"}),
    (Pipedrive(), {"domain": "ACME"}, {"domain": "acme"}),
    (Freshsales(), {"host": "https://acme.myfreshworks.com/crm/sales"}, {"host": "acme.myfreshworks.com"}),
    (SellDo(), {"host": "https://app.sell.do/dashboard"}, {"host": "app.sell.do"}),
    (Airtable(), {"base_id": f"https://airtable.com/{BASE_ID}/tblABCDEFGHIJKLMN", "table": "Leads"}, {"base_id": BASE_ID, "table": "Leads"}),
    (Notion(), {"database_id": f"https://www.notion.so/Leads-{DB}?v=1"}, {"database_id": DB}),
])
def test_each_tool_takes_what_it_needs_from_a_pasted_address(adapter: Any, typed: dict[str, str], tidy: dict[str, str]) -> None:
    assert adapter.tidy_settings(typed) == tidy


def test_what_cannot_be_read_is_left_as_typed_for_the_tools_own_check_to_refuse() -> None:
    assert Pipedrive().tidy_settings({"domain": "https://evil.example.com/x"}) == {"domain": "https://evil.example.com/x"}
    assert Pipedrive().check({}, Pipedrive().tidy_settings({"domain": "https://evil.example.com/x"})) == "config"
    assert Airtable().tidy_settings({"base_id": "nonsense", "table": "T"}) == {"base_id": "nonsense", "table": "T"}


def put(client: Any, type_: str, creds: dict[str, str], settings: dict[str, str]) -> Any:
    return client.put(f"{BASE}/{type_}", json={"credentials": creds, "settings": settings}, headers=auth("a_owner"))


def test_the_connect_route_saves_the_tidied_setting_and_refuses_a_foreign_address() -> None:
    client, repo, _, _ = world()
    got = put(client, "pipedrive", {"api_token": KEY}, {"domain": "https://acme.pipedrive.com/deals"})
    assert got.status_code == 200 and repo.conns["pipedrive"]["config"] == {"domain": "acme"}
    assert put(client, "pipedrive", {"api_token": KEY}, {"domain": "https://evil.example.com/x"}).status_code == 422
    assert put(client, "freshsales", {"api_key": KEY}, {"host": "https://acme.myfreshworks.com/crm"}).status_code == 200 and repo.conns["freshsales"]["config"] == {"host": "acme.myfreshworks.com"}
    assert put(client, "freshsales", {"api_key": KEY}, {"host": "https://acme.evil.example.com/crm"}).status_code == 422
    assert put(client, "airtable", {"token": KEY}, {"base_id": f"https://airtable.com/{BASE_ID}/tblABCDEFGHIJKLMN/viwABCDEFGHIJKLMN?blocks=hide", "table": "Leads"}).status_code == 200
    assert repo.conns["airtable"]["config"] == {"base_id": BASE_ID, "table": "Leads"}
    assert put(client, "notion", {"token": KEY}, {"database_id": f"https://www.notion.so/acme/Leads-{DB}?v=abc"}).status_code == 200
    assert repo.conns["notion"]["config"] == {"database_id": DB}
    assert put(client, "pipedrive", {"api_token": KEY}, {"domain": "   "}).status_code == 422, "an empty box is still refused"
    assert put(client, "pipedrive", {"api_token": KEY}, {"domain": "acme\nx"}).status_code == 422, "a line break is never taken"
