"""Results into a Google Sheet WITHOUT a script (app/crm_push/sheets_write.py): a fake Google that keeps a real little sheet, the token it is given, the words a failure becomes, and the card that is hidden
until the key exists. Nothing here touches the real Google (PROVIDER-WAITING for the key)."""

# ruff: noqa: E501

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import unquote

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import SecretStr

from app.config import Settings
from app.crm_push.adapters.base import Outcome
from app.crm_push.adapters.sheets import GoogleSheets
from app.crm_push.registry import build_registry, describe
from app.crm_push.service import CrmPush
from app.crm_push.sheets_write import OAUTH_ENDPOINT, SCOPE, SheetWriter, column_letters, quoted
from app.crm_push.transport import Answer
from app.workspace_secrets import FakeSecretStore
from tests.fakes import auth, make_client
from tests.test_crm_push import BASE, MAPS, FakeRepo, call_record, ok

_PRIVATE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = _PRIVATE.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
PUBLIC_PEM = _PRIVATE.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
ACCOUNT = "stack19-sheets@our-project.iam.gserviceaccount.com"
KEY_JSON = json.dumps({"type": "service_account", "client_email": ACCOUNT, "private_key": PEM})
LINK = "https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBcDe/edit#gid=0"
SHEET_ID = "1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-aBcDe"
API = f"https://sheets.googleapis.com/v4/spreadsheets/{SHEET_ID}"


class FakeGoogle:
    """The token endpoint and the Sheets API, with one sheet in it: tabs, rows, who may do what. Records every call."""

    def __init__(self, tabs: dict[str, list[list[str]]] | None = None, *, editor: bool = True, shared: bool = True, token_status: int = 200) -> None:
        self.tabs = tabs if tabs is not None else {"Leads": []}
        self.ids = {title: n for n, title in enumerate(self.tabs)}
        self.editor, self.shared, self.token_status = editor, shared, token_status
        self.calls: list[dict[str, Any]] = []
        self.append_failure: Answer | None = None
        self.ref_read_failure: Answer | None = None

    def request(self, method: str, url: str, *, headers: dict[str, str] | None = None, json_body: Any = None, form: dict[str, str] | None = None, query: dict[str, str] | None = None) -> Answer:
        self.calls.append({"method": method, "url": url, "headers": headers or {}, "json": json_body, "form": form, "query": query or {}})
        if url == OAUTH_ENDPOINT:
            return Answer(status=self.token_status, body={"access_token": "tok-1"} if self.token_status == 200 else {"error": "invalid_grant"})
        if (headers or {}).get("Authorization") != "Bearer tok-1":
            return Answer(status=401)
        if not url.startswith(API):
            return Answer(status=404)
        if not self.shared:
            return Answer(status=403)
        rest = url[len(API):]
        if rest == "":
            return ok({"sheets": [{"properties": {"sheetId": self.ids[t], "title": t}} for t in self.tabs]})
        m = re.fullmatch(r"/values/(.+?)(:append)?(\?.*)?", rest)
        assert m, rest
        target = unquote(m.group(1))
        tab_m = re.fullmatch(r"'((?:[^']|'')+)'(?:!(.+))?", target)
        assert tab_m, target
        tab, cells = tab_m.group(1).replace("''", "'"), tab_m.group(2)
        rows = self.tabs[tab]
        if method == "GET" and cells == "1:1":
            return ok({"values": [rows[0]]} if rows else {"range": "x"})
        if method == "GET":
            col_m = re.fullmatch(r"([A-Z]+)2:([A-Z]+)\d+", cells or "")
            assert col_m
            if self.ref_read_failure is not None:
                return self.ref_read_failure
            idx = sum((ord(ch) - 64) * 26 ** i for i, ch in enumerate(reversed(col_m.group(1)))) - 1
            col = [r[idx] if idx < len(r) else "" for r in rows[1:]]
            return ok({"values": [col]} if col else {"range": "x"})
        if not self.editor:
            return Answer(status=403)
        if method == "PUT":
            assert cells and cells.startswith("A1:") and (query or {}) == {} and "valueInputOption=RAW" in (m.group(3) or "")
            if rows:
                rows[0] = json_body["values"][0]
            else:
                rows.append(json_body["values"][0])
            return ok({"updatedCells": len(json_body["values"][0])})
        assert method == "POST" and m.group(2) and "valueInputOption=RAW" in (m.group(3) or "") and "insertDataOption=INSERT_ROWS" in (m.group(3) or "")
        if self.append_failure is not None:
            return self.append_failure
        rows.append(json_body["values"][0])
        return ok({"updates": {"updatedRows": 1}})

    def seen(self, method: str, fragment: str = "") -> list[dict[str, Any]]:
        return [c for c in self.calls if c["method"] == method and fragment in c["url"]]


def push(writer: SheetWriter, google: FakeGoogle, rec: Any = None, mapping: dict[str, str] | None = None, link: str = LINK) -> Outcome:
    adapter = GoogleSheets(writer)
    return adapter.push(google, {"sheet_link": link}, {}, MAPS["google_sheets"] if mapping is None else mapping, rec or call_record())


def writer() -> SheetWriter:
    w = SheetWriter.from_key(KEY_JSON)
    assert w is not None
    return w


# ============================================================================ the key
def test_only_a_service_account_key_file_turns_the_feature_on_and_it_never_shows_itself() -> None:
    assert SheetWriter.from_key(None) is None and SheetWriter.from_key("") is None and SheetWriter.from_key("not json") is None
    assert SheetWriter.from_key(json.dumps({"type": "authorized_user", "client_email": ACCOUNT, "private_key": PEM})) is None
    assert SheetWriter.from_key(json.dumps({"type": "service_account", "client_email": "x@gmail.com", "private_key": PEM})) is None
    w = writer()
    assert w.address == ACCOUNT and "BEGIN" not in repr(w) and PEM not in repr(w) and "redacted" in repr(w)


def test_the_token_asks_for_the_write_scope_for_our_account_and_is_signed_with_our_key_and_kept_for_the_next_row() -> None:
    google, w = FakeGoogle(), writer()
    assert push(w, google).word == "appended"
    token_calls = google.seen("POST", "oauth2.googleapis.com")
    assert len(token_calls) == 1 and token_calls[0]["form"]["grant_type"] == "urn:ietf:params:oauth:grant-type:jwt-bearer"
    claims = jwt.decode(token_calls[0]["form"]["assertion"], PUBLIC_PEM, algorithms=["RS256"], audience=OAUTH_ENDPOINT)
    assert claims["iss"] == ACCOUNT and claims["scope"] == SCOPE == "https://www.googleapis.com/auth/spreadsheets" and claims["exp"] - claims["iat"] <= 3600
    assert push(w, google, call_record(event_id="evt_two")).word == "appended"
    assert len(google.seen("POST", "oauth2.googleapis.com")) == 1, "the token is reused while it lives"


# ============================================================================ the address
def test_the_address_must_be_a_google_sheet_with_a_file_id_and_a_published_link_cannot_be_shared() -> None:
    assert SheetWriter.check_link(LINK) is None and SheetWriter.check_link(f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit?gid=5") is None
    for bad in ("", "nonsense", "http://docs.google.com/spreadsheets/d/" + SHEET_ID, "https://evil.example.com/spreadsheets/d/" + SHEET_ID, "https://docs.google.com/document/d/" + SHEET_ID,
                "https://docs.google.com/spreadsheets/d/e/2PACX-1vAbCdEf/pubhtml"):
        assert SheetWriter.check_link(bad) == "config", bad
    assert GoogleSheets(writer()).check({"sheet_link": LINK}, {}) is None and GoogleSheets(writer()).check({"sheet_link": "nope"}, {}) == "config"


# ============================================================================ writing
def test_an_empty_sheet_gets_its_header_and_the_row_and_a_formula_stays_text() -> None:
    google = FakeGoogle({"Leads": []})
    rec = call_record(name="=HYPERLINK(\"http://evil\")")
    assert push(writer(), google, rec).word == "appended"
    header, row = google.tabs["Leads"][0], google.tabs["Leads"][1]
    assert {"Name", "Phone", "Stack19 ref"} <= set(header) and len(header) == len(row)
    assert dict(zip(header, row, strict=True))["Stack19 ref"] == "evt_abc" and dict(zip(header, row, strict=True))["Name"].startswith("=HYPERLINK")
    for call in google.seen("POST", ":append") + google.seen("PUT", "/values/"):
        assert "valueInputOption=RAW" in call["url"], "RAW: a value is stored as typed, never run as a formula"


def test_the_same_event_is_one_row_even_when_it_is_sent_twice_and_a_new_event_is_a_new_row() -> None:
    google, w = FakeGoogle({"Leads": []}), writer()
    assert push(w, google).word == "appended"
    assert push(w, google).word == "skipped"
    assert len(google.tabs["Leads"]) == 2, "header + one row"
    assert push(w, google, call_record(event_id="evt_other")).word == "appended"
    assert len(google.tabs["Leads"]) == 3


def test_a_missing_column_is_added_to_the_header_and_existing_columns_keep_their_place() -> None:
    google = FakeGoogle({"Leads": [["Phone", "Name"], ["+91 1", "Old"]]})
    assert push(writer(), google).word == "appended"
    header = google.tabs["Leads"][0]
    assert header[:2] == ["Phone", "Name"] and "Stack19 ref" in header and len(google.tabs["Leads"]) == 3
    row = dict(zip(header, google.tabs["Leads"][2], strict=False))
    assert row["Phone"] == "+919800000001" and row["Name"] == "Asha Reddy"


def test_the_tab_from_the_address_is_used_and_a_tab_name_with_quotes_and_spaces_is_quoted() -> None:
    google = FakeGoogle({"Other": [], "Asha's leads": []})
    google.ids = {"Other": 100, "Asha's leads": 555}
    assert push(writer(), google, link=LINK.replace("gid=0", "gid=555")).word == "appended"
    assert google.tabs["Other"] == [] and len(google.tabs["Asha's leads"]) == 2
    assert any("%27Asha%27%27s%20leads%27" in c["url"] for c in google.calls), "the quote in the name is doubled, the whole name is percent-encoded"
    assert quoted("My tab", "A1:C1") == "%27My%20tab%27%21A1%3AC1" and column_letters(1) == "A" and column_letters(26) == "Z" and column_letters(27) == "AA" and column_letters(52) == "AZ"
    gone = FakeGoogle({"Leads": []})
    assert push(writer(), gone, link=LINK.replace("gid=0", "gid=999")).word == "not_found"


def test_nothing_is_sent_for_a_record_with_no_one_in_it_or_for_an_address_that_is_not_ours_to_write() -> None:
    google = FakeGoogle()
    assert push(writer(), google, call_record(name="", phone="", email="")).word == "skipped" and google.calls == []
    assert push(writer(), google, link="https://example.com/x").word == "config" and google.calls == []


# ============================================================================ failures become closed words
@pytest.mark.parametrize(("make", "word"), [
    (lambda: FakeGoogle(shared=False), "auth"),                                     # not shared with our address
    (lambda: FakeGoogle(editor=False), "auth"),                                     # shared as Viewer: the first write says no
    (lambda: FakeGoogle(token_status=400), "auth"),                                 # our key was deleted
    (lambda: FakeGoogle(token_status=500), "server"),
])
def test_a_refusal_becomes_a_closed_word(make: Any, word: str) -> None:
    google = make()
    out = push(writer(), google)
    assert out.ok is False and out.word == word, out
    assert len(google.tabs["Leads"]) <= 1, "no data row was written (at most a header)"


def test_a_busy_google_is_retried_and_a_gone_sheet_is_not_found_and_a_hiccup_in_the_duplicate_check_never_loses_the_row() -> None:
    google = FakeGoogle()
    google.append_failure = Answer(status=429)
    out = push(writer(), google)
    assert (out.ok, out.word, out.retry) == (False, "rate_limited", True)
    google = FakeGoogle({"Leads": [["Name", "Stack19 ref"]]})
    google.ref_read_failure = Answer(status=500)
    assert push(writer(), google).word == "appended", "the check could not be made: the row is written, a lead is never lost"
    assert push(writer(), FakeGoogle(), mapping={}).word == "skipped", "a mapping with nothing in it writes nothing"
    google = FakeGoogle()
    google.shared = False
    google.ref_read_failure = None
    gone = Answer(status=404)
    assert GoogleSheets(writer()).test(type("H", (), {"request": lambda self, *a, **k: gone if "oauth" not in a[1] else ok({"access_token": "tok-1"})})(), {"sheet_link": LINK}, {}, {}).word == "not_found"


def test_a_key_that_is_not_a_usable_private_key_is_a_missing_secret_not_a_crash() -> None:
    bad = SheetWriter(ACCOUNT, "not a pem")
    out = GoogleSheets(bad).push(FakeGoogle(), {"sheet_link": LINK}, {}, MAPS["google_sheets"], call_record())
    assert (out.ok, out.word) == (False, "no_secret")


# ============================================================================ test it
def test_test_it_reads_the_sheet_and_writes_nothing() -> None:
    google = FakeGoogle({"Leads": [["Name"]]})
    out = GoogleSheets(writer()).test(google, {"sheet_link": LINK}, {}, {})
    assert out.ok and out.word == "skipped" and google.tabs["Leads"] == [["Name"]] and not google.seen("POST", ":append") and not google.seen("PUT")
    unshared = FakeGoogle(shared=False)
    assert GoogleSheets(writer()).test(unshared, {"sheet_link": LINK}, {}, {}).word == "auth"
    assert GoogleSheets(None).test(google, {"sheet_link": LINK}, {}, {}).word == "no_secret"


# ============================================================================ the card is hidden until the key exists
def settings_with(key: str | None) -> Settings:
    return Settings(google_sheets_service_account_key=SecretStr(key) if key else None)


def test_without_the_key_the_second_way_is_not_in_the_card_and_with_it_the_card_shows_the_address_and_the_steps() -> None:
    plain = build_registry(settings_with(None))["google_sheets"]
    assert plain.shared_address() is None and "shared" not in describe(plain, None)
    card = describe(build_registry(settings_with(KEY_JSON))["google_sheets"], None)
    assert card["shared"]["address"] == ACCOUNT and [c["key"] for c in card["shared"]["credentials"]] == ["sheet_link"] and "Editor" in " ".join(card["shared"]["setup_steps"])
    assert [c["key"] for c in card["credentials"]] == ["script_url", "word"], "the script way is unchanged"
    assert PEM not in json.dumps(card) and "private_key" not in json.dumps(card)


def world(settings: Settings) -> tuple[Any, FakeRepo, FakeSecretStore, FakeGoogle]:
    repo, store, google = FakeRepo(), FakeSecretStore(), FakeGoogle()
    client, _ = make_client(crm_push=CrmPush(repo, store, build_registry(settings), http=google))
    return client, repo, store, google


def test_the_save_route_takes_the_address_only_while_we_hold_the_key_and_the_address_is_kept_as_a_secret() -> None:
    link_body = {"credentials": {"sheet_link": LINK}}
    client, _, _, _ = world(settings_with(None))
    refused = client.put(f"{BASE}/google_sheets", json=link_body, headers=auth("a_owner"))
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "credentials_invalid"
    client, repo, store, google = world(settings_with(KEY_JSON))
    got = client.put(f"{BASE}/google_sheets", json=link_body, headers=auth("a_owner"))
    assert got.status_code == 200 and LINK not in got.text and PEM not in got.text
    assert LINK not in json.dumps(list(repo.conns.values()), default=str), "the address is in the secret store, not in the database"
    assert client.put(f"{BASE}/google_sheets", json={"credentials": {"sheet_link": "https://example.com/x"}}, headers=auth("a_owner")).status_code == 422
    assert client.put(f"{BASE}/google_sheets", json={"credentials": {"sheet_link": LINK, "word": "w"}}, headers=auth("a_owner")).status_code == 422, "one way or the other, never a mix"
    tested = client.post(f"{BASE}/google_sheets/test", headers=auth("a_owner"))
    assert tested.status_code == 200 and tested.json()["ok"] is True
    assert not google.seen("POST", ":append"), "pressing Test never writes a row"
    assert len(repo.conns) == 1


def test_the_script_way_still_works_beside_the_new_one() -> None:
    client, _, _, _ = world(settings_with(KEY_JSON))
    script = {"credentials": {"script_url": "https://script.google.com/macros/s/" + "A" * 40 + "/exec", "word": "w0rd"}}
    assert client.put(f"{BASE}/google_sheets", json=script, headers=auth("a_owner")).status_code == 200


def test_the_connection_says_which_way_it_uses_and_nothing_of_the_keys() -> None:
    client, repo, store, _ = world(settings_with(KEY_JSON))
    saved = client.put(f"{BASE}/google_sheets", json={"credentials": {"sheet_link": LINK}}, headers=auth("a_owner"))
    assert saved.json()["connection"]["config"] == {"way": "shared"} and LINK not in saved.text

    def card() -> dict[str, Any]:
        got = client.get(BASE, headers=auth("a_owner"))
        assert LINK not in got.text and "A" * 40 not in got.text
        found: dict[str, Any] = next(c for c in got.json()["items"] if c["type"] == "google_sheets")["connection"]
        return found

    assert card()["config"]["way"] == "shared"
    repo.conns["google_sheets"]["config"] = {}   # a row saved before the word was stored: worked out from the names of the stored keys, without a re-save
    assert card()["config"]["way"] == "shared" and repo.conns["google_sheets"]["config"] == {}, "told, not written"
    store.secrets.clear()   # unreadable keys: no word is made up
    assert "way" not in card()["config"]
    script = client.put(f"{BASE}/google_sheets", json={"credentials": {"script_url": "https://script.google.com/macros/s/" + "A" * 40 + "/exec", "word": "w0rd"}}, headers=auth("a_owner"))
    assert script.status_code == 200, script.text
    assert script.json()["connection"]["config"] == {"way": "script"} and card()["config"]["way"] == "script"
