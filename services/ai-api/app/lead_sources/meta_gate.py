"""Which workspaces may connect Facebook or Instagram (META_CONNECT_TENANTS; planner, 1 Dec 2026: while Meta reviews the other app, the reviewer's workspace must see exactly what it saw before).

  unset, empty or "none"     NO workspace (the default: switching the feature on shows it to nobody)
  workspace ids (; or ,)     only those
  all                        every workspace

For every other workspace each door answers as if the feature were off: its routes are 404, the card is the one of a system without it, and the older per-address Facebook webhook goes on working.
The web asks the API (GET /v1/tenants/{t}/meta-connect), so there is no second list."""

# ruff: noqa: E501

from __future__ import annotations

import re
import uuid

_SEP = re.compile(r"[;,\s]+")


def parse_allowed(raw: str | None) -> frozenset[uuid.UUID] | None:
    """The setting as a set of workspace ids; None means every workspace. An entry that is not a workspace id stops the process at start: a typo must not open or close it unseen."""
    words = [w for w in _SEP.split((raw or "").strip()) if w and w.lower() != "none"]
    if [w.lower() for w in words] == ["all"]:
        return None
    try:
        return frozenset(uuid.UUID(w) for w in words)
    except ValueError:
        raise ValueError("META_CONNECT_TENANTS: workspace ids (separated by ; or ,), or the single word all") from None


def allows(allowed: frozenset[uuid.UUID] | None, tenant_id: uuid.UUID) -> bool:
    return allowed is None or tenant_id in allowed
