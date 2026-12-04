"""An in-memory Meta for development (META_LEAD_PROVIDER=fake) and the tests. It keeps the one rule that matters for isolation: a lead and a form are read only with the token of the Page that has them.
Every value is invented."""

# ruff: noqa: E501

from __future__ import annotations

import urllib.parse
from typing import Any

from app.lead_sources.meta import MetaError
from app.lead_sources.meta_graph import REQUIRED_PERMISSIONS, MetaPageAccess, TokenInfo

FAKE_APP_ID = "1000000000001"


class FakeMetaGraph:
    def __init__(self, app_id: str = FAKE_APP_ID) -> None:
        self.app_id = app_id
        self.scopes: set[str] = set(REQUIRED_PERMISSIONS)
        self.user_id = "9000000000001"
        self.token_app_id = app_id
        self.token_valid = True
        self.my_pages: list[MetaPageAccess] = [MetaPageAccess("100000000000001", "Invented Sample Page", "fake-page-token-1", frozenset({"ADVERTISE", "MANAGE"}))]
        self.leads: dict[str, tuple[str, dict[str, Any]]] = {}   # leadgen id -> (page id, Graph lead object)
        self.forms: dict[str, tuple[str, dict[str, Any]]] = {}   # form id -> (page id, Graph form object)
        self.subscribed: set[str] = set()
        self.fields: dict[str, tuple[str, ...]] = {}   # page id -> the subscription's fields (Meta replaces the list at each subscribe)
        self.granted_page_ids: set[str] = set()   # what debug_token names under pages_show_list
        self.unlisted: set[str] = set()   # Pages of this person that me/accounts does not list (they can still be read by id)
        self.no_lead_access: set[str] = set()   # Pages whose lead forms Meta refuses to this person
        self.fail: dict[str, MetaError] = {}   # method name -> what it raises
        self.calls: list[str] = []

    def _step(self, name: str) -> None:
        self.calls.append(name)
        if name in self.fail:
            raise self.fail[name]

    def _page_token(self, page_id: str, token: str) -> None:
        if not any(p.id == page_id and p.token == token for p in self.my_pages):
            raise MetaError("permission", "http=403 code=200")

    def add_lead(self, page_id: str, leadgen_id: str, body: dict[str, Any]) -> None:
        self.leads[leadgen_id] = (page_id, {"id": leadgen_id, **body})

    def add_form(self, page_id: str, form_id: str, form: dict[str, Any]) -> None:
        self.forms[form_id] = (page_id, form)

    def authorize_url(self, *, state: str, redirect_uri: str) -> str:
        self._step("authorize_url")
        return "https://www.facebook.com/dialog/oauth?" + urllib.parse.urlencode({"mock": "1", "client_id": self.app_id, "state": state, "redirect_uri": redirect_uri})

    def exchange_code(self, code: str, redirect_uri: str) -> str:
        self._step("exchange_code")
        return f"fake-user-token-for-{code}"

    def long_lived_token(self, user_token: str) -> str:
        self._step("long_lived_token")
        return f"long-{user_token}"

    def inspect_token(self, token: str) -> TokenInfo:
        self._step("inspect_token")
        return TokenInfo(valid=self.token_valid, app_id=self.token_app_id, user_id=self.user_id, scopes=frozenset(self.scopes), expires_at=0, page_ids=frozenset(self.granted_page_ids))

    def pages(self, user_token: str) -> list[MetaPageAccess]:
        self._step("pages")
        return [p for p in self.my_pages if p.id not in self.unlisted]

    def page_by_id(self, page_id: str, user_token: str) -> MetaPageAccess | None:
        self._step("page_by_id")
        return next((MetaPageAccess(p.id, p.name, p.token) for p in self.my_pages if p.id == page_id), None)

    def lead_forms_readable(self, page_id: str, page_token: str) -> bool:
        self._step("lead_forms_readable")
        self._page_token(page_id, page_token)
        return page_id not in self.no_lead_access

    def subscribe(self, page_id: str, page_token: str, fields: tuple[str, ...] = ("leadgen",)) -> None:
        self._step("subscribe")
        self._page_token(page_id, page_token)
        self.subscribed.add(page_id)
        self.fields[page_id] = tuple(fields)

    def is_subscribed(self, page_id: str, page_token: str, field: str = "leadgen") -> bool:
        self._step("is_subscribed")
        self._page_token(page_id, page_token)
        return page_id in self.subscribed and field in self.fields.get(page_id, ("leadgen",))

    def unsubscribe(self, page_id: str, page_token: str) -> None:
        self._step("unsubscribe")
        self._page_token(page_id, page_token)
        self.subscribed.discard(page_id)
        self.fields.pop(page_id, None)

    def form_ids(self, page_id: str, page_token: str, limit: int) -> list[str]:
        self._step("form_ids")
        self._page_token(page_id, page_token)
        return [form_id for form_id, (page, _form) in self.forms.items() if page == page_id][:limit]

    def form_lead_refs(self, form_id: str, page_token: str, since: int, limit: int) -> list[tuple[str, str]]:
        self._step("form_lead_refs")
        page_id = self.forms[form_id][0]
        self._page_token(page_id, page_token)
        return [(lead_id, str(body.get("created_time") or "")) for lead_id, (page, body) in self.leads.items() if page == page_id and body.get("form_id") == form_id][:limit]   # `since` is not applied here: the caller must not trust Meta's filter

    def form_ids(self, page_id: str, page_token: str, limit: int) -> list[str]:
        self._step("form_ids")
        self._page_token(page_id, page_token)
        return [form_id for form_id, (page, _form) in self.forms.items() if page == page_id][:limit]

    def form_lead_refs(self, form_id: str, page_token: str, since: int, limit: int) -> list[tuple[str, str]]:
        self._step("form_lead_refs")
        page_id = self.forms[form_id][0]
        self._page_token(page_id, page_token)
        return [(lead_id, str(body.get("created_time") or "")) for lead_id, (page, body) in self.leads.items() if page == page_id and body.get("form_id") == form_id][:limit]   # `since` is not applied here: the caller must not trust Meta's filter

    def lead(self, leadgen_id: str, page_token: str) -> dict[str, Any]:
        self._step("lead")
        if leadgen_id not in self.leads:
            raise MetaError("refused", "http=400 code=100")
        page_id, body = self.leads[leadgen_id]
        self._page_token(page_id, page_token)
        return dict(body)

    def form(self, form_id: str, page_token: str) -> dict[str, Any]:
        self._step("form")
        if form_id not in self.forms:
            raise MetaError("refused", "http=400 code=100")
        page_id, body = self.forms[form_id]
        self._page_token(page_id, page_token)
        return dict(body)
