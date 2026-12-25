"""A clear wish to talk to the owner or the manager, on an OUTGOING goal call (24 Dec 2026). There the model may promise nothing and no to-do is written for what it says, so a wish the code does not hear is lost.

A match ENDS the call (the fixed hand-over line, then Today shows it), so this is strict: one clause of the turn must be the wish and nothing else, with polite words, "about the price" or "please" around it. It is no wish when the
person speaks of their OWN owner, or will ask somebody and tell us. An incoming call does not use this: its words are in triggers.py. English, Telugu, Hindi, Kannada; no native speaker has read the lists."""

# ruff: noqa: E501

from __future__ import annotations

import re
from collections.abc import Callable

from app.telephony import triggers
from app.text_rules import hindi_spellings

_EN = r"(?:shop\s+|store\s+)?(?:owner|manager|boss|proprietor)"
_TE = r"(?:owner|ఓనర్|ఓనరు|యజమాని|మేనేజర్|manager|boss|బాస్)(?:\s*గారి?)?"
_HI = r"(?:owner|ओनर|मालिक|मालकिन|मैनेजर|manager|boss|बॉस)(?:\s*(?:जी|साहब|साहिब|सर))?"
_KN = r"(?:owner|ಓನರ್|ಓನರ|ಮಾಲೀಕರು?|ಮಾಲಿಕರು?|ಮಾಲೀಕ|ಮ್ಯಾನೇಜರ್|manager|boss|ಬಾಸ್)"

_POLITE = (
    r"(?:ok|okay|no|yes|yeah|hello|hi|hey|please|sorry|sir|madam|ma'am|so|actually|just|well|look|"
    r"సరే|ఓకే|హలో|లేదు|కాదు|అండి|అండీ|సార్|మేడం|ప్లీజ్|"
    r"ठीक है|ठीक|ओके|हेलो|हैलो|नहीं|जी|हाँ|सर|मैडम|प्लीज|"
    r"ಸರಿ|ಓಕೆ|ಹಲೋ|ಇಲ್ಲ|ರೀ|ಸರ್|ಮೇಡಂ|ಪ್ಲೀಸ್)"
)
_THE = r"(?:the\s+|your\s+|an?\s+)?"
_WISHES = (
    # ---- English
    rf"(?:can|could|may)\s+i\s+(?:please\s+|just\s+)?(?:talk|speak)\s+(?:to|with)\s+{_THE}{_EN}",
    rf"(?:let\s+me|i\s+want\s+to|i'?d\s+like\s+to|i\s+would\s+like\s+to|i\s+wish\s+to)\s+(?:please\s+|just\s+)?(?:talk|speak)\s+(?:to|with)\s+{_THE}{_EN}",
    rf"i\s+need\s+to\s+(?:talk|speak)\s+(?:to|with)\s+your\s+{_EN}",   # ("I need to talk to the owner" may be the person's own)
    rf"(?:connect|transfer|put)\s+me\s+(?:through\s+)?(?:to|with)\s+{_THE}{_EN}",
    rf"(?:give|hand|pass)\s+(?:the\s+|your\s+)?(?:phone|call|line)\s+to\s+{_THE}{_EN}",
    rf"(?:put|get)\s+{_THE}{_EN}\s+on\s+the\s+(?:phone|line|call)",
    rf"(?:get|give)\s+me\s+{_THE}{_EN}",
    # ---- Telugu
    rf"(?:మీ\s+)?{_TE}\s*తో(?:నే)?\s*(?:నేను\s+|ఒకసారి\s+|call\s*లో\s+)?(?:మాట్లాడాలి|మాట్లాడాలండి|మాట్లాడాలండీ|మాట్లాడాలని\s+ఉంది|మాట్లాడాలనుకుంటున్నాను|మాట్లాడొచ్చా|మాట్లాడచ్చా|మాట్లాడవచ్చా|మాట్లాడించండి|మాట్లాడిస్తారా|మాట్లాడనివ్వండి)",
    rf"మీ\s+{_TE}\s*తో(?:నే)?\s*(?:ఒకసారి\s+)?మాట్లాడతాను",   # (without "your" it is "I will talk to the owner": theirs)
    rf"(?:మీ\s+)?{_TE}\s*కి\s*(?:(?:ఫోన్|phone|call|కాల్|line|లైన్)\s*)?(?:ఇవ్వండి|ఇస్తారా|ఇవ్వగలరా)",
    rf"(?:మీ\s+)?{_TE}\s*(?:కి|తో)\s*(?:connect|కనెక్ట్)\s*(?:చేయండి|చెయ్యండి|చేస్తారా|చేయగలరా)",
    rf"(?:మీ\s+)?{_TE}\s*ని\s*(?:పిలవండి|పిలుస్తారా|పిలవగలరా)",
    # ---- Hindi
    rf"(?:आपके\s+|दुकान\s+के\s+)?{_HI}\s+से\s+(?:(?:मुझे|मेरी|एक\s+बार)\s+)?बात\s+(?:करनी\s+है|करना\s+है|करनी\s+थी|करना\s+चाहता\s+हूँ|करना\s+चाहती\s+हूँ|कर\s+सकता\s+हूँ|कर\s+सकती\s+हूँ|हो\s+सकती\s+है|"
    r"कराइए|करवाइए|कराओ|करवाओ|करा\s+दो|करवा\s+दो|करा\s+दीजिए|करवा\s+दीजिए|करा\s+दीजिये|करवा\s+दीजिये)",
    rf"मेरी\s+बात\s+(?:आपके\s+)?{_HI}\s+से\s+(?:कराइए|करवाइए|करा\s+दो|करवा\s+दो|करा\s+दीजिए|करवा\s+दीजिए)",
    rf"(?:आपके\s+)?{_HI}\s+को\s+(?:फोन|phone|call|कॉल|लाइन|line)\s+(?:दीजिए|दीजिये|दो|दे\s+दीजिए|दे\s+दो|पकड़ाइए)",
    rf"(?:आपके\s+)?{_HI}\s+से\s+(?:मिलाइए|मिला\s+दीजिए|मिला\s+दो|(?:connect|कनेक्ट)\s+(?:कीजिए|करो|कर\s+दीजिए|कर\s+दो|कराइए)|जोड़\s+दीजिए)",
    rf"(?:आपके\s+)?{_HI}\s+को\s+(?:बुलाइए|बुलाओ|बुला\s+दीजिए|बुला\s+दो)",
    # ---- Kannada
    rf"(?:ನಿಮ್ಮ\s+|ಅಂಗಡಿ\s+)?{_KN}\s*(?:ಅವರ\s+|ಸರ್\s+)?(?:ಜೊತೆ|ಜೊತೆಗೆ|ಹತ್ತಿರ|ಹತ್ರ|ಬಳಿ)\s*(?:ಒಮ್ಮೆ\s+|ನಾನು\s+)?(?:ಮಾತಾಡಬೇಕು|ಮಾತನಾಡಬೇಕು|ಮಾತಾಡ್ಬೇಕು|ಮಾತಾಡಬೇಕಿತ್ತು|ಮಾತಾಡಬಹುದಾ|ಮಾತನಾಡಬಹುದಾ|ಮಾತಾಡ್ಬಹುದಾ|ಮಾತಾಡಿಸಿ|ಮಾತಾಡಿಸ್ತೀರಾ)",
    rf"(?:ನಿಮ್ಮ\s+)?(?:{_KN}|ಮಾಲೀಕರಿ|ಮಾಲಿಕರಿ)\s*ಗೆ\s*(?:ಫೋನ್|phone|call|ಕಾಲ್|line|ಲೈನ್)\s*(?:ಕೊಡಿ|ಕೊಡ್ತೀರಾ|ಕೊಡ್ತೀರ)",
    rf"(?:ನಿಮ್ಮ\s+)?(?:{_KN}|ಮಾಲೀಕರಿ|ಮಾಲಿಕರಿ)\s*(?:ಗೆ|ಜೊತೆ)\s*(?:connect|ಕನೆಕ್ಟ್)\s*(?:ಮಾಡಿ|ಮಾಡ್ತೀರಾ)",
    rf"(?:ನಿಮ್ಮ\s+)?{_KN}\s*(?:ನ್ನು|ಅನ್ನು|ನ)\s*(?:ಕರೀರಿ|ಕರೆಯಿರಿ|ಕರೀತೀರಾ)",
)
_FRONT = rf"(?:{_POLITE}\s+)*(?:(?:నేను|నాకు|मुझे|क्या\s+मैं|क्या|मैं|ನಾನು|ನನಗೆ)\s+)?(?:(?:\S+\s+){{1,3}}(?:గురించి|के\s+बारे\s+में|ಬಗ್ಗೆ)\s+)?"
_BACK = rf"(?:\s+(?:about\s+(?:the\s+)?\S+(?:\s+\S+){{0,2}}|now|directly|once|{_POLITE}))*"
_WISH = re.compile(rf"{_FRONT}(?:{'|'.join(_WISHES)}){_BACK}")

# about their OWN owner, not wanting ours, or a talk that is over: never a hand-over on a goal call, whatever the lists in triggers.py say. Each names the owner or manager: "I do not want to talk to a MACHINE" is an annoyed person who does want one
_OWN = re.compile(
    rf"\b(?:my|our)\s+{_EN}\b|\b(?:don'?t|do\s+not|no\s+need)\b(?:\s+(?:want|need|have))?(?:\s+to)?\s+(?:talk|speak)\s+(?:to|with)\s+{_THE}{_EN}\b|^\W*(?:did|have|has)\s+(?:you|they|he|she)\s+(?:talk|speak|spoken)\b|"
    rf"(?<!\S)(?:మా|నా|మన)\s+{_TE}|(?<!\S)(?:मेरे|हमारे)\s+{_HI}|(?<!\S)अपने\s+{_HI}\s+से\s+(?!(?:मेरी\s+)?बात\s+कर(?:ा|वा))|"
    rf"{_HI}\s+से\s+(?:\S+\s+)?बात\s+(?:हो\s+(?:गई|चुकी)|हुई|कर\s+ली|कर(?:ूँग|ूंग|ेंग|ने\s+की)|नहीं)|"
    rf"(?<!\S)(?:ನಮ್ಮ|ನನ್ನ)\s+{_KN}|{_KN}\s*(?:ಜೊತೆ|ಹತ್ತಿರ|ಹತ್ರ|ಬಳಿ)\s*(?:ಮಾತಾಡಿದ|ಮಾತಾಡ್ತ|ಮಾತಾಡಬೇಕಾಗಿಲ್ಲ|ಮಾತಾಡೋದು\s+ಬೇಡ)")
_CLAUSE = re.compile(r"[.,?!।;]+|(?<!\S)(?:but|కానీ|लेकिन|मगर|पर|ಆದರೆ|ಆದ್ರೆ)(?!\S)")


def _clauses(text: str) -> list[str]:
    return [" ".join(clause.split()) for clause in _CLAUSE.split(hindi_spellings(triggers._norm(text))[-1]) if clause.strip()]


def wishes(text: str) -> bool:
    """One clause of the turn is a clear wish to be put through to the owner or the manager."""
    return any(_WISH.fullmatch(clause) and not _OWN.search(clause) for clause in _clauses(text))


def heard(text: str, asked: Callable[[str], bool]) -> bool:
    """On a goal call: a clear wish, or what `asked` (the lists every call uses) hears once the clauses about their own owner are left out."""
    if wishes(text):
        return True
    clauses = _clauses(text)
    own = [clause for clause in clauses if _OWN.search(clause)]
    if not own:
        return asked(text)
    return asked(", ".join(clause for clause in clauses if clause not in own)) or (asked(text) and not any(asked(clause) for clause in own))
