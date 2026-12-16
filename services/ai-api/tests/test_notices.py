"""The notice board's door (docs/contracts/notices.md): staff write and end notices, the sign-in page and every member read the live ones. The database decides who may write and what is live (pgTAP); this
tests the door: shapes, the refusals, no sign-in for the public read, and that nothing but staff text goes out."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from app.notices.service import NoticeIn, NoticeService
from tests.fakes import TENANT_A, TENANT_B, auth, make_client

NOW = datetime.now(UTC)


class Repo:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.staff = True

    def _need_staff(self) -> None:
        if not self.staff:
            from app.admin.service import NotStaffError

            raise NotStaffError("SM941")

    def list(self, token: str) -> dict[str, Any]:
        self._need_staff()
        return {"items": []}

    def create(self, token: str, body: NoticeIn) -> dict[str, Any]:
        self._need_staff()
        self.calls.append(("create", body))
        return {"id": str(uuid.uuid4()), "kind": body.kind, "audience": body.audience, "starts_at": body.starts_at.isoformat(), "ends_at": body.ends_at.isoformat(), "state": "live",
                "text": {k: v for k, v in body.text.model_dump().items() if v}, "created_at": NOW.isoformat()}

    def end(self, token: str, notice_id: uuid.UUID) -> dict[str, Any]:
        self._need_staff()
        self.calls.append(("end", notice_id))
        return {"id": str(notice_id), "kind": "info", "audience": "all", "starts_at": NOW.isoformat(), "ends_at": NOW.isoformat(), "state": "ended", "text": {"en": "x y z"}, "created_at": NOW.isoformat()}

    def public(self) -> dict[str, Any]:
        self.calls.append(("public", None))
        return {"items": [{"id": str(uuid.uuid4()), "kind": "maintenance", "ends_at": (NOW + timedelta(hours=1)).isoformat(), "text": {"en": "Planned maintenance tonight"}}]}

    def tenant(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self.calls.append(("tenant", tenant_id))
        return {"items": []}


def world() -> tuple[Any, Repo]:
    repo = Repo()
    client, _ = make_client(notices=NoticeService(repo))
    return client, repo


def body(**kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {"kind": "maintenance", "audience": "all", "starts_at": (NOW + timedelta(hours=1)).isoformat(), "ends_at": (NOW + timedelta(hours=2)).isoformat(), "text": {"en": "Planned maintenance tonight", "te": ""}}
    base.update(kw)
    return base


def test_the_sign_in_page_reads_the_live_notices_with_no_sign_in_and_a_short_cache() -> None:
    client, _ = world()
    got = client.get("/v1/public/notices")
    assert got.status_code == 200 and got.json()["items"][0]["kind"] == "maintenance" and "max-age=15" in got.headers["cache-control"]
    assert set(got.json()["items"][0]) == {"id", "kind", "ends_at", "text"}, "nothing but what a banner needs"


def test_a_member_reads_their_own_workspaces_notices_and_a_stranger_gets_the_plain_404() -> None:
    client, repo = world()
    assert client.get(f"/v1/tenants/{TENANT_A.id}/notices", headers=auth("a_viewer")).status_code == 200 and ("tenant", TENANT_A.id) in repo.calls
    assert client.get(f"/v1/tenants/{TENANT_A.id}/notices").status_code == 401
    assert client.get(f"/v1/tenants/{TENANT_B.id}/notices", headers=auth("a_owner")).status_code == 404


def test_staff_write_a_notice_blank_translations_are_dropped_and_it_is_created() -> None:
    client, repo = world()
    got = client.post("/v1/admin/notices", json=body(), headers=auth("a_owner"))
    assert got.status_code == 201, got.text
    kind, sent = repo.calls[0]
    assert kind == "create" and sent.text.te is None and got.json()["text"] == {"en": "Planned maintenance tonight"}


def test_a_notice_that_breaks_the_rules_is_refused_before_the_database() -> None:
    client, repo = world()
    bad = [
        body(kind="alarm"), body(audience="everyone"),
        body(ends_at=(NOW + timedelta(days=40)).isoformat()),   # longer than 30 days
        body(starts_at=(NOW + timedelta(hours=3)).isoformat()),   # ends before it starts
        body(starts_at=(NOW - timedelta(hours=3)).isoformat(), ends_at=(NOW - timedelta(hours=1)).isoformat()),   # already over
        body(audience="selected"), body(audience="all", tenant_ids=[str(uuid.uuid4())]),
        body(text={"en": "no"}), body(text={"en": "x" * 301}), body(text={}),
        body(starts_at="2026-12-20T10:00:00", ends_at="2026-12-20T11:00:00"),   # no time zone
        {**body(), "title": "extra"},
    ]
    for one in bad:
        assert client.post("/v1/admin/notices", json=one, headers=auth("a_owner")).status_code == 422, one
    assert repo.calls == []


def test_someone_who_is_not_staff_is_refused_with_the_consoles_own_code_and_no_sign_in_is_401() -> None:
    client, repo = world()
    repo.staff = False
    answers = [client.get("/v1/admin/notices", headers=auth("a_owner")), client.post("/v1/admin/notices", json=body(), headers=auth("a_owner")), client.post(f"/v1/admin/notices/{uuid.uuid4()}/end", headers=auth("a_owner"))]
    for got in answers:
        assert got.status_code == 403 and got.json()["error"]["code"] == "not_staff"
    assert client.get("/v1/admin/notices").status_code == 401 and repo.calls == []


def test_end_now_ends_it_and_a_bad_id_is_422() -> None:
    client, repo = world()
    nid = uuid.uuid4()
    assert client.post(f"/v1/admin/notices/{nid}/end", headers=auth("a_owner")).json()["state"] == "ended" and ("end", nid) in repo.calls
    assert client.post("/v1/admin/notices/not-an-id/end", headers=auth("a_owner")).status_code == 422


def test_without_the_service_every_notice_route_is_404() -> None:
    client, _ = make_client()
    assert client.get("/v1/public/notices").status_code == 404 and client.get("/v1/admin/notices", headers=auth("a_owner")).status_code == 404
