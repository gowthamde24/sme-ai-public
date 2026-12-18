"""Finishing a bought number by itself (18 Dec 2026): the worker's pass.

A purchase that did not reach "attached" (the routing was refused, the process stopped, VoiceLink was unreachable) is listed by the database (scheduler account only), and each one is carried forward:
the number is found at VoiceLink by its digits, given to the business's client if it is not there, its bot and routing are made (every step reads first, so a repeat changes nothing), and the number becomes the
workspace's line. Never buys. After 24 hours without success the purchase is marked `needs_team` (staff see an alert and the customer sees "we are on it"); after 3 days the first month goes back to the customer
and the number is given back to VoiceLink. Only closed words are logged: no number, id, name or address."""

# ruff: noqa: E501

from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from typing import Any

from app.numbers.buyer import BuyerSettings, PickerRefused, finish_setup
from app.telephony.voicelink_api import VoicelinkApi, VoicelinkError

log = logging.getLogger("app.numbers.finisher")
NEEDS_TEAM_AFTER_MIN = 24 * 60
RELEASE_AFTER_MIN = 3 * 24 * 60


@dataclass(frozen=True)
class FinishResult:
    attached: int = 0
    waiting: int = 0
    needs_team: int = 0
    released: int = 0


class NumberFinisher:
    def __init__(self, api: VoicelinkApi, buyer: BuyerSettings, rpc: Any) -> None:
        self._api, self._buyer, self._rpc = api, buyer, rpc

    def run(self, token: str, limit: int = 20) -> FinishResult:
        attached = waiting = needs = released = 0
        items = self._rpc.call(token, "number_claims_stuck", {"p_limit": limit})
        for item in items if isinstance(items, list) else []:
            try:
                outcome = self._one(token, item)
            except Exception as exc:  # noqa: BLE001 - one purchase never stops the others; the next pass tries again
                log.warning("number_claim stuck_failed %s", exc.__class__.__name__)
                continue
            attached += outcome == "attached"
            waiting += outcome == "waiting"
            needs += outcome == "needs_team"
            released += outcome == "released"
        if attached or needs or released:
            log.info("number_claim stuck_pass attached=%d needs_team=%d released=%d", attached, needs, released)
        return FinishResult(attached, waiting, needs, released)

    def _one(self, token: str, item: dict[str, Any]) -> str:
        purchase_id, number, state = str(item["id"]), str(item["number"]), str(item.get("state") or "")
        age = int(item.get("age_minutes") or 0)
        waiting_for_team = int(item.get("needs_team_minutes") or 0)
        if state == "needs_team" and waiting_for_team >= RELEASE_AFTER_MIN:
            return self._release(token, purchase_id, number)
        client = item.get("client_id")
        reason: str | None = None
        if client is None:
            reason = "no_client"
        else:
            try:
                finish_setup(self._api, replace(self._buyer, client_id=int(client)), number)
            except PickerRefused as refused:
                reason = refused.reason
        if reason is None:
            self._rpc.call(token, "number_claim_progress", {"p_id": purchase_id, "p_state": "routed", "p_reason": None})
            self._rpc.call(token, "number_claim_attach_system", {"p_id": purchase_id})
            log.info("number_claim stuck_finished")
            return "attached"
        if age >= NEEDS_TEAM_AFTER_MIN:
            self._rpc.call(token, "number_claim_progress", {"p_id": purchase_id, "p_state": "needs_team", "p_reason": reason})
            log.warning("number_claim needs_team reason=%s", reason)
            return "needs_team"
        self._rpc.call(token, "number_claim_progress", {"p_id": purchase_id, "p_state": state if state in ("bought", "mapped", "routed") else "mapped", "p_reason": reason})
        return "waiting"

    def _release(self, token: str, purchase_id: str, number: str) -> str:
        """3 days with the team and still no working number: the number is given back to VoiceLink FIRST, and only when that worked (or VoiceLink does not know it any more) the first month goes back to the customer (the database does it, once) and the purchase is marked released.
        If VoiceLink cannot be reached the purchase stays with the team (the staff alert stays) and the next daily pass tries again."""
        try:
            self._api.release_did(number)
        except VoicelinkError as exc:
            log.warning("number_claim release_failed reason=%s", exc.reason)
            self._rpc.call(token, "number_claim_progress", {"p_id": purchase_id, "p_state": "needs_team", "p_reason": "release_failed"})
            return "needs_team"
        self._rpc.call(token, "number_claim_release_system", {"p_id": purchase_id})
        log.warning("number_claim released")
        return "released"


__all__ = ["FinishResult", "NumberFinisher"]
