"""The words of a trip update to the site contact (job CN): FIXED templates, no model, no amounts. They are made to pass the outbox's content rules by themselves (no price, payment, commitment or complaint word
for the kinds that may go automatically); `delay` names a delay, which the outbox holds for a person, and that is on purpose. English is the reviewed text; the others are drafts for a native reader
(te, hi, kn in everyday spoken words since 27 Dec 2026). Kannada `delay` keeps the written word ವಿಳಂಬ: the outbox does not know "ಲೇಟ್", and the message would then go without a person."""

from __future__ import annotations

TEMPLATES: dict[str, dict[str, str]] = {
    "left": {
        "en": "Truck {v} has left with your material and should reach the site around {eta}.",
        "te": "Truck {v} మీ material తో బయలుదేరింది, సుమారు {eta} కి site కి వస్తుంది.",
        "hi": "ट्रक {v} आपका माल लेकर निकल गया है, करीब {eta} तक साइट पर पहुँच जाएगा।",
        "kn": "ಟ್ರಕ್ {v} ನಿಮ್ಮ ಮೆಟೀರಿಯಲ್ ತಗೊಂಡು ಹೊರಟಿದೆ, ಸುಮಾರು {eta} ಕ್ಕೆ ಸೈಟ್‌ಗೆ ಬರುತ್ತೆ.",
        "ta": "லாரி {v} உங்கள் பொருட்களுடன் புறப்பட்டுவிட்டது, சுமார் {eta} மணிக்கு தளத்தை அடையும்.",
        "ml": "ലോറി {v} നിങ്ങളുടെ സാധനങ്ങളുമായി പുറപ്പെട്ടു, ഏകദേശം {eta} ന് സൈറ്റിൽ എത്തും.",
    },
    "left_no_eta": {
        "en": "Truck {v} has left with your material and is on its way to the site.",
        "te": "Truck {v} మీ material తో బయలుదేరింది, site కి వస్తోంది.",
        "hi": "ट्रक {v} आपका माल लेकर निकल गया है, साइट पर आ रहा है।",
        "kn": "ಟ್ರಕ್ {v} ನಿಮ್ಮ ಮೆಟೀರಿಯಲ್ ತಗೊಂಡು ಹೊರಟಿದೆ, ಸೈಟ್‌ಗೆ ಬರ್ತಿದೆ.",
        "ta": "லாரி {v} உங்கள் பொருட்களுடன் புறப்பட்டுவிட்டது, தளத்தை நோக்கி வருகிறது.",
        "ml": "ലോറി {v} നിങ്ങളുടെ സാധനങ്ങളുമായി പുറപ്പെട്ടു, സൈറ്റിലേക്ക് വരുന്നു.",
    },
    "soon": {
        "en": "Truck {v} will reach the site shortly. Please be ready to receive the material.",
        "te": "Truck {v} కాసేపట్లో site కి వస్తుంది. Material తీసుకోవడానికి ready గా ఉండండి.",
        "hi": "ट्रक {v} थोड़ी देर में साइट पर पहुँच जाएगा। माल लेने के लिए तैयार रहिए।",
        "kn": "ಟ್ರಕ್ {v} ಸ್ವಲ್ಪ ಹೊತ್ತಲ್ಲಿ ಸೈಟ್‌ಗೆ ಬರುತ್ತೆ. ಮೆಟೀರಿಯಲ್ ತಗೊಳ್ಳೋಕೆ ರೆಡಿಯಾಗಿರಿ.",
        "ta": "லாரி {v} விரைவில் தளத்தை அடையும். பொருட்களைப் பெற தயாராக இருங்கள்.",
        "ml": "ലോറി {v} ഉടൻ സൈറ്റിൽ എത്തും. സാധനങ്ങൾ സ്വീകരിക്കാൻ തയ്യാറായിരിക്കൂ.",
    },
    "delivered": {
        "en": "Your material has been delivered to the site. Thank you.",
        "te": "మీ material site కి చేరింది అండి. Thank you.",
        "hi": "आपका माल साइट पर पहुँच गया है। थैंक्यू।",
        "kn": "ನಿಮ್ಮ ಮೆಟೀರಿಯಲ್ ಸೈಟ್‌ಗೆ ತಲುಪಿದೆ. ಥ್ಯಾಂಕ್ಸ್.",
        "ta": "உங்கள் பொருட்கள் தளத்தில் சேர்க்கப்பட்டுவிட்டன. நன்றி.",
        "ml": "നിങ്ങളുടെ സാധനങ്ങൾ സൈറ്റിൽ എത്തിച്ചിട്ടുണ്ട്. നന്ദി.",
    },
    "delay": {
        "en": "Truck {v} is delayed. We will tell you as soon as it is on its way.",
        "te": "Truck {v} late అవుతోంది. బయలుదేరగానే మీకు చెప్తాం.",
        "hi": "ट्रक {v} में देरी हो रही है। निकलते ही हम आपको बता देंगे।",
        "kn": "ಟ್ರಕ್ {v} ವಿಳಂಬ ಆಗ್ತಿದೆ. ಹೊರಟ ತಕ್ಷಣ ನಿಮಗೆ ಹೇಳ್ತೀವಿ.",
        "ta": "லாரி {v} தாமதமாகிறது. புறப்பட்டவுடன் தெரிவிக்கிறோம்.",
        "ml": "ലോറി {v} വൈകുന്നു. പുറപ്പെട്ടാലുടൻ അറിയിക്കാം.",
    },
}

def compose(kind: str, language: str, vehicle: str | None, eta: str | None) -> str:
    """The text of one update. The vehicle number is the trip's own; the time is what the person typed (digits, a colon, am or pm only)."""
    key = "left_no_eta" if kind == "left" and not eta else kind
    template = TEMPLATES[key].get(language, TEMPLATES[key]["en"])   # job M1: a language with no words here yet (Marathi) gets the English ones
    v = vehicle.strip() if vehicle else ""
    text = template.format(v=v, eta=eta or "")
    return " ".join(text.split())  # a missing vehicle number leaves no double space
