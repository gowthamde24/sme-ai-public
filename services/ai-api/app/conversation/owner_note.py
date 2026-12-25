"""The owner's instruction for ONE reply (the phone's whisper) rides in the last user message of that one request (3 Dec 2026). Everything that reads the CALLER's words out of a request (the refusal, the
identity question, the person-asked triggers, the question test for the goodbye) must see the caller's words only: `caller_text` cuts the note off. Pure functions."""

# ruff: noqa: E501
from __future__ import annotations

import re
from collections.abc import AsyncIterator, Callable

MARK = "[THE OWNER'S INSTRUCTION FOR THIS REPLY ONLY."
LANGUAGE_MARK = "[THE CALL'S LANGUAGE."
PRICE_MARK = "[NO PRICE WAS ASKED."


def with_language(content: str, language: str) -> str:
    """After the call has changed its language (24 Dec 2026: in 5 of 15 simulated calls that became Hindi or Kannada the model still wrote 7 answers in Telugu, like the lines before it in the history): which language and letters to answer in, where the
    model reads it last. For this request only: never in the history."""
    return f"{content}\n\n{LANGUAGE_MARK} The call is in {language} now, whatever language the lines above are in. Write the whole answer in {language}, in its own letters (everyday English words may stay), unless the caller asks here for another language.]"


def with_no_price(content: str) -> str:
    """The caller named what they want and nobody has spoken of money (25 Dec 2026: a price was told at once, although the call's instructions say to wait). The last sentence is for a question our own word check did not know.
    For this request only: never in the history. When it is added: app/telephony/price_note.py."""
    return (f"{content}\n\n{PRICE_MARK} The caller has not asked what it costs. Give no price or amount in this reply; if they say what they want, say whether you have it and ask one helpful question. "
            "If their words do ask for a price, tell it, unless the owner's notes say not to.]")


def caller_text(content: str) -> str:
    """The caller's own words of a user message that may carry notes for this one reply after them."""
    cuts = [at for at in (content.find(MARK), content.find(LANGUAGE_MARK), content.find(PRICE_MARK)) if at >= 0]
    return content[: min(cuts)].rstrip() if cuts else content


_STARTS = tuple(" ".join(m.rstrip(".").casefold().split()) for m in ("[THE OWNER'S INSTRUCTION", LANGUAGE_MARK, PRICE_MARK))


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\u2019", "'").casefold())


async def unspoken(pieces: AsyncIterator[str], cut: Callable[[], None]) -> AsyncIterator[str]:
    """The model's text without a note of ours it repeats: a bracket that starts with one of the marks goes, up to its end (or the end of the reply), before anything is spoken or written down. Any other
    bracket passes. `cut` is told once for each. Text is held back only from a "[" on, and only while it may still become one of the marks."""
    held, depth = "", 0
    async for piece in pieces:
        held += piece
        while held:
            if depth:   # inside a note: find its end (an instruction may hold brackets of its own)
                at = next((i for i, c in enumerate(held) if c in "[]"), None)
                if at is None:
                    held = ""
                    break
                depth += 1 if held[at] == "[" else -1
                held = held[at + 1 :]
                continue
            at = held.find("[")
            if at < 0:
                yield held
                held = ""
                break
            if at:
                yield held[:at]
                held = held[at:]
            start = _plain(held)
            if any(start.startswith(mark) for mark in _STARTS):
                cut()
                held, depth = held[1:], 1
            elif any(mark.startswith(start.rstrip()) for mark in _STARTS):
                break   # may still become one
            else:
                yield held[0]
                held = held[1:]
    if held and not depth:
        yield held
