"""Sentences built from parts, to compare how a refusal is read now with how it was read before 27 Dec 2026 (main 40b00d60b). The old answers are in fixtures/refusal_before.json, one letter a sentence in the order of `sentences()`:
s stop, u unsure, n nothing. Written once, from the old file:  python -m tests.refusal_compare <the old triggers.py>
After a change of the parts it has to be written again from that same old file."""

# ruff: noqa: E501, RUF001

from __future__ import annotations

import importlib.util
import json
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

FIXTURE = Path(__file__).parent / "fixtures" / "refusal_before.json"
JOINERS = (". ", ", ", " ")

# {x}: where a time, a person or a place goes. The first of EXTRA is nothing: then the refusal is all that is said
WISHES = {
    "en": ("call me tomorrow", "please call me in the evening", "yes, you can call me"),
    "te": ("రేపు కాల్ చేయండి", "సాయంత్రం ఫోన్ చేయండి", "call చేయండి"),
    "hi": ("कल कॉल करना", "शाम को फोन कीजिए", "मुझे call करो"),
    "kn": ("ನಾಳೆ ಕರೆ ಮಾಡಿ", "ಸಂಜೆ ಫೋನ್ ಮಾಡಿ", "ನನಗೆ call ಮಾಡಿ"),
}
REFUSALS = {
    "en": ("don't call{x}", "no, do not call{x} again", "never phone{x}", "please stop calling{x}", "no more calls{x}", "please not to call{x} any more"),
    "te": ("{x}కాల్ చేయకండి", "వద్దు, {x}మళ్ళీ కాల్ చేయకండి", "{x}ఫోన్ చేయొద్దు", "{x}ఇంకెప్పుడూ కాల్ వద్దు", "{x}call చేయకండి", "దయచేసి {x}ఫోన్ చెయ్యకండి"),
    "hi": ("{x}कॉल मत करना", "नहीं, {x}फिर कॉल मत कीजिए", "{x}दोबारा फोन मत करिए", "नहीं, {x}फोन नहीं करना", "{x}कभी कॉल न करें", "{x}call मत करो"),
    "kn": ("{x}ಕಾಲ್ ಮಾಡಬೇಡಿ", "ಬೇಡ, {x}ಮತ್ತೆ ಕರೆ ಮಾಡಬೇಡಿ", "{x}ಫೋನ್ ಮಾಡಬೇಡಿ", "{x}ಇನ್ನು ಮೇಲೆ ಫೋನ್ ಮಾಡಬೇಡ", "{x}ಕರೆ ಮಾಡಬೇಡಿ", "{x}call ಮಾಡಬೇಡಿ"),
}
EXTRA = {   # nothing, "me", then a time, a person, a place, another number, sir or madam as somebody else
    "en": ("", " me", " in the morning", " before ten", " my wife", " the driver", " at the shop", " that number", " sir", " to madam"),
    "te": ("", "నాకు ", "ఉదయం ", "పది గంటలకు ముందు ", "మా ఆవిడకి ", "డ్రైవర్ కి ", "షాపుకి ", "ఆ నంబర్ కి ", "సార్ కి ", "మేడం కు "),
    "hi": ("", "मुझे ", "सुबह ", "दस बजे से पहले ", "मेरी पत्नी को ", "ड्राइवर को ", "दुकान पर ", "उस नंबर पर ", "सर को ", "मैडम को "),
    "kn": ("", "ನನಗೆ ", "ಬೆಳಿಗ್ಗೆ ", "ಹತ್ತು ಗಂಟೆಗೆ ಮೊದಲು ", "ಅವರಿಗೆ ", "ಡ್ರೈವರ್ ಗೆ ", "ಅಂಗಡಿಗೆ ", "ಆ ನಂಬರ್ ಗೆ ", "ಸರ್ ಗೆ ", "ಮೇಡಂ ಅವರಿಗೆ "),
}
SOMEBODY = 5   # the driver: when THEY rang us, nobody calls them for that (an exception of its own, reviewed 27 Dec)

OFF = ("remove my number", "remove my name", "remove this number", "take me off", "take my number off", "take my name off")
OWNER = ("your", "the", "this")
PLACE = ("", "waiting", "guest", "order", "bill", "booking", "appointment", "wedding", "visit", "call", "calling", "marketing", "customer")
THING = ("", " list", " calls", " offers", " reminders", " card offers", " messages", " list for bill reminders", " list and call me")
OFF_INDIAN = {
    "te": (("", "మీ "), ("", "వెయిటింగ్ ", "గెస్ట్ ", "ఆర్డర్ ", "బిల్ ", "కాల్ ", "ఆఫర్ "), ("లిస్ట్ నుంచి ",), ("నా నంబర్ తీసేయండి", "నా పేరు తీసేయండి")),
    "hi": (("", "आपके "), ("", "वेटिंग ", "गेस्ट ", "ऑर्डर ", "बिल ", "कॉल ", "ऑफर "), ("लिस्ट से ",), ("मेरा नंबर हटा दो", "मेरा नाम हटा दो")),
    "kn": (("", "ನಿಮ್ಮ "), ("", "ವೇಟಿಂಗ್ ", "ಗೆಸ್ಟ್ ", "ಆರ್ಡರ್ ", "ಬಿಲ್ ", "ಕಾಲ್ ", "ಆಫರ್ "), ("ಲಿಸ್ಟ್ ನಿಂದ ",), ("ನನ್ನ ನಂಬರ್ ತೆಗೆದುಹಾಕಿ", "ನನ್ನ ಹೆಸರು ತೆಗೆದುಹಾಕಿ")),
}


@dataclass(frozen=True)
class Sentence:
    text: str
    kind: str        # "alone", "wish_first", "wish_last", "off"
    only: bool       # nothing in the refusal besides the refusal
    somebody: bool = False
    ordinary: bool = False   # a list or a paper that has nothing to do with calling, and no word of calls, offers or reminders


def sentences() -> Iterator[Sentence]:
    for lang in WISHES:
        for refusal in REFUSALS[lang]:
            for at, extra in enumerate(EXTRA[lang]):
                said, only, somebody = refusal.format(x=extra), at < 2, at == SOMEBODY
                yield Sentence(said, "alone", only, somebody)
                for wish in WISHES[lang]:
                    for joiner in JOINERS:
                        yield Sentence(wish + joiner + said, "wish_first", only, somebody)
                        yield Sentence(said + joiner + wish, "wish_last", only, somebody)
    for off in OFF:
        for owner in OWNER:
            for place in PLACE:
                for thing in THING:
                    if place or thing:
                        text = f"{off} {'' if off.endswith('off') else 'from '}{owner} {place}{thing}".replace("  ", " ")
                        waits = place in ("waiting", "guest") or (owner != "your" and place in ("order", "bill", "booking", "appointment"))
                        yield Sentence(text, "off", place in ("", "call", "calling") and thing == " list", ordinary=waits and thing in ("", " list"))
    for parts in OFF_INDIAN.values():
        for whose in parts[0]:
            for at, place in enumerate(parts[1]):
                for end in parts[3]:
                    yield Sentence(whose + place + parts[2][0] + end, "off", False, ordinary=at in (1, 2) or (not whose and at in (3, 4)))


def before() -> str:
    return "".join(json.loads(FIXTURE.read_text())["answers"])


if __name__ == "__main__":
    spec = importlib.util.spec_from_file_location("old_triggers", sys.argv[1])
    assert spec is not None and spec.loader is not None
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    letters = "".join({"stop": "s", "unsure": "u", None: "n"}[old.refusal_kind(one.text)] for one in sentences())
    FIXTURE.parent.mkdir(exist_ok=True)
    FIXTURE.write_text(json.dumps({"from": "main 40b00d60b, app/telephony/triggers.py", "answers": [letters[at : at + 160] for at in range(0, len(letters), 160)]}, indent=0) + "\n")
    print(len(letters))
