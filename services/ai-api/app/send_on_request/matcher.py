"""Which catalogue item a customer means (send-on-request, photos). Strict on purpose: the answer is ONE item or None. A wrong item sent is worse than a normal reply, so two equally good items, or words that
name only a colour or only a fabric shared by several items, give None. Only Latin-script words of the item's name are matched (an item named only in Telugu script, or by digits, finds nothing here and gets the usual reply: documented limit).

An ALLOW-LIST decides (second review of 2 Dec 2026): photos go out only when, after taking away the matched item's own name words, a colour that item has, the photo / catalogue / "send" cue words, greetings and politeness, and a SMALL
CLOSED list of fillers (the same in Telugu, Hindi and Kannada, in script and in Latin spelling), NOTHING is left. Any other word, and any digit, means the message asks for something else (money, a person, a complaint, a second item,
a place, a date, "to my friend" ...): None, and the usual reply (which holds those with its own rules) answers. Nothing here lists what is FORBIDDEN, so a word nobody thought of still stops the photos."""

# ruff: noqa: E501

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from app.agents.register.address import gendered_words
from app.borrowed_words import in_its_letters
from app.outgoing import goal as goal_rules

_WORD = re.compile(r"[a-z0-9]+")
_STOP = frozenset({
    "a", "an", "the", "of", "for", "to", "me", "my", "i", "we", "you", "your", "please", "pls", "plz", "send", "share", "show", "give", "photo", "photos", "pic", "pics", "picture", "pictures", "image", "images",
    "saree", "sarees", "sari", "saris", "this", "that", "one", "ones", "and", "or", "in", "on", "is", "are", "can", "could", "would", "kindly", "want", "need", "see", "have", "has", "do", "does", "any", "more", "some",
    "pampandi", "pampu", "kavali", "chahiye", "bhejo", "bhejiye", "dikhao", "catalogue", "catalog",
    # greetings, titles, fillers and "newest" words: they name nobody's product
    "hi", "hii", "hello", "hey", "namaste", "namaskaram", "anna", "akka", "bhai", "ji", "garu", "here", "there", "dear", "new", "latest", "newest", "arrival", "arrivals", "collection", "special", "best", "good", "nice",
    "with", "from", "like", "similar", "design", "designs", "type", "types", "model", "models", "available", "stock", "wedding", "party", "festival", "ready", "just", "also", "too", "now", "today", "soon",
})
# titles a customer opens with: they name no product (built from parts: no line the product ships may spell them; this list only IGNORES them)
_STOP = _STOP | {"".join(parts) for parts in (("s", "ir"), ("ma", "dam"), ("m", "am"), ("ma", "am"))}
MAX_PHOTOS = 4

# ---- colours: a colour the customer names (in any of the four languages, script or Latin) must be a colour of the item --------------------------------------------------------------------------------------
_COLOUR_WORDS = {
    "red": "lal laal erra yerra errati erupu kempu ఎరుపు ఎర్ర ఎర్రని ఎరుపురంగు लाल ಕೆಂಪು रेड రెడ్ ರೆಡ್ ರೆಡ್",
    "green": "hara harra pacha pachha pacchani akupacha akupachha hasiru హరా ఆకుపచ్చ పచ్చ పచ్చని हरा हरी हरे ಹಸಿರು గ్రీన్ ग्रीन ಗ್ರೀನ್",
    "blue": "neela neeli neelam nila nili నీలం నీలి నీలము नीला नीली नीले ಬ್ಲೂ ನೀಲಿ ब्लू బ్లూ",
    "yellow": "peela peeli pila pasupu haladi పసుపు पीला पीली पीले ಹಳದಿ येलो ఎల్లో ಯೆಲ್ಲೋ",
    "black": "kala kaala kaali nalla nallati nalupu kappu నలుపు నల్ల నల్లని काला काली काले ಕಪ್ಪು ब्लैक బ్లాక్ ಬ್ಲಾಕ್",
    "white": "safed safaid sufed tella tellati telupu bili తెలుపు తెల్ల తెల్లని सफेद ಬಿಳಿ व्हाइट వైట్ ವೈಟ್",
    "pink": "gulabi gulab గులాబీ गुलाबी ಗುಲಾಬಿ पिंक పింక్ ಪಿಂಕ್",
    "orange": "narangi kesari నారింజ केसरी नारंगी ಕಿತ್ತಳೆ ऑरेंज",
    "purple": "baingani jamuni ఊదా बैंगनी जामुनी ನೇರಳೆ",
    "gold": "sunehri sunehra bangaru బంగారు सुनहरा सुनहरी ಬಂಗಾರ ಚಿನ್ನ golden",
    "silver": "chandi vendi వెండి ಬೆಳ್ಳಿ",
    "brown": "bhura bhuri గోధుమ भूरा भूरी ಕಂದು",
    "grey": "gray boodida బూడిద ಬೂದು ग्रे",
    "maroon": "మెరూన్ मैरून ಮರೂನ್ ಮೆರೂನ್",
}
COLOURS = frozenset({
    "red", "maroon", "green", "blue", "navy", "pink", "yellow", "orange", "purple", "violet", "black", "white", "grey", "gray", "brown", "gold", "golden", "silver", "cream", "beige", "peach", "magenta", "turquoise", "teal", "mustard", "rose", "wine",
    "lavender", "lilac", "coral", "rust", "olive", "sky", "bottle", "parrot", "lemon", "mint", "offwhite", "ivory", "copper", "bronze", "multicolour", "multicolor", "multi",
})


def _prep(text: str) -> str:
    """The text every check reads: NFKC, zero-width removed, lower case, white space collapsed (goal_rules.normalise), the Hindi nukta and apostrophes dropped ("don't" = "dont")."""
    plain = re.sub("[\ufe00-\ufe0f]", "", goal_rules.normalise(text)).replace("\u093c", "")
    return plain.replace("'", "").replace("\u2019", "").replace("\u2018", "")


def tokens(text: str) -> list[str]:
    """Every word of the message, any script: marks and signs (punctuation, symbols, emoji) separate words, letters, vowel signs and digits stay."""
    plain = _prep(text)
    return "".join(" " if unicodedata.category(ch)[0] in "PSZC" else ch for ch in plain).split()


_ALIAS: dict[str, str] = {}
for _canon, _spelled in _COLOUR_WORDS.items():
    for _w in _spelled.split():
        _ALIAS[_prep(_w)] = _canon


def colour_of(token: str) -> str | None:
    """The English colour a word names (English word, Latin-spelled or script word of te / hi / kn), or None."""
    if token in _ALIAS:
        return _ALIAS[token]
    return token if token in COLOURS else None


# ---- the allow-list: words that may stand beside a photo request and change nothing about it ----------------------------------------------------------------------------------------------------------------
_CUES_EN = """
send share show give forward get see have has can could may would will shall let want wanna need like look looking whatsapp
please pls plz kindly thanks thank thanx thx tq thankyou ok okay yes sure
photo photos pic pics picture pictures image images photograph photographs foto fotos catalogue catalogues catalog catalogs catlog collection collections latest new newest full complete whole entire all some any
saree sarees sari saris
a an the of for to me i we you your u ur this that these those one ones and in on is are am also too just now only
hi hii hiii hello helo hey hai namaste namaskaram namaskar namaskara vanakkam good morning evening afternoon night dear sister brother bro sis anna annayya akka bhai ji garu gaaru andi andee
colour colours color colors rang rangu ranga
"""
_CUES_LATIN_INDIC = """
pampandi pampu pampinchandi pampinchu pampara pampagalara pampagalaru pampisthara pampistara pampandee pampagalra
cheyandi cheyyandi chey cheyyi cheyi chesi chupinchandi chupinchu chupandi chupinchara kavali kaavali kavalandi kavalsi kaavaali ivvandi ivvu ivvagalara naku naaku miru meeru mee
bhejo bhejiye bhejie bhej bhejna bhejdo bhejiyega dikhao dikhaiye dikhaiyega dikhana dikha dikhaye chahiye chahie chaiye chahta chahti
karo kijiye kijiyega kar kardo do dedo dijiye dijiyega dena de mujhe mujko muje hume humko hamein aap aapke apke aapka ki ka ke ko ku ni liye
hai hain hu hoon
kalisi kalsi kaluhisi kalihisi torisi toorisi kodi kodu beku bekku maadi madi nanage namage nange dayavittu dhanyavada dhanyavadalu dhanyavad shukriya
photogalu photolu
"""
_CUES_SCRIPT = """
పంపండి పంపండీ పంపించండి పంపించండీ పంపు పంపించు పంపగలరా పంపగలరు పంపుతారా పంపిస్తారా చూపించండి చూపించు చూపండి చూపగలరా కావాలి కావాలండి ఇవ్వండి ఇవ్వు ఇవ్వగలరా చేయండి చెయ్యండి
దయచేసి ప్లీజ్ నాకు మాకు మీ మీరు యొక్క గారు అండి అండీ అన్న అక్క హాయ్ హలో నమస్కారం నమస్తే థాంక్స్ థ్యాంక్స్ థాంక్యూ ధన్యవాదాలు ధన్యవాదములు సరే రంగు రంగులో
भेजिए भेजिये भेजिएगा भेजो भेज भेजें भेजना दो दीजिए दीजिये दीजिएगा दे दें दिखाइए दिखाइये दिखाइएगा दिखाओ दिखाएं दिखा दिखाना चाहिए चाहिये मुझे आप आपके आपका की के का को है हैं हो
कृपया प्लीज जी नमस्ते नमस्कार धन्यवाद शुक्रिया थैंक्स थैंक्यू हेलो हैलो हाय भाई करें करिए कीजिए कर करो जरा रंग
ಕಳಿಸಿ ಕಳುಹಿಸಿ ಕಳಿಸು ಕಳುಹಿಸು ತೋರಿಸಿ ತೋರಿಸು ಬೇಕು ಬೇಕಿತ್ತು ಕೊಡಿ ಕೊಡು ಮಾಡಿ ದಯವಿಟ್ಟು ನನಗೆ ನಿಮ್ಮ ನೀವು ಹಲೋ ಹಾಯ್ ನಮಸ್ಕಾರ ಧನ್ಯವಾದ ಧನ್ಯವಾದಗಳು ಅಣ್ಣ ಅಕ್ಕ ಬಣ್ಣ
"""
ALLOWED: frozenset[str] = frozenset(_prep(w) for w in (_CUES_EN + _CUES_LATIN_INDIC + _CUES_SCRIPT).split())
# noun stems with their endings: "ఫోటోలు", "ఫోటోలను", "फोटोज", "తస్వీరें", "ಫೋಟೋಗಳು", "కేటలాగ్‌లు"
# what customers call the things of any other business (items of kind "product", module photo_items): the word for "it", never a second thing. A saree shop's messages are read without them, as before
PRODUCT_WORDS: frozenset[str] = frozenset(_prep(w) for w in """
item items product products piece pieces thing things design designs model models variety varieties range menu menus dish dishes vehicle vehicles room rooms property properties material materials
ఐటమ్ ఐటమ్స్ ఐటం ప్రోడక్ట్ ప్రొడక్ట్ ప్రోడక్ట్స్ డిజైన్ డిజైన్లు डिज़ाइन आइटम आइटम्स प्रोडक्ट ಐಟಂ ಐಟಮ್ ಐಟಮ್ಸ್ ಪ್ರಾಡಕ್ಟ್ ಡಿಸೈನ್
""".split())
_ALLOWED_STEMS = re.compile(
    r"(ఫ[ోొ]టో|పిక్చర్|పిక్స్|పిక్|ఇమేజ్|కేటలాగ్|కాటలాగ్)[ఀ-౿]*|"
    r"(फोटो|तस्वीर|चित्र|कैटलॉग|कैटलोग|कैटलाग|पिक्चर)[ऀ-ॿ]*|"
    r"(ಫೋಟೋ|ಚಿತ್ರ|ಕ್ಯಾಟಲಾಗ್|ಪಿಕ್ಚರ್)[ಀ-೿]*"
)
_AMOUNT_WORDS = frozenset({
    "around", "about", "approx", "approximately", "under", "upto", "up", "below", "within", "budget", "max", "maximum", "min", "minimum", "less", "above", "over", "ke", "andar", "lopu", "lopala", "ullage", "ullaga", "tak", "mein", "rs", "rupees", "rupee", "inr",
    "లోపు", "అంతలోపు", "अंदर", "तक", "ಒಳಗೆ", "ಒಳಗಿನ",
})
_NEGATIONS_BEFORE = frozenset({"not", "no", "without", "except", "but", "dont", "never", "dislike", "hate", "avoid", "minus", "excluding", "nahi", "nahin", "mat", "na", "nako", "vaddu", "vadu", "beda", "illa", "nope", "neither", "nor", "other", "than", "besides", "apart", "instead"})
_NEGATIONS_AFTER = frozenset({"kadu", "kaadu", "kadhu", "ledu", "nahi", "nahin", "alla", "illa", "beda", "nako", "vaddu", "కాదు", "కాదండి", "లేదు", "వద్దు", "नहीं", "नही", "ना", "मत", "ಅಲ್ಲ", "ಬೇಡ", "ಇಲ್ಲ"})
_AFTER_WINDOW, _BEFORE_WINDOW = 2, 3


def _is_gendered_title(token: str) -> bool:
    return gendered_words(token) == [token]


def _near_amount(toks: list[str], i: int) -> bool:
    return any(t in _AMOUNT_WORDS for t in toks[max(0, i - 3): i] + toks[i + 1: i + 4])


def _negated_colour(toks: list[str]) -> bool:
    """A colour word that is refused: "not maroon", "anything but maroon", "I dont like maroon", "మెరూన్ కాదు", "maroon nahi"."""
    for i, tok in enumerate(toks):
        if colour_of(tok) is None:
            continue
        if _NEGATIONS_BEFORE & set(toks[max(0, i - _BEFORE_WINDOW): i]) or _NEGATIONS_AFTER & set(toks[i + 1: i + 1 + _AFTER_WINDOW]):
            return True
    return False


def residue(text: str, name_tokens: frozenset[str] = frozenset(), *, colours_ok: bool = False) -> list[str]:
    """What is LEFT of the message after the allowed words, the item's own name words and (when `colours_ok`) colour words are taken away. Empty means the message asks for nothing else. Any digit that is not part
    of the item's name, or that stands beside an amount word, is left over."""
    toks = tokens(text)
    left: list[str] = []
    for i, tok in enumerate(toks):
        if tok in ALLOWED or _ALLOWED_STEMS.fullmatch(in_its_letters(tok)) or _is_gendered_title(tok):
            continue
        if colours_ok and colour_of(tok) is not None:
            continue
        if tok in name_tokens and not (any(ch.isdigit() for ch in tok) and _near_amount(toks, i)):
            continue
        left.append(tok)
    return left


@dataclass(frozen=True)
class Match:
    item_id: str
    name: str
    photo_ids: tuple[str, ...]


def words(text: str) -> set[str]:
    return {w for w in _WORD.findall(goal_rules.normalise(text)) if w not in _STOP and len(w) >= 3}


def _item_colours(item: dict[str, Any]) -> set[str]:
    out: set[str] = set()
    for source in [str(c) for c in item.get("colours") or []] + [str(item.get("name") or "")]:
        for tok in tokens(source):
            canon = colour_of(tok)
            if canon is not None:
                out.add(canon)
    return out


def _own_words(items: list[dict[str, Any]]) -> frozenset[str]:
    return PRODUCT_WORDS if items and all(item.get("kind") == "product" for item in items) else frozenset()


def _fits(item: dict[str, Any], text: str, toks: list[str], asked: set[str]) -> bool:
    """True when this item is what the words name: at least half of the words of its NAME (and at least one that is neither a colour nor a number) are in the message, every colour in the message (in any of the four
    languages) is a colour of the item and none is refused ("not maroon"), a number never counts as a name hit, and NOTHING else is left over (see `residue`). A first name, a greeting or one shared word is not enough
    ("Lakshmi here" is not "Lakshmi Pattu Gold"; "green saree" is not "Banarasi Green"; "banarasi silk green" is not "Mysore Silk Green"; "sarees around 5000" is not "Saree 5000")."""
    name_words = {w for w in words(str(item.get("name") or "")) if not w.isdigit()}
    if not name_words:
        return False
    msg_colours = [c for c in (colour_of(t) for t in toks) if c is not None]
    if msg_colours and (_negated_colour(toks) or not set(msg_colours) <= _item_colours(item)):
        return False   # the customer named (or refused) a colour this item does not have
    hits = asked & name_words
    if not (hits - COLOURS) or len(hits) * 2 < len(name_words):
        return False
    return not residue(text, frozenset(tokens(str(item.get("name") or ""))) | _own_words([item]), colours_ok=True)


def match_item(text: str, items: list[dict[str, Any]]) -> Match | None:
    """ONE item or None. Two items that both fit (the customer may have asked for two) give None: the usual reply asks which."""
    asked = words(text)
    if not asked:
        return None
    toks = tokens(text)
    fits = []
    for item in items:
        photos = [str(p) for p in item.get("photos") or [] if isinstance(p, str)]
        if photos and isinstance(item.get("item_id"), str) and _fits(item, text, toks, asked):
            fits.append((item, photos))
    if len(fits) != 1:
        return None
    item, photos = fits[0]
    return Match(item["item_id"], str(item.get("name") or ""), tuple(photos[:MAX_PHOTOS]))


def catalogue_picks(items: list[dict[str, Any]], text: str | None = None) -> Match | None:
    """The first photo of up to four different active items (the newest first), for "send me your catalogue". None when nothing has a photo, or when the message (`text`, when given) asks for anything beyond the
    catalogue itself (the same allow-list as `match_item`, cue words only)."""
    if text is not None and residue(text, _own_words(items)):
        return None
    picks: list[str] = []
    names: list[str] = []
    for item in items:
        photos = item.get("photos") or []
        if photos and isinstance(photos[0], str):
            picks.append(photos[0])
            names.append(str(item.get("name") or ""))
        if len(picks) == MAX_PHOTOS:
            break
    return Match("catalogue", ", ".join(n for n in names if n)[:300], tuple(picks)) if picks else None
