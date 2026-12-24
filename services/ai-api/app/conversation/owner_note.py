"""The owner's instruction for ONE reply (the phone's whisper) rides in the last user message of that one request (3 Dec 2026). Everything that reads the CALLER's words out of a request (the refusal, the
identity question, the person-asked triggers, the question test for the goodbye) must see the caller's words only: `caller_text` cuts the note off. Pure functions."""

# ruff: noqa: E501
from __future__ import annotations

MARK = "[THE OWNER'S INSTRUCTION FOR THIS REPLY ONLY."
LANGUAGE_MARK = "[THE CALL'S LANGUAGE."


def with_language(content: str, language: str) -> str:
    """After the call has changed its language (24 Dec 2026: in 5 of 15 simulated calls that became Hindi or Kannada the model still wrote 7 answers in Telugu, like the lines before it in the history): which language and letters to answer in, where the
    model reads it last. For this request only: never in the history."""
    return f"{content}\n\n{LANGUAGE_MARK} The call is in {language} now, whatever language the lines above are in. Write the whole answer in {language}, in its own letters (everyday English words may stay), unless the caller asks here for another language.]"


def caller_text(content: str) -> str:
    """The caller's own words of a user message that may carry notes for this one reply after them."""
    cuts = [at for at in (content.find(MARK), content.find(LANGUAGE_MARK)) if at >= 0]
    return content[: min(cuts)].rstrip() if cuts else content
