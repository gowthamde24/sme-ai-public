# ruff: noqa: E501
"""What a demo business WOULD have sent (998898, school messages): the simulated messages of one campaign or one marks / absent batch. Owner, Admin and Sales
read it; a campaign message carries its text, a marks / report / absent one never does (only kind, language, person, time). Nothing here sends anything."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict

SimKind = Literal["payment_due", "delivery_update", "fee_due", "event", "exam", "holiday", "offer", "ptm", "info", "marks", "report_ready", "absent"]


class SimulationOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: uuid.UUID
    kind: SimKind
    contact_id: uuid.UUID | None = None
    contact_name: str | None = None
    language: str | None = None
    text: str | None = None   # null for marks, report_ready and absent: the platform never keeps those words
    made_at: datetime


class SimulationsOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[SimulationOut]


class SimulationReader(Protocol):
    def simulations(self, token: str, tenant_id: uuid.UUID, campaign_id: uuid.UUID | None, batch_id: uuid.UUID | None) -> list[dict[str, Any]]: ...


def read(rpc: Any, token: str, tenant_id: uuid.UUID, campaign_id: uuid.UUID | None, batch_id: uuid.UUID | None) -> list[dict[str, Any]]:
    out = rpc.call(token, "message_simulations_list", {"p_tenant_id": str(tenant_id), "p_campaign_id": str(campaign_id) if campaign_id else None, "p_batch_id": str(batch_id) if batch_id else None})
    return [r for r in out if isinstance(r, dict)] if isinstance(out, list) else []
