"""Business KYC through the app (Model B): a VoiceLink client per workspace, its KYC steps in plain words.

The identity details and files pass through this process to VoiceLink and are dropped: nothing here is stored or logged except the state word and VoiceLink's client id (migration 20261231991200).
Aadhaar never reaches us: DigiLocker opens in the person's browser and returns to VoiceLink's page. Every unknown answer of VoiceLink becomes a closed word, never a raw message."""

# ruff: noqa: E501

from __future__ import annotations

import base64
import binascii
import contextvars
import logging
import re
import secrets
import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from app.business_kyc import rules
from app.claim_waits import OverRpc, put_back
from app.errors import ApiError
from app.rpc_base import RpcClient
from app.telephony.voicelink_api import VoicelinkApi, VoicelinkError
from app.tenancy.repository import TokenRejected

log = logging.getLogger("app.business_kyc")

# the numbers page's live check of an open verification (shown_as): at most once per shop per LIVE_CHECK_EVERY_S, waited for at most LIVE_CHECK_WAIT_S, on a pool of its own (never the routes' or the side reads')
LIVE_CHECK_EVERY_S = 300.0
LIVE_CHECK_WAIT_S = 2.5
_SHOWN_CHECKED: dict[uuid.UUID, float] = {}
_SHOWN_VERIFIED: dict[uuid.UUID, float] = {}   # a live "verified" for the display window (an Admin's check cannot store it)
_SHOWN_LOCK = threading.Lock()
_LIVE_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="kyc-live")
MAX_FILE = 10 * 1024 * 1024
MAX_PHOTO = 5 * 1024 * 1024
TYPES = {"image/jpeg": "jpg", "image/png": "png", "application/pdf": "pdf"}
PHOTO_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MAGIC = {"image/webp": b"RIFF", "application/pdf": b"%PDF-", "image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff"}

WORDS = {
    "unavailable": "We could not reach the verification service. Please try again in a few minutes.",
    "email_in_use": "That e-mail address is already used for another phone-service account. Please contact us.",
    "pan_mismatch": "The name does not match the PAN card. Type it exactly as on the card.",
    "pan_invalid": "That PAN is not valid. Check the ten characters and try again.",
    "pan_dob_mismatch": "The date does not match the PAN records. Type it exactly as on the card.",
    "pan_still_checking": "Your PAN is still being checked. Please try again later.",
    "pan_not_accepted": "The phone service did not accept this PAN. The number may still be right. Please contact us and we will check it.",
    "pan_already_used": "This PAN is already registered with another account. Our team has been told and will get back to you.",
    "pan_reused": "We use the verification you already did for your other business.",
    "gst_invalid": "That GSTIN could not be verified. Check the 15 characters and try again.",
    "step_order": "Please finish the earlier step first.",
    "file_unreadable": "The file could not be read. Please upload a clear photo or PDF (up to 10 MB).",
    "file_too_big": "That file is bigger than 10 MB.",
    "missing_documents": "Some documents are still missing.",
    "live_photo_needed": "One more step is needed: take a photo of yourself now and send it.",
    "photo_too_big": "That photo is bigger than 5 MB.",
    "photo_already_sent": "Your photo has already been sent. There is nothing more to do for it.",
    "pan_is_business": "This is the PAN of a business. Choose Business as the account type, or enter the owner's own PAN.",
    "account_type_fixed": "The PAN is already verified for the account type you chose first. Please contact us and we will change it for you.",
    "refused": "That could not be saved. Please check the details and try again.",
    "not_started": "Start the verification first.",
    "no_line_yet": "We are setting up your line. This takes a short while.",
    "credits_needed": "Add credits to set up your phone number: the first month is taken from your credits now and given back if you do not finish.",
    "stuck": "We could not finish. Our team has been told; your details are kept as they were.",
}


DOCUMENTS = {"pan": "PAN Card", "aadhaar": "Aadhaar", "gst": "GST Certificate"}   # in the words of VoiceLink's own list of missing documents
NEEDED = {"individual": ("pan", "aadhaar"), "business": ("pan", "aadhaar", "gst")}   # what its final submit wants of each account type
DETAIL_FIELDS = ("account_type", "business_name", "full_name", "phone", "billing_address", "state", "city", "pincode", "term_and_condition", "email", "client_id")


class Repo(Protocol):
    def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any] | None: ...
    def put(self, token: str, tenant_id: uuid.UUID, client_id: int, account_type: str | None, state: str, reason: str | None) -> dict[str, Any]: ...


class RpcRepo:
    def __init__(self, rest_url: str, anon_key: str, *, rpc: RpcClient | None = None, server_token: Callable[[], str] | None = None) -> None:
        self._rpc = rpc or RpcClient(rest_url, anon_key, {})
        self._server_token = server_token   # the billing server identity: the database gives a reserve back to it only

    def get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any] | None:
        out = self._rpc.call(token, "business_client_get", {"p_tenant_id": str(tenant_id)})
        return out if isinstance(out, dict) else None

    def put(self, token: str, tenant_id: uuid.UUID, client_id: int, account_type: str | None, state: str, reason: str | None) -> dict[str, Any]:
        return self._rpc.object(token, "business_client_put", {"p_tenant_id": str(tenant_id), "p_client_id": client_id, "p_account_type": account_type, "p_state": state, "p_reason": reason})

    def reusable(self, token: str, tenant_id: uuid.UUID) -> int | None:
        """The verified VoiceLink client of ANOTHER workspace of the same signed-in Owner (the same login is the same person), or None."""
        out = self._rpc.call(token, "business_client_reusable", {"p_tenant_id": str(tenant_id)})
        return int(out) if isinstance(out, int) and not isinstance(out, bool) and out > 0 else None

    def wait_get(self, token: str, tenant_id: uuid.UUID) -> bool:
        out = self._rpc.call(token, "business_line_wait_get", {"p_tenant_id": str(tenant_id)})
        return isinstance(out, dict) and out.get("waiting") is True

    def wait_put(self, token: str, tenant_id: uuid.UUID) -> None:
        self._rpc.call(token, "business_line_wait_put", {"p_tenant_id": str(tenant_id)})

    def wait_clear(self, token: str, tenant_id: uuid.UUID) -> None:
        self._rpc.call(token, "business_line_wait_clear", {"p_tenant_id": str(tenant_id)})

    def reserve_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        out = self._rpc.call(token, "line_reserve_get", {"p_tenant_id": str(tenant_id)})
        return out if isinstance(out, dict) else {}

    def reserve_place(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        out = self._rpc.call(token, "line_reserve_place", {"p_tenant_id": str(tenant_id)})
        return out if isinstance(out, dict) else {}

    def reserve_close(self, token: str, tenant_id: uuid.UUID, outcome: str) -> bool:
        who = self._server_token() if outcome == "refunded" and self._server_token is not None else token   # the route has proved this is the Owner; the money goes back through the server
        out = self._rpc.call(who, "line_reserve_close", {"p_tenant_id": str(tenant_id), "p_outcome": outcome})
        return isinstance(out, dict) and out.get("closed") is True

    def client_remove(self, token: str, tenant_id: uuid.UUID) -> None:
        self._rpc.call(token, "business_client_remove", {"p_tenant_id": str(tenant_id)})


def refusal(reason: str, *, status: int = 422, extra: dict[str, Any] | None = None) -> ApiError:
    return ApiError(status, "kyc_unavailable" if reason == "unavailable" else "kyc_refused", WORDS.get(reason, WORDS["refused"]), extra={"reason": reason, **(extra or {})})


def _inr(paise: int) -> str:
    return f"₹{paise // 100:,}" if paise % 100 == 0 else f"₹{paise / 100:,.2f}"


def names_another_account(message: str, own_client: int | None = None) -> bool:
    """VoiceLink's PAN refusal clearly names SOMEBODY ELSE'S account: "another client", "a different account", "client 77" (a number after "client" that is not this client's own; other numbers mean nothing). "already registered", "duplicate" or "for the client" alone do not: they may be about this very client."""
    text = (message or "").lower()
    if re.search(r"\b(another|other|different)\s+(\w+\s+)?(client|account|user|customer|reseller)s?\b|\bsomeone else\b", text):
        return True
    return any(int(n) != own_client for n in re.findall(r"\bclient\s*(?:id\b)?\s*[:#]?\s*(\d{1,12})\b", text))


def looks_like_a_duplicate(message: str) -> bool:
    """Words that may mean "used by another account" but as well "you did this already": VoiceLink's status decides, not the words."""
    text = (message or "").lower()
    return names_another_account(text) or any(w in text for w in DUPLICATE_WORDS) or any(w in text for w in ("verified", "in progress"))


def _match(data: dict[str, Any]) -> str:
    """VoiceLink's pan_match_status as text: it may come as a number or as text."""
    return str(data.get("pan_match_status")).strip()


def pan_check(live: dict[str, Any]) -> str | None:
    """Where the PAN stands in VoiceLink's KYC status: matched, checking, name_mismatch, date_mismatch, or None when it does not say."""
    if live.get("pan_verified") is True:
        return "matched"
    if live.get("pan_verification_in_progress") is True:
        return "checking"
    return {"1": "matched", "2": "name_mismatch", "3": "checking", "4": "date_mismatch"}.get(_match(live))


PAN_CHECK_REASON = {"name_mismatch": "pan_mismatch", "date_mismatch": "pan_dob_mismatch"}
PAN_MISMATCH = {"2": "pan_mismatch", "4": "pan_dob_mismatch"}   # VoiceLink's pan_match_status: 0 not checked, 1 matched, 2 the name, 3 still checking, 4 the date of birth


DUPLICATE_WORDS = ("already", "duplicate", "exists", "registered", "in use", "another")


def pan_refusal_class(message: str) -> str:
    """Which kind of refusal VoiceLink's own PAN answer is, read from its words and never logged: `duplicate` (words of a PAN that is taken; whose it is, VoiceLink's status and `names_another_account` say), `repeat` (this account's own PAN was sent before: already verified, or in progress), `mismatch`, `invalid` (only when it says that the PAN is invalid or has a wrong format) or `other`."""
    text = (message or "").lower()
    if any(w in text for w in ("dob", "date of birth", "birth date", "incorporation")):   # first: "invalid" or "already" is then said of the date
        return "other"
    if any(w in text for w in ("mismatch", "does not match")):   # before "registered": "does not match the registered name"
        return "mismatch"
    if not names_another_account(text) and any(w in text for w in ("already verified", "verified already", "in progress")):
        return "repeat"
    if any(w in text for w in DUPLICATE_WORDS):
        return "duplicate"
    if "name" in text:
        return "mismatch"
    if any(w in text for w in ("invalid", "format", "incorrect", "not valid")):
        return "invalid"
    return "other"


LOG_WORDS = frozenset(("failed verification verify service server unavailable try again later limit attempts step complete first business individual company firm partnership type holder match balance wallet permission support "
                       "not found record source government required invalid date birth dob incorporation").split())
PAN_FIELDS = ("client_id", "pan_number", "pan_holder_name", "pan_dob")
DOCUMENT_WORDS = ("aadhaar", "gst", "pan", "photo", "selfie")


def log_words(message: str, sent: dict[str, Any]) -> str:
    """The words of the FIXED list in VoiceLink's message, in its order, for the log. A name may hold such a word ("First Choice Company"), so a word counts only when it is written small (or opens a sentence and
    a small word follows), stands alone, and is not part of anything we sent."""
    ours = set(re.findall(r"[a-z]+", " ".join(str(v) for v in sent.values()).lower()))
    tokens, found, opens = (message or "").split(), [], True
    for i, token in enumerate(tokens):
        word = token.strip(".,:;!?()'\"")
        small = word.islower() or (opens and word.istitle() and i + 1 < len(tokens) and tokens[i + 1].islower())
        if small and word.lower() in LOG_WORDS and word.lower() not in ours:
            found.append(word.lower())
        opens = token.endswith((".", "!", "?", ":"))
    return " ".join(found) or "none"


PHOTO_REASONS = (("no_match", ("match", "different", "same person")), ("too_dark", ("dark", "light", "bright", "glare")), ("face_not_visible", ("face", "eyes", "mask", "covered", "cropped")), ("unclear", ("blur", "clear", "quality", "focus", "visible")))


STATUS_KEYS = ("documents", "kyc_status", "is_complete", "current_step", "account_type", "pan_verified", "pan_match_status", "pan_verification_in_progress", "aadhaar_verified", "gst_verified", "pan", "aadhaar", "gst", "user_photo",
               "live_photo", "photo", "selfie", "status", "rejection_reason", "missing_documents")


def status_keys(live: dict[str, Any]) -> str:
    """For the log: which KNOWN names VoiceLink's KYC status has, at the top and under `documents`, and how many others. Never a value, never an unknown name."""
    docs = live.get("documents")
    parts = []
    for label, found in (("data", live), ("documents", docs if isinstance(docs, dict) else {})):
        known = [k for k in STATUS_KEYS if k in found]
        parts.append(f"{label}={','.join(known) or 'none'} {label}_unknown={len(found) - len(known)}")
    return " ".join(parts)


def live_photo(live: dict[str, Any]) -> dict[str, str | None] | None:
    """{state: none|pending|approved|rejected, reason} from VoiceLink's KYC status (its `status` of the photo: 1, 2, 3). Its `rejection_reason` is free text: it is read for a closed word and goes nowhere else.
    WHERE the photo stands in that answer is not proven yet (their page shows no example): under `documents` or beside it; None when it is in neither place."""
    docs = live.get("documents")
    photo = (docs.get(rules.LIVE_PHOTO) if isinstance(docs, dict) else None) or live.get(rules.LIVE_PHOTO)
    if not isinstance(photo, dict):
        return None
    state = {"1": "pending", "2": "approved", "3": "rejected"}.get(str(photo.get("status"))) or ("pending" if photo.get("uploaded") is True else "none")
    text = str(photo.get("rejection_reason") or "").lower()
    return {"state": state, "reason": next((word for word, signs in PHOTO_REASONS if any(x in text for x in signs)), "other") if state == "rejected" else None}


def document_kind(label: str) -> str:
    """One of VoiceLink's labels of a missing document as a closed word: aadhaar, gst, pan, photo (the live photo) or other."""
    text = label.lower()
    kind = next((w for w in DOCUMENT_WORDS if w in text), "other")
    return "photo" if kind == "selfie" else kind


def refused_fields(exc: VoicelinkError) -> str:
    """The names of OUR fields that VoiceLink's refusal speaks of, for the log: words of a closed list, so no value can be among them."""
    text = exc.message.lower().replace("_", " ")
    named = (f for f in DETAIL_FIELDS if f in exc.fields or f in exc.data or re.search(rf"\b{f.replace('_', ' ')}\b", text))
    return ",".join(named) or "unknown"


def names_login(exc: VoicelinkError) -> bool:
    """VoiceLink's refusal of a new client speaks of its login name."""
    return "username" in exc.fields or "username" in exc.data or re.search(r"\b(user ?name|login name)\b", exc.message.lower().replace("_", " ")) is not None


def username_for(tenant_id: uuid.UUID) -> str:
    """The login name of a workspace's VoiceLink client: always the same, so the client is found again."""
    return "s19-" + tenant_id.hex[:12]


PHOTO_SENT = "photo_sent"   # our own closed word in the row's reason: VoiceLink took the live photo. Never shown: its status may not name the photo, and this is then all we know of it
PHOTO_WAIT = timedelta(hours=24)


def kept_reason(row: dict[str, Any]) -> str | None:
    """What a later step leaves in the row's reason: only that the live photo was sent."""
    return PHOTO_SENT if row.get("reason") == PHOTO_SENT else None


def older_than(row: dict[str, Any], age: timedelta) -> bool:
    """The row's last change is longer ago than `age`; False when its time cannot be read."""
    try:
        return datetime.now(UTC) - datetime.fromisoformat(str(row.get("updated_at"))) > age
    except (ValueError, TypeError):
        return False


NAMED_PART = re.compile(r"\b(photo|selfie|image|picture|documents?|aadhaar|aadhar|pan|gst|gstin|address|bank)\b")
WHOLE_KYC = re.compile(r"\b(kyc|verification|application)\b.{0,30}?\b(already (been )?submitted|under review)\b|\balready submitted (your|the) (kyc|verification|application)\b")
NOT_NOW = re.compile(r"\b(not|no|never|cannot|will|once|until|before|after|unless|if|when|previously|was|incomplete|rejected|failed|steps?)\b|n[\u2019']t\b")


def says_submitted(message: str) -> bool:
    """VoiceLink says that the KYC AS A WHOLE is with them ("KYC has already been submitted", "Cannot submit. Your verification is under review"). Not when the message speaks of one part of it, and not when the SAME sentence says no, later or formerly before those words.
    In doubt False: a person looks, and no shop waits for a review that never began."""
    text = message.lower().replace("_", " ")
    if NAMED_PART.search(text):
        return False
    found = ((WHOLE_KYC.search(sentence), sentence) for sentence in re.split(r"[.!?:;\n]", text))
    return any(hit is not None and NOT_NOW.search(sentence[:hit.end()]) is None for hit, sentence in found)


def is_verified(live: dict[str, Any]) -> bool:
    """VoiceLink's own word that the business is verified: `kyc_status == 1` AND `is_complete`. NEVER `is_complete` alone: on the real account it became true right after the Aadhaar check while `kyc_status` stayed 0 (Pending) until the Aadhaar document upload and the final submit (26 Nov 2026)."""
    return live.get("kyc_status") == 1 and live.get("is_complete") is True


def _unavailable(exc: VoicelinkError) -> bool:
    return exc.reason in ("unreachable", "server", "auth")


class BusinessKycService:
    def __init__(self, repo: Repo, api: VoicelinkApi, *, return_url: str) -> None:
        self._repo, self._api, self._return_url = repo, api, return_url

    # ------------------------------------------------------------------------------------------ reads
    def _row(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any] | None:
        return self._repo.get(token, tenant_id)

    def _need_client(self, token: str, tenant_id: uuid.UUID) -> tuple[int, dict[str, Any]]:
        row = self._row(token, tenant_id)
        if row is None:
            raise refusal("not_started")
        return int(row["client_id"]), row

    def status(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        row = self._row(token, tenant_id)
        if row is None:
            if self._waiting(token, tenant_id):
                return {"state": "waiting_for_line", "account_type": None, "step": None, "steps": {}, "missing": [], "reason": "no_line_yet", "words": WORDS["no_line_yet"]}
            return {"state": "not_started", "account_type": None, "step": None, "steps": {}, "missing": [], "reason": None, "words": None}
        out: dict[str, Any] = {"state": row["state"], "account_type": row.get("account_type"), "step": None, "steps": {}, "missing": [], "reason": row.get("reason"), "words": WORDS.get(str(row.get("reason") or ""))}
        if out["reason"] == PHOTO_SENT:
            out["reason"] = "submit_refused" if row["state"] == "stuck" else None
        if row["state"] == "stuck" and out["words"] is None:
            out["words"] = WORDS["stuck"]
        if row["state"] == "verified":
            return out
        try:
            live = self._api.kyc_status(int(row["client_id"]))
        except VoicelinkError as exc:
            if _unavailable(exc):
                return out   # what we last knew; VoiceLink is not answering
            return out
        raw_docs = live.get("documents")
        docs: dict[str, Any] = raw_docs if isinstance(raw_docs, dict) else {}
        out["steps"] = {k: bool(isinstance(v, dict) and v.get("uploaded")) for k, v in docs.items() if k in ("pan", "aadhaar", "gst")}
        out["missing"] = [DOCUMENTS[d] for d in NEEDED.get(str(row.get("account_type")), ()) if not out["steps"].get(d)]
        log.info("business_kyc status_keys %s", status_keys(live))
        photo = live_photo(live)
        if photo is not None:
            out["live_photo"] = photo
        verified_flag = live.get("aadhaar_verified")
        out["aadhaar_verified"] = verified_flag if isinstance(verified_flag, bool) else None
        out["pan_check"] = pan_check(live)
        reopen = PAN_CHECK_REASON.get(out["pan_check"] or "")
        if reopen and row["state"] in ("in_progress", "submitted") and not is_verified(live):   # the check that was still running ended badly: the Owner sends the PAN again
            out.update(state="in_progress", reason=reopen, words=WORDS[reopen])
            if row["state"] == "submitted":
                self._record(token, tenant_id, int(row["client_id"]), "in_progress", kept_reason(row) or reopen)
        step = live.get("current_step")
        out["step"] = step if isinstance(step, str) and step.isalpha() and len(step) < 20 else None
        if is_verified(live):
            out.update(state="verified", missing=[])
            self._record(token, tenant_id, int(row["client_id"]), "verified", None)
        return out

    def _record(self, token: str, tenant_id: uuid.UUID, client_id: int, state: str, reason: str | None) -> None:
        """What a READ found out. An Admin may read but not write (403), and the database may be busy: neither may fail the read; the Owner's next look or the worker writes it."""
        try:
            self._repo.put(token, tenant_id, client_id, None, state, reason)
        except Exception as err:  # noqa: BLE001
            log.warning("business_kyc status_not_recorded %s", err.__class__.__name__)

    def ensure_client(self, token: str, tenant_id: uuid.UUID, email: str, name: str) -> int:
        """The workspace's own VoiceLink client: made now if it has none (the account details are the signed-in Owner's e-mail and the business name). Raises the plain refusal of `start` when VoiceLink cannot."""
        row = self._row(token, tenant_id)
        if row is None:
            self.start(token, tenant_id, email, name, None)
            row = self._row(token, tenant_id)
        if row is None:
            raise refusal("unavailable", status=503)
        return int(row["client_id"])

    def has_client(self, token: str, tenant_id: uuid.UUID) -> bool:
        return self._row(token, tenant_id) is not None

    def verified(self, token: str, tenant_id: uuid.UUID) -> bool:
        return self.client_for(token, tenant_id) is not None

    def refresh_pending(self, system_token: str, rpc: RpcClient) -> int:
        """The worker's pass: ask VoiceLink about each client still waiting and mark the approved ones, so a number goes live without the owner opening a page. Returns how many were marked."""
        marked = 0
        waiting = rpc.call(system_token, "business_client_pending", {"p_limit": PENDING_FETCH})
        rows = waiting if isinstance(waiting, list) else []
        for item in this_tick(rows, secrets.randbelow(max(len(rows), 1))):
            try:
                live = self._api.kyc_status(int(item["client_id"]))
            except (VoicelinkError, KeyError, ValueError, TypeError):
                continue
            if is_verified(live):
                rpc.call(system_token, "business_client_mark_verified", {"p_tenant_id": str(item["tenant_id"])})
                marked += 1
        try:   # the same pass: first months held too long go back, and the free-channel figure is kept for the low-stock alert
            self.release_due(system_token, rpc)
            self.note_stock(system_token, rpc)
        except Exception as exc:  # noqa: BLE001 - a failed release never hides the approvals above; it is tried again next tick
            log.warning("business_kyc release_failed %s", exc.__class__.__name__)
        return marked

    def shown_as(self, token: str, tenant_id: uuid.UUID) -> tuple[bool, bool]:
        """(has a client, verified) for the NUMBERS PAGE only (fast-reads, 30 Dec 2026; planner's decision): the stored state, which the worker refreshes every tick for every open state
        (business_client_pending: created, in_progress, submitted; a VoiceLink error is asked again next tick), so "verified" may show about a minute later. No dead end: an open state gets ONE live
        check per shop per LIVE_CHECK_EVERY_S, waited for at most LIVE_CHECK_WAIT_S on its own small pool; a slow or failed check answers the stored state. Buying, attaching and paying never use this:
        they keep `client_for` (the live check). A member who may not read the business's verification gets Forbidden, as before."""
        row = self._row(token, tenant_id)
        if row is None:
            return False, False
        if row["state"] == "verified":
            return True, True
        if row["state"] not in ("submitted", "in_progress", "created"):
            return True, False
        now = time.monotonic()
        with _SHOWN_LOCK:
            seen = _SHOWN_VERIFIED.get(tenant_id)
            if seen is not None and now - seen < LIVE_CHECK_EVERY_S:
                # a live check said verified a moment ago, but this member may not store it (an Admin's write is refused): shown as verified for the window, display only, until the worker stores it
                return True, True
            last = _SHOWN_CHECKED.get(tenant_id)
            if last is not None and now - last < LIVE_CHECK_EVERY_S:
                return True, False
            _SHOWN_CHECKED[tenant_id] = now
            if len(_SHOWN_CHECKED) > 5000:
                _SHOWN_CHECKED.clear()
                _SHOWN_CHECKED[tenant_id] = now
        future = None
        try:
            future = _LIVE_POOL.submit(contextvars.copy_context().run, self.status, token, tenant_id)   # inside the try: a pool that is shut down answers the stored state, never a 500
            verified = future.result(timeout=LIVE_CHECK_WAIT_S)["state"] == "verified"
        except Exception as exc:  # noqa: BLE001 - slow or failed: the stored state answers; only the class is logged
            if future is not None:
                future.cancel()   # a check that has not started yet is dropped instead of waiting in the queue
            log.info("business_kyc shown_as: live check not used (%s)", exc.__class__.__name__)
            return True, False
        if verified:
            with _SHOWN_LOCK:
                _SHOWN_VERIFIED[tenant_id] = time.monotonic()
                if len(_SHOWN_VERIFIED) > 5000:
                    _SHOWN_VERIFIED.clear()
        return True, verified

    def client_for(self, token: str, tenant_id: uuid.UUID) -> int | None:
        """The client number may be bought under: only when its KYC is complete."""
        row = self._row(token, tenant_id)
        if row is None:
            return None
        if row["state"] == "verified":
            return int(row["client_id"])
        if row["state"] in ("submitted", "in_progress", "created"):
            status = self.status(token, tenant_id)
            if status["state"] == "verified":
                return int(row["client_id"])
        return None

    def _waiting(self, token: str, tenant_id: uuid.UUID) -> bool:
        wait_get = getattr(self._repo, "wait_get", None)
        try:
            return bool(wait_get(token, tenant_id)) if wait_get is not None else False
        except Exception:   # noqa: BLE001 - an unreadable marker is "not waiting": the status then says not started and the Owner may try again
            return False

    def _set_waiting(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """No free channel at VoiceLink for this business's own client: it WAITS (the staff console says so; the Owner is told, not turned away)."""
        wait_put = getattr(self._repo, "wait_put", None)
        if wait_put is not None:
            wait_put(token, tenant_id)
        log.warning("business_kyc no_free_channel tenant_fp=%s", str(tenant_id)[:8])
        return self.status(token, tenant_id)

    def retry_waiting(self, token: str, tenant_id: uuid.UUID, email: str, name: str) -> dict[str, Any]:
        """The Owner's screen read the status while the business waits for a line: if a channel is free now the client is made (the same call as `start`)."""
        return self.start(token, tenant_id, email, name, None)

    def _reserve(self, token: str, tenant_id: uuid.UUID) -> bool:
        """Places the reserve; True when THIS call debited it (so a failed client can give it back). 402 `credits_needed` when the balance is too low: nothing is created."""
        place = getattr(self._repo, "reserve_place", None)
        if place is None:
            return False
        out = place(token, tenant_id)
        if out.get("placed") is not True:
            needed = int(out.get("needed_paise") or 0)
            raise ApiError(402, "credits_needed", WORDS["credits_needed"], extra={"needed_paise": needed, "needed_text": _inr(needed), "needed": {"text": _inr(needed), "paise": needed}, "balance_paise": int(out.get("balance_paise") or 0)})
        return out.get("replayed") is not True and int(out.get("amount_paise") or 0) > 0

    def _repo_close(self, token: str, tenant_id: uuid.UUID, outcome: str) -> bool:
        close = getattr(self._repo, "reserve_close", None)
        return bool(close(token, tenant_id, outcome)) if close is not None else False

    def reserve_info(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any] | None:
        get = getattr(self._repo, "reserve_get", None)
        if get is None:
            return None
        try:
            got = get(token, tenant_id)
        except Exception:   # noqa: BLE001 - the screen can do without it
            return None
        price, amount = int(got.get("price_paise") or 0), int(got.get("amount_paise") or 0)
        return {"state": got.get("state") or "none", "amount_paise": amount, "amount_text": _inr(amount), "price_paise": price, "price_text": _inr(price), "due_at": got.get("due_at")}

    def reserve_applied(self, token: str, tenant_id: uuid.UUID) -> None:
        """The number was bought: the held first month is now the number fee (no money moves)."""
        self._repo_close(token, tenant_id, "applied")

    def cancel(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """The Owner stops before the number is bought: the first month is refunded (once: only a held one goes back) and the business can start again.
        The VoiceLink client is NOT deleted: their delete is a soft one, and the login name and e-mail of a client are unique, so a deleted client could block every later Start. The next Start finds it by its login name.
        (It keeps its one channel meanwhile, about Rs 99 a month of ours. It may also be the client that the Owner's other workspace uses.)"""
        row = self._row(token, tenant_id)
        if row is not None and row["state"] == "verified":
            raise refusal("refused")
        self._repo_close(token, tenant_id, "refunded")
        remove = getattr(self._repo, "client_remove", None)
        if remove is not None:
            remove(token, tenant_id)
        return self.status(token, tenant_id)

    def release_due(self, system_token: str, rpc: Any) -> int:
        """The worker's pass: a first month held for 14 days without a verified business goes back, whatever the state (the database then forgets an unfinished verification and keeps one that is stuck or submitted; migration 998817).
        The VoiceLink client stays, as in `cancel`. Idempotent: a refunded reserve is not listed again."""
        released = 0
        due = rpc.call(system_token, "scheduler_line_reserves_due", {"p_limit": 50})
        for item in due if isinstance(due, list) else []:
            try:
                rpc.call(system_token, "scheduler_line_reserve_refund", {"p_tenant_id": str(item["tenant_id"]), "p_reason": "expired"})
                released += 1
            except TokenRejected:
                raise
            except Exception as exc:   # one shop's refund that fails never stops the refunds after it; it is tried again after a wait (a refund happens once: the reserve's state decides)
                log.error("business_kyc reserve_refund_failed (%s)", exc.__class__.__name__)
                put_back(OverRpc(rpc), system_token, "line_refund", uuid.UUID(str(item["tenant_id"])))   # after a wait, so it does not hold the place of the others
        return released

    def note_stock(self, system_token: str, rpc: Any) -> None:
        free = self._api.free_channels()
        if free is not None:
            rpc.call(system_token, "scheduler_channel_stock_put", {"p_free": max(int(free), 0)})

    # ------------------------------------------------------------------------------------------ steps
    def start(self, token: str, tenant_id: uuid.UUID, email: str, name: str, phone: str | None, account_type: str | None = None) -> dict[str, Any]:
        row = self._row(token, tenant_id)
        if row is not None:
            if account_type and row["state"] == "created" and row.get("account_type") != account_type:   # no details sent yet: the choice may still change
                self._repo.put(token, tenant_id, int(row["client_id"]), account_type, "created", row.get("reason"))
            return self.status(token, tenant_id)
        reused = self._reuse(token, tenant_id)
        if reused is not None:
            return reused
        kept = self._kept_client(tenant_id)
        free = self._api.free_channels() if kept is None else None   # (a client that exists has its channel already)
        if free is not None and free < 1:   # known to be empty: do not even ask (VoiceLink would refuse)
            return self._set_waiting(token, tenant_id)
        placed = self._reserve(token, tenant_id)   # the first month of the number leaves the balance now (only when a channel is free); too little credit: nothing is created
        if kept is not None:
            log.info("business_kyc client_found_again")
            return self._started(token, tenant_id, kept, account_type)
        first, _, last = (name.strip() or "Business owner").partition(" ")
        try:
            client_id = self._api.create_client(
                username=username_for(tenant_id), email=email, first_name=first[:40] or "Business", last_name=(last or "Owner")[:40], password=secrets.token_urlsafe(18), phone=phone, channel_count=1,
            )
        except VoicelinkError as exc:
            if placed:
                self._repo_close(token, tenant_id, "refunded")   # nothing was made: the money goes straight back
            if exc.reason == "no_channel":
                return self._set_waiting(token, tenant_id)
            if _unavailable(exc):
                raise refusal("unavailable", status=503) from None
            log.warning("business_kyc client_refused reason=%s", "login_name_taken" if names_login(exc) else "other")   # login_name_taken: the client exists, yet our list did not show it (deleted, switched off, or another page): a person must look at VoiceLink
            raise refusal("email_in_use") from None
        return self._started(token, tenant_id, client_id, account_type)

    def _kept_client(self, tenant_id: uuid.UUID) -> int | None:
        """The client this workspace already has at VoiceLink though we hold no row of it: after a Stop, after the 14 days, or when the answer to `create` was lost."""
        try:
            return self._api.client_by_username(username_for(tenant_id))
        except VoicelinkError as exc:
            if _unavailable(exc):
                raise refusal("unavailable", status=503) from None
            return None   # the list was refused: `create` decides

    def _started(self, token: str, tenant_id: uuid.UUID, client_id: int, account_type: str | None) -> dict[str, Any]:
        self._repo.put(token, tenant_id, client_id, account_type, "created", None)
        wait_clear = getattr(self._repo, "wait_clear", None)
        if wait_clear is not None:
            wait_clear(token, tenant_id)
        return self.status(token, tenant_id)

    def _reuse(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any] | None:
        """The same person's second workspace: the verified client of the Owner's other workspace is used, so there is no second verification, no second client and no channel to find. The first month of this workspace's first number is still held (credits needed, as for a new client)."""
        find = getattr(self._repo, "reusable", None)
        client_id = find(token, tenant_id) if find is not None else None
        if client_id is None:
            return None
        placed = self._reserve(token, tenant_id)
        try:
            self._repo.put(token, tenant_id, client_id, None, "created", "pan_reused")
        except Exception:
            if placed:
                self._repo_close(token, tenant_id, "refunded")
            raise
        log.info("business_kyc client_reused")
        out = self.status(token, tenant_id)
        return {**out, "reason": "pan_reused", "words": WORDS["pan_reused"]}

    def _step(self, token: str, tenant_id: uuid.UUID, step: str, fields: dict[str, Any], *, account_type: str | None = None) -> dict[str, Any]:
        client_id, row = self._need_client(token, tenant_id)
        try:
            data = self._api.kyc_step(step, client_id, fields)
        except VoicelinkError as exc:
            if _unavailable(exc):
                raise refusal("unavailable", status=503) from None
            data = exc.data
            if step == "register-details" and "city" in exc.message.lower() and "not found" in exc.message.lower():   # VoiceLink's own list of cities per state: "City 'Anantapur' was not found in the selected state."
                raise rules.refuse({"city": "city_not_found"}) from None
            if step == "pan-verify" and _match(data) in PAN_MISMATCH:
                raise refusal(PAN_MISMATCH[_match(data)]) from None
            if step == "pan-verify":
                kind = pan_refusal_class(exc.message)
                log.warning("business_kyc pan_refused=%s status=%s words=%s fields=%s", kind, exc.status, log_words(exc.message, fields), ",".join(f for f in PAN_FIELDS if f in exc.fields) or "none")   # closed words only: never VoiceLink's text, a number or a name
                check = pan_check(self._readable(client_id)) if looks_like_a_duplicate(exc.message) else None   # the status is asked first, whatever the words say
                if check in ("matched", "checking"):   # sent again after it was taken (the photo failed, say): the step is done
                    log.info("business_kyc pan_taken_before")
                    self._repo.put(token, tenant_id, client_id, account_type, "in_progress", kept_reason(row))
                    return data
                if check in PAN_CHECK_REASON:
                    raise refusal(PAN_CHECK_REASON[check]) from None
                if kind == "duplicate" and names_another_account(exc.message, client_id):   # only when the words name another account AND the status says nothing else
                    try:   # `stuck` is what tells the team: the staff alert and e-mail read it (migration 998817)
                        self._repo.put(token, tenant_id, client_id, account_type, "stuck", "pan_already_used")
                    except Exception as err:  # noqa: BLE001 - the person still gets the answer; the ERROR line is for us
                        log.error("business_kyc stuck_not_recorded %s", err.__class__.__name__)
                    raise refusal("pan_already_used") from None
                raise refusal("pan_invalid" if kind == "invalid" else "pan_not_accepted") from None
            if step == "register-details":   # the first step: no earlier one can be missing, so it is the details
                log.warning("business_kyc details_refused status=%s fields=%s", exc.status, refused_fields(exc))
                raise refusal("refused") from None
            raise refusal({"gst-verify": "gst_invalid"}.get(step, "step_order" if exc.status == 422 else "refused")) from None
        if step == "pan-verify" and _match(data) in PAN_MISMATCH:   # (3, their PAN source does not answer now, is no failure: the PAN is saved and the shop goes on)
            raise refusal(PAN_MISMATCH[_match(data)])
        self._repo.put(token, tenant_id, client_id, account_type, "in_progress", kept_reason(row))
        return data

    def _live(self, client_id: int) -> dict[str, Any]:
        """VoiceLink's own status where an answer depends on it: 503 when it does not answer, {} when it refuses."""
        try:
            return self._api.kyc_status(client_id)
        except VoicelinkError as exc:
            if _unavailable(exc):
                raise refusal("unavailable", status=503) from None
            return {}

    def _readable(self, client_id: int) -> dict[str, Any]:
        """The same where a shop could be called stuck: a status we cannot read (refused, or none of its known names) is no verdict but "try again later"."""
        live = self._live(client_id)
        if not any(k in live for k in STATUS_KEYS):
            log.warning("business_kyc refused_without_status")
            raise refusal("unavailable", status=503)
        return live

    def details(self, token: str, tenant_id: uuid.UUID, fields: dict[str, Any]) -> dict[str, Any]:
        """May be sent again for the same client, also with the other account type, until the PAN is verified."""
        client_id, row = self._need_client(token, tenant_id)
        if row.get("account_type") not in (None, fields.get("account_type")) and self._live(client_id).get("pan_verified") is True:
            raise refusal("account_type_fixed")
        self._step(token, tenant_id, "register-details", {**fields, "term_and_condition": True}, account_type=str(fields.get("account_type")))
        return self.status(token, tenant_id)

    def pan(self, token: str, tenant_id: uuid.UUID, pan_number: str, holder_name: str, pan_dob: str) -> dict[str, Any]:
        """The date goes to VoiceLink like the PAN itself: never stored, never logged."""
        _, row = self._need_client(token, tenant_id)
        if row.get("account_type") == "individual" and rules.business_pan(pan_number):
            raise refusal("pan_is_business")
        self._step(token, tenant_id, "pan-verify", {"pan_number": pan_number.upper(), "pan_holder_name": holder_name, "pan_dob": pan_dob})
        return self.status(token, tenant_id)

    def gst(self, token: str, tenant_id: uuid.UUID, gst_number: str) -> dict[str, Any]:
        self._step(token, tenant_id, "gst-verify", {"gst_number": gst_number.upper()})
        return self.status(token, tenant_id)

    def aadhaar_start(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        """The address DigiLocker opens at, in the person's own browser (their phone). Aadhaar details never come to us."""
        data = self._step(token, tenant_id, "aadhaar-init", {"redirect_url": self._return_url})
        url = data.get("redirect_url")
        if not isinstance(url, str) or not url.startswith("https://"):
            raise refusal("refused")
        return {"redirect_url": url}

    def _photo_state(self, client_id: int) -> str | None:
        try:
            return (live_photo(self._api.kyc_status(client_id)) or {}).get("state")
        except VoicelinkError:
            return None

    def upload(self, token: str, tenant_id: uuid.UUID, document_type: str, content_type: str, content_base64: str) -> dict[str, Any]:
        client_id, row = self._need_client(token, tenant_id)
        photo = document_type == rules.LIVE_PHOTO
        types, most, too_big = (PHOTO_TYPES, MAX_PHOTO, "photo_too_big") if photo else (TYPES, MAX_FILE, "file_too_big")
        if content_type not in types or document_type not in (*rules.DOCUMENT_TYPES, rules.LIVE_PHOTO) or len(content_base64) > most * 4 // 3 + 16:
            raise refusal(too_big if len(content_base64) > most * 4 // 3 + 16 else "file_unreadable")
        try:
            content = base64.b64decode(content_base64, validate=True)
        except (binascii.Error, ValueError):
            raise refusal("file_unreadable") from None
        if not content or len(content) > most or not content.startswith(MAGIC[content_type]) or (content_type == "image/webp" and content[8:12] != b"WEBP"):
            raise refusal(too_big if len(content) > most else "file_unreadable")
        try:
            self._api.kyc_upload(client_id, document_type, f"{document_type}.{types[content_type]}", content, content_type)
        except VoicelinkError as exc:
            if _unavailable(exc):
                raise refusal("unavailable", status=503) from None
            if exc.status == 413:
                raise refusal(too_big) from None
            if photo:   # VoiceLink takes no second photo while one is waiting or approved
                state = self._photo_state(client_id)
                raise refusal("photo_already_sent" if state in ("pending", "approved") or (state is None and kept_reason(row)) else "file_unreadable") from None
            live = self._live(client_id)
            if live.get(f"{document_type}_verified") is False and not (document_type == "pan" and pan_check(live) == "checking"):   # VoiceLink takes a document only after its number is verified
                raise refusal("step_order") from None
            log.warning("business_kyc upload_refused type=%s status=%s", document_type, exc.status)
            raise refusal("file_unreadable") from None
        finally:
            del content
        if photo:
            self._note_photo(token, tenant_id)
        return self.status(token, tenant_id)

    def _note_photo(self, token: str, tenant_id: uuid.UUID) -> None:
        """VoiceLink took the live photo: kept as a closed word. The photo is sent, so a failed save must not fail the upload. A shop that is `stuck` stays so, and keeps a reason that staff need (`pan_already_used`); a verified one needs no note."""
        try:
            row = self._row(token, tenant_id)   # read again: the upload took its time
            if row is not None and (row["state"] in ("created", "in_progress", "submitted") or (row["state"] == "stuck" and row.get("reason") == "submit_refused")):
                self._repo.put(token, tenant_id, int(row["client_id"]), None, "in_progress" if row["state"] == "created" else row["state"], PHOTO_SENT)
        except Exception as err:  # noqa: BLE001
            log.warning("business_kyc photo_not_recorded %s", err.__class__.__name__)

    def submit(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        client_id, row = self._need_client(token, tenant_id)
        try:
            self._api.kyc_final_submit(client_id)
        except VoicelinkError as exc:
            if _unavailable(exc):
                raise refusal("unavailable", status=503) from None
            missing, only_photo = exc.data.get("missing_documents"), False
            if isinstance(missing, list) and missing:   # (an empty list says nothing)
                labels = [m for m in missing if isinstance(m, str) and len(m) < 40][:5]
                kinds = {document_kind(m) for m in labels}
                log.warning("business_kyc submit_missing=%s", ",".join(sorted(kinds)) or "none")
                only_photo = kinds == {"photo"}
                if not only_photo:
                    raise refusal("missing_documents", extra={"missing": labels}) from None
                if kept_reason(row) is None:
                    raise refusal("live_photo_needed", extra={"missing": labels}) from None
                # VoiceLink took a photo from us and still misses it: its status decides below, never "send it again" for ever
            live = self._readable(client_id)   # once, and before anything is called stuck
            check, photo, text = pan_check(live), live_photo(live), exc.message.lower().replace("_", " ")
            about_photo = only_photo or re.search(r"\b(photo|selfie|image|picture)\b", text) is not None
            sent = photo is None and (kept_reason(row) is not None or (about_photo and re.search(r"\bunder review\b", text) is not None))   # the status does not name the photo, but VoiceLink took one from us, or says that it looks at it
            if is_verified(live):
                self._record(token, tenant_id, client_id, "verified", None)
                return self.status(token, tenant_id)
            if check in PAN_CHECK_REASON:
                raise refusal(PAN_CHECK_REASON[check]) from None
            if (photo is not None and photo["state"] in ("none", "rejected")) or (photo is None and about_photo and not sent):
                log.warning("business_kyc submit_missing=photo")
                raise refusal("live_photo_needed") from None
            if check == "checking":   # nothing is wrong and nobody must look: the Owner submits again when the PAN is checked
                raise refusal("pan_still_checking") from None
            if photo is not None and photo["state"] == "pending":   # waiting for VoiceLink's approval, whatever the words say
                raise refusal("photo_already_sent") from None
            if any(live.get(k) in (False, "0") for k in ("pan_verified", "aadhaar_verified", *(("gst_verified",) if row.get("account_type") == "business" else ()))):   # (an individual has no GST)
                raise refusal("step_order") from None
            docs, needed = live.get("documents"), NEEDED.get(str(row.get("account_type")), NEEDED["individual"])
            gone = [DOCUMENTS[d] for d in needed if isinstance(docs, dict) and isinstance(docs.get(d), dict) and docs[d].get("uploaded") is False]
            if gone:   # named by the status as not uploaded
                raise refusal("missing_documents", extra={"missing": gone}) from None
            if live.get("is_complete") is True and says_submitted(exc.message):   # never on is_complete alone: it is true before the submit too (see is_verified)
                self._repo.put(token, tenant_id, client_id, None, "submitted", kept_reason(row))
                return self.status(token, tenant_id)
            if sent and row["state"] != "stuck" and not older_than(row, PHOTO_WAIT):   # (a stuck one stays with the person who looks)
                raise refusal("photo_already_sent") from None
            if photo is None and not sent and re.search(r"\ball (the )?(\w+ )?steps\b", text):   # VoiceLink's status does not name the photo at all: it is the one step we cannot see
                log.warning("business_kyc submit_missing=photo_unseen")
                raise refusal("live_photo_needed") from None
            self._repo.put(token, tenant_id, client_id, None, "stuck", kept_reason(row) or "submit_refused")   # not a missing document: a person at Stack19 looks (`stuck` tells the team, as above)
            raise refusal("stuck", status=409) from None
        self._repo.put(token, tenant_id, client_id, None, "submitted", kept_reason(row))
        return self.status(token, tenant_id)


# the worker's KYC pass (fast-reads review, 30 Dec 2026): business_client_pending lists the open verifications oldest first and asking does not move a row, so a fixed "first 50" would ask the same
# 50 abandoned ones forever and never a newer shop. The pass fetches up to PENDING_FETCH (the function's own cap) and asks a window of ASK_PER_TICK starting at a RANDOM row each pass (each pass
# is a new process, so nothing counts passes; a clock-based start could lock onto one window when passes come at a matching cadence). VoiceLink is still asked at most ASK_PER_TICK times a tick.
PENDING_FETCH = 200
ASK_PER_TICK = 50


def this_tick(waiting: list[Any], start: int) -> list[Any]:
    """ASK_PER_TICK rows from `start` on, wrapping round; all of them when there are not more."""
    if len(waiting) <= ASK_PER_TICK:
        return waiting
    start %= len(waiting)
    return [waiting[(start + i) % len(waiting)] for i in range(ASK_PER_TICK)]
