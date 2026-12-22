"""Staff controls for real outbound calls (docs/contracts/admin-outbound.md; migration 998310). Models, database calls and the service. No customer data: counts, closed words and the platform's own switches."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Annotated, Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.admin.service import ERRORS as ADMIN_ERRORS
from app.rpc_base import RpcClient

Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CallsTodayOut(_Out):
    placed: int
    refused: int
    answered: int


class OutboundStateOut(_Out):
    mode: Literal["off", "sandbox", "live"] | None   # the API's own TELEPHONY_MODE (null: this API could not say)
    live_confirmed: bool | None                       # TELEPHONY_LIVE_CONFIRMED
    outbound_real: bool | None                        # OUTBOUND_REAL: the deployment kill switch (a settings release)
    outbound_enabled: bool | None                     # TELEPHONY_OUTBOUND
    controls_missing: bool = False                    # the one row of controls is gone: every live call is refused as paused until it is put back
    paused: bool                                      # the instant staff pause (no deploy); true when it cannot be read
    paused_reason: str | None
    paused_at: str | None
    daily_cap_default: int | None                     # outbound calls per workspace per day (every real outbound call row of the workspace today); null = NO platform cap, set on purpose by staff
    calls_today: CallsTodayOut                        # India day
    refusals_by_reason: dict[str, int]                # closed words (gate.REASONS), today
    abandoned_rate_24h: float | None                  # percent; null while there are too few answered calls
    complaints_paused_workspaces: int
    workspaces_with_outbound_on: int                  # own verified number and the accepted usage statement


class PauseIn(_Out):
    paused: bool
    reason: Reason
    # 18 Dec 2026 (S14): the typed word, checked here AND in the database. OPTIONAL for one release so the emergency brake is never down while web and
    # API are released one after the other (absent = the call as before); a later release makes it required.
    confirm: Literal["PAUSE", "RESUME"] | None = None

    @model_validator(mode="after")
    def _word_matches(self) -> PauseIn:
        if self.confirm is not None and self.confirm != ("PAUSE" if self.paused else "RESUME"):
            raise ValueError("type PAUSE to pause and RESUME to resume")
        return self


class PauseOut(_Out):
    paused: bool


class LimitsIn(_Out):
    daily_cap_default: int | None = Field(default=None, ge=1, le=10000)   # null = no platform cap
    reason: Reason


class LimitsOut(_Out):
    daily_cap_default: int | None


class OutboundRepository(Protocol):
    def state(self, token: str) -> dict[str, Any]: ...
    def pause(self, token: str, paused: bool, reason: str, confirm: str | None) -> dict[str, Any]: ...
    def limits(self, token: str, daily_cap_default: int | None, reason: str) -> dict[str, Any]: ...


class PostgrestOutboundRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: Any = None) -> None:
        self._rpc = RpcClient(rest_url, anon_key, ADMIN_ERRORS, client=client)

    def state(self, token: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_outbound_state", {})

    def pause(self, token: str, paused: bool, reason: str, confirm: str | None) -> dict[str, Any]:
        args: dict[str, Any] = {"p_paused": paused, "p_reason": reason}
        if confirm is not None:
            args["p_confirm"] = confirm   # the three-argument function checks the word in the database too; without it, the two-argument one as before
        return self._rpc.object(token, "admin_outbound_pause", args)

    def limits(self, token: str, daily_cap_default: int | None, reason: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_outbound_limits_set", {"p_daily_cap_default": daily_cap_default, "p_reason": reason})


class OutboundService:
    def __init__(self, repo: OutboundRepository, gate_settings: Any = None) -> None:
        self._repo, self._gate = repo, gate_settings

    def state(self, token: str) -> OutboundStateOut:
        d = dict(self._repo.state(token))
        g = self._gate
        d.update(
            mode=getattr(g, "mode", None), live_confirmed=getattr(g, "live_confirmed", None),
            outbound_real=getattr(g, "outbound_real", None), outbound_enabled=getattr(g, "outbound", None),
        )
        rate = d.get("abandoned_rate_24h")
        d["abandoned_rate_24h"] = float(rate) if rate is not None else None
        d["paused"] = d.get("paused") is not False or d.get("controls_missing") is True   # fail closed: only an explicit false shows as running
        return OutboundStateOut.model_validate(d)

    def pause(self, token: str, body: PauseIn) -> PauseOut:
        return PauseOut.model_validate(self._repo.pause(token, body.paused, body.reason, body.confirm))

    def limits(self, token: str, body: LimitsIn) -> LimitsOut:
        return LimitsOut.model_validate(self._repo.limits(token, body.daily_cap_default, body.reason))
