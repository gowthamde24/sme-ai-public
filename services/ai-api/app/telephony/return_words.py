"""What the assistant says when it calls a person back who hung up or could not get through (HUNG_UP_AUTO_CALL, 25 Dec 2026; docs/contracts/hung-up-auto-call.md): who is calling, that they had called, how it can help. Never an offer.
The words of every language but English are drafts until a native speaker has heard them."""

# ruff: noqa: E501

from __future__ import annotations

KIND = "return"   # the kind of the call in the answer address (plivo_outbound.answer_query)
JOB = "answer_calls"   # it carries on the call they made: that job's "say AI when greeting" and follow-up words hold

# the first words, then the same second sentence with and without the AI mention
_WHO: dict[str, tuple[str, str]] = {
    "en": ("Hello, this is the AI assistant of {business}.", "Hello, this is {business}."),
    "te": ("నమస్కారం అండీ, నేను {business} నుంచి AI assistant ని మాట్లాడుతున్నాను.", "నమస్కారం అండీ, {business} నుంచి మాట్లాడుతున్నాను."),
    "hi": ("नमस्ते जी, मैं {business} की AI assistant बोल रही हूँ।", "नमस्ते जी, {business} से बोल रही हूँ।"),
    "kn": ("ನಮಸ್ಕಾರ, ನಾನು {business} ಇಂದ ಎಐ ಅಸಿಸ್ಟೆಂಟ್ ಮಾತಾಡ್ತಾ ಇದ್ದೀನಿ.", "ನಮಸ್ಕಾರ, {business} ಇಂದ ಮಾತಾಡ್ತಾ ಇದ್ದೀನಿ."),
    "ta": ("வணக்கம், நான் {business} இன் AI assistant பேசுகிறேன்.", "வணக்கம், {business} இலிருந்து பேசுகிறேன்."),
    "ml": ("നമസ്കാരം, ഞാൻ {business} ന്റെ AI assistant ആണ്.", "നമസ്കാരം, {business} ൽ നിന്ന് വിളിക്കുന്നു."),
    "mr": ("नमस्कार, मी {business} ची AI assistant बोलत आहे.", "नमस्कार, {business} कडून बोलत आहे."),
}
_WHY: dict[str, str] = {
    "en": "You called us a little while ago and we could not talk. How can I help you?",
    "te": "మీరు కొంచెం సేపటి క్రితం మాకు కాల్ చేశారు, మాట్లాడటం కుదరలేదు. మీకు ఏం కావాలో చెప్పండి?",
    "hi": "आपने थोड़ी देर पहले हमें कॉल किया था, पर बात नहीं हो पाई। बताइए, मैं आपकी क्या मदद कर सकती हूँ?",
    "kn": "ನೀವು ಸ್ವಲ್ಪ ಹೊತ್ತಿನ ಹಿಂದೆ ನಮಗೆ ಕಾಲ್ ಮಾಡಿದ್ರಿ, ಮಾತಾಡೋಕೆ ಆಗ್ಲಿಲ್ಲ. ನಿಮಗೆ ಏನು ಬೇಕಿತ್ತು ಹೇಳಿ?",
    "ta": "நீங்கள் சிறிது நேரம் முன்பு எங்களை அழைத்தீர்கள், பேச முடியவில்லை. உங்களுக்கு என்ன வேண்டும்?",
    "ml": "നിങ്ങൾ കുറച്ചു മുമ്പ് ഞങ്ങളെ വിളിച്ചിരുന്നു, സംസാരിക്കാൻ കഴിഞ്ഞില്ല. എന്താണ് വേണ്ടത്?",
    "mr": "तुम्ही थोड्या वेळापूर्वी आम्हाला कॉल केला होता, पण बोलणे झाले नाही. सांगा, मी काय मदत करू?",
}

GOAL = ("They rang the business a little while ago and hung up, or could not get through, so you are calling them back, once. You already said so. Find out what they needed and answer that, only from the approved facts. "
        "They asked for nothing yet: never offer, advertise or recommend anything of your own accord, never mention an offer or a discount, never push, and say a price only when they ask what something costs. "
        "If they need nothing, or did not mean to call, thank them and say goodbye at once.")
WHY_CALLED = ("WHY THEY WERE CALLED: they rang the business themselves a little while ago and it did not come to a talk; this is the only call back they get. If they ask why you called, say exactly that. You do not know why they rang: "
              "never guess it.")


def opening(language: str, say_ai: bool) -> str:
    lang = language if language in _WHO else "en"
    return f"{_WHO[lang][0 if say_ai else 1]} {_WHY[lang]}"
