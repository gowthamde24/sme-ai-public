"""Words of another language that a locked recogniser writes in the CALL's letters (24 Dec 2026, a simulated call: "हैलो, मुझे सूती साड़ी चाहिए" on the Telugu line became "హలో, ముజు సూతీ సారీ చాహియే", the detector
said English, and the caller was answered in Telugu). Each word here is one that nobody says in the call's own language.

THE TABLE is made for reading by the owner (Telugu, Kannada, Hindi): one line per word, how sure it is, and what it means.
  strong: alone it is one piece of evidence, like a turn the detector was sure of
  weak:   border speakers mix it in ("ఆ చీర బేకు అండీ" is Telugu), so it counts only in twos, or when the detector heard something else than the call's language; weak words alone never move a call
DIALECT: what people in and around Dharmavaram say; it is Telugu, whatever else is in the sentence ("ఎర్ర సీరె బేకు మాకి ఎష్టు ఐతాది").
When in doubt the call stays in the line's language: a Hindi caller understood one turn later is the smaller harm.
A turn with ONE clear word of the call's own language in it gives no sign at all (app/telephony/language_ear.py: sign_of).

Left out on purpose, because Telugu speakers of Rayalaseema say or write them: ఎంత, చీర, సారీ, సాడీ, సీరె (the item itself); బహుత్, అచ్ఛా, ఠీక్ హై, క్యా బాత్ హై (said in Telugu); ఆప్ (an app), మేరీ (a name), హై (hi, high),
వాలా, కల్, మాడి, నిమ్మ, నమ్మ, కొడి, కొడ్తీరా, బేడ, ఎల్లి, కెంపు, అంగడి, స్వల్ప, ఇదేయా, ఇదే, యావ, సక్తి (power), ఆప్‌కి (to the app), ఆపకే (do not stop), బన్నీ, పడేగా (Telugu words, names or their look-alikes). No name of a person, a place or an item is in the table."""

# ruff: noqa: E501

from __future__ import annotations

import re
import unicodedata

STRONG, WEAK = "strong", "weak"

# (written in the letters of, the language it belongs to, how sure, the words, what it means)
TABLE: tuple[tuple[str, str, str, str, str], ...] = (
    # ---- Hindi in Telugu letters
    ("te", "hi", STRONG, "చాహియే చాహిఏ చాహ్యే చాహియేథా చాహియేథీ", "चाहिए: want"),
    ("te", "hi", STRONG, "ముఝే ముజే ముజు ముఝు ముజ్జే ముఝ్కో ముజ్కో", "मुझे: to me"),
    ("te", "hi", WEAK, "కితనా కితనే కితనీ కిత్నా కిత్నే కిత్నీ", "कितना / कितने / कितनी: how much (said inside Telugu too)"),
    ("te", "hi", STRONG, "దిఖాయియే దిఖాఇయే దిఖాఇఏ దిఖాయే దిఖాఓ దిఖావో", "दिखाइए: show"),
    ("te", "hi", STRONG, "బతాయియే బతాఇయే బతాఇఏ బతాయే బతాఓ బతావో", "बताइए: tell"),
    ("te", "hi", STRONG, "కీజియే కీజిఏ దీజియే దీజిఏ", "कीजिए / दीजिए: please do / give"),
    ("te", "hi", STRONG, "మిలేగా మిలేగీ మిలతా మిలతీ మిల్తా మిల్తీ", "मिलेगा / मिलती: is to be had"),
    ("te", "hi", STRONG, "సకతా సకతీ సకతే సక్తా సక్తే", "सकता / सकती: can"),
    ("te", "hi", STRONG, "ఖులతీ ఖులతా ఖుల్తీ ఖుల్తా ఖులేగీ ఖులేగా", "खुलती / खुलेगी: opens"),
    ("te", "hi", STRONG, "పడేగీ లగేగా లగేగీ", "पड़ेगी / लगेगा: will cost"),
    ("te", "hi", WEAK, "ఆపకీ ఆపకా ఆప్కే ఆప్కా", "आपके / आपकी: your"),
    ("te", "hi", STRONG, "కౌనసా కౌనసీ కౌన్సా కౌన్సీ", "कौन सा: which"),
    ("te", "hi", STRONG, "రహతీ రహతా రహతే రహేగీ రహేగా", "रहती / रहेगी: stays, will be"),
    ("te", "hi", WEAK, "క్యా", "क्या: what"),
    ("te", "hi", WEAK, "నహీ నహీం", "नहीं: no, not"),
    ("te", "hi", WEAK, "కీమత్ కీమత", "कीमत: price"),
    ("te", "hi", WEAK, "దుకాన్", "दुकान: shop (Telugu: దుకాణం)"),
    ("te", "hi", WEAK, "బజే", "बजे: o'clock"),
    ("te", "hi", WEAK, "మేరే హమే హమారే హమారీ", "मेरे / हमें / हमारी: my, us, our"),
    ("te", "hi", WEAK, "ఉసకీ ఉసకా ఉస్కీ ఉస్కా ఇసకీ ఇసకా ఇస్కీ ఇస్కా", "उसकी / इसकी: its"),
    ("te", "hi", WEAK, "రహీ రహే ఖులీ", "रही / रहे / खुली: -ing, open"),
    ("te", "hi", WEAK, "లియే", "लिए: for"),
    ("te", "hi", WEAK, "కబ్ కైసే కైసా", "कब / कैसे: when, how"),
    ("te", "hi", WEAK, "ఔర్ లేకిన్", "और / लेकिन: and, but"),
    # ---- Kannada in Telugu letters
    ("te", "kn", WEAK, "ఎష్టు ఎష్ట్", "ಎಷ್ಟು: how much (said by border speakers inside Telugu)"),
    ("te", "kn", STRONG, "ఎష్టాగుత్తె", "ಎಷ್ಟಾಗುತ್ತೆ: how much will it be"),
    ("te", "kn", STRONG, "హేళి హేళ్తీరా హేళ్రి", "ಹೇಳಿ: tell"),
    ("te", "kn", STRONG, "నమగె నమగే ననగె ననగే నంగె", "ನಮಗೆ / ನನಗೆ: to us, to me"),
    ("te", "kn", STRONG, "బర్తీని బర్తీవి బరుత్తీని బరబహుదా బరబోదా", "ಬರ್ತೀನಿ / ಬರಬಹುದಾ: I come / may I come"),
    ("te", "kn", STRONG, "బేకిత్తు బేకాగిత్తు బేకాగిదె", "ಬೇಕಿತ್ತು: wanted"),
    ("te", "kn", STRONG, "ఇద్దీని నోడ్తా నోడ్తీని నోడ్తిద్దీని", "ಇದ್ದೀನಿ / ನೋಡ್ತಾ: I am / looking"),
    ("te", "kn", STRONG, "ఆగుత్తె ఆగత్తె ఇరుత్తె ఇరుత్తా తెరెదిరుత్తె తెరెదిరుత్తా తెరెయుత్తె సిగుత్తా సిగుత్తె", "ಆಗುತ್ತೆ / ಇರುತ್ತೆ / ತೆರೆಯುತ್ತೆ / ಸಿಗುತ್ತೆ: comes to / is / opens / is to be had"),
    ("te", "kn", STRONG, "యావుదు యావాగ", "ಯಾವುದು / ಯಾವಾಗ: which / when"),
    ("te", "kn", STRONG, "మాతాడ్తీరా మాతాడి మాడ్తీరా తోరిసి తోర్సి", "ಮಾತಾಡಿ / ಮಾಡ್ತೀರಾ / ತೋರಿಸಿ: speak / do you / show"),
    ("te", "kn", STRONG, "గంటెగె", "ಗಂಟೆಗೆ: at ... o'clock (Telugu: గంటలకి)"),
    ("te", "kn", STRONG, "అంగడిగె అంగడియల్లి నిమ్మల్లి మదువెగె", "ಅಂಗಡಿಗೆ / ಅಂಗಡಿಯಲ್ಲಿ / ಮದುವೆಗೆ: to the shop / in the shop / for the wedding (Telugu: అంగడికి, అంగడిలో)"),
    ("te", "kn", STRONG, "తగోబేకు ఇరబేకు బరబేకు మాతాడ్తీని మాతాడ్తిదీని", "ತಗೋಬೇಕು / ಇರಬೇಕು / ಮಾತಾಡ್ತಿದೀನಿ: must buy / must be / I am speaking"),
    ("te", "kn", WEAK, "బేకు బేకా", "ಬೇಕು: want (said by border speakers inside Telugu)"),
    ("te", "kn", WEAK, "ఇదెయా ఇదియా ఇద్యా", "ಇದೆಯಾ: is there"),
    ("te", "kn", WEAK, "బెలె", "ಬೆಲೆ: price"),
    ("te", "kn", WEAK, "బణ్ణ బణ్ణద బణ్ణద్దు హసిరు", "ಬಣ್ಣ / ಹಸಿರು: colour / green"),
    ("te", "kn", WEAK, "హౌదు నోడి", "ಹೌದು / ನೋಡಿ: yes / look"),
    ("te", "kn", WEAK, "నాళె ఇవత్తు ఒందు హెసరు", "ನಾಳೆ / ಇವತ್ತು / ಒಂದು / ಹೆಸರು: tomorrow / today / one / name"),
    # ---- the other way round: the call speaks Kannada
    ("kn", "te", STRONG, "ಕಾವಾಲಿ ಕಾವಾಲ", "కావాలి: want"),
    ("kn", "te", STRONG, "ಉಂದಾ ಉಂದಿ ಉನ್ನಾಯಾ ಉನ್ನಾಯಿ ಉಂಟುಂದಾ ಉಂಟಾರಾ", "ఉందా / ఉన్నాయా: is there"),
    ("kn", "te", STRONG, "ಚೆಪ್ಪಂಡಿ ಚೂಪಿಂಚಂಡಿ", "చెప్పండి / చూపించండి: tell / show"),
    ("kn", "te", STRONG, "ಎಪ್ಪುಡು ರಾವಚ್ಚಾ ವಸ್ತಾನು", "ఎప్పుడు / రావచ్చా / వస్తాను: when / may I come / I will come"),
    ("kn", "te", STRONG, "ಮಾಕು ಮೀಕು ನೇನು ಅಂಡಿ ಲೇದು ಅವುನು ತೆಲುಸು", "మాకు / మీకు / నేను / అండీ / లేదు / అవును / తెలుసు: to us / to you / I / (polite) / no / yes / know"),
    ("kn", "te", STRONG, "ಚೀರ ಚೀರಲು ರೇಪು ಇಪ್ಪುಡು ಎಕ್ಕಡ ಚೆಪ್ಪು ಚೂಪಿಂಚು ವಸ್ತಾಮು ವಸ್ತಾರಾ ಉಂಟುಂದಿ", "చీర / రేపు / ఇప్పుడు / ఎక్కడ / చెప్పు / చూపించు / వస్తాము / ఉంటుంది: saree / tomorrow / now / where / tell / show / we will come / is"),
    ("kn", "te", STRONG, "ಗಂಟಲಕು ಗಂಟಲಕಿ ವರಕು ನುಂಚಿ ಕೊಂಚೆಂ ಕೋಸಂ", "గంటలకు / వరకు / నుంచి / కొంచెం / కోసం: at ... o'clock / until / from / a little / for"),
    ("kn", "te", WEAK, "ನಾಕು ಎಂತ ಧರ ಮೀರು", "నాకు / ఎంత / ధర / మీరు: to me / how much / price / you (close to Kannada words)"),
    ("kn", "hi", STRONG, "ಚಾಹಿಯೇ ಚಾಹಿಏ ಮುಝೇ ಮುಜೇ", "चाहिए / मुझे: want / to me"),
    ("kn", "hi", STRONG, "ಕಿತನಾ ಕಿತನೇ ಕಿತನೀ ಕಿತ್ನಾ ಕಿತ್ನೇ ಕಿತ್ನೀ", "कितना: how much"),
    ("kn", "hi", STRONG, "ದಿಖಾಯಿಯೇ ದಿಖಾಇಯೇ ಬತಾಯಿಯೇ ಬತಾಇಯೇ", "दिखाइए / बताइए: show / tell"),
    ("kn", "hi", WEAK, "ಕ್ಯಾ ನಹೀ ನಹೀಂ", "क्या / नहीं: what / no"),
    # ---- ... or Hindi
    ("hi", "te", STRONG, "कावाली कावालि", "కావాలి: want"),
    ("hi", "te", STRONG, "उन्नाया उन्नायि चेप्पंडी चेप्पंडि चूपिंचंडी", "ఉన్నాయా / చెప్పండి: are there / tell"),
    ("hi", "te", STRONG, "एप्पुडु रावच्चा", "ఎప్పుడు / రావచ్చా: when / may I come"),
    ("hi", "te", STRONG, "नाकु माकु मीकु मीरु नेनु मेमु अंडी लेदु अवुनु कादु तेलुसु", "నాకు / మాకు / మీకు / మీరు / నేను / అండీ / లేదు / అవును / కాదు / తెలుసు: to me / to us / to you / you / I / (polite) / no / yes / not / know"),
    ("hi", "te", STRONG, "एंत एंता धर चीर चीरा चीरलु रंगु पट्टु तक्कुव", "ఎంత / ధర / చీర / రంగు / పట్టు / తక్కువ: how much / price / saree / colour / silk / less"),
    ("hi", "te", STRONG, "रेपु इप्पुडु ईरोजु एक्कड गंटलकु गंटलकि वरकु नुंचि कोंचेम कोंचें कोसम", "రేపు / ఇప్పుడు / ఈరోజు / ఎక్కడ / గంటలకు / వరకు / నుంచి / కొంచెం / కోసం: tomorrow / now / today / where / at ... o'clock / until / from / a little / for"),
    ("hi", "te", STRONG, "वस्तानु वस्तामु वस्तारा उंदि उंदा उंटुंदा उंटुंदि उन्नारा चेप्पु चूपिंचु कावाल", "వస్తాను / వస్తారా / ఉంది / ఉందా / ఉంటుందా / ఉన్నారా / చెప్పు / చూపించు / కావాల: will come / is / are you there / tell / show / want"),
    ("hi", "kn", STRONG, "एष्टु नमगे ननगे", "ಎಷ್ಟು / ನಮಗೆ: how much / to us"),
    ("hi", "kn", STRONG, "बेकित्तु हेळि", "ಬೇಕಿತ್ತು / ಹೇಳಿ: wanted / tell"),
    ("hi", "kn", WEAK, "बेकु", "ಬೇಕು: want"),
)
# Telugu as it is spoken in Rayalaseema (for the owner to add to): one of these words makes the sentence Telugu. సీరె, అంగడి, సామీ and ఏడ are not here: Kannada callers say them too (ಸಾಮಿ, ಎಡ), so they decide nothing
DIALECT = ("మాకి నాకి మీకి వానికి ఐతాది అయితాది అయితది ఐతది అవుతాది అవుతది ఉండాది ఉండాయి ఉంటాది ఉంటది ఉంటదా ఉన్యాయి ఉండావా యాడ యాడికి యాడుంది ఏడుంది సెప్పు సెప్పండి సెప్తా సెప్తారా సెప్పినా చెప్పు "
           "సూపియ్యి సూపించు సూపించండి సూపీ చూపియ్యి సూడాల చూడాల కావాల కావల్ల గావాల ఇయ్యి ఇయ్యండి ఇస్తావా ఇస్తారా ఎట్ల ఎట్లా ఎంతకి ఏంది ఏమిటికి రావాల పోవాల తీసుకోవాల ఎర్ర ఎర్రటి పెండ్లి పెండ్లికి బాగుండాది వస్తా వస్తాం లేదే")
# said by Telugu speakers as they are: taken out before anything is looked up
SET_PHRASES = re.compile(r"క్యా\s+బాత్(?:\s+హై)?|ఠీక్\s+హై|బహుత్\s+అచ్ఛా(?:\s+హై)?")

_LONG = str.maketrans({"ే": "ె", "ో": "ొ", "ీ": "ి", "ూ": "ు", "ఝ": "జ", "ఏ": "ఎ", "ఁ": None, "ी": "ि", "ू": "ु", "ँ": "ं", "़": None,
                       "ೇ": "ೆ", "ೋ": "ೊ", "ೀ": "ಿ", "ೂ": "ು", "ಝ": "ಜ", "ಏ": "ಎ", "\u200c": None, "\u200d": None})


def fold(word: str) -> str:
    """Long and short vowels, జ and ఝ: a recogniser writes them either way."""
    return unicodedata.normalize("NFC", word).translate(_LONG)


_DIALECT = frozenset(fold(w) for w in DIALECT.split())


def dialect(words: list[str]) -> bool:
    return any(fold(w) in _DIALECT for w in words)


_LOOK: dict[str, dict[str, tuple[str, str]]] = {}
for _script, _language, _sure, _list, _ in TABLE:
    for _w in _list.split():
        _LOOK.setdefault(_script, {})[fold(_w)] = (_language, _sure)


def found(words: list[str], written_in: str) -> dict[str, tuple[int, int]]:
    """language -> (different strong words, different weak words) among these."""
    look = _LOOK.get(written_in, {})
    out: dict[str, tuple[int, int]] = {}
    for word in {fold(w) for w in words}:
        if (hit := look.get(word)) is not None:
            strong, weak = out.get(hit[0], (0, 0))
            out[hit[0]] = (strong + 1, weak) if hit[1] == STRONG else (strong, weak + 1)
    return out


# (25 Dec 2026, gate D, jhi-10) "आ सकती हूँ" is written "ఆ సక్తి హూ": neither word is a sign alone (సక్తి: power, a name; హూ: the English "who"), the two side by side are two clear words of Hindi. సక్తి only before హూ: "సక్తి హై స్కూల్" is a school; హై (also "high") only at the end of the sentence: "కర్తా హై వే పక్కన"
_HINDI_VERB = re.compile(r"(?<!\S)(?:(సక్తి|సక్తీ)\s+(?:హూ|హూం|హూఁ)|(సక్తా|సక్తే|సకతి|సకతీ|సకతా|సకతే|కర్తి|కర్తీ|కర్తా|కర్తే|కరతీ|కరతా|కరతే|చాహ్తి|చాహ్తీ|చాహ్తా|చాహ్తే|చాహతీ|చాహతా|చాహతే|చాహియే|చాహిఏ|మిల్తి|మిల్తీ|మిల్తా|మిలతీ|మిలతా|రఖ్తే|రఖతే|బేచ్తే|బేచతే)\s+(?:హూ|హూం|హూఁ|హైం|హో|హై(?=\s*(?:[.,!?।]|$))))(?![\w\u0c00-\u0c7f])")


def hindi_verb(text: str) -> tuple[int, int]:
    """(strong, weak) that a Hindi verb with its "am / is / are" adds to `found`, in Telugu letters: two clear words, the verb itself only when the table does not know it."""
    hit = _HINDI_VERB.search(text)
    return (0, 0) if hit is None else (int(fold(hit[1] or hit[2]) not in _LOOK["te"]), 1)


# (25 Dec 2026, gate D, jkn-11) forms that no Telugu speaker says, also not near the border: with one of them two counted words of a sure detector are a sentence. NOT here: words border Telugu borrows (ಬೇಕು, ಎಷ್ಟು, ಹೇಳಿ, ಕೊಡ್ತೀರಾ),
# ಇದೆಯಾ (sounds like Telugu ఇదేయా, "only this?"), and endings Telugu has too (వస్తీని, చేస్తీరా). Kannada in folded letters; ಬಹುದಾ only as an ending (బహుదా is a river and a place name)
_ONLY = {
    "kn": re.compile(r"(?:(?<=\S)ಬಹುದಾ|(?:ಬರ|ನೊಡ|ಮಾಡ|ತಗೊ|ಸಿಗ)ಬೊದಾ|(?:ಮಾಡ್|ಹೆಳ್|ಬರ್|ಇರ್|ತೊರಿಸ್|ನೊಡ್|ತಗೊಳ್|ಕಳಿಸ್)ತಿರಾ|(?:ಮಾಡು|ಹೆಳು|ಬರು|ಇರು|ತೊರಿಸು|ನೊಡು|ಕಳಿಸು)ತ್ತಿರಾ|(?:ಇರು|ಿರು|ಆಗು|ಾಗು|ಸಿಗು|ಬರು|ತೆರೆಯು)ತ್ತ[ಾೆ]|(?:ಬರ್|ಮಾಡ್|ನೊಡ್)ತಿನಿ|(?:ಬರು|ಮಾಡು|ನೊಡು)ತ್ತೆನೆ|ಇದ್ದಿನಿ)$"),
    "hi": re.compile(r"(?:सकता|सकति|सकते|करता|करति|करते|चाहता|चाहति|चाहते|मिलता|मिलति|मिलते|रखते|बेचते) (?:हुं|है|हैं|हो)$|(?:चाहिए|चाहिये|मिलेगा|मिलेगि|खुलेगा|खुलेगि)$"),
}
_TO_KANNADA = {code: code + 0x80 for code in range(0x0c00, 0x0c80)}


def only(language: str, text: str) -> bool:
    """A form that only a speaker of Kannada or Hindi uses is in the text (also in Telugu letters)."""
    rule = _ONLY.get(language)
    if rule is None:
        return False
    if language == "hi" and (found(re.findall(r"[\u0c00-\u0c7f]+", text), "te").get("hi", (0, 0))[0] or hindi_verb(text)[1]):
        return True
    words = [fold(w) for w in re.findall(r"[\w\u0900-\u0cff\u200c\u200d]+", text)]
    if language == "kn":
        words = [fold(w.translate(_TO_KANNADA)) for w in words]
    return any(rule.search(w) or rule.search(f"{before} {w}") for before, w in zip(["", *words], words, strict=False))
