"""The owner's instruction for ONE reply (the phone's whisper) rides in the last user message of that one request (3 Dec 2026). Everything that reads the CALLER's words out of a request (the refusal, the
identity question, the person-asked triggers, the question test for the goodbye) must see the caller's words only: `caller_text` cuts the note off. Pure functions."""

# ruff: noqa: E501
from __future__ import annotations

MARK = "[THE OWNER'S INSTRUCTION FOR THIS REPLY ONLY."


def caller_text(content: str) -> str:
    """The caller's own words of a user message that may carry the owner's one-reply note after them."""
    cut = content.find(MARK)
    return content if cut < 0 else content[:cut].rstrip()
