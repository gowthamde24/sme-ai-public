"""HUNG_UP_AUTO_CALL (25 Dec 2026, off by default; docs/contracts/hung-up-auto-call.md): the assistant calls back ONCE, by itself, a person who hung up or could not get through. Only for a business whose Owner switched it on.

  1. return_call_due: people who may be next (3 minutes to 2 hours after their call, one entry, nobody taken before);
  2. return_call_take: this one person, once, under a lock, with the keys of their number (the database compares them with the do-not-call list, "Not a customer" and the calls of the last 7 days);
  3. PlivoOutbound.place with purpose `return_call`: the same gate as every call, which reads this kind's own facts again at the moment of the call and writes the incoming call on the row before anything is dialled.

A person is taken before the call and never given back once something was decided about them, so a step that dies in between rings nobody twice. Only counts and closed words are logged: never a number."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Collection
from typing import Any

from app.connectors.phone import normalise
from app.rpc_base import RpcClient
from app.tasks.call_step import StepCount
from app.telephony import gate, return_words

log = logging.getLogger("app.telephony.return_calls")
MAX_PER_STEP = 5


class ReturnCallsStep:
    def __init__(self, rpc: RpcClient, placer: Any, key_ring: Any, *, shop_numbers: Collection[str] = (), say_ai_for: Callable[[str, uuid.UUID, str | None], bool] | None = None) -> None:
        self._rpc, self._placer, self._keys, self._shop, self._say_ai_for = rpc, placer, key_ring, shop_numbers, say_ai_for

    def check(self, token: str) -> None:
        """Only the registered scheduler account may ask."""
        from app.outreach.dial_service import OutreachDialService

        OutreachDialService(self._rpc, None, None).check(token)

    def step(self, token: str, limit: int = MAX_PER_STEP) -> StepCount:
        from app.telephony.plivo_api import PlivoError
        from app.telephony.plivo_outbound import OutboundRefused, StartNotFree

        rows = self._rpc.call(token, "return_call_due", {"p_limit": max(1, min(int(limit), MAX_PER_STEP))})
        started = refused = held = failed = 0
        for row in rows if isinstance(rows, list) else []:
            who = {"p_tenant_id": str(row["tenant_id"]), "p_call_id": str(row["call_id"])}
            taken = False
            reason: str | None = None
            try:
                taken = self._one(token, row, who)
                started += int(taken)
                refused += int(not taken)
                continue
            except StartNotFree:
                held += 1   # nothing was decided about the person: they may be taken again
            except OutboundRefused as exc:
                refused += 1
                reason = exc.reason
                log.info("return calls: refused reason=%s", reason)
            except PlivoError as exc:
                failed += 1   # the call's row is there and names the incoming call: never a second try
                reason = "failed"
                log.warning("return calls: the provider did not take the call (%s)", exc.__class__.__name__)
            except Exception as exc:  # noqa: BLE001 - one person's trouble never stops the others; whoever was taken stays taken
                failed += 1
                log.error("return calls: a call could not be started (%s)", exc.__class__.__name__)
                continue
            try:
                self._rpc.call(token, "return_call_end", {**who, "p_reason": reason})
            except Exception as exc:  # noqa: BLE001 - they stay taken: nobody is called again
                log.warning("return calls: a person was not closed (%s)", exc.__class__.__name__)
        out = StepCount(0, started, refused, held, failed)
        if any((started, refused, held, failed)):
            log.info("return calls: %s started, %s refused, %s held, %s failed", started, refused, held, failed)
        return out

    def _one(self, token: str, row: dict[str, Any], who: dict[str, str]) -> bool:
        """True: a call was placed. False: this person is not called (their closed word is in the database)."""
        from app.telephony.plivo_outbound import OutboundRefused, ReturnOf

        phone = normalise(str(row.get("phone") or ""))
        keys, also = self._keys.keys_of(None, phone) if phone is not None else ({}, {})
        if phone is None or not keys.get("phone"):
            log.warning("return calls: a number whose keys cannot be made is not called")
            return False
        got = self._rpc.object(token, "return_call_take", {**who, "p_phone": phone, "p_keys": keys, "p_also": dict(also)})
        if got.get("taken") is not True:
            log.info("return calls: not taken why=%s", str(got.get("why"))[:40])
            return False
        if phone in self._shop:   # one of the shop's own mobiles
            raise OutboundRefused("no_consent")
        tenant = uuid.UUID(who["p_tenant_id"])
        say_ai = True
        if self._say_ai_for is not None:
            try:
                say_ai = bool(self._say_ai_for(token, tenant, return_words.JOB))
            except Exception as exc:  # noqa: BLE001 - an unreadable setting says it is an AI, as everywhere
                log.warning("return calls: greeting setting not read (%s)", exc.__class__.__name__)
        contact = got.get("contact_id")
        self._placer.place(token, tenant, phone, approval_kind=gate.RETURN_CALL, approval_ref=uuid.UUID(who["p_call_id"]), language=str(row.get("language") or "en"), purpose=gate.RETURN_CALL, kind=return_words.KIND,
                           business=str(row.get("business") or "the business"), say_ai=say_ai, contact_id=uuid.UUID(str(contact)) if contact else None, returning=ReturnOf(dict(keys), dict(also)))
        return True
