"""The owner's call of 26 Dec 2026: "whatever you have, will you send it on WhatsApp once?", "yes, send", and nothing went. Which sentences ask for items on WhatsApp and which do not, for several kinds of business, in four languages.
Each sentence stands with the kind of business and, where it needs one, our line before it. Telugu, Hindi and Kannada sentences are drafts."""

# ruff: noqa: E501
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.send_on_request import matcher
from app.telephony import call_samples as cs
from app.telephony.whatsapp_word import something_else


def _shop(*names: str) -> cs._Shop:
    return cs._Shop([{"item_id": n, "photo_id": n, "name": n, "fabric": "other", "colours": []} for n in names])


SHOPS = {
    "saree": _shop("Maroon saree with extra wide gold border", "Green peacock design saree with red border", "Purple checks saree with elephant border"),
    "flat": _shop("2 BHK flat Hebbal", "3 BHK flat Yelahanka", "Villa Sarjapur", "Corner plot Kadapa"),
    "food": _shop("Chicken biryani", "Paneer tikka", "Royyala pulusu", "Birthday cake chocolate"),
    "furniture": _shop("L shape sofa grey", "Teak dining table", "Queen size bed", "White wardrobe"),
    "jewel": _shop("Gold kada", "Silver anklet", "Ruby necklace", "Temple jhumka"),
    "salon": _shop("Bridal makeup", "Layer haircut", "Mehndi design"),
}
# our line (or the caller's own) right before the sentence
MAROON = "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి."
SOFA = "Yes, we have the L shape sofa in grey."
FLAT = "जी, 3 BHK flat Yelahanka में है।"
CAKE = "ಹೌದು, ಚಾಕಲೇಟ್ cake ಇದೆ."
PLACE_TE, PLACE_EN, PLACE_HI, PLACE_KN = "మా అడ్రస్ మెయిన్ రోడ్ అండీ.", "Our address is Main Road, near the temple.", "हमारा एड्रेस मेन रोड है।", "ನಮ್ಮ ಅಡ್ರೆಸ್ ಮೈನ್ ರೋಡ್."

SEND: list[tuple[str, str, str]] = [   # (kind of business, the line before, the sentence)
    # Telugu
    ("saree", MAROON, "ఆ ఏదున్నా ఒకసారి వాట్సాప్ లో పంపుతారా?"), ("saree", "", "ఏదైనా మెరూన్ సారీస్ వాట్సాప్ కి పంపించండి"), ("saree", "", "మెరూన్ సారీస్ వాట్సాప్ లో పంపగలరా"), ("saree", "", "ఫొటోస్ వాట్సాప్ చేయండి"),
    ("saree", "", "ఏవైనా మెరూన్ కలర్ సారీస్ ఫోటోలు ఉంటే వాట్సాప్ చేయండి"), ("saree", MAROON, "వాట్సాప్ లో పెట్టండి"), ("saree", MAROON, "అవి వాట్స్ యాప్ లో పంపిస్తారా అండి"), ("saree", "", "మెరూన్ సారీస్ ఉంటే, నా వాట్సాప్ నంబర్ కి పంపండి"), ("saree", "", "మీ దగ్గర గ్రీన్ సారీస్ ఉన్నాయా? ఉంటే వాట్సాప్ చేయండి"), ("saree", "", "పోటోస్ వాట్సాప్ లో పెట్టేయండి"),
    ("flat", "", "3 బిహెచ్కే ఫ్లాట్ వాట్సాప్ లో చూపించండి"), ("flat", "", "విల్లా వాట్సాప్ చేయగలరా అండి"), ("food", "", "చికెన్ బిర్యానీ వాట్సాప్ లో పెట్టండి"), ("food", "", "మెనూ వాట్సాప్ చేయండి"), ("furniture", "", "సోఫా మోడల్స్ వాట్సప్ కి పంపించగలరా"),
    ("furniture", "", "sofa models WhatsApp cheyandi"), ("jewel", "", "silver anklet whatsapp lo pampistara"), ("salon", "", "బ్రైడల్ మేకప్ డిజైన్స్ వాట్సాప్ లో పంపండి"), ("saree", MAROON, "సరే వాట్సాప్ చేయండి"),
    # Hindi
    ("saree", "", "कोई मरून साड़ी WhatsApp पर भेज दीजिए"), ("saree", "", "मरून साड़ियाँ व्हाट्सएप कर दो"), ("saree", "", "फोटोज व्हाट्सएप कीजिए"), ("saree", "जी, मरून साड़ी है।", "जो भी है एक बार व्हाट्सएप पर भेज दीजिए"), ("saree", "जी, मरून साड़ी है।", "व्हाट्सएप पर भेज सकते हैं क्या?"),
    ("saree", "", "मरून साड़ी है क्या? है तो व्हाट्सएप कर दीजिए"), ("flat", FLAT, "वही वॉट्सऐप पर डाल दीजिए"), ("flat", "", "3 BHK फ्लैट व्हाट्सएप पर दिखाइए"), ("flat", "", "विला मेरे व्हाट्सएप नंबर पर भेज दो"),
    ("food", "", "मेन्यू व्हाट्सएप कर दीजिए"), ("food", "", "chocolate cake WhatsApp par bhej do"), ("furniture", "", "सोफा के डिजाइन व्हाट्सएप पर भेजिए"), ("furniture", "", "डाइनिंग टेबल व्हाट्सएप पर भिजवा दीजिए"), ("jewel", "", "gold kada whatsapp kar dijiye"), ("salon", "", "ब्राइडल मेकअप की फोटो व्हाट्सएप करो"),
    # Kannada
    ("saree", "", "ಮರೂನ್ ಸೀರೆ ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸಿ"), ("saree", "", "ಯಾವುದಾದರೂ ಮರೂನ್ ಸೀರೆ ಇದ್ರೆ ವಾಟ್ಸಾಪ್ ಮಾಡಿ"), ("saree", "", "ಫೋಟೋಸ್ ವಾಟ್ಸಾಪ್ ಮಾಡ್ತೀರಾ"), ("saree", "ಹೌದು, ಮರೂನ್ ಸೀರೆ ಇದೆ.", "ಅದನ್ನ ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಕಳ್ಸಿ"), ("saree", "ಹೌದು, ಮರೂನ್ ಸೀರೆ ಇದೆ.", "ಒಂದ್ಸಲ ವಾಟ್ಸಾಪ್ ಮಾಡಿ"),
    ("saree", "", "maroon saree whatsapp ge kalisi"), ("saree", "", "ಹೊಸ ಡಿಸೈನ್ ವಾಟ್ಸಾಪ್ ಗೆ ಹಾಕಿ"), ("flat", "", "3 ಬಿಎಚ್ಕೆ ಫ್ಲಾಟ್ ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ತೋರಿಸಿ"), ("flat", "", "ವಿಲ್ಲಾ ನನ್ನ ವಾಟ್ಸಾಪ್ ನಂಬರ್ ಗೆ ಕಳುಹಿಸಿ"),
    ("food", "", "ಮೆನು ವಾಟ್ಸಾಪ್ ಮಾಡಿ"), ("food", CAKE, "ಅದು ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸಬಹುದಾ"), ("food", "", "ಚಿಕನ್ ಬಿರಿಯಾನಿ ವಾಟ್ಸಪ್ ಗೆ ಕಳಿಸಿ"), ("furniture", "", "ಸೋಫಾ ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಕಳಿಸ್ತೀರಾ"), ("furniture", "", "ಡೈನಿಂಗ್ ಟೇಬಲ್ ವಾಟ್ಸ್ ಆಪ್ ಗೆ ಕಳಿಸಿಕೊಡಿ"), ("furniture", "", "sofa designs whatsapp maadi"),
    ("jewel", "", "ಸಿಲ್ವರ್ ಆಂಕ್ಲೆಟ್ ವಾಟ್ಸಾಪ್ ಮಾಡಬಹುದಾ"), ("salon", "", "ಬ್ರೈಡಲ್ ಮೇಕಪ್ ಫೋಟೋ ವಾಟ್ಸಾಪ್ ಮಾಡಿ"),
    # English
    ("saree", "", "Send any maroon sarees to my WhatsApp"), ("saree", "", "Can you WhatsApp me the maroon ones?"), ("saree", "", "Could you share a few green sarees on WhatsApp please"), ("saree", "We have maroon sarees.", "Please send it on WhatsApp"),
    ("saree", "We have maroon sarees.", "ok whatsapp them"), ("saree", "", "Do you have green sarees? If so, WhatsApp me"), ("flat", "", "Please WhatsApp the 3 BHK flat to this number"), ("flat", "", "Can you put the villa on WhatsApp?"), ("flat", "", "send the corner plot on whats app"),
    ("food", "", "whatsapp me the menu"), ("food", "", "send the chocolate cake on WhatsApp"), ("furniture", SOFA, "Can you send that on WhatsApp?"), ("furniture", "", "WhatsApp me the dining table"), ("furniture", "", "Forward your sofa models to my WhatsApp"),
    ("jewel", "", "Send the ruby necklace to my WhatsApp number"), ("jewel", "", "please share temple jhumka on whatsapp"), ("salon", "", "Send mehndi designs on WhatsApp"), ("salon", "", "Could you whatsapp me the bridal makeup"),
    # a second round, written after the rules
    ("saree", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి.", "అవన్నీ వాట్సాప్ చేసేయండి"), ("saree", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి.", "ఆ ఉన్నవి వాట్సాప్ లో పెట్టేయండి"), ("saree", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి.", "ఒకసారి నాకు వాట్సాప్ లో పంపగలుగుతారా"), ("flat", "", "వాట్సాప్ లో ఫ్లాట్స్ పంపండి"), ("furniture", "Yes, we have the L shape sofa.", "can u whatsapp it to me"), ("furniture", "Yes, we have the L shape sofa.", "could you please send those over WhatsApp"), ("furniture", "Yes, we have the L shape sofa.", "yes please send on whatsapp"),
    ("saree", "जी, मरून साड़ी है।", "हाँ व्हाट्सएप कर दीजिए ना"), ("saree", "ಹೌದು, ಮರೂನ್ ಸೀರೆ ಇದೆ.", "ಅದು ವಾಟ್ಸಾಪ್ ಮಾಡ್ತೀರಾ ಸ್ವಲ್ಪ"), ("saree", "", "mee daggara unna maroon sarees whatsapp cheyandi"),
    # a third and a fourth round
    ("saree", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి.", "ఆ మెరూన్ వి వాట్సాప్ లో పెడతారా"), ("saree", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి.", "వాటిని వాట్సాప్ కి పంపగలరా అండి"), ("jewel", "", "టెంపుల్ ఝుంకా మోడల్స్ ఏమైనా ఉంటే వాట్సాప్ చేయండి"), ("furniture", "", "వైట్ వార్డ్రోబ్ వాట్సాప్ లో పంపిస్తారా"),
    ("food", "", "కేక్ డిజైన్స్ కొన్ని వాట్సాప్ లో పెట్టండి"), ("furniture", "जी, L shape sofa grey है।", "ये वाला व्हाट्सएप पर भेज दीजिए"), ("furniture", "जी, L shape sofa grey है।", "ठीक है व्हाट्सएप कर दो भैया"), ("furniture", "", "कुछ सोफे व्हाट्सएप पर दिखा दीजिए"),
    ("flat", "ಹೌದು, 2 BHK flat Hebbal ನಲ್ಲಿ ಇದೆ.", "ಅದನ್ನು ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸ್ತೀರಾ"), ("flat", "", "ವಿಲ್ಲಾ ಇದ್ದರೆ ವಾಟ್ಸಾಪ್ ಮಾಡಿ ಪ್ಲೀಸ್"), ("furniture", "", "ಸೋಫಾ ಮಾಡೆಲ್ಸ್ ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಹಾಕಿ"),
    ("salon", "Yes, we do bridal makeup and layer haircut.", "could you send me that on my whatsapp"), ("salon", "", "any bridal makeup looks you have, just whatsapp me"), ("jewel", "", "please forward the silver anklets on whatsapp"), ("saree", "అవునండీ, గ్రీన్ peacock saree ఉంది.", "అది ఒక్కసారి వాట్సాప్ లో చూపిస్తారా"), ("saree", "అవునండీ, గ్రీన్ peacock saree ఉంది.", "సరే అండి వాట్సాప్ కి పంపేయండి"), ("food", "जी, chicken biryani और paneer tikka है।", "दोनों व्हाट्सएप पर भेज दीजिए"), ("food", "जी, chicken biryani और paneer tikka है।", "एक बार व्हाट्सएप पर दिखाइए ना"), ("jewel", "ಹೌದು, Gold kada ಮತ್ತು silver anklet ಇದೆ.", "ಎರಡೂ ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸಿ"), ("flat", "Yes, the villa in Sarjapur is available.", "please share it over whatsapp"), ("flat", "", "Kindly share the 2 BHK on WhatsApp"),
]
NOT_SEND: list[tuple[str, str, str]] = [
    # Telugu
    ("saree", "", "మీ అడ్రస్ వాట్సాప్ లో పంపండి"), ("saree", MAROON, "లొకేషన్ వాట్సాప్ చేయండి"), ("saree", "", "మెరూన్ సారీ ధర వాట్సాప్ లో పంపండి"), ("saree", MAROON, "బిల్లు వాట్సాప్ లో పెట్టండి"), ("saree", MAROON, "వాట్సాప్ లో మెసేజ్ పెట్టండి"), ("saree", MAROON, "నేను మీకు వాట్సాప్ లో పంపించాను"),
    ("saree", MAROON, "వాట్సాప్ లో పంపకండి"), ("saree", MAROON, "మెరూన్ సారీస్ వాట్సాప్ లో వద్దు"), ("saree", "", "మీ వాట్సాప్ నంబర్ చెప్పండి"), ("saree", MAROON, "మీ వాట్సాప్ నంబర్ పంపండి"), ("saree", PLACE_TE, "వాట్సాప్ లో పంపండి"), ("saree", "", "వాట్సాప్ లో పంపండి"),
    ("saree", MAROON, "ఒరేయ్ నువ్వు వాట్సాప్ లో పంపు"), ("saree", MAROON, "మా అక్కకి వాట్సాప్ లో పంపండి"), ("saree", "", "సారీ, వాట్సాప్ లో పంపండి"), ("saree", "మీ పేరు చెప్తారా?", "పంపించండి"), ("saree", "", "మెరూన్ సారీ ఇంటికి పంపించండి"), ("saree", MAROON, "నేను మీ వాట్సాప్ కి పంపిస్తాను"),
    ("flat", "", "ఫ్లాట్ డాక్యుమెంట్స్ వాట్సాప్ లో పంపండి"), ("flat", "", "ఫ్లాట్ లొకేషన్ మ్యాప్ వాట్సాప్ చేయండి"), ("food", "", "చికెన్ బిర్యానీ ఆర్డర్ వాట్సాప్ లో పెట్టొచ్చా"), ("furniture", "", "సోఫా కొటేషన్ వాట్సాప్ కి పంపండి"), ("jewel", "", "gold rate whatsapp cheyandi"), ("salon", "", "అపాయింట్మెంట్ కన్ఫర్మేషన్ వాట్సాప్ లో పంపండి"),
    # Hindi
    ("saree", "", "अपना एड्रेस व्हाट्सएप पर भेज दीजिए"), ("saree", "", "लोकेशन व्हाट्सएप कर दो"), ("saree", "", "मरून साड़ी का दाम व्हाट्सएप पर भेजिए"), ("saree", "", "मैंने आपको व्हाट्सएप पर भेज दिया"), ("saree", "जी, मरून साड़ी है।", "व्हाट्सएप पर मत भेजिए"), ("saree", "जी, मरून साड़ी है।", "व्हाट्सएप पर नहीं भेजना"),
    ("saree", "", "आपका व्हाट्सएप नंबर क्या है"), ("saree", "जी, मरून साड़ी है।", "आपका व्हाट्सएप नंबर भेज दीजिए"), ("saree", PLACE_HI, "व्हाट्सएप पर भेज दीजिए"), ("saree", "", "व्हाट्सएप पर भेज दीजिए"), ("saree", "जी, मरून साड़ी है।", "मेरे पति को व्हाट्सएप पर भेज दीजिए"), ("saree", "जी, मरून साड़ी है।", "बेटा तू व्हाट्सएप कर दे"),
    ("flat", "", "फ्लैट का नाप व्हाट्सएप पर भेजो"), ("flat", FLAT, "बिल व्हाट्सएप पर भेजिए"), ("food", "", "मेरा ऑर्डर व्हाट्सएप पर भेज दूँगा"), ("food", "", "बिरयानी घर पर भेज दीजिए"), ("furniture", "", "सोफा का कोटेशन व्हाट्सएप पर भेजिए"), ("jewel", "", "gold ka rate whatsapp par bhejo"), ("salon", "", "अपॉइंटमेंट का मैसेज व्हाट्सएप पर भेज दीजिए"),
    ("saree", "आपका नाम क्या है?", "भेज दीजिए"),
    # Kannada
    ("saree", "", "ನಿಮ್ಮ ಅಡ್ರೆಸ್ ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸಿ"), ("saree", "", "ಲೊಕೇಶನ್ ವಾಟ್ಸಾಪ್ ಮಾಡಿ"), ("saree", "", "ಮರೂನ್ ಸೀರೆ ಬೆಲೆ ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸಿ"), ("saree", "ಹೌದು, ಮರೂನ್ ಸೀರೆ ಇದೆ.", "ನಾನು ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸ್ತೀನಿ"), ("saree", "ಹೌದು, ಮರೂನ್ ಸೀರೆ ಇದೆ.", "ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸಬೇಡಿ"), ("saree", "ಹೌದು, ಮರೂನ್ ಸೀರೆ ಇದೆ.", "ವಾಟ್ಸಾಪ್ ಬೇಡ"),
    ("saree", "", "ನಿಮ್ಮ ವಾಟ್ಸಾಪ್ ನಂಬರ್ ಏನು"), ("saree", "ಹೌದು, ಮರೂನ್ ಸೀರೆ ಇದೆ.", "ನಿಮ್ಮ ವಾಟ್ಸಾಪ್ ನಂಬರ್ ಕಳಿಸಿ"), ("saree", PLACE_KN, "ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸಿ"), ("saree", "", "ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸಿ"), ("saree", "ಹೌದು, ಮರೂನ್ ಸೀರೆ ಇದೆ.", "ನಮ್ಮ ಅಕ್ಕನಿಗೆ ವಾಟ್ಸಾಪ್ ಮಾಡಿ"), ("saree", "ಹೌದು, ಮರೂನ್ ಸೀರೆ ಇದೆ.", "ಲೋ ನೀನು ವಾಟ್ಸಾಪ್ ಮಾಡು"),
    ("flat", "", "ಫ್ಲಾಟ್ ವಿವರ ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸಿ"), ("flat", "", "ಫ್ಲಾಟ್ ಮ್ಯಾಪ್ ವಾಟ್ಸಾಪ್ ಮಾಡಿ"), ("food", "", "ಬಿರಿಯಾನಿ ಮನೆಗೆ ಕಳಿಸಿ"), ("food", CAKE, "ಬಿಲ್ ವಾಟ್ಸಾಪ್ ಮಾಡಿ"), ("furniture", "", "ಸೋಫಾ ಕೊಟೇಶನ್ ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸಿ"), ("jewel", "", "ಗೋಲ್ಡ್ ರೇಟ್ ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸಿ"), ("salon", "", "ಅಪಾಯಿಂಟ್ಮೆಂಟ್ ಮೆಸೇಜ್ ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸಿ"),
    ("saree", "ನಿಮ್ಮ ಹೆಸರು ಏನು?", "ಕಳಿಸಿ"),
    # English
    ("saree", "", "Send your address on WhatsApp"), ("saree", "We have maroon sarees.", "WhatsApp me the location"), ("saree", "", "Send me the price of the maroon saree on WhatsApp"), ("saree", "We have maroon sarees.", "I sent you a WhatsApp"), ("saree", "We have maroon sarees.", "I will WhatsApp you"), ("saree", "We have maroon sarees.", "Don't send it on WhatsApp"),
    ("saree", "", "What is your WhatsApp number?"), ("saree", "We have maroon sarees.", "Send me your WhatsApp number"), ("saree", PLACE_EN, "Send it on WhatsApp"), ("saree", "", "Send it on WhatsApp"), ("saree", "We have maroon sarees.", "My husband will send you a WhatsApp"), ("saree", "We have maroon sarees.", "Did you send me a WhatsApp?"),
    ("flat", "", "WhatsApp me the documents of the flat"), ("flat", "", "Send the flat registration link and price list on WhatsApp"), ("food", "", "Can I order biryani on WhatsApp?"), ("food", "", "Send two chicken biryani to my home"), ("furniture", SOFA, "WhatsApp me the bill"), ("furniture", "", "Please WhatsApp the sofa quotation"),
    ("jewel", "", "Send today's gold rate on WhatsApp"), ("salon", "", "Send the appointment message on WhatsApp"), ("saree", "What is your name?", "Send it please"), ("saree", "", "I saw the maroon saree on your WhatsApp status"),
    # a second round, written after the rules: seven of these were wrong at first (the caller's own things, their repair and delivery)
    ("saree", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి.", "వాట్సాప్ ఉందా మీకు"), ("saree", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి.", "వాట్సాప్ లో చూసి చెప్తాను"), ("saree", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి.", "వాట్సాప్ లో పంపారు కదా"), ("saree", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి.", "నాకు వాట్సాప్ లేదు"),
    ("saree", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి.", "వాట్సాప్ చేస్తాను"), ("saree", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి.", "వాట్సాప్ లో పంపిస్తాను నా బ్లౌజ్ ఫోటో"), ("saree", "", "I bought a maroon saree from you, send my refund on WhatsApp"), ("saree", "", "The maroon saree you sent on WhatsApp is not good"),
    ("saree", "", "Can I send you a saree on WhatsApp?"), ("saree", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి.", "సోమవారం వస్తాను, వాట్సాప్ లో రిమైండర్ పెట్టండి"), ("salon", "", "Send me a reminder on WhatsApp for my haircut"), ("food", "", "I want to order biryani, my WhatsApp number is this one"),
    ("furniture", "Yes, we have the L shape sofa.", "I need a sofa delivered, WhatsApp me when it is ready"), ("furniture", "Your sofa is ready for delivery.", "ok send it"), ("furniture", "Your sofa is ready.", "send it home"), ("saree", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి.", "మా వాళ్ళు వాట్సాప్ లో పంపుతారు"),
    ("saree", "", "मेरी साड़ी का फॉल लगा दिया क्या, व्हाट्सएप कर देना"), ("saree", "जी, मरून साड़ी है।", "मैं व्हाट्सएप पर भेज दूँ?"), ("saree", "जी, मरून साड़ी है।", "हम आपको व्हाट्सएप पर भेजेंगे"), ("jewel", "", "Send my necklace repair status on WhatsApp"),
    ("saree", "", "మెరూన్ సారీ డ్యామేజ్ అయింది వాట్సాప్ లో ఎవరికి పంపాలి"), ("saree", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి.", "Please hold, beta send the WhatsApp to papa"), ("flat", "", "నా ఆధార్ కార్డు వాట్సాప్ లో పంపమంటారా"), ("saree", "", "WhatsApp పేమెంట్ చేయండి"),
    ("flat", "Yes, we have the L shape sofa.", "నా ఫ్లాట్ అమ్మాలి వాట్సాప్ లో పంపితే చూస్తారా"),
    # a third and a fourth round
    ("saree", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి.", "వాట్సాప్ లో కాల్ చేయండి"), ("saree", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి.", "మీ వాట్సాప్ లో చూశాను ఆ సారీ"), ("saree", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి.", "వాట్సాప్ గ్రూప్ లో యాడ్ చేయండి"), ("flat", "", "ఫ్లాట్ చూడటానికి వస్తాను వాట్సాప్ లో టైం పంపండి"),
    ("food", "", "బిర్యానీ రెండు ప్లేట్లు పంపించండి"), ("furniture", "जी, L shape sofa grey है।", "व्हाट्सएप पर बात करेंगे"), ("furniture", "जी, L shape sofa grey है।", "सोफा भेज दीजिए घर"), ("furniture", "जी, L shape sofa grey है।", "व्हाट्सएप पर मेरा नाम लिख दीजिए"),
    ("jewel", "", "नेकलेस का वजन व्हाट्सएप कर दीजिए"), ("flat", "ಹೌದು, 2 BHK flat Hebbal ನಲ್ಲಿ ಇದೆ.", "ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಮಾತಾಡೋಣ"), ("flat", "ಹೌದು, 2 BHK flat Hebbal ನಲ್ಲಿ ಇದೆ.", "ನಾನು ವಾಟ್ಸಾಪ್ ಮಾಡ್ತೀನಿ"), ("flat", "", "ಫ್ಲಾಟ್ ಸೈಟ್ ಪ್ಲಾನ್ ಪೇಪರ್ಸ್ ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸಿ"),
    ("salon", "Yes, we do bridal makeup and layer haircut.", "I will confirm on WhatsApp"), ("salon", "Yes, we do bridal makeup and layer haircut.", "Is this number on WhatsApp?"), ("salon", "", "Put my haircut on your WhatsApp calendar"), ("jewel", "", "How much is the gold kada, WhatsApp me"),
    ("food", "", "WhatsApp me when the cake is done"), ("flat", "", "Send your agent to show me the flat"), ("furniture", "", "Send someone to measure for the wardrobe and WhatsApp me"), ("saree", "అవునండీ, గ్రీన్ peacock saree ఉంది.", "వాట్సాప్ లో మాట్లాడదాం"),
    ("saree", "అవునండీ, గ్రీన్ peacock saree ఉంది.", "వాట్సాప్ లో పంపాల్సిన అవసరం లేదు"), ("saree", "అవునండీ, గ్రీన్ peacock saree ఉంది.", "అయితే నేనే వాట్సాప్ లో అడుగుతాను"), ("furniture", "", "సోఫా కవర్ కొలతలు వాట్సాప్ లో పంపిస్తాను"), ("food", "जी, chicken biryani और paneer tikka है।", "व्हाट्सएप पर ऑर्डर कर दूँ क्या"),
    ("food", "जी, chicken biryani और paneer tikka है।", "दो बिरयानी पैक कर दीजिए"), ("food", "", "कल का बिल और मेन्यू का रेट व्हाट्सएप करो"), ("jewel", "ಹೌದು, Gold kada ಮತ್ತು silver anklet ಇದೆ.", "ವಾಟ್ಸಾಪ್ ಅಲ್ಲಿ ಆಮೇಲೆ ಹೇಳ್ತೀನಿ"), ("jewel", "ಹೌದು, Gold kada ಮತ್ತು silver anklet ಇದೆ.", "ನಮ್ಮ ಅಮ್ಮನಿಗೆ ತೋರಿಸ್ತೀನಿ ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ"),
    ("flat", "Yes, the villa in Sarjapur is available.", "Is the owner on WhatsApp?"), ("flat", "Yes, the villa in Sarjapur is available.", "I'd rather not use WhatsApp"), ("flat", "", "WhatsApp me the registration charges for the villa"), ("flat", "Yes, the villa in Sarjapur is available.", "My son handles WhatsApp, I will ask him"),
    ("salon", "", "Send the bridal makeup package charges on WhatsApp"), ("saree", "అవునండీ, గ్రీన్ peacock saree ఉంది.", "వాట్సాప్ లో కాదు ఫోన్ లో చెప్పండి"),
]


def heard(kind: str, before: str, text: str) -> str | None:
    return cs.wish(text, SHOPS[kind].names_item, [before] if before else [])


@pytest.mark.parametrize("kind,before,text", SEND)
def test_items_on_whatsapp_are_a_wish_for_their_photos(kind: str, before: str, text: str) -> None:
    assert heard(kind, before, text) == "send"


@pytest.mark.parametrize("kind,before,text", NOT_SEND)
def test_another_thing_another_person_or_a_no_is_not(kind: str, before: str, text: str) -> None:
    assert heard(kind, before, text) != "send"


IN_DOUBT: list[tuple[str, str, str]] = [   # they probably mean photos, but a word in them is not known to the rules, or "send" alone may be an order: the model answers, as on the version before
    ("saree", MAROON, "పంపించండి"), ("saree", "", "గ్రీన్ వద్దు మెరూన్ సారీస్ వాట్సాప్ లో పంపండి"), ("saree", "", "కొత్త కలెక్షన్ వాట్సాప్ లో పెట్టగలరా"),
    ("jewel", "", "గోల్డ్ కడా వాట్సాప్‌కి పంపండి"), ("saree", "", "हरी नहीं मरून साड़ी व्हाट्सअप पर भेजो"), ("food", "", "पनीर टिक्का वाट्सएप पर भेजिए"),
    ("jewel", "", "सिल्वर पायल और नेकलेस व्हाट्सएप पर भेजो"), ("jewel", "", "मुझे झुमका व्हाट्सएप पर चाहिए"), ("salon", "", "मेहंदी डिजाइन व्हाट्सएप पर भेज दीजिए"),
    ("flat", FLAT, "भेज दीजिए"), ("saree", "", "ಹಸಿರು ಬೇಡ ಮರೂನ್ ಸೀರೆ ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಕಳಿಸಿ"), ("jewel", "", "ಗೋಲ್ಡ್ ಕಡಾ ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸಿ"),
    ("salon", "", "ಮೆಹಂದಿ ಡಿಸೈನ್ ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸಿ"), ("food", CAKE, "ಕಳಿಸಿ"), ("saree", "", "I want to see maroon sarees on WhatsApp"),
    ("furniture", SOFA, "Send it please"), ("saree", "", "What sarees do you have, send them on WhatsApp"), ("saree", "", "బోర్డర్ ఉన్న సారీస్ వాట్సాప్ లో పెట్టండి"),
    ("food", "", "నాకు బిర్యానీ ఎలా ఉంటుందో వాట్సాప్ లో చూపించండి"), ("saree", "", "I'm looking for a maroon saree, please WhatsApp me"), ("saree", "", "మా అమ్మాయికి మెరూన్ సారీస్ కావాలి, వాట్సాప్ లో పంపండి"),
    ("jewel", "", "नेकलेस के कुछ मॉडल व्हाट्सएप पर डालिए"), ("flat", "", "I would like to see the villa on WhatsApp"), ("furniture", "", "డైనింగ్ టేబుల్స్ వాట్సాప్ లో పెడతారా అండి"),
    ("salon", "", "మెహందీ డిజైన్లు వాట్సాప్ పంపండి"), ("jewel", "ಹೌದು, Gold kada ಮತ್ತು silver anklet ಇದೆ.", "ವಾಟ್ಸಾಪ್ ಮಾಡಿ ನೋಡ್ತೀನಿ"), ("flat", "Yes, the villa in Sarjapur is available.", "Could you WhatsApp it across to me?"),
]


@pytest.mark.parametrize("kind,before,text", IN_DOUBT)
def test_in_doubt_the_model_answers(kind: str, before: str, text: str) -> None:
    assert heard(kind, before, text) is None


REVIEW: dict[str, Any] = json.loads((Path(__file__).parent / "photo_review_cases.json").read_text(encoding="utf-8"))
REVIEW_SHOPS = {kind: cs._Shop(rows) for kind, rows in REVIEW["shops"].items()}


@pytest.mark.parametrize("send,language,kind,ours,text", REVIEW["cases"])
def test_the_sentences_of_the_review(send: bool, language: str, kind: str, ours: str, text: str) -> None:
    names = REVIEW_SHOPS[kind].names_item
    before = [ours, "where is your shop?" if "Main Road" in ours or "మెయిన్" in ours or "मेन रोड" in ours or "ಮೈನ್" in ours else "maroon sarees?"]
    assert (cs.accepts(text, ours, names) or cs.wish(text, names, before) == "send") is send


def test_there_are_enough_of_both() -> None:
    assert len(SEND) + len(NOT_SEND) >= 150 and min(len(SEND), len(NOT_SEND)) >= 75


@pytest.mark.parametrize("text", ["ఏదైనా మెరూన్ సారీస్ వాట్సాప్ కి పంపించండి", "koi maroon saree whatsapp kar do", "Send any maroon sarees to my WhatsApp", "ಮರೂನ್ ಸೀರೆ ವಾಟ್ಸಾಪ್ ಗೆ ಕಳಿಸಿ"])
def test_the_words_around_the_wish_are_no_question_for_the_model(text: str) -> None:
    assert cs.rest_of(text, SHOPS["saree"].names_item) is None


@pytest.mark.parametrize("text,rest", [("మెరూన్ సారీస్ వాట్సాప్ లో పంపండి, ధర ఎంత?", "ధర ఎంత"), ("Send maroon sarees on WhatsApp. What time do you open?", "what time do you open")])
def test_what_else_was_asked_is_still_answered(text: str, rest: str) -> None:
    assert rest in (cs.rest_of(text, SHOPS["saree"].names_item) or "").lower()


# ---- our own offer, wherever it stands in our turn ----------------------------------------------------------------------------------------------------------------
OFFERS: list[tuple[str, str, str]] = [   # (the offer with something behind it that asks nothing, a yes, another question behind it)
    ("అవునండీ, WhatsApp లో photos పంపమంటారా? ఈ నంబర్‌కే పంపుతాం.", "అవునండి పంపండి.", "Photos WhatsApp లో పంపమంటారా? మీ పేరు ఏమిటి?"), ("Shall I send photos on WhatsApp? They come to this number.", "Yes, send them.", "Shall I send photos on WhatsApp? What is your name?"),
    ("क्या photos WhatsApp पर भेज दूँ? इसी नंबर पर आएँगे।", "जी भेज दीजिए", "क्या photos WhatsApp पर भेज दूँ? आपका नाम क्या है?"), ("ಫೋಟೋಸ್ ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಕಳಿಸಲಾ? ಇದೇ ನಂಬರ್ ಗೆ ಬರುತ್ತೆ.", "ಹೌದು ಕಳಿಸಿ", "ಫೋಟೋಸ್ ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಕಳಿಸಲಾ? ನಿಮ್ಮ ಹೆಸರು ಏನು?"),
]


@pytest.mark.parametrize("offer,yes,then_asks", OFFERS)
def test_a_yes_counts_wherever_the_offer_stands(offer: str, yes: str, then_asks: str) -> None:
    for plain_yes in (yes, "yes", "అవును", "हाँ", "ಹೌದು"):
        assert cs.accepts(plain_yes, offer)
    assert cs.accepts(yes, then_asks), "it says send"
    assert not any(cs.accepts(t, then_asks) for t in ("yes", "అవును", "हाँ", "ಹೌದು")), "the yes may be for the other question"
    assert not any(cs.accepts(t, o) for t in ("no", "వద్దు", "नहीं", "ಬೇಡ", "yes, but don't send") for o in (offer, then_asks))


# written after the rules; the version before took 34 of the 45 first ones for a yes
NOT_CLEAN = {"te": ["హా సరే అండి ఉంటాను", "అవును కానీ రేపు వస్తా", "సరే మా ఆయనని అడుగుతాను", "పంపండి కొరియర్ లో", "సరే చీర ఇంటికి పంపండి", "ఓకే ఫోన్ చేస్తాను", "హా వినిపిస్తుందా", "సరే డెలివరీ ఉందా", "ఓకే అండి థాంక్యూ", "హా ఒక్క నిమిషం", "సరే ఆర్డర్ పెట్టండి", "హా నేను పంపిస్తాను"],
             "en": ["ok then bye", "yes I am listening", "sure, where is your shop", "ok book a visit", "yes I have WhatsApp but no internet", "send the maroon saree home", "ok give me your number", "okay let me see at the shop", "yes order it", "send it by post", "ok I will send you a design", "yes speaking", "okay one minute", "send after lunch", "yes she is here", "fine, tomorrow then"],
             "hi": ["हाँ बोलिए", "ठीक है मैं सोचता हूँ", "हाँ मैं भेजता हूँ", "जी घर भेज दीजिए", "ठीक है कल आता हूँ", "हाँ रुकिए", "ओके धन्यवाद", "जी पार्सल कर दीजिए", "शाम को भेजना", "ठीक है ऑर्डर कर दो"],
             "kn": ["ಹೌದು ಹೇಳಿ", "ಸರಿ ನಾಳೆ ಬರ್ತೀನಿ", "ಮನೆಗೆ ಕಳಿಸಿ", "ಸರಿ ಥ್ಯಾಂಕ್ಸ್", "ನಾಳೆ ಕಳಿಸಿ", "ಸರಿ ಯೋಚನೆ ಮಾಡ್ತೀನಿ", "ಹೌದು ಒಂದು ನಿಮಿಷ"]}
CLEAN = {"te": ["అవునండి పంపించండి", "సరే పంపండి చూస్తాను", "హా వాట్సాప్ లో పెట్టండి", "అవును పంపండి ధర ఎంత", "ఓకే పంపండి అండి ప్లీజ్"],
         "en": ["yes please send them", "ok send the green one", "sure, send me", "yeah okay", "yes, on this number"],
         "hi": ["हाँ जी भेज दीजिए", "जी हाँ प्लीज", "ठीक है भेज दो देखता हूँ", "हाँ हरी वाली भेजिए"],
         "kn": ["ಹೌದು ಕಳಿಸಿ ನೋಡ್ತೀನಿ", "ಸರಿ ಕಳಿಸಿ ಪ್ಲೀಸ್", "ಹೂಂ"]}


@pytest.mark.parametrize("language", ["te", "en", "hi", "kn"])
def test_a_yes_must_be_clean(language: str) -> None:
    offer = cs.LINES[language]["ask"]
    names = SHOPS["saree"].names_item
    for ours in (offer, offer + " It is free."):
        assert [t for t in NOT_CLEAN[language] if cs.accepts(t, ours, names)] == [] and [t for t in CLEAN[language] if not cs.accepts(t, ours, names)] == []


def test_a_yes_to_the_visit_details_is_not_for_photos() -> None:
    assert not cs.accepts("అవును పంపండి", "Photos WhatsApp లో పంపమంటారా? మీ విజిట్ డీటెయిల్స్ WhatsApp లో పంపమంటారా?")
    assert not cs.accepts("yes, send", "Shall we send you the visit details on WhatsApp?")
    assert not cs.accepts("అవును", "మెరూన్ సారీస్ WhatsApp లో పంపమంటారా?", SHOPS["saree"].names_item), "our offer names photos"


def test_every_spelling_of_whatsapp_is_one_word() -> None:
    from app.telephony.whatsapp_word import one_way

    for word in "వాట్సాప్ వాట్సప్ వాట్స్అప్ వాట్సాఅప్ వాట్సాపు వాట్స్యాప్ व्हाट्सएप व्हाट्सऐप वॉट्सऐप वाट्सअप व्हाट्सप्प वाट्सैप ವಾಟ್ಸಾಪ್ ವಾಟ್ಸಪ್ ವಾಟ್ಸ್ಆಪ್ ವಾಟ್ಸ್ಯಾಪ್ whatsapp watsapp whatsap".split() + ["వాట్స్ యాప్", "व्हाट्स ऐप", "ವಾಟ್ಸ್ ಆಪ್", "whats app"]:
        assert one_way(word) == "whatsapp", word
    assert one_way("వాట్సాప్లో") == "whatsapp లో" and one_way("what app do you use") == "what app do you use"


def items(shop: cs._Shop) -> list[dict[str, Any]]:
    return [{"item_id": i.photo, "photo_id": i.photo, "name": i.photo, "fabric": "other", "colours": []} for i in shop.items]


def test_which_photos_go_is_as_before() -> None:
    assert cs.choose(["ఏదైనా మెరూన్ సారీస్ వాట్సాప్ కి పంపించండి"], [], items(SHOPS["saree"])).photo_ids == ("Maroon saree with extra wide gold border",)
    assert cs.choose(["లెహంగా వాట్సాప్ లో పంపండి"], [], items(SHOPS["saree"])).photo_ids == ()


# ---- the follow-up of 26 Dec 2026: figures in a name, "once", "tomorrow", "both" ----------------------------------------------------------------------------
PHONES = _shop("iPhone 15 black", "Redmi Note 13 blue", "Gold chain 22 carat", "Mysore pak 1 kg", "Box of 6 cupcakes", "Set of 3 steel bowls")
OFFER_EN, OFFER_TE, OFFER_HI, OFFER_KN = "Yes. Shall I send photos on WhatsApp?", "ఉన్నాయి అండీ. WhatsApp లో photos పంపమంటారా?", "जी। Photos WhatsApp पर भेज दूँ?", "ಇದೆ. ವಾಟ್ಸಾಪ್ ನಲ್ಲಿ ಫೋಟೋಸ್ ಕಳಿಸಲಾ?"


@pytest.mark.parametrize("said", ["yes send the iPhone 15", "yes the Redmi Note 13", "send the 22 carat gold chain", "yes the iPhone"])
def test_a_figure_of_a_name_is_no_quantity(said: str) -> None:
    assert cs.accepts(said, OFFER_EN, PHONES.names_item)


@pytest.mark.parametrize("said", ["send 15", "send 15 iPhone", "send 2 iPhone 15", "yes 13 gold chain", "send 1 kg mysore pak", "send 2 redmi", "send the iPhone 16", "send 15 black", "send 6 cupcakes", "send 3 steel bowls"])
def test_every_other_figure_still_is_one(said: str) -> None:
    assert not cs.accepts(said, OFFER_EN, PHONES.names_item)


@pytest.mark.parametrize(("ours", "said"), [(OFFER_TE, "ఒక సారి పంపండి"), (OFFER_TE, "హా ఒక సారి పెట్టండి"), (OFFER_KN, "ಒಂದು ಸಾರಿ ಕಳಿಸಿ"), (OFFER_KN, "ಒಂದು ಸಲ ಕಳಿಸಿ")])
def test_once_is_no_number_of_sarees(ours: str, said: str) -> None:
    assert cs.accepts(said, ours, SHOPS["saree"].names_item)


@pytest.mark.parametrize(("ours", "said"), [(OFFER_TE, "ఒక సారీ పంపండి"), (OFFER_TE, "ఒక చీర పంపండి"), (OFFER_KN, "ಒಂದು ಸೀರೆ ಕಳಿಸಿ")])
def test_one_saree_still_is_an_order(ours: str, said: str) -> None:
    assert not cs.accepts(said, ours, SHOPS["saree"].names_item)


LATER = """send the photos tomorrow|send photos of the maroon saree tomorrow|can you send me the photos later|please whatsapp the photos later|later send the photos|send photos after 6|send photos tomorrow morning|yes, send the photos tomorrow|yes send them later
ఫోటోలు తర్వాత పంపండి|ఫోటోలు రేపు పంపండి|రేపు మెరూన్ చీర ఫోటోలు పంపండి|సాయంత్రం ఫోటోలు వాట్సాప్ చేయండి|ఫోటోలు పంపండి తర్వాత|అవును తర్వాత పంపండి|photos repu pampandi|photos tarvata pampandi
फोटो बाद में भेजिए|फोटो कल भेज दीजिए|कल सुबह फोटो भेज देना|शाम को फोटो व्हाट्सएप कर दो|photo baad mein bhejo|हाँ, बाद में भेजो
ಫೋಟೋ ನಾಳೆ ಕಳಿಸಿ|ಫೋಟೋಸ್ ಆಮೇಲೆ ಕಳಿಸಿ|ಸಂಜೆ ಫೋಟೋ ವಾಟ್ಸಾಪ್ ಮಾಡಿ|ಹೌದು ಆಮೇಲೆ ಕಳಿಸಿ|photo naale kalisi""".replace("\n", "|").split("|")
NOW = """send photos now I will come tomorrow|tomorrow is the function please send photos|good morning send photos|good evening please send me the photos|send photos of the evening gown|the wedding is tomorrow send me maroon saree photos
రేపు ఫంక్షన్ ఉంది ఫోటోలు పంపండి|ఫోటోలు పంపండి రేపు వస్తాను|ముందు ఫోటోలు పంపండి తర్వాత వస్తాను|कल शादी है फोटो भेज दो|फोटो भेज दो मैं कल आऊंगा|ನಾಳೆ ಮದುವೆ ಇದೆ ಫೋಟೋ ಕಳಿಸಿ|ಫೋಟೋ ಕಳಿಸಿ ನಾಳೆ ಬರ್ತೀನಿ""".replace("\n", "|").split("|")


@pytest.mark.parametrize("said", LATER)
def test_photos_for_later_are_not_sent_at_once(said: str) -> None:
    names = SHOPS["saree"].names_item
    assert cs.wish(said, names) is None and not cs.accepts(said, OFFER_EN, names)


@pytest.mark.parametrize("said", NOW)
def test_another_thing_is_tomorrow_the_photos_go_now(said: str) -> None:
    assert cs.wish(said, SHOPS["saree"].names_item) == "send"


# ---- the second request of a turn is never lost: what is not part of the photo wish stays over for the model ----------------------------------------------------
SECOND = [
    ("ఫోటోలు పంపండి, లొకేషన్ పంపండి", "లొకేషన్ పంపండి"),
    ("ఫోటోలు పంపండి లొకేషన్ పంపండి", "లొకేషన్ పంపండి"),
    ("లొకేషన్ పంపండి ఫోటోలు పంపండి", "లొకేషన్"),
    ("లొకేషన్ మరియు ఫోటోలు పంపండి", "లొకేషన్"),
    ("ఫోటోలు మరియు లొకేషన్ పంపండి", "లొకేషన్ పంపండి"),
    ("ఫోటోలు పంపండి, అపాయింట్‌మెంట్ బుక్ చేయండి", "అపాయింట్‌మెంట్ బుక్ చేయండి"),
    ("ఫోటోలు పంపండి మరియు డిస్కౌంట్ ఉందా", "డిస్కౌంట్ ఉందా"),
    ("ఫోటోలు పంపండి, డిస్కౌంట్ ఉందా?", "డిస్కౌంట్ ఉందా?"),
    ("ఫోటోలు పంపండి, ఆర్డర్ చేయాలి", "ఆర్డర్ చేయాలి"),
    ("మెరూన్ చీర ఫోటోలు పంపండి, నాకు కాల్ చేయండి", "నాకు కాల్ చేయండి"),
    ("ఫోటోలు పంపండి, సోమవారం వస్తాను", "సోమవారం వస్తాను"),
    ("ఫోటోలు పంపండి, బ్లౌజ్ కుడతారా?", "బ్లౌజ్ కుడతారా?"),
    ("फोटो भेजो और लोकेशन भेजो", "लोकेशन भेजो"),
    ("फोटो भेज दीजिए, अपॉइंटमेंट बुक कर दीजिए", "अपॉइंटमेंट बुक कर दीजिए"),
    ("फोटो भेज दीजिए लोकेशन भी भेज दीजिए", "लोकेशन भी भेज दीजिए"),
    ("फोटो भेजो, डिस्काउंट है क्या?", "डिस्काउंट है क्या?"),
    ("फोटो भेजो और ऑर्डर करना है", "ऑर्डर करना है"),
    ("फोटो भेज दीजिए, सिलाई भी करते हैं क्या", "सिलाई भी करते हैं क्या"),
    ("ಫೋಟೋ ಕಳಿಸಿ, ಲೊಕೇಶನ್ ಕಳಿಸಿ", "ಲೊಕೇಶನ್ ಕಳಿಸಿ"),
    ("ಫೋಟೋ ಕಳಿಸಿ ಲೊಕೇಶನ್ ಕಳಿಸಿ", "ಲೊಕೇಶನ್ ಕಳಿಸಿ"),
    ("ಫೋಟೋ ಕಳಿಸಿ, ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬುಕ್ ಮಾಡಿ", "ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬುಕ್ ಮಾಡಿ"),
    ("ಫೋಟೋ ಕಳಿಸಿ ಮತ್ತು ಡಿಸ್ಕೌಂಟ್ ಇದೆಯಾ", "ಡಿಸ್ಕೌಂಟ್ ಇದೆಯಾ"),
    ("ಫೋಟೋ ಕಳಿಸಿ, ಆರ್ಡರ್ ಮಾಡಬೇಕು", "ಆರ್ಡರ್ ಮಾಡಬೇಕು"),
    ("send me the photos, send the location", "send the location"),
    ("send the photos and the location", "the location?"),
    ("send me the location and photos", "send me the location?"),
    ("send photos and book an appointment", "book an appointment"),
    ("send photos, any discount?", "any discount?"),
    ("send photos and I want to order one", "I want to order one"),
    ("send photos where is your shop", "where is your shop?"),
    ("send photos, my parcel did not come", "my parcel did not come"),
    ("send photos and call me back", "call me back"),
    ("photos pampandi, location pampandi", "location pampandi"),
    ("photos bhejo aur location bhejo", "location bhejo?"),
    ("photos kalisi, order madbeku", "order madbeku"),
]
ONLY_PHOTOS = """ఫోటోలు పంపండి, థాంక్యూ
సరే అండి, ఫోటోలు పంపండి, ప్లీజ్
మెరూన్ చీర, ఫోటోలు పంపండి
నాకు మెరూన్ చీర కావాలి, ఫోటోలు పంపండి
పెళ్లికి కావాలి, ఫోటోలు పంపండి
ఫోటోలు పంపండి, ఇదే నంబర్ కి
కంచి మరియు ధర్మవరం చీర ఫోటోలు పంపండి
ఫోటోలు పంపండి అండి ఒకసారి
हाँ जी, फोटो भेज दीजिए, धन्यवाद
शादी के लिए चाहिए, फोटो भेज दीजिए
फोटो भेजो, इसी नंबर पर
लाल और हरी साड़ी की फोटो भेजो
ಸರಿ, ಫೋಟೋ ಕಳಿಸಿ, ಥ್ಯಾಂಕ್ಸ್
ಫೋಟೋ ಕಳಿಸಿ ಪ್ಲೀಸ್
ಫೋಟೋ ಕಳಿಸಿ, ಮದುವೆಗೆ ಬೇಕು
ಫೋಟೋ ಕಳಿಸಿ ರೀ ಒಂದ್ಸಲ
hello, please send me the photos, thank you
okay sir, send photos please, thanks
send photos of maroon and green sarees
send photos of chairs and sofas
send photos and whatsapp them to this number
I want a saree for my daughter's wedding, send photos
if possible, send photos
send me photos on whatsapp, to this same number
photos pampandi andi, please
photos bhej dijiye ji, thank you""".split("\n")


@pytest.mark.parametrize(("said", "rest"), SECOND)
def test_the_second_request_stays_over(said: str, rest: str) -> None:
    names = SHOPS["saree"].names_item
    assert cs.wish(said, names) == "send" and cs.rest_of(said, names) == rest


@pytest.mark.parametrize("said", ONLY_PHOTOS)
def test_politeness_items_and_occasions_leave_nothing_over(said: str) -> None:
    names = SHOPS["saree"].names_item
    assert cs.wish(said, names) == "send" and cs.rest_of(said, names) is None


def test_a_yes_with_another_question_leaves_only_the_question() -> None:
    names = SHOPS["saree"].names_item
    assert cs.rest_of("okay send, what is the price", names) == "what is the price" and cs.rest_of("yes and how much is it", names) == "how much is it" and cs.rest_of("yes, send them to this number please", names) is None


def test_no_sentence_of_the_review_that_only_asks_for_photos_leaves_anything_over() -> None:
    over = []
    for send, _, kind, ours, text in REVIEW["cases"]:
        names = REVIEW_SHOPS[kind].names_item
        rest = cs.rest_of(text, names, [ours]) if send else None
        if rest is not None and not (cs._ASKS & set(matcher.tokens(rest)) or something_else(rest) or "?" in rest):
            over.append((text, rest))
    assert over == []
