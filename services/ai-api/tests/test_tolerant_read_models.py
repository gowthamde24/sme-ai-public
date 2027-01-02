"""An API rolled back while a later migration is in: the database answers may carry keys this API does not know yet. The four read models drop them, never a 500
(StudentOut, AdmissionOut, CampaignOut, PreviewOut)."""

# ruff: noqa: E501

from __future__ import annotations

from app.campaigns.models import CampaignOut, PreviewOut
from app.education.models import AdmissionOut, StudentOut
from tests.cp_fakes import campaign_row
from tests.cr_fakes import admission_row, student_row

ID = "00000000-0000-4000-8000-0000000000ca"


def test_a_student_or_an_admission_with_a_key_from_a_newer_database_reads_and_drops_it() -> None:
    assert "parent_language" not in StudentOut.model_validate({**student_row(), "parent_language": "te"}).model_dump()
    assert "parent_language" not in AdmissionOut.model_validate({**admission_row(ID), "parent_language": "te"}).model_dump()


def test_a_campaign_and_its_preview_with_keys_from_a_newer_database_read_and_drop_them() -> None:
    campaign = {**campaign_row(ID), "language_choices": {"kn": "leave_out"}, "texts": {"en": "Hello."}}
    assert "texts" not in CampaignOut.model_validate(campaign).model_dump()
    preview = {"campaign": campaign, "samples": [], "samples_sha256": "a" * 64, "content_sha256": "b" * 64, "recipients": 0, "total_amount_paise": 0, "first_due": None, "last_due": None,
               "disclosure": "", "issues": [], "issue_text": {}, "sending_on": True, "languages": [], "skipped": [], "no_language_saved": 0, "meta_charges_school": True}
    out = PreviewOut.model_validate(preview).model_dump()
    assert "languages" not in out and "texts" not in out["campaign"]
