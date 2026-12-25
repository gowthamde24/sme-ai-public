"""The owner's instruction for ONE reply (the phone's whisper) rides in the last user message of that one request (3 Dec 2026). Everything that reads the CALLER's words out of a request (the refusal, the
identity question, the person-asked triggers, the question test for the goodbye) must see the caller's words only: `caller_text` cuts the note off. Pure functions."""

# ruff: noqa: E501
from __future__ import annotations

import re
from collections.abc import AsyncIterator, Callable

MARK = "[THE OWNER'S INSTRUCTION FOR THIS REPLY ONLY."
LANGUAGE_MARK = "[THE CALL'S LANGUAGE."
PRICE_MARK = "[PRICE CHECK."


def with_language(content: str, language: str) -> str:
    """After the call has changed its language (24 Dec 2026: in 5 of 15 simulated calls that became Hindi or Kannada the model still wrote 7 answers in Telugu, like the lines before it in the history): which language and letters to answer in, where the
    model reads it last. For this request only: never in the history."""
    return f"{content}\n\n{LANGUAGE_MARK} The call is in {language} now, whatever language the lines above are in. Write the whole answer in {language}, in its own letters (everyday English words may stay), unless the caller asks here for another language.]"


_PRICE_NOTE = (
    f"{PRICE_MARK} Are the caller's words, or your own last question to them, about cost in any way (price, rate, fee, rent, deposit, package, offer, discount, budget, cheaper), or do they go on from a price to another item? "
    "Then give the listed amount for what they asked. If not: no price or amount in this reply; if they say what they want, say whether you have it and ask one helpful question. "
    "The owner's notes win if they say to tell prices first, together with the item, or never.]"
)


def with_price_check(content: str) -> str:
    """The rule about prices beside the caller's words (25 Dec 2026: a price was told at once to somebody who only named an item, although the call's instructions say to wait). It asks the model to judge, it does not claim that no price was asked:
    a word our lists never heard of is still a price question. For this request only: never in the history. When it is added: app/telephony/price_note.py."""
    return f"{content}\n\n{_PRICE_NOTE}"


def caller_text(content: str) -> str:
    """The caller's own words of a user message that may carry notes for this one reply after them."""
    cuts = [at for at in (content.find(MARK), content.find(LANGUAGE_MARK), content.find(PRICE_MARK)) if at >= 0]
    return content[: min(cuts)].rstrip() if cuts else content


_STARTS = tuple(" ".join(m.rstrip(".").casefold().split()) for m in ("[THE OWNER'S INSTRUCTION", LANGUAGE_MARK, PRICE_MARK))


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\u2019", "'").casefold())


# the last words of the notes that are always the same: a repeated note ends there, also when its closing bracket is missing
_ENDS = ("together with the item, or never.", "unless the caller asks here for another language.")
_CLOSES = {"[": "]", "(": ")"}


async def unspoken(pieces: AsyncIterator[str], cut: Callable[[], None]) -> AsyncIterator[str]:
    """The model's text without a note of ours it repeats: a bracket, "[" or "(", that starts with one of the marks goes, up to its end (or the note's last words, or the end of the reply), before anything is spoken or written down. Any other
    bracket passes. `cut` is told once for each. Text is held back only from a bracket on, and only while it may still become one of the marks."""
    held, depth, opened, inside, ended = "", 0, "[", "", False
    async for piece in pieces:
        held += piece
        while held:
            if ended:   # right behind the note's last words: its closing bracket goes too
                held = held.lstrip()
                if not held:
                    break
                held, ended = held.removeprefix(_CLOSES[opened]), False
                continue
            if depth:   # inside a note: find its end (an instruction may hold brackets of its own)
                c, held = held[0], held[1:]
                inside = (inside + c)[-120:]
                if c == opened:
                    depth += 1
                elif c == _CLOSES[opened]:
                    depth -= 1
                elif c == "." and _plain(inside).endswith(_ENDS):
                    depth, ended = 0, True
                continue
            at = next((i for i, c in enumerate(held) if c in _CLOSES), -1)
            if at < 0:
                yield held
                held = ""
                break
            if at:
                yield held[:at]
                held = held[at:]
            start = "[" + _plain(held[1:])
            if any(start.startswith(mark) for mark in _STARTS):
                cut()
                held, depth, opened, inside = held[1:], 1, held[0], ""
            elif any(mark.startswith(start.rstrip()) for mark in _STARTS):
                break   # may still become one
            else:
                yield held[0]
                held = held[1:]
    if held and not depth and not ended:
        yield held
