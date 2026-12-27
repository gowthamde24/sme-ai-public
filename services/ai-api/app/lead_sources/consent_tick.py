"""The consent tick on a lead source (jobs contract 1.0 section 6; JOBS slice S1).

With the flag JOBS on, connecting a source needs `consent_confirmed: true` in the body: the owner's word that the people who will arrive through it agreed to be contacted. Absent, false or anything else is
`422 consent_required` and nothing is connected. Once the source is connected the database stores who ticked, when and which version of the sentence they saw (`consent_confirmed_by`, `consent_confirmed_at`,
`consent_text_version` on the source). The sentence itself is the web's; the API stores its version word. With JOBS off nothing changes: the body is not read and no tick is stored (the old screens keep working)."""

from __future__ import annotations

from typing import Any

from app.errors import ApiError

# the version word of the sentence the web shows next to the tick; a new sentence is a new word (the web and the API change together). The API decides the word from the card; the web sends only
# `consent_confirmed: true`, so a client cannot pick another word.
TEXT_VERSION = "lead-tick-1"   # website, meta and every card not named in _CARD_VERSION

# each word with the exact English sentence the web shows for it, and its key in apps/web/i18n/strings/app.json (tests/test_consent_tick_versions.py holds the two together). None of them is a
# promise of automatic calls: a source's tick is never consent to be called (call_facts goes by each contact's own consent).
SENTENCES: dict[str, tuple[str, str]] = {
    "lead-tick-1": ("jobs.trust.consent", "The form asks each person to agree to be contacted by phone and WhatsApp, in words they can read. Each answer is recorded with the date."),
    "lead-tick-google-1": ("jobs.trust.consent.google_ads", "The Google Ads form asks each person to agree to be contacted by phone and WhatsApp, in words they can read. Each answer is recorded with the date."),
    "lead-tick-missed-1": ("jobs.trust.consent.missed_calls", "A person who gives a missed call rang your number themselves, to be called back. They arrive in your Leads; your business decides whether and how to contact them."),
    "lead-tick-indiamart-1": ("jobs.trust.consent.indiamart", "A person who enquires on IndiaMART asked the sellers there to contact them. They arrive in your Leads; your business decides whether and how to contact them."),
    "lead-tick-portal-1": ("jobs.trust.consent.email_forward", "A person in a portal e-mail sent an enquiry to you through that portal and asked to be contacted. They arrive in your Leads; your business decides whether and how to contact them."),
}

# the cards whose sentence is their own (28 Dec 2026: C2 words each source; connecting them without the tick was a 422 in the web)
_CARD_VERSION: dict[str, str] = {"google_ads": "lead-tick-google-1", "missed_calls": "lead-tick-missed-1", "indiamart": "lead-tick-indiamart-1", "email_forward": "lead-tick-portal-1"}

# the source kinds (lead_sources.kind) behind a card; every other card has one source kind of its own name
_CARD_KINDS: dict[str, tuple[str, ...]] = {"website": ("website_form", "webhook"), "meta": ("meta_lead_ads",)}


def text_version(card: str) -> str:
    """The word stored for a tick on this card (lead_sources.consent_text_version: at most 32 of a-z 0-9 . _ -)."""
    return _CARD_VERSION.get(card, TEXT_VERSION)


def source_kinds(card: str) -> list[str]:
    return list(_CARD_KINDS.get(card, (card,)))


def required(runtime: Any, body: Any) -> bool:
    """True when the tick was given and must be stored; False when JOBS is off (nothing is asked, nothing stored). Raises 422 `consent_required` when JOBS is on and the tick is not exactly `true`."""
    if getattr(runtime, "jobs", None) is None:
        return False
    if isinstance(body, dict) and body.get("consent_confirmed") is True:
        return True
    raise ApiError(422, "consent_required", "Confirm that the people in this source agreed to be contacted, then connect it.", extra={"fields": ["consent_confirmed"]})
