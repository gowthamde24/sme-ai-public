"""The worker's pass over the Google Sheets that are kept in sync (job DR / A2). Runs on every tick; the database says which links are due (never synced, or last synced over 15 minutes ago), so a
tick with nothing due costs one call. A sheet that cannot be read stops that link (`needs_attention`) and the owner sees why; it never stops the tick. Rows seen before are skipped by the database
(the phone is the identity), so only new rows become leads."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from app.integrations.sheet import SheetRefused, load_grid
from app.lead_sources import reading
from app.lead_sources.phones import check_phone
from app.lead_sources.service import PART_ROWS, LeadSourcesService
from app.lead_sources.sheets import SheetError, SheetRef

logger = logging.getLogger("app.lead_sources.sync")
MAX_LINKS_PER_TICK = 5
MAX_LISTED = 50
_NOT_ADDED = ("invalid", "no_consent", "dnd", "blocked")


def build_report(raw: list[dict[str, Any]], prepared: Any, counts: dict[str, int]) -> dict[str, Any]:
    """What this pass did with the sheet, for the owner's page: counts from the database and, by row number, every row the worker could not use (2 Dec 2026: a row whose phone cell was
    #ERROR! vanished without a word). Row numbers are the sheet's; no cell's text is kept."""
    listed: list[dict[str, Any]] = []
    sent_but_useless = 0
    for r in raw:
        phone = check_phone(r.get("phone"))
        email = isinstance(r.get("email"), str) and bool(r.get("email"))
        unreadable_cell = "phone" in (r.get("unreadable") or [])
        bad_phone = unreadable_cell or (bool(r.get("phone")) and phone.stored is None)
        if phone.stored is not None:
            continue
        if not bad_phone and email:
            continue
        reason = "phone_unreadable" if bad_phone else "no_phone"
        item: dict[str, Any] = {"row": int(r.get("line", 0)), "reason": reason}
        if email:
            item["kept_by_email"] = True
        else:
            sent_but_useless += 1
        listed.append(item)
    for p in prepared.problems:
        if p.get("reason") == "duplicate_in_file":
            listed.append({"row": int(p["row"]), "reason": "duplicate_in_file"})
    listed.sort(key=lambda i: i["row"])
    not_added = sum(int(counts.get(k, 0)) for k in _NOT_ADDED)
    return {
        "rows_read": len(raw),
        "added": int(counts.get("ready", 0)),
        "merged": int(counts.get("duplicates_merged", 0)),
        "already_imported": int(counts.get("already_imported", 0)),
        "other_not_added": max(0, not_added - sent_but_useless),
        "skipped": listed[:MAX_LISTED],
        "skipped_total": sum(1 for i in listed if not i.get("kept_by_email")) + max(0, int(prepared.in_file) - sum(1 for i in listed if i["reason"] == "duplicate_in_file")),
    }


class SheetSync:
    def __init__(self, service: LeadSourcesService) -> None:
        self._service = service

    def run(self, worker_token: str) -> int:
        repo, fetcher = self._service.repo, self._service.sheets
        if fetcher is None:
            return 0
        done = 0
        for link in repo.sheets_due(worker_token, MAX_LINKS_PER_TICK, self._service.sheet_sync_every_min):
            link_id = uuid.UUID(str(link["id"]))
            try:
                grid = load_grid(fetcher.fetch(SheetRef(str(link["sheet_id"]), link.get("gid"))))
            except SheetError as exc:
                repo.sheet_failed(worker_token, link_id, exc.code if exc.code in ("sheet_not_public", "too_large") else "unreachable")
                continue
            except SheetRefused as exc:
                repo.sheet_failed(worker_token, link_id, "too_large" if exc.code in ("too_large", "too_many_rows") else "unreachable")
                continue
            sha = reading.header_sha(grid.header)
            mapping: dict[str, Any] = link.get("mapping") or {}
            if sha != link.get("header_sha"):
                repo.sheet_apply(worker_token, link_id, [], sha)   # the database stops the link (`columns_changed`)
                continue
            raw = reading.rows_from_grid(grid, {k: int(v) for k, v in mapping.items()})
            prepared = self._service.prepare(raw, external_prefix=f"sh:{str(link_id)[:8]}")
            totals: dict[str, int] = {}
            if not prepared.rows:
                repo.sheet_apply(worker_token, link_id, [], sha)
            for start in range(0, len(prepared.rows), PART_ROWS):
                answer = repo.sheet_apply(worker_token, link_id, prepared.rows[start : start + PART_ROWS], sha)
                for key, value in (answer.get("counts") or {}).items():
                    if isinstance(value, int) and not isinstance(value, bool):
                        totals[key] = totals.get(key, 0) + value
            try:
                repo.sheet_report(worker_token, link_id, build_report(raw, prepared, totals))
            except Exception as exc:  # noqa: BLE001 - the report is a courtesy: a database without the function (a rollback) must not stop the sync
                logger.warning("sheet sync: the report could not be saved (%s)", exc.__class__.__name__)
            done += 1
        return done
