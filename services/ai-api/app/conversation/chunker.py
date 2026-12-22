"""Cut the model's reply into pieces the voice can start on (job natural-voice): the FIRST piece goes to the voice as soon as it is a clause (a comma, a stop, or 100 characters), so the caller hears the
start of the answer while the model is still writing the rest. Later pieces go at sentence ends, never longer than 150 characters. Never waits for the whole reply.

Works for the scripts of our languages: the sentence marks are `. ! ? | ... ;` and the danda; a comma ends the FIRST piece only (a comma in the middle of a long reply is a breath, not a stop).
A short acknowledgement at the start is not a piece by itself (see OPENER_WORDS)."""

# ruff: noqa: E501

from __future__ import annotations

FIRST_MIN = 6       # a first piece shorter than this ("Hmm,") is too little to speak (Telugu counts code points: "హా అండీ," is 8)
FIRST_SOFT_MAX = 44   # no clause mark yet: cut at the last space before this (was 100; Track C, 15 Nov 2026: the caller waited for a whole sentence before the voice could start, about 250 ms of the 1.2 s at p50)
HARD_MAX = 150
# an acknowledgement ("సరే అండీ,", "Okay sure.") is never a piece of its own: spoken as a separate request it comes out with its own tune and weight, like another voice (owner, 30 Nov 2026).
# It goes with the words that follow it, up to the next mark or OPENER_SOFT_MAX characters; a reply that is ONLY the acknowledgement is handed out when the reply ends.
OPENER_WORDS, OPENER_CHARS, OPENER_SOFT_MAX = 2, 18, 36
STOPS = "!?।…;"      # always end a piece (a '.' too, unless it sits inside a number)
CLAUSE = ",:"        # end the FIRST piece only


def _only_an_opener(piece: str) -> bool:
    return len(piece.strip()) < OPENER_CHARS and len(piece.split()) <= OPENER_WORDS


def _starts_with_an_opener(buf: str) -> bool:
    for i, ch in enumerate(buf[:OPENER_CHARS]):
        if ch in CLAUSE or ch in STOPS or ch == ".":
            return _only_an_opener(buf[: i + 1])
    return False


def _a_whole_closing_line(buf: str) -> bool:
    """The reply in hand is only our closing thank-you, complete ("ठीक है जी, thank you."): one short line, said in one breath, never cut at its comma (21 Dec 2026)."""
    from app.telephony.closing import thanks_only

    line = buf.strip()
    return line[-1:] in ".!।" and thanks_only(line)


class ClauseBuffer:
    def __init__(self) -> None:
        self._buf = ""
        self._sent = 0  # pieces already handed out

    def feed(self, delta: str) -> list[str]:
        self._buf += delta
        out: list[str] = []
        while (piece := self._take()) is not None:
            out.append(piece)
        return out

    def flush(self) -> list[str]:
        rest = self._buf.strip()
        self._buf = ""
        if rest:
            self._sent += 1
            return [rest]
        return []

    def _take(self) -> str | None:
        buf = self._buf
        first = self._sent == 0
        for i, ch in enumerate(buf):
            end = False
            if ch in STOPS:
                end = True
            elif ch == ".":
                nxt = buf[i + 1] if i + 1 < len(buf) else ""
                prev = buf[i - 1] if i else ""
                if nxt == "" and prev.isdigit():
                    return self._cut_long(buf, first)  # '2.' might be '2.5': wait for the next piece of text
                end = not (prev.isdigit() and nxt.isdigit())
            elif first and ch in CLAUSE:
                end = True
            if end and (i + 1 >= (FIRST_MIN if first else 1) or ch in "!?।"):
                if first and (_only_an_opener(buf[: i + 1]) or (ch in CLAUSE and _a_whole_closing_line(buf))):
                    continue
                return self._emit(i + 1)
            if i + 1 >= HARD_MAX:
                break
        return self._cut_long(buf, first)

    def _cut_long(self, buf: str, first: bool) -> str | None:
        limit = (OPENER_SOFT_MAX if _starts_with_an_opener(buf) else FIRST_SOFT_MAX) if first else HARD_MAX
        if len(buf) < limit:
            return None
        cut = buf.rfind(" ", 0, limit)
        return self._emit(cut + 1 if cut > 0 else limit)

    def _emit(self, n: int) -> str | None:
        piece, self._buf = self._buf[:n].strip(), self._buf[n:].lstrip()
        if not piece:
            return None
        self._sent += 1
        return piece
