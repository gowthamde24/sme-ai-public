"""The packs' dedicated refusals (job CK). Each carries NO text from the data layer: the API maps it to a fixed sentence (app/main.py)."""

from __future__ import annotations

from app.tenancy.repository import RepositoryError


class ModuleOffError(RepositoryError):
    """SM701: the module is off for this business (default deny): the database refused the work."""


class NotAvailableYetError(RepositoryError):
    """SM709 / SM710 (998898): school messages that would really go out are not switched on yet (the platform flag), or a demo business asked to send to Meta:
    a demo business only ever simulates. A fixed sentence, no data-layer text."""


class PackUnavailableError(RepositoryError):
    """SM702: no such business type (or it is not published): `PUT /pack` answers 422 on the field `pack` (found on staging 25 Nov 2026: unmapped, it was a 502)."""


class ExampleAlreadyLoadedError(RepositoryError):
    """SM721: the example data is already loaded for this business."""
