"""Cut the model's reply into pieces the voice can start on (job natural-voice): the FIRST piece goes to the voice as soon as it is a clause (a comma, a stop, or 100 characters), so the caller hears the
start of the answer while the model is still writing the rest. Later pieces go at sentence ends, never longer than 150 characters. Never waits for the whole reply.

Works for the scripts of our languages: the sentence marks are `. ! ? | ... ;` and the danda; a comma ends the FIRST piece only (a comma in the middle of a long reply is a breath, not a stop).
A short acknowledgement at the start is not a piece by itself (see OPENER_WORDS)."""

# ruff: noqa: E501

from __future__ import annotations

from collections.abc import Callable

from app.conversation import number_cuts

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
    def __init__(self, hold: Callable[[str], bool] | None = None) -> None:
        self._hold = hold   # asked before the FIRST piece goes out in the middle of its sentence: True keeps it until the sentence ends (or HARD_MAX): a stated time nobody can judge yet
        self._buf = ""
        self._sent = 0  # pieces already handed out

    def already_started(self) -> None:
        """Something is being said in front of this reply: what follows goes at sentence ends."""
        self._sent = max(self._sent, 1)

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
                short = number_cuts.ends_no_sentence(buf[:i], buf[i + 1:])
                if short is None:
                    return self._cut_long(buf, first)   # the next piece of text says whether it is "No. 5"
                if short:
                    continue
                end = not (prev.isdigit() and nxt.isdigit()) and not number_cuts.after_currency(buf[:i]) and not number_cuts.in_am_pm(buf[:i], buf[i + 1:])
            elif first and ch in CLAUSE:
                inside = number_cuts.in_figures(buf, i)   # "10:30", "15,000": a mark inside a number is no breath
                if inside is None:
                    return self._cut_long(buf, first)   # the next piece of text says which it is
                if ch == "," and not inside:   # "twenty thousand, five hundred rupees" is one amount
                    inside = number_cuts.between_numbers(buf, i)
                    if inside is None:
                        return self._cut_long(buf, first)
                end = not inside
            if end and (i + 1 >= (FIRST_MIN if first else 1) or ch in "!?।"):
                if first and (_only_an_opener(buf[: i + 1]) or (ch in CLAUSE and _a_whole_closing_line(buf))):
                    continue
                if first and ch in CLAUSE and self._hold is not None and self._hold(buf[: i + 1]):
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
        if cut <= 0:
            return self._emit(limit)
        at = number_cuts.safe_cut(buf, cut + 1, longest=HARD_MAX)   # never inside a price or a stated time: the voice guard sees it whole (24 Dec 2026)
        if at is None or (first and len(buf) < HARD_MAX and self._hold is not None and self._hold(buf[:at])):
            return None
        return self._emit(at)

    def _emit(self, n: int) -> str | None:
        piece, self._buf = self._buf[:n].strip(), self._buf[n:].lstrip()
        if not piece:
            return None
        self._sent += 1
        return piece
