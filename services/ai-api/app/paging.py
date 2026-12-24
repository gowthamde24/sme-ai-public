# ruff: noqa: E501
"""One row more than the page, so that a last page that is exactly full offers no "next" page with nobody on it (planner, 24 Dec 2026).

Several database functions refuse a limit above their own maximum (`most`). At that maximum one row more cannot be asked for: the old rule stays there (a full page may have a next one). The screens ask for less."""

from __future__ import annotations

from typing import Any


def ask(limit: int, most: int) -> int:
    """The limit to give to the database for a page of `limit` rows."""
    return min(limit + 1, most)


def cut(rows: list[dict[str, Any]], limit: int, most: int) -> tuple[list[dict[str, Any]], bool]:
    """The page itself, and whether there is (or, at the maximum, may be) a next one."""
    return rows[:limit], len(rows) > limit or (limit >= most and len(rows) >= limit)
