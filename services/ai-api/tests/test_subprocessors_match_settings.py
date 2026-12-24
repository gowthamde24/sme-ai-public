# ruff: noqa: E501
"""The public partner list must stay true to the production settings (owner approved the wording, 24 Dec 2026).

Who writes the assistant's answers during calls is a setting (TELEPHONY_LLM): with "haiku" it is the AI partner, with "sarvam" the
voice partner in India. The list said the India partner wrote the replies while production ran on haiku; this test ties the two
together, so the list cannot become untrue again unnoticed. If the setting changes, the list's wording must change with it
(and that is a new privacy version).
"""

from pathlib import Path

from app.dpdp.routes import public_subprocessors

PRODUCTION_API_ENV = Path(__file__).resolve().parents[3] / "deploy" / "settings" / "production" / "api.env"


def declared(name: str) -> str | None:
    for line in PRODUCTION_API_ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{name}="):
            return line.split("=", 1)[1].strip()
    return None


def row(kind: str) -> dict[str, str]:
    return next(r for r in public_subprocessors()["subprocessors"] if r["id"] == kind)


def test_who_writes_the_call_answers_matches_the_production_setting() -> None:
    llm = declared("TELEPHONY_LLM")
    ai, india = row("ai"), row("voice_india")
    if llm == "haiku":
        assert "during calls" in ai["purpose"], ai["purpose"]
        assert "call" in ai["data"], ai["data"]
        assert "repl" not in india["purpose"].lower() and "answer" not in india["purpose"].lower(), india["purpose"]
        assert "reply" not in india["data"].lower() and "words of the call" not in india["data"].lower(), india["data"]
    elif llm == "sarvam":
        assert "repl" in india["purpose"].lower() or "answer" in india["purpose"].lower(), "TELEPHONY_LLM=sarvam: the India row must say it writes the answers on calls"
        assert "during calls" not in ai["purpose"], "TELEPHONY_LLM=sarvam: the AI row must not say it writes the answers during calls"
    else:
        raise AssertionError(f"TELEPHONY_LLM={llm!r} in production: decide which partner the list names for the answers on calls")
