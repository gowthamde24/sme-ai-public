"""Who the assistant says will follow up (owner decision, 1 Dec 2026; docs/contracts/follow-up.md). Pure.

One workspace setting in the Talk training document (`follow_up_with`: owner | team | a typed name), with a job's own override (`follow_up_by_job`). A small shop says the owner, never "team"; a school, a clinic or another institution
starts with the team. A typed name is spoken as typed: no honorific is ever added to it. The assistant never says that IT will call: a first-person promise to call is swapped for the line that names who will."""

# ruff: noqa: E501

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from app.packs.registry import follow_up_default, walk_in

VALUES = ("owner", "team", "name")
NAME_MAX = 40


class FollowUpError(ValueError):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason   # name_needed | name_too_long | name_characters


def check_name(text: object) -> str:
    """A name as it may be spoken and put into the call's instructions: letters (any script, with their marks), spaces, and . ' - only; 1 to 40 characters."""
    name = " ".join(unicodedata.normalize("NFC", text).split()) if isinstance(text, str) else ""
    if not name:
        raise FollowUpError("name_needed")
    if len(name) > NAME_MAX:
        raise FollowUpError("name_too_long")
    if any(c not in " .'-‌‍" and unicodedata.category(c)[0] not in "LM" for c in name) or not any(unicodedata.category(c)[0] == "L" for c in name):
        raise FollowUpError("name_characters")
    return name


# ------------------------------------------------------------------------------------------------------------------ owner or team, in the owner's words
# Words that mean the owner or the team, never a person's name (the setup's draft copies them as said: "owner గారు", "మా team", "मालिक", "ನಮ್ಮ ಟೀಮ್", "me"). The words are compared whole, after a possessive in
# front ("the", "our", "మా", "हमारी", "ನಮ್ಮ", "shop") and an honorific behind ("గారు", "जी", "ji") are taken off; anything else is a name.
_FRONT = frozenset({"the", "our", "my", "shop", "store", "business", "మా", "మన", "షాప్", "हमारी", "हमारे", "हमारा", "मेरी", "मेरे", "दुकान", "ನಮ್ಮ", "ನನ್ನ", "ಅಂಗಡಿ"})
_BEHIND = frozenset({"గారు", "garu", "gaaru", "जी", "ji", "అండి", "ಅವರು", "ರವರು", "himself", "herself", "itself", "only", "self"})
_OWNER_WORDS = frozenset({
    "owner", "proprietor", "ఓనర్", "యజమాని", "యజమానిని", "मालिक", "ओनर", "ಮಾಲೀಕ", "ಮಾಲೀಕರು", "ಓನರ್",
    "me", "myself", "i", "i myself", "నేను", "నేనే", "मैं", "मैं खुद", "ನಾನು", "ನಾನೇ",
})
_TEAM_WORDS = frozenset({"team", "staff", "టీమ్", "టీం", "स्टाफ", "टीम", "ಟೀಮ್", "ಟೀಂ", "ಸ್ಟಾಫ್", "స్టాఫ్"})


def _plain_words(text: str) -> list[str]:
    flat = unicodedata.normalize("NFC", text).casefold()
    flat = "".join(" " if unicodedata.category(c)[0] in "PSZC" else c for c in flat)   # punctuation, symbols, spaces and the joiners (ZWNJ, ZWJ) are spaces
    return flat.split()


def spoken_choice(text: object) -> str | None:
    """'owner' or 'team' when the words mean one of them (in English, Telugu, Hindi or Kannada, as the setup's draft gives them), else None (a person's name, or nothing). Pure."""
    words = _plain_words(text) if isinstance(text, str) else []
    while words and words[0] in _FRONT:
        words = words[1:]
    while words and words[-1] in _BEHIND:
        words = words[:-1]
    core = " ".join(words)
    if core in _OWNER_WORDS:
        return "owner"
    if core in _TEAM_WORDS:
        return "team"
    return None


@dataclass(frozen=True)
class FollowUp:
    value: str = "owner"
    name: str | None = None
    saved: bool = False   # somebody chose it (False: the default of the business type)
    walk_in: bool = field(default=False, compare=False)   # a shop one simply walks into (app/telephony/visit_question.py)

    @property
    def label(self) -> str:
        """The word a screen shows: owner, team, or the typed name."""
        return self.name if self.value == "name" and self.name else self.value


TEAM = FollowUp("team")


def default_value(pack_id: str | None) -> str:
    return follow_up_default(pack_id)   # data per business type: packages/packs/follow_up.json


def _saved(raw: object) -> FollowUp | None:
    if not isinstance(raw, Mapping) or raw.get("value") not in VALUES:
        return None
    if raw["value"] != "name":
        return FollowUp(str(raw["value"]), None, True)
    try:
        return FollowUp("name", check_name(raw.get("name")), True)
    except FollowUpError:
        return None


def job_choice(doc: object, job: str | None) -> FollowUp | None:
    """The job's own choice, or None (it follows the business)."""
    by_job = doc.get("follow_up_by_job") if isinstance(doc, Mapping) else None
    return _saved(by_job.get(job)) if job and isinstance(by_job, Mapping) else None


def effective(doc: object, pack_id: str | None, job: str | None = None) -> FollowUp:
    own = job_choice(doc, job) or (_saved(doc.get("follow_up_with")) if isinstance(doc, Mapping) else None) or FollowUp(default_value(pack_id))
    return replace(own, walk_in=walk_in(pack_id))


# ------------------------------------------------------------------------------------------------------------------ the words
_OWNER = {"en": "the owner", "te": "owner గారు", "hi": "owner जी", "kn": "owner", "ta": "owner", "ml": "owner", "mr": "owner"}
_TEAM = {"en": "the team", "te": "మా team", "hi": "हमारी team", "kn": "ನಮ್ಮ team", "ta": "எங்க team", "ml": "ഞങ്ങളുടെ team", "mr": "आमची team"}
# "ask WHOM" (before the verb "ask")
_TE_WHOM_OWNER, _TE_WHOM_TEAM = "owner గారిని", "మా team ని"


def who(language: str, fu: FollowUp) -> str:
    """Who, as the subject of a sentence in `language`."""
    if fu.value == "name" and fu.name:
        return fu.name
    table = _TEAM if fu.value == "team" else _OWNER
    return table.get(language, table["en"])


def _te_whom(fu: FollowUp) -> str:
    if fu.value == "team":
        return _TE_WHOM_TEAM
    if fu.value == "name" and fu.name:
        # a typed name that already ends in the honorific takes its object form; nothing is ever added to a name
        return f"{fu.name[: -len('గారు')]}గారిని" if fu.name.endswith("గారు") else f"{fu.name} ని"
    return _TE_WHOM_OWNER


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


_CALLBACK = {
    "en": "{Who} will call you back.",
    "te": "{who} మీకు call చేస్తారు.",
    "hi": "{who} आपको कॉल करेंगे।",
    "kn": "{who} ನಿಮಗೆ ಕಾಲ್ ಮಾಡ್ತಾರೆ.",
    "ta": "{who} உங்களை கூப்பிடுவாங்க.",
    "ml": "{who} നിങ്ങളെ വിളിക്കും.",
    "mr": "{who} तुम्हाला कॉल करतील.",
}
_HANDOVER = {
    "en": "Sure, {who} will call you back soon. Thank you!",
    "te": "సరేనండీ, {who} త్వరలో కాల్ చేస్తారు. Thank you!",
    "hi": "ठीक है जी, {who} आपको जल्दी कॉल करेंगे। Thank you!",
    "kn": "ಸರಿ ರೀ, {who} ಬೇಗ ಕಾಲ್ ಮಾಡ್ತಾರೆ. Thank you!",
    "ta": "சரிங்க, {who} சீக்கிரம் கூப்பிடுவாங்க. Thank you!",
    "ml": "ശരി, {who} ഉടൻ വിളിക്കും. Thank you!",
    "mr": "ठीक आहे, {who} लवकरच तुम्हाला कॉल करतील. Thank you!",
}
_DEFLECT = {   # said instead of a line the business never wants said, or a price that is not on the list
    "en": "I don't have that here. {Who} can get back to you about it.",
    "te": "దాని గురించి {whom} అడిగి మీకు చెప్తాం అండీ.",
    "hi": "इसके बारे में {who} से पूछकर आपको बताएंगे।",
    "kn": "ಅದರ ಬಗ್ಗೆ {who} ಹತ್ರ ಕೇಳಿ ನಿಮಗೆ ಹೇಳ್ತೀವಿ.",
    "ta": "அதைப் பற்றி {who} கிட்ட கேட்டு உங்களுக்குச் சொல்றோம்.",
    "ml": "അതിനെക്കുറിച്ച് {who}-നോട് ചോദിച്ച് പറയാം.",
    "mr": "याबद्दल {who} यांना विचारून तुम्हाला सांगू.",
}

_PRICE = {   # said instead of a price that is not on the list (24 Dec 2026): DRAFTS in te, hi and kn; the other languages keep _DEFLECT
    "en": "I'm not sure of that price. {Who} can get back to you about it.",
    "te": "ఆ ధర నాకు కచ్చితంగా తెలియదండీ. {whom} అడిగి మీకు చెప్తాం అండీ.",
    "hi": "इस दाम का मुझे पक्का पता नहीं है। {who} से पूछकर आपको बताएंगे।",
    "kn": "ಆ ಬೆಲೆ ನನಗೆ ಖಚಿತವಾಗಿ ಗೊತ್ತಿಲ್ಲ. {who} ಹತ್ರ ಕೇಳಿ ನಿಮಗೆ ಹೇಳ್ತೀವಿ.",
}

_PHOTOS = {   # said instead of "I have sent you the photos" (25 Dec 2026, app/telephony/photo_claims.py): DRAFTS in te, hi and kn; the other languages keep _DEFLECT
    "en": "I cannot send photos myself on this call. {Who} can get back to you about it.",
    "te": "ఈ call నుంచి photos నేను పంపలేను అండీ. {whom} అడిగి మీకు చెప్తాం అండీ.",
    "hi": "इस call से मैं photos नहीं भेज पाती। {who} से पूछकर आपको बताएंगे।",
    "kn": "ಈ ಕಾಲ್ ನಿಂದ ಫೋಟೋಸ್ ಕಳಿಸೋಕೆ ನನಗೆ ಆಗಲ್ಲ. {who} ಹತ್ರ ಕೇಳಿ ನಿಮಗೆ ಹೇಳ್ತೀವಿ.",
}


def _fill(table: Mapping[str, str], language: str, fu: FollowUp) -> str:
    language = language if language in table else "en"
    subject = who(language, fu)
    return table[language].format(who=subject, Who=_cap(subject), whom=_te_whom(fu) if language == "te" else subject)


def callback_line(language: str, fu: FollowUp) -> str:
    return _fill(_CALLBACK, language, fu)


def handover_line(language: str, fu: FollowUp) -> str:
    return _fill(_HANDOVER, language, fu)


def deflect_line(language: str, fu: FollowUp) -> str:
    return _fill(_DEFLECT, language, fu)


def price_line(language: str, fu: FollowUp) -> str:
    return _fill(_PRICE if language in _PRICE else _DEFLECT, language, fu)


def photo_line(language: str, fu: FollowUp) -> str:
    return _fill(_PHOTOS if language in _PHOTOS else _DEFLECT, language, fu)


def hand_over(language: str, fu: FollowUp | None, team_lines: Mapping[str, str]) -> str:
    """The fixed hand-over line: the long-standing team line, or the one naming who follows up."""
    if fu is None or fu.value == "team":
        return team_lines.get(language, team_lines["en"])
    return handover_line(language, fu)


# ------------------------------------------------------------------------------------------------------------------ "I will call you" is never said
_I_WILL_CALL = tuple(re.compile(rx, re.IGNORECASE) for rx in (
    r"\bI(?:'ll|\s+will|\s+shall|'m\s+going\s+to|\s+am\s+going\s+to)\s+(?:(?:definitely|surely|also)\s+)?(?:call|ring|phone)\b",
    r"\bI(?:'ll|\s+will|\s+shall)\s+give\s+you\s+a\s+(?:call|ring)\b",
    r"(?:call|కాల్|ఫోన్|phone)\s*(?:back\s*)?(?:చేస్తాను|చేస్తా(?![రండయ])|చేస్తానండీ|చేస్తానండి)",
    r"(?:कॉल|फोन|call)\s*(?:करूँगी|करूंगी|करूँगा|करूंगा|करती\s*हूँ|करता\s*हूँ)",
    r"(?:ಕಾಲ್|ಫೋನ್|call)\s*(?:ಮಾಡ್ತೀನಿ|ಮಾಡುತ್ತೇನೆ|ಮಾಡ್ತೇನೆ)",
    r"(?:கால்|ஃபோன்|call)\s*(?:பண்றேன்|பண்ணுறேன்|பண்ணுவேன்|பண்ணறேன்|செய்கிறேன்|செய்வேன்)|கூப்பிடு(?:றேன்|வேன்)",
    r"ഞാൻ[^.?!]{0,30}വിളിക്കാം|വിളിക്കാം\s*ഞാൻ",
    r"मी[^.?!।]{0,30}(?:कॉल|फोन|call)\s*(?:करेन|करते(?!\s*का)|करतो(?!\s*का))",
))
_SENTENCE = re.compile(r"(?<=[.?!।])\s+")


def says_i_will_call(sentence: str) -> bool:
    line = unicodedata.normalize("NFC", sentence)
    return any(rx.search(line) for rx in _I_WILL_CALL)


def without_i_will_call(text: str, language: str, fu: FollowUp) -> tuple[str, int]:
    """(the text with every first-person promise to call swapped for the line naming who will, how many were swapped)."""
    kept: list[str] = []
    swapped = 0
    for sentence in _SENTENCE.split(text.strip()):
        if says_i_will_call(sentence):
            swapped += 1
            if swapped == 1:
                kept.append(callback_line(language, fu))
        else:
            kept.append(sentence)
    return (" ".join(kept), swapped) if swapped else (text, 0)


# ------------------------------------------------------------------------------------------------------------------ the call's instructions
_EN_THE_TEAM = re.compile(r"\b(the|our)\s+team\b", re.IGNORECASE)
_TEAM_WORD = re.compile(r"(?:(?:మా|हमारी|हमारे|ನಮ್ಮ|எங்க|ഞങ്ങളുടെ|आमची)\s+)?(?:\bteam\b|టీమ్‌?|टीम|ಟೀಮ್|டீம்|ടീം)", re.IGNORECASE)


def in_rules(text: str, fu: FollowUp, language: str) -> str:
    """OUR OWN rules and example calls with "team" replaced by who follows up. Never used on the business's facts, notes or training."""
    if fu.value == "team":
        return text
    name_en = who("en", fu)
    text = _EN_THE_TEAM.sub(lambda m: _cap(name_en) if m.group(0)[0].isupper() else name_en, text)
    if language == "te":
        text = re.sub(r"(?:మా\s+)?(?:\b[Tt]eam\b|టీమ్‌?)\s*(?:ని|కి|కు)(?![ఀ-౿])", lambda m: _te_whom(fu) if m.group(0).rstrip().endswith("ని") else f"{who('te', fu)}కి".replace("గారుకి", "గారికి"), text)
    short = fu.name if fu.value == "name" and fu.name else "owner"
    return _TEAM_WORD.sub(who("te", fu) if language == "te" else short, text)


def rule(fu: FollowUp, language: str) -> str:
    """The rule the call's instructions carry."""
    never = "You yourself never call or message anyone after this call: never say that you will call them."
    if fu.value == "team":
        return f"WHO FOLLOWS UP: the team. {never}"
    return (f"WHO FOLLOWS UP: whoever finds out what you do not know, or gets in touch, is {who('en', fu)}. Name them so (as in: \"{callback_line(language, fu)}\") and never say \"team\". {never}")
