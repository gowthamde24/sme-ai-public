"""The notes page is told whether the notes reach a phone call whole (22 Dec 2026): the call's pack gives the notes only what is left of 1,500 tokens and drops the end of longer notes silently. ContextOut.call_fit
{fits, notes_tokens, room_tokens} comes from the same pack and the same builder as a real call; it is None when the pack cannot be read (the web then shows no line)."""

# ruff: noqa: E501
from __future__ import annotations

import uuid
from typing import Any

from app.assistant_context.service import ContextService
from app.telephony import fact_pack
from tests.eb_fakes import FakeContextRepository

T = uuid.UUID(int=9)
HOURS = {"days": [1, 2, 3, 4, 5, 6], "from_minute": 540, "to_minute": 1140}


class _Repo(FakeContextRepository):
    def __init__(self, pack: Any = None, fail: bool = False) -> None:
        super().__init__()
        self.pack, self.fail = pack, fail

    def fact_pack(self, token: str, tenant_id: uuid.UUID) -> Any:
        if self.fail:
            raise RuntimeError("42501")
        return self.pack


def _service(repo: Any) -> ContextService:
    return ContextService(repo, b"k" * 32)


def test_short_notes_fit_and_the_room_is_what_the_call_leaves() -> None:
    repo = _Repo({"notes": "ignored: the page's own notes are measured", "hours": HOURS, "prices": [], "faqs": []})
    repo.save("tok", T, "We sell Dharmavaram silk sarees.\nParking behind the shop.", 0, "added")
    fit = _service(repo).get("tok", T).call_fit
    others = fact_pack.build({"hours": HOURS}).tokens
    assert fit is not None and fit.fits and fit.room_tokens == fact_pack.MAX_TOKENS - others and 0 < fit.notes_tokens < 40


def test_long_telugu_notes_do_not_fit_and_say_so() -> None:
    repo = _Repo({"hours": HOURS})
    long_notes = "\n".join("మా షాప్ లో పట్టు చీరలు, కాటన్ చీరలు, పెళ్లి చీరలు అన్నీ దొరుకుతాయి అండీ." for _ in range(60))
    repo.save("tok", T, long_notes, 0, "added")
    fit = _service(repo).get("tok", T).call_fit
    assert fit is not None and not fit.fits and fit.notes_tokens > fit.room_tokens


def test_the_answer_of_a_save_carries_it_too() -> None:
    from types import SimpleNamespace

    repo = _Repo({"hours": HOURS})
    runtime: Any = SimpleNamespace(tasks=None)
    ctx: Any = SimpleNamespace(principal=SimpleNamespace(token="tok"), tenant=SimpleNamespace(id=T))
    out = _service(repo).save(runtime, ctx, "We sell silk sarees.", 0)
    assert out.version == 1 and out.call_fit is not None and out.call_fit.fits


def test_no_pack_no_line() -> None:
    assert _service(_Repo(fail=True)).get("tok", T).call_fit is None, "a refused read (before the Owner may read the pack) shows no line"
    assert _service(_Repo(pack=None)).get("tok", T).call_fit is None
    assert _service(FakeContextRepository()).get("tok", T).call_fit is None, "an older repository without the read"


def test_the_measure_is_the_calls_own_amounts_taken_out_and_blank_lines_ignored() -> None:
    repo = _Repo({})
    repo.save("tok", T, "Rs 500 to Rs 1,00,000\n\n\nOpen 9 to 7", 0, "added")
    fit = _service(repo).get("tok", T).call_fit
    lines = [" ".join(x.split()) for x in fact_pack.strip_amounts("Rs 500 to Rs 1,00,000\n\n\nOpen 9 to 7").splitlines() if x.strip()]
    assert fit is not None and fit.notes_tokens == sum(fact_pack.tokens(x) for x in lines) and fit.room_tokens == fact_pack.MAX_TOKENS - fact_pack.build({}).tokens


def test_a_pack_the_builder_cannot_read_hides_the_line_and_never_breaks_the_page() -> None:
    repo = _Repo({"hours": {"days": "not a list"}, "prices": [{"paise": "x"}], "faqs": "nope"})
    repo.save("tok", T, "We sell silk sarees.", 0, "added")
    out = _service(repo).get("tok", T)
    assert out.notes == "We sell silk sarees."   # the page still answers
