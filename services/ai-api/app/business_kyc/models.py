"""Shapes of the business KYC routes (docs/contracts/business-kyc.md). Identity numbers go in, never come back out."""

# ruff: noqa: E501

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LivePhotoOut(_Strict):
    state: Literal["none", "pending", "approved", "rejected"]
    reason: Literal["unclear", "too_dark", "face_not_visible", "no_match", "other"] | None   # of a rejected photo only


class StatusOut(_Strict):
    state: Literal["not_started", "waiting_for_line", "created", "in_progress", "submitted", "verified", "stuck"]
    account_type: Literal["individual", "business"] | None
    step: str | None
    steps: dict[str, bool]
    aadhaar_verified: bool | None = None   # the DigiLocker check reached VoiceLink (None until VoiceLink says; false while it is still pending)
    pan_check: Literal["matched", "checking", "name_mismatch", "date_mismatch"] | None = None   # what VoiceLink says about the PAN now; the two mismatches open the PAN step again (`reason` says it too); null when it does not say
    live_photo: LivePhotoOut | None = Field(default=None, exclude_if=lambda v: v is None)   # the person's live photo at VoiceLink (its team looks at it; nothing waits for that); ABSENT when VoiceLink was not asked, did not answer or does not name it
    missing: list[str]
    reason: str | None
    words: str | None
    # audit 22 Dec (item 13), display only (the hold itself is the database's, line_reserve_place): what pressing Start holds now (0 for a billing-exempt workspace; null when it cannot be read) and
    # whether the balance covers it (an exempt workspace always can; true when the balance cannot be read, as Start itself then answers 402 credits_needed with the amount)
    hold_paise: int | None = None
    can_afford: bool = True
    reserve: dict[str, object] | None = None   # the first month of the number held on the wallet: {state: none|held|refunded|applied, amount_paise, amount_text, price_paise, price_text, due_at}


class StartIn(_Strict):
    """Optional: a caller that sends no body or `{}` starts as before."""

    account_type: str | None = None   # individual | business: kept with the verification, so a reload shows the choice (checked by rules.check_account_type)


class DetailsIn(_Strict):
    """Lenient on purpose: every rule is checked by app/business_kyc/rules.py, which answers 422 `kyc_fields_invalid` with a closed word per field (`reasons`), never the value."""

    account_type: str | None = None
    business_name: str | None = None
    full_name: str | None = None
    phone: str | None = None
    billing_address: str | None = None
    state: str | None = None
    city: str | None = None
    pincode: str | None = None
    accept_terms: bool | None = None


class PanIn(_Strict):
    pan_number: str | None = None
    holder_name: str | None = None
    pan_dob: str | None = None   # YYYY-MM-DD: the date of birth on the PAN, or the date of incorporation of a business


class GstIn(_Strict):
    gst_number: str | None = None


class AadhaarOut(_Strict):
    redirect_url: str


class UploadIn(_Strict):
    document_type: str | None = None   # pan | aadhaar | gst (checked by rules.check_document)
    content_type: str | None = None    # image/jpeg | image/png | application/pdf
    content_base64: str


class LivePhotoIn(_Strict):
    content_type: str | None = None    # image/jpeg | image/png | image/webp (checked by rules.check_photo)
    content_base64: str
