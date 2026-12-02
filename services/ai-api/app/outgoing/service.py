"""What the call-list routes share: the repository, the key ring (the do-not-call key of a number), whether calling is switched on, and the read of a contact."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

from app.outgoing.repository import OutgoingRepository
from app.suppression.keys import KeyRing


class OutgoingService:
    def __init__(self, repo: OutgoingRepository, key_ring: KeyRing | None, calling_on: bool, contact_reader: Callable[[str, uuid.UUID, uuid.UUID], dict[str, Any] | None] | None = None) -> None:
        self.repo, self._ring, self.calling_on, self._contact = repo, key_ring, calling_on, contact_reader

    def bind_contacts(self, reader: Callable[[str, uuid.UUID, uuid.UUID], dict[str, Any] | None]) -> None:
        """The contact reader needs the CRM, which exists only once the runtime does."""
        self._contact = reader

    def phone_key(self, phone: str) -> str | None:
        return self._ring.key_for("phone", phone) if self._ring is not None else None

    def contact(self, token: str, tenant: uuid.UUID, contact_id: uuid.UUID) -> dict[str, Any] | None:
        return self._contact(token, tenant, contact_id) if self._contact is not None else None
