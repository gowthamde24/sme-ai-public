# ruff: noqa: E501
"""What people answer to OUR question "shall we not call you again?" (29 Dec 2026). "stop": a refusal, the call ends with the promise. "unsure": not clear, the call goes on and the Owner looks. "call_ok": they want the call.
Expectations of "call_ok" come from triggers.wants_call, which reads a clear wish anywhere in a call. DRAFT for te, hi and kn: no native speaker has read them."""

TABLE: dict[str, dict[str, tuple[str, ...]]] = {
    "te": {
        "stop": ("చేయొద్దు", "చేయకండి", "చెయ్యొద్దు", "చెయ్యకండి", "సరే చేయొద్దు", "మళ్ళీ చేయకండి", "లేదు చేయొద్దు", "అవును చేయొద్దు", "ప్లీజ్ చేయకండి", "నాకు చేయొద్దు", "ఆపేయండి", "ఆపండి", "అవును ఆపేయండి", "స్టాప్ చేయండి",
                 "నాకు ఇంట్రెస్ట్ లేదు", "ఇంట్రెస్ట్ లేదు", "వద్దు", "వద్దండి", "నాకు వద్దు", "వద్దు వద్దు", "అవును", "అవునండి", "హా అవును", "అవును వద్దు", "కాల్ చేయొద్దు", "కాల్ చేయకండి", "మళ్ళీ కాల్ చేయకండి",
                 "vaddu", "cheyoddu", "cheyakandi", "avunu", "avunu vaddu", "malli cheyakandi"),
        "unsure": ("అవును చేయండి", "వద్దు వద్దు కాల్ చేయండి", "లేదు చేయండి", "లేదు", "కాదు", "సరే", "ఏంటి?", "ఆపొద్దు", "ఆపకండి", "అవును, ధర ఎంత?", "avunu cheyandi", "ledu cheyandi", "మళ్ళీ కాల్ చేయండి", "ఇప్పుడు వద్దు", "అవును కాల్"),
        "call_ok": ("మీరు కాల్ చేయవచ్చు", "కాల్ చేయొచ్చు"),
    },
    "hi": {
        "stop": ("मत करो", "मत कीजिए", "मत करना", "नहीं करना", "नहीं मत करो", "ठीक है मत करो", "जी मत कीजिए", "हाँ मत करो", "हां मत कीजिए", "प्लीज़ मत करो", "मुझे मत करो", "फिर से मत करना", "दोबारा मत कीजिए", "बंद करो",
                 "बंद कर दो", "हाँ बंद करो", "बंद कर दीजिए", "नहीं चाहिए", "मुझे नहीं चाहिए", "इंटरेस्ट नहीं है", "हाँ", "जी हाँ", "हाँ जी", "बिल्कुल", "सही है", "कॉल मत करो", "कॉल मत कीजिए", "न करें", "ना करें", "haan mat karo",
                 "ji haan", "mat karo", "mat kijiye", "band karo", "nahi chahiye"),
        "unsure": ("हाँ कीजिए", "हाँ करो", "नहीं नहीं कीजिए कॉल", "नहीं", "जी नहीं", "ठीक है", "बंद मत करो", "क्या?", "हाँ जी, साड़ी कितने की है?", "haan karo", "nahi", "haan kijiye", "अभी नहीं चाहिए", "हाँ कॉल"),
        "call_ok": ("आप कॉल कर सकते हैं",),
    },
    "kn": {
        "stop": ("ಮಾಡಬೇಡಿ", "ಮಾಡ್ಬೇಡಿ", "ಸರಿ ಮಾಡಬೇಡಿ", "ಮತ್ತೆ ಮಾಡಬೇಡಿ", "ಹೌದು ಮಾಡಬೇಡಿ", "ಬೇಡ ಮಾಡಬೇಡಿ", "ದಯವಿಟ್ಟು ಮಾಡಬೇಡಿ", "ನನಗೆ ಮಾಡಬೇಡಿ", "ಇಲ್ಲ ಮಾಡಬೇಡಿ", "ನಿಲ್ಲಿಸಿ", "ಹೌದು ನಿಲ್ಲಿಸಿ", "ಸ್ಟಾಪ್ ಮಾಡಿ", "ಬಂದ್ ಮಾಡಿ",
                 "ಬೇಡ", "ನನಗೆ ಬೇಡ", "ಬೇಡ ಬೇಡ", "ಹೌದು ಬೇಡ", "ಬೇಡಪ್ಪ", "ಹಾಂ", "ಹೌದು", "ಹೌದು ಹೌದು", "ಇಂಟರೆಸ್ಟ್ ಇಲ್ಲ", "ನನಗೆ ಆಸಕ್ತಿ ಇಲ್ಲ", "ಕಾಲ್ ಮಾಡಬೇಡಿ", "ಮತ್ತೆ ಕಾಲ್ ಮಾಡಬೇಡಿ", "haudu", "beda", "madabedi", "haudu beda", "howdu"),
        "unsure": ("ಹೌದು ಮಾಡಿ", "ಬೇಡ ಬೇಡ ಮಾಡಿ", "ಇಲ್ಲ ಮಾಡಿ", "ಇಲ್ಲ", "ಸರಿ", "ನಿಲ್ಲಿಸಬೇಡಿ", "ಏನು?", "ಹೌದು, ಬೆಲೆ ಎಷ್ಟು?", "haudu madi", "illa", "ಸರಿ ಮಾಡಿ", "ಮತ್ತೆ ಕಾಲ್ ಮಾಡಿ", "ಈಗ ಬೇಡ"),
        "call_ok": ("ನೀವು ಕಾಲ್ ಮಾಡಬಹುದು",),
    },
    "en": {
        "stop": ("don't", "please don't", "no, don't", "no don't call", "never", "never again", "of course", "please stop", "stop", "stop it", "yes stop", "yes please stop", "yes", "yes please", "yeah", "correct", "that's right", "sure",
                 "do not", "yes, don't", "don't call", "don't call me", "don't call me again", "not interested", "I'm not interested", "no need", "yes don't call", "okay don't", "please don't call again", "absolutely", "exactly"),
        "unsure": ("yes call", "yes do", "no", "okay", "not now", "not sure", "of course not", "never mind", "yes again", "please call me again", "what?", "don't stop", "yes, how much is it?", "no no call", "yes you can call me", "sorry?"),
        "call_ok": ("no, do call", "please call"),
    },
}

# written AFTER the rule: 57 of 60 as expected at the first try. "కాల్స్ చేయొద్దండి" was missed (repaired); "ಸರಿ ಕಾಲ್ ಮಾಡಿ" and "no, you can call" were expected to be unclear and are a wish for the call
FRESH: dict[str, dict[str, tuple[str, ...]]] = {
    "te": {
        "stop": ("సరే అండి, చేయకండి", "లేదండి, మళ్ళీ చేయొద్దు", "అవును ఆపండి ప్లీజ్", "ఇంక చేయొద్దు", "నాకు అవసరం లేదు", "వద్దు సార్", "హా చేయకండి", "కాల్స్ చేయొద్దండి", "నాకు కాల్ చేయకండి ప్లీజ్", "avunu cheyoddu"),
        "unsure": ("సరే చేయండి", "లేదు లేదు చేయండి", "హా చేయండి పర్వాలేదు", "ఎందుకు?", "ఒక్క నిమిషం"),
    },
    "hi": {
        "stop": ("जी बिल्कुल", "नहीं जी मत करना", "अब मत करो", "हाँ प्लीज़ बंद कर दीजिए", "मुझे ज़रूरत नहीं है", "कभी मत करना", "हाँ हाँ मत करो", "रोक दो", "nahi mat karna", "haan band kar do"),
        "unsure": ("ठीक है कीजिए", "नहीं नहीं करो", "हाँ कर लो कॉल", "क्यों?", "एक मिनट"),
    },
    "kn": {
        "stop": ("ಹಾಂ ಮಾಡಬೇಡಿ", "ಇನ್ನು ಮಾಡಬೇಡಿ", "ಬೇಡ ಸರ್", "ನಮಗೆ ಬೇಡ", "ದಯವಿಟ್ಟು ನಿಲ್ಲಿಸಿ", "ಹೌದು ಸರ್", "ಸರಿ ಬೇಡ", "ಫೋನ್ ಮಾಡಬೇಡಿ", "matte madabedi", "beda sir"),
        "unsure": ("ಹಾಂ ಮಾಡಿ ಪರವಾಗಿಲ್ಲ", "ಇಲ್ಲ ಇಲ್ಲ ಮಾಡಿ", "ಯಾಕೆ?", "ಒಂದು ನಿಮಿಷ"),
        "call_ok": ("ಸರಿ ಕಾಲ್ ಮಾಡಿ",),
    },
    "en": {
        "stop": ("yes sir, don't", "no please don't", "please never call", "yep, stop calling", "nope, don't call me", "definitely", "stop please", "yes that's correct", "no thanks, not interested", "okay, please stop it"),
        "unsure": ("sure, call", "why?", "one minute", "okay, do"),
        "call_ok": ("no, you can call",),
    },
}
