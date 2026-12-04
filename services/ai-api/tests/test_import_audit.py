"""The consent and duplicate audit of every way a list of people gets into a workspace (connectors v2 item 2, 5 Dec 2026; reports/import-audit-5dec.md). One section per path:

  A  POST leads/import (+ preview)            the older row-by-row import
  B  POST lead-imports (file, paste, vCard, sheet)   the Files card
  C  POST imports/spreadsheet (customers)     the owner's spreadsheet import (goes through A's commit)
  D  the assistant's file import (photo, scan, handwriting, any list)

What is proven here is what the API decides, with fakes. What the DATABASE decides (consent states, duplicate keys, the call gate) is in the pgTAP tests the report names. The rule these tests hold:
a LIST never counts as "the person enquired" (the call-back proof counts a live source word as one), and a name or number the reader was not sure of is never added on its own."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from typing import Any

import pytest

from app.crm.models import LIVE_SOURCE_WORDS
from app.lead_sources.models import IMPORT_TAGS
from app.leads.models import NEUTRAL_IMPORT_SOURCE, without_live_sources
from tests.fakes import FakeLeadsRepository, auth
from tests.test_aw_files import cards_of
from tests.test_aw_files_read import fid, png
from tests.test_dr_lead_sources import T, import_body, world
from tests.test_import_v2 import turn
from tests.test_import_v2 import world as assistant_world
from tests.test_integrations_routes import JOB, World, confirm, preview
from tests.test_integrations_routes import S as SPREADSHEET
from tests.test_leads_routes import Env

LIVE_WORDS = sorted(LIVE_SOURCE_WORDS)


# ============================================================================ the rule itself
def test_every_word_the_call_back_proof_counts_is_a_live_word_and_no_list_word_is() -> None:
    sql_words = {"website_form", "meta_lead_ads", "google_ads", "indiamart", "justdial", "99acres", "magicbricks", "housing", "sulekha", "tradeindia", "email_forward", "click_to_whatsapp"}   # app.call_back_proof, supabase/migrations/20261231993200
    assert sql_words <= LIVE_SOURCE_WORDS, "a word the database counts as an enquiry is missing from the list an import must not claim"
    assert not set(IMPORT_TAGS) & LIVE_SOURCE_WORDS and NEUTRAL_IMPORT_SOURCE in IMPORT_TAGS


def test_the_helper_makes_only_live_words_neutral_whatever_the_spelling_and_copies_the_rows() -> None:
    rows: list[dict[str, Any]] = [{"source": "Website Form"}, {"source": " META-lead-ads "}, {"source": "99acres"}, {"source": "Facebook ad"}, {"source": "walk-in"}, {"source": None}, {}, {"source": 5}]
    out = without_live_sources(rows)
    assert [r.get("source") for r in out] == [NEUTRAL_IMPORT_SOURCE] * 3 + ["Facebook ad", "walk-in", None, None, 5]
    assert rows[0]["source"] == "Website Form", "the caller's rows are not changed"


# ============================================================================ A: leads/import
def spy(leads: FakeLeadsRepository) -> list[list[dict[str, Any]]]:
    seen: list[list[dict[str, Any]]] = []
    real = leads.import_leads

    def spying(token: str, tenant_id: uuid.UUID, batch_id: uuid.UUID, rows: list[dict[str, Any]], **kw: Any) -> Any:
        seen.append([dict(r) for r in rows])
        return real(token, tenant_id, batch_id, rows, **kw)

    leads.import_leads = spying   # type: ignore[method-assign]
    return seen


@pytest.mark.parametrize("path", ["leads/import/preview", "leads/import"])
def test_A_a_row_cannot_claim_a_live_source_and_no_consent_goes_with_the_rows(path: str) -> None:
    env = Env()
    seen = spy(env.leads)
    body = {"batch_id": str(uuid.uuid4()), "rows": [{"company_name": "Test Co", "contact_name": "Asha", "contact_phone": "9876543210", "source": "website_form"}, {"company_name": "Other Co", "source": "walk-in"}]}
    res = env.client.post(f"{env.base_url()}/{path}", json=body, headers=auth("a_owner"))
    assert res.status_code in (200, 201), res.text
    assert [r["source"] for r in seen[0]] == [NEUTRAL_IMPORT_SOURCE, "walk-in"]
    assert not any("consent" in k for r in seen[0] for k in r), "this path never sends a consent: the contact stays 'unknown' (pgTAP 28 F/G)"
    assert "consent" not in json.dumps(res.json()).lower() or "consent_state" not in res.text


# ============================================================================ B: lead-imports
@pytest.mark.parametrize("word", LIVE_WORDS)
@pytest.mark.parametrize("path", ["/lead-imports", "/lead-imports/preview"])
def test_B_a_file_import_of_a_real_workspace_cannot_carry_a_live_source_tag(word: str, path: str) -> None:
    """The database decides (lead_intake_apply); the API passes its refusal on as a 422 and nothing is stored. The fake repository models the rule."""
    client, repo, _ = world()
    body = import_body(source=word, **({"import_id": str(uuid.uuid4())} if path == "/lead-imports" else {}))
    res = client.post(T + path, json=body, headers=auth("a_owner"))
    assert res.status_code == 422, (word, res.text)
    assert repo.contacts == {} and repo.parts == {}, "nothing was stored"


def test_B_a_demo_or_trial_workspace_with_its_real_data_gate_closed_may_tag_its_invented_leads_as_it_likes() -> None:
    client, repo, _ = world(gate_closed=True)
    res = client.post(T + "/lead-imports", json={**import_body(source="meta_lead_ads"), "import_id": str(uuid.uuid4())}, headers=auth("a_owner"))
    assert res.status_code == 201 and res.json()["source"] == "meta_lead_ads", res.text


@pytest.mark.parametrize("tag", IMPORT_TAGS)
def test_B_the_list_tags_still_work_and_the_default_is_unchanged(tag: str) -> None:
    client, repo, _ = world()
    res = client.post(T + "/lead-imports", json={**import_body(source=tag), "import_id": str(uuid.uuid4())}, headers=auth("a_owner"))
    assert res.status_code == 201 and res.json()["source"] == tag and {c["tag"] for c in repo.contacts.values()} == {tag}
    default = client.post(T + "/lead-imports", json={**import_body(), "import_id": str(uuid.uuid4())}, headers=auth("a_owner"))
    assert default.json()["source"] == "excel_upload"


def test_B_without_a_consent_the_contacts_are_stored_but_marked_for_no_message_and_a_sales_member_cannot_confirm_for_the_owner() -> None:
    client, repo, _ = world()
    kept = client.post(T + "/lead-imports", json={**import_body(), "import_id": str(uuid.uuid4()), "consent_choice": "keep_only"}, headers=auth("a_owner"))
    assert kept.status_code == 201 and kept.json()["consent_id"] is None and all(c["consent"] is None for c in repo.contacts.values())
    asked = client.post(T + "/lead-imports", json={**import_body(), "import_id": str(uuid.uuid4()), "consent_choice": "asked"}, headers=auth("a_sales"))
    assert asked.status_code == 403 and asked.json()["error"]["code"] == "consent_needs_owner"


# ============================================================================ C: spreadsheet import of customers
CUSTOMERS_WITH_SOURCE = b"Party Name,Mobile,Email,City,Lead source\nRavi Silks,9876543210,,Hyderabad,website_form\nLakshmi Sarees,,l@example.test,Guntur,Referral\n"


def test_C_a_customers_file_cannot_claim_a_live_source_in_the_preview_or_the_import_and_never_carries_consent() -> None:
    leads = FakeLeadsRepository()
    w = World(leads=leads)
    seen = spy(leads)
    assert preview(w, CUSTOMERS_WITH_SOURCE).status_code == 200
    assert confirm(w, CUSTOMERS_WITH_SOURCE).status_code == 200
    assert len(seen) == 2, "one dry run, one real run"
    for rows in seen:
        sources = {r.get("contact_name") or r.get("company_name"): r.get("source") for r in rows}
        assert sources["Ravi Silks"] in (NEUTRAL_IMPORT_SOURCE, None) and sources["Lakshmi Sarees"] == "Referral", sources
        assert not any("consent" in k for r in rows for k in r), "this path never sends a consent"
    assert SPREADSHEET and JOB


def test_C_the_plain_customers_file_still_imports_with_the_default_source() -> None:
    leads = FakeLeadsRepository()
    w = World(leads=leads)
    seen = spy(leads)
    preview(w)
    assert confirm(w).status_code == 200 and {r["source"] for rows in seen for r in rows} == {"Spreadsheet import"}


# ============================================================================ D: the assistant's file import
def test_D_a_handwritten_page_adds_nobody_until_the_owner_ticks_the_row() -> None:
    client, _ = assistant_world(None, {"text": "Ravi Kumar 98765 43210\nAnita Devi 91234 56789\n"})
    cards = cards_of(turn(client, "add these", [fid(client, "list.png", png(), "image/png")]))
    rows = cards[0]["rows"]
    assert rows and all(r["include"] is False for r in rows), "every cell of a handwritten page is unsure: nobody is added on its own"
    assert cards[0]["counts"]["included"] == 0 and cards[0]["counts"]["unsure"] == cards[0]["counts"]["rows"]


def test_D_a_photo_with_one_doubtful_name_leaves_only_that_row_out() -> None:
    from tests.test_aw_files_read import FakeLocal

    client, _ = assistant_world(FakeLocal(ocr="Rav1 Kumar 98765 43210\nMeena Devi 98480 12345\n"))
    cards = cards_of(turn(client, "add these", [fid(client, "list.png", png("Ravi"), "image/png")]))
    by_name = {r["cells"]["name"]["value"]: r for r in cards[0]["rows"]}
    assert by_name["Rav1 Kumar"]["include"] is False and by_name["Rav1 Kumar"]["cells"]["name"]["unsure"] is True
    assert by_name["Meena Devi"]["include"] is True, "a clean row is added as before"


def test_D_a_typed_file_is_unchanged_nobody_is_unsure() -> None:
    from tests.test_import_v2 import preview_of

    client, _ = assistant_world()
    card = preview_of(client)
    assert card["counts"]["unsure"] == 0 and card["counts"]["included"] == 1


# ============================================================================ a lead made by hand or by the API: only an Owner or an Admin may claim a live source
@pytest.mark.parametrize("word", ["website_form", "Meta Lead Ads", "indiamart", "justdial", "click_to_whatsapp"])
def test_a_sales_member_cannot_make_a_lead_with_a_live_source_but_an_owner_can_and_free_words_are_fine(word: str) -> None:
    env = Env()
    base = env.base_url()
    made = env.client.post(f"{base}/leads", json={"id": str(uuid.uuid4()), "source": word}, headers=auth("a_sales"))
    assert made.status_code == 422, (word, made.text)
    ok = env.client.post(f"{base}/leads", json={"id": str(uuid.uuid4()), "source": "walk-in"}, headers=auth("a_sales"))
    assert ok.status_code == 201, ok.text
    changed = env.client.patch(f"{base}/leads/{ok.json()['id']}", json={"source": word}, headers=auth("a_sales"))
    assert changed.status_code == 422, (word, changed.text)
    owner = env.client.post(f"{base}/leads", json={"id": str(uuid.uuid4()), "source": word}, headers=auth("a_owner"))
    assert owner.status_code == 201, (word, owner.text)   # the owner-run IndiaMART pull writes "IndiaMART" this way


# ============================================================================ the undo of the older import and the keys that travel with the rows (migration 997800)
def test_A_the_older_import_can_be_undone_by_an_owner_or_an_admin_once() -> None:
    env = Env()
    base = env.base_url()
    batch = uuid.uuid4()
    rows = [{"company_name": "Acme", "contact_name": "Asha", "contact_phone": "9876543210"}, {"company_name": "Bina Co", "contact_name": "Bina", "contact_phone": "9876543211"}, {"company_name": "Only Co"}]
    assert env.client.post(f"{base}/leads/import", json={"batch_id": str(batch), "rows": rows}, headers=auth("a_owner")).status_code == 201
    for user in ("a_sales", "a_viewer"):
        assert env.client.post(f"{base}/leads/import/{batch}/undo", headers=auth(user)).status_code == 403, user
    assert env.client.post(f"{base}/leads/import/{batch}/undo").status_code == 401
    assert env.client.post(f"{base}/leads/import/not-a-uuid/undo", headers=auth("a_owner")).status_code == 404
    first = env.client.post(f"{base}/leads/import/{batch}/undo", headers=auth("a_admin"))
    assert first.status_code == 200 and first.json() == {"archived": 2, "kept": 0, "already_undone": 0}
    second = env.client.post(f"{base}/leads/import/{batch}/undo", headers=auth("a_owner"))
    assert second.json() == {"archived": 0, "kept": 0, "already_undone": 2}


def test_C_the_customers_spreadsheet_import_can_be_undone_by_its_job_and_other_kinds_cannot() -> None:
    leads = FakeLeadsRepository()
    w = World(leads=leads)
    assert preview(w).status_code == 200 and confirm(w).status_code == 200
    undo = w.client.post(f"{SPREADSHEET}/{JOB}/undo", headers=auth("a_owner"))
    assert undo.status_code == 200 and undo.json()["archived"] == 2 and leads.calls.count("import_batches_undo") == 1, undo.text
    assert w.client.post(f"{SPREADSHEET}/{JOB}/undo", headers=auth("a_sales")).status_code == 403
    assert w.client.post(f"{SPREADSHEET}/{uuid.uuid4()}/undo", headers=auth("a_owner")).status_code == 404


def test_C_the_keys_of_a_new_person_travel_with_the_row_so_the_database_records_them_in_the_same_step() -> None:
    from tests.fakes import make_client
    from tests.suppression_fakes import RING, FakeSuppression

    leads = FakeLeadsRepository()
    client, _ = make_client(leads=leads, suppression=FakeSuppression(), key_ring=RING)
    seen = spy(leads)
    body = {"batch_id": str(uuid.uuid4()), "rows": [{"company_name": "Acme", "contact_name": "Asha", "contact_email": "asha@example.test", "contact_phone": "9876543210"}, {"company_name": "No Contact"}]}
    base = f"/v1/tenants/{Env().base_url().rsplit('/', 1)[-1]}"
    assert client.post(f"{base}/leads/import", json=body, headers=auth("a_owner")).status_code == 201
    first, second = seen[-1][0], seen[-1][1]
    assert first["contact_keys"]["version"] == 1 and len(first["contact_keys"]["phone"]) == 64 and len(first["contact_keys"]["email"]) == 64
    assert "asha@example.test" not in json.dumps(first["contact_keys"]) and "9876543210" not in json.dumps(first["contact_keys"]), "only keyed hashes, never the identifier"
    assert "contact_keys" not in second, "a row with nobody to key is sent as it was"


def test_C_without_a_key_ring_the_rows_go_as_they_were() -> None:
    env = Env()
    seen = spy(env.leads)
    body = {"batch_id": str(uuid.uuid4()), "rows": [{"company_name": "Acme", "contact_phone": "9876543210"}]}
    assert env.client.post(f"{env.base_url()}/leads/import", json=body, headers=auth("a_owner")).status_code == 201
    assert "contact_keys" not in seen[-1][0]
