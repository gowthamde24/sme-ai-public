"""The fixed sentences the connectors put in a customer's mouth. Written once per language (never by a model); a native reader should check them. A payment request mentions the amount and the link, so
the outbox policy always holds it for a person's approval (a message with an amount waits)."""

from __future__ import annotations

PAY_REQUEST: dict[str, str] = {
    "en": "Please pay {amount} for your order {order} using this UPI link: {url}",
    "te": "మీ order {order} కి {amount} ఈ UPI link లో pay చేయండి: {url}",
    "hi": "आपके ऑर्डर {order} के {amount} इस UPI लिंक से पे कर दीजिए: {url}",
    "kn": "ನಿಮ್ಮ ಆರ್ಡರ್ {order} ಗೆ {amount} ಈ UPI ಲಿಂಕ್‌ನಲ್ಲಿ ಪೇ ಮಾಡಿ: {url}",
    "ta": "உங்கள் ஆர்டர் {order}க்கு {amount} தொகையை இந்த UPI இணைப்பில் செலுத்துங்கள்: {url}",
    "ml": "നിങ്ങളുടെ ഓർഡർ {order} ന് {amount} ഈ UPI ലിങ്ക് വഴി അടയ്ക്കുക: {url}",
    "mr": "कृपया तुमच्या ऑर्डर {order} साठी {amount} या UPI लिंकने भरा: {url}",
}
MISSED_CALL_REPLY: dict[str, str] = {
    "en": "Thank you for calling. We missed your call and will get back to you shortly.",
    "te": "Call చేసినందుకు thank you అండి. మీ call miss అయింది, త్వరలోనే మేము మిమ్మల్ని contact చేస్తాం.",
    "hi": "कॉल करने के लिए थैंक्यू। आपकी कॉल मिस हो गई, हम जल्दी ही आपसे कॉन्टैक्ट करेंगे।",
    "kn": "ಕಾಲ್ ಮಾಡಿದ್ದಕ್ಕೆ ಥ್ಯಾಂಕ್ಸ್. ನಿಮ್ಮ ಕಾಲ್ ಮಿಸ್ ಆಯ್ತು, ಬೇಗನೇ ನಿಮ್ಮನ್ನ ಕಾಂಟ್ಯಾಕ್ಟ್ ಮಾಡ್ತೀವಿ.",
    "ta": "அழைத்ததற்கு நன்றி. உங்கள் அழைப்பைத் தவறவிட்டோம், விரைவில் உங்களைத் தொடர்புகொள்வோம்.",
    "ml": "വിളിച്ചതിന് നന്ദി. നിങ്ങളുടെ കോൾ എടുക്കാൻ കഴിഞ്ഞില്ല, ഉടൻ തിരിച്ചു വിളിക്കാം.",
    "mr": "कॉल केल्याबद्दल धन्यवाद. तुमचा कॉल घेता आला नाही, आम्ही लवकरच तुमच्याशी संपर्क करू.",
}
LANGUAGES = tuple(PAY_REQUEST)
