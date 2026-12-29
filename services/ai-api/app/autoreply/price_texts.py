# ruff: noqa: E501
"""EVERY word of the automatic WhatsApp reply about a price (28 Dec 2026). The owner reads and changes the wording HERE. Code puts the shop's own saved names and amounts in; no model writes a word of it.

  opening line / one line for each thing: "name (label): price" / one closing question

te, hi, kn: in their own letters; te-en, hi-en, kn-en: the same languages typed in English letters, when the customer writes so. The te, hi and kn lines are DRAFTS until the owner has read them."""

from __future__ import annotations

LANGUAGES = ("en", "te", "hi", "kn", "te-en", "hi-en", "kn-en")

# the opening line: one price, several prices, or some of many
ONE = {
    "en": "Hello! Here is the price:", "te": "నమస్తే అండి! Price ఇదిగో:", "hi": "नमस्ते जी! ये रहा रेट:", "kn": "ನಮಸ್ತೆ! ಬೆಲೆ ಇಲ್ಲಿದೆ:",
    "te-en": "Namaste andi! Price idigo:", "hi-en": "Namaste ji! Ye raha rate:", "kn-en": "Namaste! Price illide:",
}
MANY = {
    "en": "Hello! Here are the prices:", "te": "నమస్తే అండి! Prices ఇలా ఉన్నాయి:", "hi": "नमस्ते जी! ये रहे रेट:", "kn": "ನಮಸ್ತೆ! ಬೆಲೆಗಳು ಇಲ್ಲಿವೆ:",
    "te-en": "Namaste andi! Prices ila unnayi:", "hi-en": "Namaste ji! Ye rahe rates:", "kn-en": "Namaste! Prices illive:",
}
SOME = {
    "en": "Hello! Here are some of our prices:", "te": "నమస్తే అండి! మా దగ్గర కొన్ని prices ఇలా ఉన్నాయి:", "hi": "नमस्ते जी! हमारे कुछ रेट ये हैं:", "kn": "ನಮಸ್ತೆ! ನಮ್ಮ ಕೆಲವು ಬೆಲೆಗಳು ಇಲ್ಲಿವೆ:",
    "te-en": "Namaste andi! Maa daggara konni prices ila unnayi:", "hi-en": "Namaste ji! Humare kuch rates ye hain:", "kn-en": "Namaste! Namma kelavu prices illive:",
}

# the closing question: several things / one thing / one thing with photos (the words in quotes are what the photo answer understands)
WHICH = {
    "en": "Which one would you like?", "te": "మీకు ఏది కావాలి?", "hi": "आपको इनमें से क्या चाहिए?", "kn": "ನಿಮಗೆ ಯಾವುದು ಬೇಕು?",
    "te-en": "Meeku edi kavali?", "hi-en": "Aapko inme se kya chahiye?", "kn-en": "Nimage yavudu beku?",
}
MORE = {
    "en": "Would you like to know anything else?", "te": "ఇంకేమైనా తెలుసుకోవాలా?", "hi": "और कुछ जानना है?", "kn": "ಇನ್ನೇನಾದರೂ ತಿಳ್ಕೋಬೇಕಾ?",
    "te-en": "Inkemaina telusukovala?", "hi-en": "Aur kuch jaanna hai?", "kn-en": "Innenadru tilkobeka?",
}
PHOTO_WORDS = "send {name} photos"   # {words}: what the customer writes back; the photo answer understands exactly this
PHOTOS = {
    "en": "Would you like to see photos? Just write \"{words}\".", "te": "Photos చూడాలా? \"{words}\" అని రాయండి.", "hi": "फोटो देखनी है? \"{words}\" लिखिए।", "kn": "ಫೋಟೋಸ್ ನೋಡಬೇಕಾ? \"{words}\" ಅಂತ ಬರೆಯಿರಿ.",
    "te-en": "Photos chudala? \"{words}\" ani rayandi.", "hi-en": "Photo dekhni hai? \"{words}\" likhiye.", "kn-en": "Photos nodabeka? \"{words}\" antha bareyiri.",
}

# a price range, and one of which only the beginning is saved
RANGE = {
    "en": "{low} to {high}", "te": "{low} నుంచి {high} వరకు", "hi": "{low} से {high} तक", "kn": "{low} ರಿಂದ {high} ವರೆಗೆ",
    "te-en": "{low} nunchi {high} varaku", "hi-en": "{low} se {high} tak", "kn-en": "{low} inda {high} varege",
}
FROM = {
    "en": "from {low}", "te": "{low} నుంచి", "hi": "{low} से शुरू", "kn": "{low} ರಿಂದ",
    "te-en": "{low} nunchi", "hi-en": "{low} se shuru", "kn-en": "{low} inda",
}
GST = {"en": "GST", "te": "GST", "hi": "जीएसटी", "kn": "ಜಿಎಸ್ಟಿ", "te-en": "GST", "hi-en": "GST", "kn-en": "GST"}

# what the price is for. {price} stands for the amount
_KEYS = ("kg", "gram", "litre", "month", "year", "day", "hour", "person", "plate", "sqft", "sqm", "metre", "box", "pack", "set", "pair", "bag", "tonne", "truckload", "dozen", "cubic")


def _table(shape: str, words: str) -> dict[str, str]:
    return {key: shape.replace("{unit}", word.strip()) for key, word in zip(_KEYS, words.split("|"), strict=True)}


PER = {
    "en": _table("{price} per {unit}", "kg|gram|litre|month|year|day|hour|person|plate|sq ft|sq metre|metre|box|pack|set|pair|bag|tonne|truckload|dozen|cubic foot"),
    "te": _table("{unit} {price}", "కిలోకి|గ్రాముకి|లీటర్‌కి|నెలకి|సంవత్సరానికి|రోజుకి|గంటకి|ఒక్కరికి|ప్లేట్‌కి|sq ft కి|sq metre కి|మీటర్‌కి|బాక్స్‌కి|ప్యాకెట్‌కి|సెట్‌కి|జతకి|బ్యాగ్‌కి|టన్నుకి|లోడ్‌కి|డజన్‌కి|cubic foot కి"),
    "hi": _table("एक {unit} का {price}", "किलो|ग्राम|लीटर|महीने|साल|दिन|घंटे|व्यक्ति|प्लेट|वर्ग फुट|वर्ग मीटर|मीटर|बॉक्स|पैकेट|सेट|जोड़ी|बैग|टन|लोड|दर्जन|घन फुट"),
    "kn": _table("{unit} {price}", "ಕೆಜಿಗೆ|ಗ್ರಾಂಗೆ|ಲೀಟರ್‌ಗೆ|ತಿಂಗಳಿಗೆ|ವರ್ಷಕ್ಕೆ|ದಿನಕ್ಕೆ|ಗಂಟೆಗೆ|ಒಬ್ಬರಿಗೆ|ಪ್ಲೇಟ್‌ಗೆ|ಚದರ ಅಡಿಗೆ|ಚದರ ಮೀಟರ್‌ಗೆ|ಮೀಟರ್‌ಗೆ|ಬಾಕ್ಸ್‌ಗೆ|ಪ್ಯಾಕೆಟ್‌ಗೆ|ಸೆಟ್‌ಗೆ|ಜೋಡಿಗೆ|ಬ್ಯಾಗ್‌ಗೆ|ಟನ್‌ಗೆ|ಲೋಡ್‌ಗೆ|ಡಜನ್‌ಗೆ|ಕ್ಯೂಬಿಕ್ ಅಡಿಗೆ"),
    "te-en": _table("{unit} {price}", "kiloki|gram ki|litre ki|nelaki|samvatsaraniki|rojuki|gantaki|okkariki|plate ki|sq ft ki|sq metre ki|metre ki|box ki|pack ki|set ki|pair ki|bag ki|tonne ki|load ki|dozen ki|cubic foot ki"),
    "hi-en": _table("ek {unit} ka {price}", "kilo|gram|litre|mahine|saal|din|ghante|vyakti|plate|sq ft|sq metre|metre|box|pack|set|pair|bag|tonne|load|dozen|cubic foot"),
    "kn-en": _table("{unit} {price}", "kg ge|gram ge|litre ge|tingalige|varshakke|dinakke|gantege|obbarige|plate ge|sq ft ge|sq metre ge|metre ge|box ge|pack ge|set ge|pair ge|bag ge|tonne ge|load ge|dozen ge|cubic foot ge"),
}
