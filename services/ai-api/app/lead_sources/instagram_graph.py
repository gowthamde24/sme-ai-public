"""The door to Meta for "Connect Instagram" (docs/contracts/instagram-dm.md): the Instagram API with FACEBOOK Login, so an Instagram professional account is reached through the Facebook Page it is
linked to, with that Page's token. Written from Meta's public documentation (read 1 Dec 2026); NOT run against Meta. The same app, the same rules about tokens and logs as meta_graph.py; only the
sign-in configuration is Instagram's own (META_INSTAGRAM_CONFIG_ID).

UNVERIFIED until a real run: whether subscribing the Page to `messages` needs pages_messaging (Meta's Messenger Platform page says so; its Instagram page does not list it), so it is asked for."""

# ruff: noqa: E501

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass
from typing import Any, Protocol

from app.lead_sources.meta import MetaError
from app.lead_sources.meta_graph import (
    _PAGE_ROUNDS,
    DIALOG_BASE,
    INSTAGRAM_PAGE_SCOPES,
    MetaLeadsApi,
    MetaLeadsGraph,
    MetaPageAccess,
    _id,
)
from app.lead_sources.meta_graph_fake import FAKE_APP_ID, FakeMetaGraph

REQUIRED_PERMISSIONS = ("instagram_basic", "instagram_manage_messages", "pages_manage_metadata", "pages_messaging", "pages_show_list")
# Meta's pages name different Page tasks for answering messages ("MESSAGE" on the send page, "MODERATE" on Get started; the Page list answers "MESSAGING"): any of these lets us try, and Meta itself
# refuses the send of a person who may not. A Page listed with no tasks at all is not guessed
MESSAGE_TASKS = frozenset({"MESSAGING", "MODERATE", "MANAGE"})
MAX_REPLY_BYTES = 1000   # Meta: "Message text must be UTF-8 and be 1,000 bytes or less"
USERNAME = re.compile(r"[A-Za-z0-9._]{1,40}")


@dataclass(frozen=True)
class InstagramAccount:
    ig_id: str
    username: str
    page: MetaPageAccess


class InstagramApi(MetaLeadsApi, Protocol):
    def accounts(self, user_token: str) -> list[InstagramAccount]: ...
    def account_by_page_id(self, page_id: str, user_token: str) -> InstagramAccount | None: ...
    def messages_readable(self, page_id: str, page_token: str) -> bool: ...
    def profile(self, igsid: str, page_token: str) -> tuple[str, str]: ...
    def send_text(self, page_token: str, igsid: str, text: str) -> str: ...


class InstagramGraph(MetaLeadsGraph):
    page_scopes = INSTAGRAM_PAGE_SCOPES

    def accounts(self, user_token: str) -> list[InstagramAccount]:
        """The Pages the person shared that have an Instagram professional account linked, each with that account. Paged by cursor, like `pages`."""
        found: list[InstagramAccount] = []
        after: str | None = None
        for _ in range(_PAGE_ROUNDS):
            params = {"fields": "id,name,access_token,tasks,instagram_business_account{id,username}", "limit": "100"}
            if after:
                params["after"] = after
            body = self._call("accounts", "GET", "me/accounts", token=user_token, params=params)
            for item in body.get("data") or []:
                account = account_of(item)
                if account is not None:
                    found.append(account)
            paging = body.get("paging")
            cursors = paging.get("cursors") if isinstance(paging, dict) and paging.get("next") else None
            after = cursors.get("after") if isinstance(cursors, dict) and isinstance(cursors.get("after"), str) else None
            if not after:
                break
        return found

    def account_by_page_id(self, page_id: str, user_token: str) -> InstagramAccount | None:
        """One Page read by its id, with the Instagram account linked to it. The id must come from debug_token of the same token (instagram_connect.py), never from a browser."""
        account = account_of(self._call("account", "GET", _id(page_id), token=user_token, params={"fields": "id,name,access_token,instagram_business_account{id,username}"}))
        return account if account is not None and account.page.id == page_id else None

    def messages_readable(self, page_id: str, page_token: str) -> bool:
        """Does Meta let this Page token read the Page's Instagram conversations (Meta's own last step of "Get started")? False for a refusal; anything else is raised. Nothing of the answer is kept."""
        try:
            self._call("message_access", "GET", f"{_id(page_id)}/conversations", token=page_token, params={"platform": "instagram", "limit": "1", "fields": "id"})
        except MetaError as exc:
            if exc.reason in ("permission", "refused"):
                return False
            raise
        return True

    def authorize_url(self, *, state: str, redirect_uri: str) -> str:
        query = {"client_id": self.app_id, "redirect_uri": redirect_uri, "state": state, "config_id": self._config_id, "response_type": "code", "override_default_response_type": "true"}
        return f"{DIALOG_BASE}/{self._version}/dialog/oauth?{urllib.parse.urlencode(query)}"

    def profile(self, igsid: str, page_token: str) -> tuple[str, str]:
        """(name, username) of a person who wrote to the business; either may be empty."""
        body = self._call("profile", "GET", _id(igsid), token=page_token, params={"fields": "name,username"})
        return str(body.get("name") or "")[:200], str(body.get("username") or "")[:40]

    def send_text(self, page_token: str, igsid: str, text: str) -> str:
        """Sends one text and returns Meta's message id. A success without an id is reported as `unreachable`: Meta may have the message, so it is never sent again."""
        body = self._call("send", "POST", "me/messages", token=page_token, body_json={"recipient": {"id": _id(igsid)}, "message": {"text": text}})
        mid = body.get("message_id")
        if not isinstance(mid, str) or not 0 < len(mid) <= 600:
            raise MetaError("unreachable", "no_message_id")
        return mid


def account_of(item: Any) -> InstagramAccount | None:
    if not isinstance(item, dict):
        return None
    linked = item.get("instagram_business_account")
    page_id, token = str(item.get("id") or ""), item.get("access_token")
    if not isinstance(linked, dict) or not re.fullmatch(r"[0-9]{1,32}", page_id) or not isinstance(token, str) or not token:
        return None
    ig_id, username = str(linked.get("id") or ""), str(linked.get("username") or "")
    if not re.fullmatch(r"[0-9]{1,32}", ig_id):
        return None
    tasks = item.get("tasks")
    page = MetaPageAccess(page_id, " ".join(str(item.get("name") or "").split())[:200] or page_id, token, frozenset(str(t) for t in tasks) if isinstance(tasks, list) else frozenset())
    return InstagramAccount(ig_id, username if USERNAME.fullmatch(username) else "", page)


class FakeInstagramGraph(FakeMetaGraph):
    """The in-memory Meta (development and tests): one invented professional account on the invented Page. Every value is invented."""

    def __init__(self, app_id: str = FAKE_APP_ID) -> None:
        super().__init__(app_id)
        self.scopes = set(REQUIRED_PERMISSIONS)
        self.my_accounts: list[InstagramAccount] = [InstagramAccount("170000000000001", "invented.sample.shop", self.my_pages[0])]
        self.profiles: dict[str, tuple[str, str]] = {}
        self.no_message_access: set[str] = set()
        self.sent: list[tuple[str, str]] = []

    def accounts(self, user_token: str) -> list[InstagramAccount]:
        self._step("accounts")
        return [a for a in self.my_accounts if a.page.id not in self.unlisted]

    def account_by_page_id(self, page_id: str, user_token: str) -> InstagramAccount | None:
        self._step("account_by_page_id")
        return next((InstagramAccount(a.ig_id, a.username, MetaPageAccess(a.page.id, a.page.name, a.page.token)) for a in self.my_accounts if a.page.id == page_id), None)

    def messages_readable(self, page_id: str, page_token: str) -> bool:
        self._step("messages_readable")
        self._page_token(page_id, page_token)
        return page_id not in self.no_message_access

    def profile(self, igsid: str, page_token: str) -> tuple[str, str]:
        self._step("profile")
        return self.profiles.get(igsid, ("", ""))

    def send_text(self, page_token: str, igsid: str, text: str) -> str:
        self._step("send_text")
        if not any(p.token == page_token for p in self.my_pages):
            raise MetaError("token", "http=400 code=190")
        self.sent.append((igsid, text))
        return f"fake-mid-out-{len(self.sent)}"
