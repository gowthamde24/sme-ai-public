"""The notice board's models, its database calls and its service (docs/contracts/notices.md). Plain text; staff-written; no customer data."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal, Protocol

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.admin.service import ERRORS as ADMIN_ERRORS
from app.rpc_base import RpcClient

Kind = Literal["info", "maintenance", "incident"]
Audience = Literal["all", "selected"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]
MAX_LENGTH = timedelta(days=30)


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoticeTextIn(_Out):
    en: Text
    te: Text | None = None
    hi: Text | None = None
    kn: Text | None = None

    @field_validator("te", "hi", "kn", mode="before")
    @classmethod
    def _blank_is_none(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v


class NoticeIn(_Out):
    kind: Kind
    audience: Audience
    tenant_ids: list[uuid.UUID] | None = Field(default=None, max_length=200)
    starts_at: datetime
    ends_at: datetime
    text: NoticeTextIn
    reason_text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = None

    @model_validator(mode="after")
    def _shape(self) -> NoticeIn:
        if self.starts_at.tzinfo is None or self.ends_at.tzinfo is None:
            raise ValueError("times need a time zone")
        if self.ends_at <= self.starts_at or self.ends_at - self.starts_at > MAX_LENGTH:
            raise ValueError("a notice is at most 30 days long")
        if self.ends_at <= datetime.now(UTC):
            raise ValueError("a notice cannot end in the past")
        if self.audience == "selected" and not self.tenant_ids:
            raise ValueError("choose at least one workspace")
        if self.audience == "all" and self.tenant_ids:
            raise ValueError("a notice for everyone names no workspace")
        return self


class NoticeOut(_Out):
    """What staff see: with its audience and its state."""

    id: uuid.UUID
    kind: Kind
    audience: Audience
    tenant_ids: list[uuid.UUID] | None = None
    starts_at: datetime
    ends_at: datetime
    state: Literal["scheduled", "live", "ended"]
    text: dict[str, str]
    created_at: datetime


class NoticesOut(_Out):
    items: list[NoticeOut]


class LiveNoticeOut(_Out):
    """What the app and the sign-in page see: only what is live now."""

    id: uuid.UUID
    kind: Kind
    ends_at: datetime
    text: dict[str, str]


class LiveNoticesOut(_Out):
    items: list[LiveNoticeOut]


class NoticeRepository(Protocol):
    def list(self, token: str) -> dict[str, Any]: ...
    def create(self, token: str, body: NoticeIn) -> dict[str, Any]: ...
    def end(self, token: str, notice_id: uuid.UUID) -> dict[str, Any]: ...
    def public(self) -> dict[str, Any]: ...
    def tenant(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...


class PostgrestNoticeRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: Any = None) -> None:
        self._anon_key = anon_key
        self._rpc = RpcClient(rest_url, anon_key, ADMIN_ERRORS, client=client)

    def list(self, token: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_notices_list", {})

    def create(self, token: str, body: NoticeIn) -> dict[str, Any]:
        text = {k: v for k, v in body.text.model_dump().items() if v}
        return self._rpc.object(token, "admin_notice_create", {
            "p_kind": body.kind, "p_audience": body.audience, "p_tenant_ids": [str(t) for t in body.tenant_ids] if body.tenant_ids else None,
            "p_starts_at": body.starts_at.isoformat(), "p_ends_at": body.ends_at.isoformat(), "p_text": text, "p_reason_text": body.reason_text or None})

    def end(self, token: str, notice_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "admin_notice_end", {"p_id": str(notice_id)})

    def public(self) -> dict[str, Any]:
        return self._rpc.object(self._anon_key, "public_notices", {})   # no sign-in: the project's anonymous key

    def tenant(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "tenant_notices", {"p_tenant": str(tenant_id)})


class NoticeService:
    def __init__(self, repo: NoticeRepository) -> None:
        self._repo = repo

    def list(self, token: str) -> NoticesOut:
        return NoticesOut.model_validate(self._repo.list(token))

    def create(self, token: str, body: NoticeIn) -> NoticeOut:
        return NoticeOut.model_validate(self._repo.create(token, body))

    def end(self, token: str, notice_id: uuid.UUID) -> NoticeOut:
        return NoticeOut.model_validate(self._repo.end(token, notice_id))

    def public(self) -> LiveNoticesOut:
        return LiveNoticesOut.model_validate(self._repo.public())

    def tenant(self, token: str, tenant_id: uuid.UUID) -> LiveNoticesOut:
        return LiveNoticesOut.model_validate(self._repo.tenant(token, tenant_id))
