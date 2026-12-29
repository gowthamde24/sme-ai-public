"""Which language an owner wrote in, and whether a reply is in it. Pure functions, decided by SCRIPT (the Unicode block of the letters), not by a model.

The assistant answers in the language of the owner's message: English, Telugu, Hindi, Kannada, Tamil, Malayalam or Marathi. A message that mixes English words with an Indian script
(very common) counts as that script's language when at least two fifths of its words are in it. A message in Latin letters only is English (a romanised sentence
gets an English reply: the reply's script is what the check looks at). The code checks the reply too: a reply whose letters are not in the script of its stated
language is refused and asked for again, whatever the model says it wrote in.

Marathi (owner decision 5 Nov 2026, job M1) is written in Devanagari like Hindi, so the script alone cannot tell them apart: a Devanagari text is Marathi when it has more of a few very common
Marathi-only words (आहे, नाही, तुम्ही, मला ...) than of the Hindi-only ones (है, नहीं, आप, मुझे ...), else Hindi. The Marathi lines below are DRAFTS for a native reader."""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

Language = Literal["en", "te", "hi", "kn", "ta", "ml", "mr"]
LANGUAGES: tuple[Language, ...] = ("en", "te", "hi", "kn", "ta", "ml", "mr")

_BLOCKS: dict[Language, tuple[int, int]] = {
    "hi": (0x0900, 0x097F),  # Devanagari
    "ta": (0x0B80, 0x0BFF),  # Tamil
    "te": (0x0C00, 0x0C7F),  # Telugu
    "kn": (0x0C80, 0x0CFF),  # Kannada
    "ml": (0x0D00, 0x0D7F),  # Malayalam
}
INDIAN_SHARE = 0.25  # of all the letters of a REPLY (names and product words stay in Latin letters)

# Hindi and Marathi share Devanagari. These whole words are common in one and (almost) never used in the other; a text is Marathi when it has more Marathi words than Hindi words.
# Whole words only: "काय" must not fire inside "कायदा", nor "मला" inside "हमला". Small on purpose; a native reader may add words.
MARATHI_WORDS: frozenset[str] = frozenset(
    "आहे आहेत आहोत नाही नाहीत काय तुम्ही तुम्हाला तुमचा तुमची तुमचे तुमच्या मला आम्ही आम्हाला आमचा आमची आमचे माझा माझी माझे माझ्या होय कुठे किती आणि पाहिजे हवं हवे हवी नको "
    "कधी कसा कसे कशी कसं झाले झाला झाली सांगा सांगतो सांगते येईल येतो येते मिळेल बघा बघतो".split()
)
HINDI_WORDS: frozenset[str] = frozenset(
    "है हैं था थी थे नहीं क्या मुझे मैं हूँ हूं आप आपका आपकी आपके कहाँ कहां कितना कितने कितनी चाहिए लेकिन और यह वह रहा रही गया गई बताइए बताओ कीजिए दीजिए मिलेगा देखिए".split()
)
# a Devanagari word: letters and vowel signs of the block, without the danda (।॥), the digits and the abbreviation sign, so "आहे।" is the word "आहे"
_DEVANAGARI_WORD = re.compile(r"[\u0900-\u0963\u0971-\u097F]+")


def devanagari_scores(text: str) -> tuple[int, int]:
    """(Marathi words, Hindi words) of a text, counted as whole words."""
    words = _DEVANAGARI_WORD.findall(text)
    return sum(1 for w in words if w in MARATHI_WORDS), sum(1 for w in words if w in HINDI_WORDS)


def devanagari_language(text: str) -> Literal["hi", "mr"]:
    """Marathi or Hindi, for a text already known to be Devanagari: Marathi only when its Marathi words outnumber its Hindi words (a text with neither stays Hindi, as before)."""
    marathi, hindi = devanagari_scores(text)
    return "mr" if marathi > hindi else "hi"


def _counts(text: str) -> tuple[dict[Language, int], int]:
    per: dict[Language, int] = {"en": 0, "hi": 0, "ta": 0, "te": 0, "kn": 0, "ml": 0}
    letters = 0
    for ch in text:
        category = unicodedata.category(ch)
        if not (category.startswith("L") or category in ("Mn", "Mc")):
            continue
        code = ord(ch)
        placed = False
        for lang, (low, high) in _BLOCKS.items():
            if low <= code <= high:
                per[lang] += 1
                placed = True
                break
        if not placed and category.startswith("L"):
            per["en"] += 1
        if category.startswith("L") or placed:
            letters += 1
    return per, letters


def _tokens(text: str) -> list[Language]:
    """The script of each word of a text (a word = a run of letters and marks), by the script of most of its letters; digits and punctuation are not words."""
    words: list[Language] = []
    current: list[str] = []

    def flush() -> None:
        if not current:
            return
        per, _ = _counts("".join(current))
        words.append(max(per, key=lambda lang: per[lang]))
        current.clear()

    for ch in text:
        category = unicodedata.category(ch)
        if category.startswith("L") or category in ("Mn", "Mc"):
            current.append(ch)
        else:
            flush()
    flush()
    return words


INDIAN_WORD_SHARE = 0.4  # of all the words


def detect_language(text: str) -> Language:
    """The language of an owner's message, by WORDS: the Indian script that most words are written in, if those words are at least two fifths of all the words, else English.
    (Short questions mix an English product name with a few Indian-language words; counting words, not letters, keeps "Synthetic product ధర ఎంత?" Telugu, while an English
    sentence that merely contains one pasted Telugu name stays English.)"""
    words = _tokens(text)
    if not words:
        return "en"
    best: Language = max(("hi", "ta", "te", "kn", "ml"), key=lambda lang: words.count(lang))
    if words.count(best) / len(words) < INDIAN_WORD_SHARE:
        return "en"
    return devanagari_language(text) if best == "hi" else best


# Words written in Latin letters ("romanised"), distinctive enough that an English sentence never has them. The owner types the way they speak: "Eeroju edaina kotha leads find chesaava?" is Telugu.
# Only the OWNER's own chat uses this (customers' messages keep the script rule above). The lists are small on purpose: a word that is also an English word is not in them.
ROMAN_WORDS: dict[Language, frozenset[str]] = {
    "te": frozenset(
        "eeroju roju edaina edhaina kotha kothha cheyyi cheyandi cheyyandi chesaava chesava chesara chesaru chesanu cheppu cheppandi cheppali chupinchu chupinchandi chudandi kavali kaavali kavalsina "
        "chala chaala undi vundi unna unnaru unnav unnanu ela elaa gurinchi gurunchi pettali cheyali cheyyali chestunnaru chestunnav chestunna tinnara tagara bagunnara baagunnara bagunnaru baagunnaru bagunna baagunna ee ki lo ga tho kosam baga avunu sare sarey mari kani ayithe ante enduku "
        "kotta emaina emi vacchaaya vachaya vachayaa vacchinda ledhu unnayaa kaavaali unnayi unnaayi lekapothe ippudu repu ninna nenu meeru naaku miku meeku enti emiti ekkada evaru entha ayyindi ayindi vachindi vachayi vachaaru pampu pampandi pampinchu avunu kaadu sare bagundi ante"
        " daggara dhaggara deggara vunnaya unnaya unnayaa vunnayi undha untaya cheeralu cheeralu cheerala chiralu cheera pattu dhara dharalu dharlu enta yentha cheppandi maa mee nunchi varaku".split()
    ),
    "hi": frozenset(
        "aaye aayi aaya aaj kal kya hain nahi nahin kaise kitna kitne kitni mujhe mera meri mere aap aapka aapki batao bataiye dikhao dikhaiye karo kijiye kiya abhi achha theek thik naya naye nayi koi kuch kaun kahan "
        "kab kyun chahiye bhejo bhejiye hoga hua raha rahi liye lekin aur mein yeh woh"
        " aapke apke hamare paas milega milegi milta milti keemat kimat daam bhav kitna kitne kitni batao bataiye saadi saari sadiyan".split()
    ),
    "kn": frozenset(
        "bandive bandide ivattu nale ninne beku bekku maadi maadu hegide hege yaava yaaru nanage nimage neevu naanu illa helu heli torisi thorisi kaanisi ellide yaake hosa eshtu"
        " nimma namma hatra hattira ideya idiya idya irutta irutte bele beleyu yeshtu estu seere seeregalu sigutta sigutte kalisi".split()
    ),
    "ta": frozenset(
        "inniku naalaikku naalai enna epdi eppadi irukku irukka venum vendum pannunga pannu sollunga naan neenga ungalukku enakku enga evlo kaattu kaatunga puthu pudhu".split()
    ),
    "ml": frozenset("innu entha enthanu aanu venam venda cheyyu njan ningal ente ningalude parayu kaanikku evide aaranu ethra puthiya".split()),
    # job M1 (draft): romanised Marathi; none of these is in the Hindi list ("nahi" is shared, so it is in neither)
    "mr": frozenset(
        "aahe ahe aahet ahet mala tumhi tumhala tumcha tumchi tumche amhi aamhi aamhala kaay kuthe kiti hoy pahije havay nako kadhi kasa kashi kase zala zhala zali zhali "
        "sanga saanga sangaa aani majha maza majhi mazi bagha baghto milel yeil".split()
    ),
}
_LATIN_WORD = re.compile(r"[A-Za-z]{2,24}")


def detect_owner_language(text: str) -> Language:
    """The language of what the OWNER typed or said: by script first (detect_language), else by romanised words. At least two words from one language's list and a third of all the words,
    or one such word in a very short message. Everything else is English."""
    found = detect_language(text)
    if found != "en":
        return found
    words = [w.lower() for w in _LATIN_WORD.findall(text[:1000])]
    if not words:
        return "en"
    best: Language = "en"
    hits = 0
    for language, lexicon in ROMAN_WORDS.items():
        n = sum(1 for w in words if w in lexicon)
        if n > hits:
            best, hits = language, n
    if hits >= 2 and hits / len(words) >= 0.3:
        return best
    if hits == 1 and len(words) <= 3:
        return best
    return "en"


def reply_matches(text: str, language: Language) -> bool:
    """Is a reply really written in `language`? English: letters are (almost) all Latin. An Indian language: its script is at least a quarter of the letters
    (the same share that makes a message count as that language; names and product words stay in Latin letters)."""
    per, letters = _counts(text)
    if letters == 0:
        return False
    if language == "en":
        return per["en"] / letters >= 0.9
    if language in ("hi", "mr"):
        if per["hi"] / letters < INDIAN_SHARE:
            return False
        marathi, hindi = devanagari_scores(text)
        # Devanagari either way: refused only when it is CLEARLY the other one (a short reply with none of the words is accepted, as before for Hindi)
        return not (hindi > marathi) if language == "mr" else not (marathi > hindi)
    return per[language] / letters >= INDIAN_SHARE


# Fixed phrases, written once, in each language: what the assistant says when it will not guess, cannot do something, or has no answer to show. They are not model output.
NO_ANSWER: dict[Language, str] = {
    "en": "I looked, and there is nothing to show for that yet.",
    "te": "చూశాను అండీ, దీని గురించి ఇప్పుడు ఏమీ లేదు.",
    "hi": "मैंने देखा, इसके बारे में अभी दिखाने को कुछ नहीं है।",
    "kn": "ನೋಡಿದೆ, ಇದರ ಬಗ್ಗೆ ಈಗ ತೋರಿಸಲು ಏನೂ ಇಲ್ಲ.",
    "ta": "பார்த்தேன், இதற்கு இப்போது காட்ட எதுவும் இல்லை.",
    "ml": "ഞാൻ നോക്കി, ഇതിനെക്കുറിച്ച് ഇപ്പോൾ കാണിക്കാൻ ഒന്നുമില്ല.",
    "mr": "मी पाहिलं, याबद्दल अजून दाखवण्यासारखं काही नाही.",
}

# owner decision 1 Nov 2026: a typed turn never ends in an empty bubble. When the model fails (or answers with nothing) a second time, the person is told this, in their language. Not model output.
# The words of the other languages are drafts for a native reader to check.
COULD_NOT_ANSWER: dict[Language, str] = {
    "en": "I couldn't finish that just now. Please send it again, or say it a little differently.",
    "te": "ఇప్పుడు ఇది పూర్తి చేయలేకపోయాను. మళ్ళీ పంపండి, లేదా కొంచెం వేరేగా చెప్పండి.",
    "hi": "मैं अभी इसे पूरा नहीं कर पाया। कृपया दोबारा भेजिए, या थोड़ा अलग तरीके से कहिए।",
    "kn": "ಈಗ ಇದನ್ನು ಪೂರ್ಣಗೊಳಿಸಲು ಆಗಲಿಲ್ಲ. ಮತ್ತೆ ಕಳುಹಿಸಿ, ಅಥವಾ ಸ್ವಲ್ಪ ಬೇರೆ ರೀತಿ ಹೇಳಿ.",
    "ta": "இப்போது இதை முடிக்க முடியவில்லை. மீண்டும் அனுப்புங்கள், அல்லது கொஞ்சம் வேறு விதமாகச் சொல்லுங்கள்.",
    "ml": "ഇപ്പോൾ ഇത് പൂർത്തിയാക്കാൻ കഴിഞ്ഞില്ല. ഒന്നുകൂടി അയയ്ക്കൂ, അല്ലെങ്കിൽ അല്പം വ്യത്യസ്തമായി പറയൂ.",
    "mr": "आत्ता हे पूर्ण करता आलं नाही. कृपया पुन्हा पाठवा, किंवा थोडं वेगळं सांगा.",
}

# 14 Dec 2026 (the owner's live talk ended in the general sentence above after a plain "just book the visit"): when the assistant's reply could not be read even after the one repair, the person gets a sentence that says
# what happened and what to do NEXT, never the general one. Three cases: a visit was being asked for (nothing is booked; Visits is where to add it); a draft was made (it is below, check it); anything else (one thing at a
# time). Spoken Telugu with English business words, as the owner's own lines; the other languages are drafts for a native reader to check.
SHAPE_FAILED_VISIT: dict[Language, str] = {
    "en": "I couldn't book that visit just now, so nothing is booked. Add it in Visits yourself, or send me the customer's name, the day and the time in one message and I will try again.",
    "te": "ఆ visit ఇప్పుడు book చేయలేకపోయాను, ఏమీ book కాలేదు. Visits లో మీరే add చేయండి, లేదా customer పేరు, రోజు, సమయం ఒకే message లో చెప్పండి, మళ్ళీ try చేస్తాను.",
    "hi": "मैं वह visit अभी book नहीं कर पाया, इसलिए कुछ book नहीं हुआ। Visits में खुद जोड़ दीजिए, या ग्राहक का नाम, दिन और समय एक ही संदेश में बताइए, मैं फिर कोशिश करता हूँ।",
    "kn": "ಆ visit ಈಗ book ಮಾಡಲು ಆಗಲಿಲ್ಲ, ಏನೂ book ಆಗಿಲ್ಲ. Visits ನಲ್ಲಿ ನೀವೇ ಸೇರಿಸಿ, ಅಥವಾ ಗ್ರಾಹಕರ ಹೆಸರು, ದಿನ, ಸಮಯವನ್ನು ಒಂದೇ ಸಂದೇಶದಲ್ಲಿ ಹೇಳಿ, ಮತ್ತೆ ಪ್ರಯತ್ನಿಸುತ್ತೇನೆ.",
    "ta": "அந்த visit-ஐ இப்போது book செய்ய முடியவில்லை, எதுவும் book ஆகவில்லை. Visits இல் நீங்களே சேர்க்கலாம், அல்லது வாடிக்கையாளர் பெயர், நாள், நேரத்தை ஒரே செய்தியில் சொல்லுங்கள், மீண்டும் முயல்கிறேன்.",
    "ml": "ആ visit ഇപ്പോൾ book ചെയ്യാൻ കഴിഞ്ഞില്ല, ഒന്നും book ആയിട്ടില്ല. Visits ൽ നിങ്ങൾക്കു തന്നെ ചേർക്കാം, അല്ലെങ്കിൽ ഉപഭോക്താവിന്റെ പേര്, ദിവസം, സമയം എന്നിവ ഒറ്റ സന്ദേശത്തിൽ പറയൂ, ഞാൻ വീണ്ടും ശ്രമിക്കാം.",
    "mr": "ती visit आत्ता book करता आली नाही, त्यामुळे काहीही book झालेलं नाही. Visits मध्ये तुम्ही स्वतः जोडा, किंवा ग्राहकाचं नाव, दिवस आणि वेळ एकाच संदेशात सांगा, मी पुन्हा प्रयत्न करतो.",
}
SHAPE_FAILED_DRAFTS: dict[Language, str] = {
    "en": "I got part of this ready but couldn't write the answer. Look at the card below, confirm or change it, and tell me what is still left.",
    "te": "కొంత సిద్ధం చేశాను కానీ జవాబు రాయలేకపోయాను. కింద card చూసి confirm చేయండి లేదా మార్చండి, ఇంకా ఏం మిగిలిందో చెప్పండి.",
    "hi": "मैंने इसका कुछ हिस्सा तैयार किया, पर जवाब नहीं लिख पाया। नीचे का कार्ड देखिए, पक्का कीजिए या बदलिए, और बताइए कि और क्या बाकी है।",
    "kn": "ಸ್ವಲ್ಪ ಸಿದ್ಧಪಡಿಸಿದ್ದೇನೆ ಆದರೆ ಉತ್ತರ ಬರೆಯಲು ಆಗಲಿಲ್ಲ. ಕೆಳಗಿನ ಕಾರ್ಡ್ ನೋಡಿ, confirm ಮಾಡಿ ಅಥವಾ ಬದಲಿಸಿ, ಇನ್ನೇನು ಉಳಿದಿದೆ ಹೇಳಿ.",
    "ta": "கொஞ்சம் தயார் செய்தேன், ஆனால் பதிலை எழுத முடியவில்லை. கீழே உள்ள அட்டையைப் பார்த்து உறுதிப்படுத்துங்கள் அல்லது மாற்றுங்கள், மீதம் என்ன என்று சொல்லுங்கள்.",
    "ml": "കുറച്ച് തയ്യാറാക്കി, പക്ഷേ മറുപടി എഴുതാൻ കഴിഞ്ഞില്ല. താഴെയുള്ള കാർഡ് നോക്കി ഉറപ്പിക്കൂ അല്ലെങ്കിൽ മാറ്റൂ, ബാക്കി എന്താണെന്ന് പറയൂ.",
    "mr": "थोडं तयार केलं, पण उत्तर लिहिता आलं नाही. खालचं कार्ड बघा, पक्कं करा किंवा बदला, आणि अजून काय बाकी आहे ते सांगा.",
}
SHAPE_FAILED_PLAIN: dict[Language, str] = {
    "en": "I couldn't answer that in one go. Ask me one thing at a time, and give the customer's name if it is about a customer.",
    "te": "ఇది ఒకేసారి చెప్పలేకపోయాను. ఒక్కో విషయమే అడగండి, customer గురించి అయితే పేరు కూడా చెప్పండి.",
    "hi": "मैं इसका जवाब एक बार में नहीं दे पाया। एक बार में एक ही बात पूछिए, और ग्राहक के बारे में हो तो उसका नाम भी बताइए।",
    "kn": "ಇದಕ್ಕೆ ಒಂದೇ ಬಾರಿ ಉತ್ತರಿಸಲು ಆಗಲಿಲ್ಲ. ಒಂದು ಬಾರಿಗೆ ಒಂದೇ ವಿಷಯ ಕೇಳಿ, ಗ್ರಾಹಕರ ಬಗ್ಗೆ ಆದರೆ ಅವರ ಹೆಸರನ್ನೂ ಹೇಳಿ.",
    "ta": "இதற்கு ஒரே தடவையில் பதில் சொல்ல முடியவில்லை. ஒரு தடவைக்கு ஒரு விஷயம் மட்டும் கேளுங்கள், வாடிக்கையாளரைப் பற்றி என்றால் பெயரையும் சொல்லுங்கள்.",
    "ml": "ഇതിന് ഒറ്റയടിക്ക് മറുപടി പറയാൻ കഴിഞ്ഞില്ല. ഒരു സമയം ഒരു കാര്യം മാത്രം ചോദിക്കൂ, ഉപഭോക്താവിനെക്കുറിച്ചാണെങ്കിൽ പേരും പറയൂ.",
    "mr": "याचं उत्तर एकदम देता आलं नाही. एका वेळी एकच गोष्ट विचारा, आणि ग्राहकाबद्दल असेल तर त्याचं नावही सांगा.",
}

# owner decision 1 Nov 2026: a question about the money that is held or pending, when nothing is, is answered in these words, not with the general "nothing to show yet". The Telugu is the owner's own;
# a native reader of the other languages should check them.
NO_MONEY_PENDING: dict[Language, str] = {
    "en": "No money is pending.",
    "te": "బాకీ డబ్బు ఏమీ లేదు.",
    "hi": "कोई पैसा बाकी नहीं है।",
    "kn": "ಯಾವುದೇ ಹಣ ಬಾಕಿ ಇಲ್ಲ.",
    "ta": "நிலுவையில் பணம் எதுவும் இல்லை.",
    "ml": "ബാക്കി പണം ഒന്നുമില്ല.",
    "mr": "कोणतेही पैसे बाकी नाहीत.",
}

# owner, 15 Nov 2026 (his own words in en and te): when the answer still states an amount no tool returned after ONE retry, this fixed sentence is spoken at once (no more model calls). It is TRUE because the
# runner writes "Price asked: <item>" down (public.price_asks) and Today shows it as something to answer. Hindi, Kannada, Tamil, Malayalam and Marathi are drafts for a native reader.
# 25 Dec 2026 (owner: Stack19 is for every business): "the shop" became "our team" in all of them, so te is a draft again too. A native reader of the languages other than English should check the words.
MONEY_NOT_CONFIRMED: dict[Language, str] = {
    "en": "I don't want to give you a wrong price. Our team will confirm the exact price and get back to you.",
    "te": "తప్పు ధర చెప్పకూడదు. Exact ధర మా టీమ్ confirm చేసి మీకు చెప్తారు.",
    "hi": "मैं आपको गलत कीमत नहीं बताना चाहता। हमारी टीम सही कीमत पक्की करके आपको बताएगी।",
    "kn": "ತಪ್ಪು ಬೆಲೆ ಹೇಳಲು ಇಷ್ಟವಿಲ್ಲ. ನಮ್ಮ ಟೀಮ್ ನಿಖರವಾದ ಬೆಲೆ confirm ಮಾಡಿ ನಿಮಗೆ ತಿಳಿಸುತ್ತದೆ.",
    "ta": "தவறான விலையைச் சொல்ல விரும்பவில்லை. எங்க டீம் சரியான விலையை உறுதிப்படுத்தி உங்களுக்குத் தெரிவிப்பார்கள்.",
    "ml": "തെറ്റായ വില പറയാൻ ആഗ്രഹിക്കുന്നില്ല. ഞങ്ങളുടെ ടീം കൃത്യമായ വില ഉറപ്പിച്ച് നിങ്ങളെ അറിയിക്കും.",
    "mr": "चुकीची किंमत सांगायची नाही. आमची टीम अचूक किंमत पक्की करून तुम्हाला कळवेल.",
}

# job EA: the conversational assistant says this, not the bare NO_ANSWER, when a question about the business's own records found nothing: plainly "no record", then ONE way forward. Not model output.
# A native reader of each language should check these words.
NO_RECORD_HELP: dict[Language, str] = {
    "en": "I looked, and there is nothing to show for that yet. Tell me a customer's name, a date or a product and I will look again, or ask me to draft a follow-up.",
    "te": "చూశాను అండీ, దీని గురించి ఇప్పుడు ఏమీ లేదు. Customer పేరు, date లేదా item చెప్తే మళ్ళీ చూస్తాను. Follow-up draft కావాలంటే చెప్పండి.",
    "hi": "मैंने देखा, इसके बारे में अभी दिखाने को कुछ नहीं है। किसी ग्राहक का नाम, तारीख या सामान बताइए, मैं फिर देखता हूँ; या फॉलो-अप ड्राफ़्ट बनाने को कहिए।",
    "kn": "ನೋಡಿದೆ, ಇದರ ಬಗ್ಗೆ ಈಗ ತೋರಿಸಲು ಏನೂ ಇಲ್ಲ. ಗ್ರಾಹಕರ ಹೆಸರು, ದಿನಾಂಕ ಅಥವಾ ವಸ್ತು ಹೇಳಿ, ಮತ್ತೆ ನೋಡುತ್ತೇನೆ; ಅಥವಾ ಫಾಲೋ-ಅಪ್ ಡ್ರಾಫ್ಟ್ ಮಾಡಲು ಹೇಳಿ.",
    "ta": "பார்த்தேன், இதற்கு இப்போது காட்ட எதுவும் இல்லை. வாடிக்கையாளர் பெயர், தேதி அல்லது பொருளைச் சொல்லுங்கள், மீண்டும் பார்க்கிறேன்; அல்லது பின்தொடர்வு வரைவு செய்யச் சொல்லுங்கள்.",
    "ml": "ഞാൻ നോക്കി, ഇതിനെക്കുറിച്ച് ഇപ്പോൾ കാണിക്കാൻ ഒന്നുമില്ല. ഉപഭോക്താവിന്റെ പേര്, തീയതി അല്ലെങ്കിൽ ഉൽപ്പന്നം പറയൂ, ഞാൻ വീണ്ടും നോക്കാം; അല്ലെങ്കിൽ ഫോളോ-അപ്പ് ഡ്രാഫ്റ്റ് തയ്യാറാക്കാൻ പറയൂ.",
    "mr": "मी पाहिलं, याबद्दल अजून दाखवण्यासारखं काही नाही. ग्राहकाचं नाव, तारीख किंवा वस्तू सांगा, मी पुन्हा पाहतो; किंवा फॉलो-अप ड्राफ्ट करायला सांगा.",
}

# job EA: a school's assistant does not discuss fees, marks, results or dues, and a child's details never go to a model. Said in place of any answer to such a turn. Not model output.
SCHOOL_REFUSAL: dict[Language, str] = {
    "en": "I do not talk about fees, marks, results or dues here, and a child's details never go to the AI. Please use the school's own screens for those.",
    "te": "ఫీజులు, మార్కులు, ఫలితాలు, బకాయిల గురించి నేను ఇక్కడ మాట్లాడను, పిల్లల వివరాలు AI కి వెళ్లవు. వాటికి స్కూల్ స్క్రీన్లనే వాడండి.",
    "hi": "मैं यहाँ फीस, अंकों, नतीजों या बकाया के बारे में बात नहीं करता, और बच्चे की जानकारी AI को नहीं जाती। इनके लिए स्कूल की अपनी स्क्रीन देखिए।",
    "kn": "ಶುಲ್ಕ, ಅಂಕ, ಫಲಿತಾಂಶ ಅಥವಾ ಬಾಕಿಯ ಬಗ್ಗೆ ನಾನು ಇಲ್ಲಿ ಮಾತನಾಡುವುದಿಲ್ಲ, ಮಕ್ಕಳ ವಿವರಗಳು AI ಗೆ ಹೋಗುವುದಿಲ್ಲ. ಅವಕ್ಕೆ ಶಾಲೆಯ ಸ್ವಂತ ಪರದೆಗಳನ್ನು ಬಳಸಿ.",
    "ta": "கட்டணம், மதிப்பெண், முடிவுகள், நிலுவை பற்றி நான் இங்கே பேசமாட்டேன்; குழந்தையின் விவரங்கள் AI க்குச் செல்லாது. அவற்றுக்கு பள்ளியின் சொந்தத் திரைகளைப் பயன்படுத்துங்கள்.",
    "ml": "ഫീസ്, മാർക്ക്, ഫലം, കുടിശ്ശിക എന്നിവയെക്കുറിച്ച് ഞാൻ ഇവിടെ സംസാരിക്കില്ല, കുട്ടിയുടെ വിവരങ്ങൾ AI ക്ക് പോകില്ല. അതിന് സ്കൂളിന്റെ സ്വന്തം സ്ക്രീനുകൾ ഉപയോഗിക്കൂ.",
    "mr": "मी इथे फी, गुण, निकाल किंवा थकबाकीबद्दल बोलत नाही, आणि मुलाची माहिती AI कडे जात नाही. त्यासाठी शाळेच्या स्वतःच्या स्क्रीन वापरा.",
}

# What the assistant says in place of an answer that named a tool, a function or an internal field (see hygiene.py). Not model output.
PLAIN_WORDS: dict[Language, str] = {
    "en": "I could not put that into clear words. Please ask me again, in other words.",
    "te": "నేను దీన్ని స్పష్టంగా చెప్పలేకపోయాను. దయచేసి వేరే మాటల్లో మళ్ళీ అడగండి.",
    "hi": "मैं इसे साफ़ शब्दों में नहीं कह पाया। कृपया दूसरे शब्दों में फिर से पूछिए।",
    "kn": "ನನಗೆ ಇದನ್ನು ಸ್ಪಷ್ಟವಾಗಿ ಹೇಳಲು ಆಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಬೇರೆ ಮಾತುಗಳಲ್ಲಿ ಮತ್ತೆ ಕೇಳಿ.",
    "ta": "இதை எனக்குத் தெளிவாகச் சொல்ல முடியவில்லை. தயவுசெய்து வேறு வார்த்தைகளில் மீண்டும் கேளுங்கள்.",
    "ml": "ഇത് വ്യക്തമായി പറയാൻ എനിക്ക് കഴിഞ്ഞില്ല. ദയവായി മറ്റു വാക്കുകളിൽ വീണ്ടും ചോദിക്കൂ.",
    "mr": "मला हे स्पष्ट शब्दांत सांगता आलं नाही. कृपया दुसऱ्या शब्दांत पुन्हा विचारा.",
}

# job BP: said before the web pages an answer rests on (the answer's text is stored; a web page's address is what lets the owner check it later), and in place of a shop's name or address on the map,
# which Google's terms do not let us keep (the owner sees them on the cards of the answer). Not model output. A native reader of each language should check these words.
WEB_SOURCES: dict[Language, str] = {
    "en": "From the web:",
    "te": "వెబ్ నుండి:",
    "hi": "वेब से:",
    "kn": "ವೆಬ್‌ನಿಂದ:",
    "ta": "இணையத்திலிருந்து:",
    "ml": "വെബിൽ നിന്ന്:",
    "mr": "वेबवरून:",
}
SEE_CARDS: dict[Language, str] = {
    "en": "(see the cards)",
    "te": "(కార్డులు చూడండి)",
    "hi": "(कार्ड देखें)",
    "kn": "(ಕಾರ್ಡ್‌ಗಳನ್ನು ನೋಡಿ)",
    "ta": "(அட்டைகளைப் பாருங்கள்)",
    "ml": "(കാർഡുകൾ കാണുക)",
    "mr": "(कार्ड पाहा)",
}

# Said before the items an answer about "what is waiting for me" left out, which the code then adds from the tool's own list (see runner.py, job AO). Not model output.
WAITING_ALSO: dict[Language, str] = {
    "en": "Also waiting for you:",
    "te": "మీ కోసం ఇవి కూడా ఉన్నాయి:",
    "hi": "आपके लिए ये भी इंतज़ार कर रहे हैं:",
    "kn": "ನಿಮಗಾಗಿ ಇವು ಕೂಡ ಕಾಯುತ್ತಿವೆ:",
    "ta": "உங்களுக்காக இவையும் காத்திருக்கின்றன:",
    "ml": "നിങ്ങൾക്കായി ഇവയും കാത്തിരിക്കുന്നു:",
    "mr": "तुमच्यासाठी हेही वाट पाहत आहेत:",
}
