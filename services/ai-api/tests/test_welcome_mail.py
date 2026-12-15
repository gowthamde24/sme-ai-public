"""The founder welcome mail (15 Dec 2026): English only, once per person, a switch that is off by default, and logs that hold counts only."""

# ruff: noqa: E501

from __future__ import annotations

import logging
from typing import Any

from app.billing.mail import FakeEmailSender
from app.config import Settings
from app.ops.welcome_mail import WelcomeMail, build_email, load_template

PERSON: dict[str, Any] = {"user_id": "11111111-1111-1111-1111-111111111111", "tenant_id": "22222222-2222-2222-2222-222222222222", "email": "asha@example.com", "first_name": "Asha",
                          "business_name": "Asha Sarees", "business_type": "saree_shop", "language": "te", "credit_paise": 5000}


class FakeRpc:
    def __init__(self, items: list[dict[str, Any]]) -> None:
        self.items, self.asked = items, 0
        self.marks: list[tuple[str, bool]] = []

    def object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        assert function == "scheduler_welcome_mail_due"
        self.asked += 1
        return {"items": self.items}

    def call(self, token: str, function: str, args: dict[str, Any]) -> Any:
        assert function == "scheduler_welcome_mail_mark"
        self.marks.append((args["p_user_id"], args["p_sent"]))


def test_the_mail_is_english_from_the_founder_with_the_filled_fields() -> None:
    mail = build_email(PERSON, load_template())
    assert mail is not None
    assert mail.from_name == "Gowtham from Stack19" and mail.reply_to == "support@stack19.com" and mail.idempotency_key == "welcome-11111111-1111-1111-1111-111111111111"
    assert mail.subject == "Welcome to Stack19, Asha Sarees is ready"
    assert mail.body.startswith("Hi Asha,\n\n")
    assert "saree shop" in mail.body and "speaks Telugu" in mail.body and "₹50" in mail.body and "/add-lead" in mail.body and "/talk" in mail.body
    assert "22222222-2222-2222-2222-222222222222" in mail.body   # the tenant id is part of the app links
    assert "{" not in mail.body and "}" not in mail.body       # no field is left unfilled
    assert mail.html is not None and "Asha Sarees" in mail.html


def test_no_first_name_and_no_credit_drop_their_lines_and_a_bad_row_sends_nothing() -> None:
    mail = build_email({**PERSON, "first_name": "", "credit_paise": 0}, load_template())
    assert mail is not None and mail.body.startswith("Hi,\n\n") and "free start credit" not in mail.body.lower()
    assert build_email({**PERSON, "email": ""}, load_template()) is None
    assert "your language" in (build_email({**PERSON, "language": "zz"}, load_template()) or mail).body   # an unknown code never shows a code
    nasty = build_email({**PERSON, "business_name": "Evil\nBcc: x@y.z"}, load_template())
    assert nasty is not None and "\n" not in nasty.subject   # a line break in a name cannot add a header


def test_run_sends_marks_each_person_and_logs_counts_only(caplog: Any) -> None:
    sender = FakeEmailSender()
    rpc = FakeRpc([PERSON, {**PERSON, "user_id": "33333333-3333-3333-3333-333333333333", "email": "ravi@example.com", "first_name": "Ravi"}])
    with caplog.at_level(logging.INFO):
        assert WelcomeMail(rpc, sender).run("tok") == 2
    assert [m.to for m in sender.sent] == ["asha@example.com", "ravi@example.com"]
    assert rpc.marks == [("11111111-1111-1111-1111-111111111111", True), ("33333333-3333-3333-3333-333333333333", True)]
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert "2 due, 2 sent" in logged and "asha" not in logged.lower() and "example.com" not in logged and "Asha Sarees" not in logged


def test_a_refused_send_is_marked_failed_and_nobody_due_sends_nothing() -> None:
    class Refusing:
        name = "refusing"

        def send(self, message: Any) -> bool:
            return False

    rpc = FakeRpc([PERSON])
    assert WelcomeMail(rpc, Refusing()).run("tok") == 0 and rpc.marks == [("11111111-1111-1111-1111-111111111111", False)]
    empty = FakeRpc([])
    assert WelcomeMail(empty, FakeEmailSender()).run("tok") == 0 and empty.marks == []


def test_the_switch_is_off_by_default() -> None:
    assert Settings.model_fields["welcome_mail"].default is False
