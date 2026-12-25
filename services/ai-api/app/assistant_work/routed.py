"""A routed request -> the plan card (job assistant-does-the-work design 2). The step is the screen's own route with the person's token; the card's words are made here by code from the state before
(read through the same routes) and the change. Undo is the route's own (a settings snapshot, pause <-> resume, an import's undo); the routes keep their role and second-factor rules."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import base64
import csv
import io
import logging
import uuid
from datetime import timedelta
from typing import Any

from app.assistant.language import Language
from app.assistant_tools import executor
from app.assistant_work import card_words as cw
from app.assistant_work import setups
from app.assistant_work.router import Routed
from app.assistant_work.service import FileTurn, PlanRunner, Tools, cant_do, card_of_plan
from app.assistant_work.setup_words import localize_card
from app.assistant_work.store import WorkStore
from app.tasks import names as name_match

logger = logging.getLogger("app.assistant_work.routed")

_NS = uuid.UUID("2f1d6a8e-61b5-4c1e-9b8f-9d2c4e7a1b30")
SCREENS = {
    "billing": {"label": "Plans", "href": "/plans"},
    "delete_workspace": {"label": "Settings -> Data", "href": "/settings/data"},
    "real_data_gate": {"label": "Settings -> Data", "href": "/settings/data"},
    "erase_person": {"label": "Privacy", "href": "/privacy"},
}
SCREEN_WHAT = {
    "billing": {"en": "changing your plan or payments", "te": "మీ ప్లాన్ లేదా చెల్లింపులు మార్చడం", "hi": "आपका प्लान या भुगतान बदलना", "kn": "ನಿಮ್ಮ ಪ್ಲಾನ್ ಅಥವಾ ಪಾವತಿಗಳನ್ನು ಬದಲಿಸುವುದು"},
    "delete_workspace": {"en": "deleting the workspace", "te": "వర్క్‌స్పేస్‌ను తొలగించడం", "hi": "वर्कस्पेस मिटाना", "kn": "ವರ್ಕ್‌ಸ್ಪೇಸ್ ಅಳಿಸುವುದು"},
    "real_data_gate": {"en": "switching real customer data on", "te": "నిజమైన కస్టమర్ డేటాను ఆన్ చేయడం", "hi": "असली ग्राहक डेटा चालू करना", "kn": "ನಿಜವಾದ ಗ್ರಾಹಕ ಡೇಟಾವನ್ನು ಆನ್ ಮಾಡುವುದು"},
    "erase_person": {"en": "erasing a person's data", "te": "ఒక వ్యక్తి డేటాను పూర్తిగా తొలగించడం", "hi": "किसी व्यक्ति का डेटा मिटाना", "kn": "ಒಬ್ಬ ವ್ಯಕ್ತಿಯ ಡೇಟಾ ಅಳಿಸುವುದು"},
}
WORDS: dict[str, dict[str, str]] = {
    "offer": {
        "en": "Here is the change: {summary}. Shall I make it? Check it on the card.",
        "te": "మార్పు ఇది: {summary}. చేయమంటారా? కార్డులో ఒకసారి చూడండి.",
        "hi": "बदलाव यह है: {summary}। कर दूँ? कार्ड पर एक बार देख लें।",
        "kn": "ಬದಲಾವಣೆ ಇದು: {summary}. ಮಾಡಲೇ? ಕಾರ್ಡ್‌ನಲ್ಲಿ ಒಮ್ಮೆ ನೋಡಿ.",
    },
    # DRAFT te / hi / kn (owner approved unread, 24 Dec 2026): the four about what it says on calls
    "greeting_price": {
        "en": "A price or a promise can't be in the first sentence of a call. Say it again without it.",
        "te": "కాల్ మొదటి మాటలో ధర గానీ, హామీ గానీ ఉండకూడదు. అవి లేకుండా మళ్ళీ చెప్పండి.",
        "hi": "कॉल के पहले वाक्य में कीमत या वादा नहीं हो सकता। उसके बिना फिर से कहिए।",
        "kn": "ಕಾಲ್‌ನ ಮೊದಲ ವಾಕ್ಯದಲ್ಲಿ ಬೆಲೆ ಅಥವಾ ಭರವಸೆ ಇರಬಾರದು. ಅದಿಲ್ಲದೆ ಮತ್ತೆ ಹೇಳಿ.",
    },
    "greeting_long": {
        "en": "That is too long for the first sentence of a call: at most 200 letters. Say it shorter.",
        "te": "కాల్ మొదటి మాటకి ఇది చాలా పొడవు: 200 అక్షరాల లోపు ఉండాలి. చిన్నగా చెప్పండి.",
        "hi": "कॉल के पहले वाक्य के लिए यह बहुत लंबा है: 200 अक्षर तक ही। छोटा करके कहिए।",
        "kn": "ಕಾಲ್‌ನ ಮೊದಲ ವಾಕ್ಯಕ್ಕೆ ಇದು ತುಂಬಾ ಉದ್ದ: 200 ಅಕ್ಷರಗಳೊಳಗೆ ಇರಬೇಕು. ಚಿಕ್ಕದಾಗಿ ಹೇಳಿ.",
    },
    "greeting_screen": {
        "en": "I can't change what it says on calls from here right now. Nothing was changed. You can change it in My assistant > Train how it talks > Voice & tone.",
        "te": "కాల్స్‌లో చెప్పే మాటను ఇప్పుడు ఇక్కడి నుండి మార్చలేను. ఏమీ మారలేదు. My assistant > Train how it talks > Voice & tone లో మార్చవచ్చు.",
        "hi": "कॉल पर जो बोलता है, उसे अभी यहाँ से नहीं बदल सकती। कुछ नहीं बदला। My assistant > Train how it talks > Voice & tone में बदल सकते हैं।",
        "kn": "ಕಾಲ್ಸ್‌ನಲ್ಲಿ ಹೇಳುವುದನ್ನು ಈಗ ಇಲ್ಲಿಂದ ಬದಲಿಸಲಾರೆ. ಏನೂ ಬದಲಾಗಿಲ್ಲ. My assistant > Train how it talks > Voice & tone ನಲ್ಲಿ ಬದಲಿಸಬಹುದು.",
    },
    "setting_not_yet": {   # DRAFT te / hi / kn (owner approved unread, 24 Dec 2026)
        "en": "This can't be changed yet; nothing was changed.",
        "te": "దీన్ని ఇంకా మార్చలేం; ఏమీ మారలేదు.",
        "hi": "इसे अभी बदला नहीं जा सकता; कुछ नहीं बदला।",
        "kn": "ಇದನ್ನು ಇನ್ನೂ ಬದಲಿಸಲು ಆಗುವುದಿಲ್ಲ; ಏನೂ ಬದಲಾಗಿಲ್ಲ.",
    },
    "greeting_other": {
        "en": "Your calls start in {starts_in}, so callers do not hear this {language_name} sentence first. To change what they hear, say the sentence in {starts_in}.",
        "te": "మీ కాల్స్ {starts_in}లో మొదలవుతాయి, కాబట్టి ఈ {language_name} మాట కాలర్స్‌కి మొదట వినిపించదు. వాళ్ళు వినేది మార్చాలంటే {starts_in}లో చెప్పండి.",
        "hi": "आपकी कॉल {starts_in} में शुरू होती हैं, इसलिए कॉल करने वालों को यह {language_name} वाक्य पहले नहीं सुनाई देगा। जो वे सुनते हैं उसे बदलने के लिए वाक्य {starts_in} में कहिए।",
        "kn": "ನಿಮ್ಮ ಕಾಲ್ಸ್ {starts_in} ನಲ್ಲಿ ಶುರುವಾಗುತ್ತವೆ, ಹಾಗಾಗಿ ಈ {language_name} ವಾಕ್ಯ ಕಾಲ್ ಮಾಡುವವರಿಗೆ ಮೊದಲು ಕೇಳಿಸುವುದಿಲ್ಲ. ಅವರು ಕೇಳುವುದನ್ನು ಬದಲಿಸಲು ವಾಕ್ಯವನ್ನು {starts_in} ನಲ್ಲಿ ಹೇಳಿ.",
    },
    "no_voice": {
        "en": "I could not find a voice called {name} for {language_name}. Open Settings > My assistant > Voice to hear the ones there are.",
        "te": "{language_name} కి {name} అనే వాయిస్ దొరకలేదు. ఉన్నవి వినడానికి Settings > My assistant > Voice తెరవండి.",
        "hi": "{language_name} के लिए {name} नाम की आवाज़ नहीं मिली। जो हैं उन्हें सुनने के लिए Settings > My assistant > Voice खोलिए।",
        "kn": "{language_name} ಗೆ {name} ಎಂಬ ಧ್ವನಿ ಸಿಗಲಿಲ್ಲ. ಇರುವವುಗಳನ್ನು ಕೇಳಲು Settings > My assistant > Voice ತೆರೆಯಿರಿ.",
    },
    "no_rule": {
        "en": "You have no standing rule for {source} yet, so there is no first-call time to change. Make the rule in Leads -> Rules, then tell me the minutes.",
        "te": "{source} కి ఇంకా రూల్ లేదు, కాబట్టి మార్చడానికి మొదటి కాల్ సమయం లేదు. Leads -> Rules లో రూల్ చేయండి, తర్వాత నిమిషాలు చెప్పండి.",
        "hi": "{source} के लिए अभी कोई नियम नहीं है, इसलिए बदलने को पहली कॉल का समय नहीं है। Leads -> Rules में नियम बनाइए, फिर मिनट बताइए।",
        "kn": "{source} ಗೆ ಇನ್ನೂ ನಿಯಮ ಇಲ್ಲ, ಹಾಗಾಗಿ ಬದಲಿಸಲು ಮೊದಲ ಕರೆಯ ಸಮಯ ಇಲ್ಲ. Leads -> Rules ನಲ್ಲಿ ನಿಯಮ ಮಾಡಿ, ನಂತರ ನಿಮಿಷಗಳನ್ನು ಹೇಳಿ.",
    },
    "same": {
        "en": "That is already so: {summary}. Nothing to change.",
        "te": "అది ఇప్పటికే అలానే ఉంది: {summary}. మార్చడానికి ఏమీ లేదు.",
        "hi": "यह पहले से ऐसा ही है: {summary}। बदलने को कुछ नहीं है।",
        "kn": "ಅದು ಈಗಾಗಲೇ ಹಾಗೆಯೇ ಇದೆ: {summary}. ಬದಲಿಸಲು ಏನೂ ಇಲ್ಲ.",
    },
    "screen_only": {
        "en": "Only a person can do that, on its screen: {what}. I've put the link on the card.",
        "te": "అది ఒక వ్యక్తి మాత్రమే, దాని స్క్రీన్‌లో చేయగలరు: {what}. లింక్ కార్డులో పెట్టాను.",
        "hi": "यह सिर्फ़ कोई व्यक्ति, उसकी स्क्रीन पर कर सकता है: {what}। लिंक कार्ड पर है।",
        "kn": "ಅದನ್ನು ಒಬ್ಬ ವ್ಯಕ್ತಿ ಮಾತ್ರ, ಅದರ ಸ್ಕ್ರೀನ್‌ನಲ್ಲಿ ಮಾಡಬಹುದು: {what}. ಲಿಂಕ್ ಕಾರ್ಡ್‌ನಲ್ಲಿ ಇಟ್ಟಿದ್ದೇನೆ.",
    },
    "clarify": {
        "en": "Tell me a little more, please: what exactly should I change?",
        "te": "దయచేసి ఇంకొంచెం చెప్పండి: సరిగ్గా ఏమి మార్చాలి?",
        "hi": "थोड़ा और बताइए: ठीक-ठीक क्या बदलना है?",
        "kn": "ದಯವಿಟ್ಟು ಇನ್ನೂ ಸ್ವಲ್ಪ ಹೇಳಿ: ನಿಖರವಾಗಿ ಏನು ಬದಲಿಸಬೇಕು?",
    },
    "no_source": {
        "en": "I couldn't find a lead source called '{source}'. Your sources: {names}.",
        "te": "'{source}' అనే లీడ్ సోర్స్ కనిపించలేదు. మీ సోర్స్‌లు: {names}.",
        "hi": "'{source}' नाम का लीड सोर्स नहीं मिला। आपके सोर्स: {names}।",
        "kn": "'{source}' ಎಂಬ ಲೀಡ್ ಸೋರ್ಸ್ ಸಿಗಲಿಲ್ಲ. ನಿಮ್ಮ ಸೋರ್ಸ್‌ಗಳು: {names}.",
    },
    "no_example": {
        "en": "There is no example data in this workspace.",
        "te": "ఈ వర్క్‌స్పేస్‌లో ఉదాహరణ డేటా ఏదీ లేదు.",
        "hi": "इस वर्कस्पेस में कोई उदाहरण डेटा नहीं है।",
        "kn": "ಈ ವರ್ಕ್‌ಸ್ಪೇಸ್‌ನಲ್ಲಿ ಉದಾಹರಣೆ ಡೇಟಾ ಇಲ್ಲ.",
    },
    "key_card": {
        "en": "Paste your IndiaMART CRM key on the card below. It goes straight to a locked store: it is never in this chat, never shown again (only its last four), and nobody is messaged.",
        "te": "మీ IndiaMART CRM కీని కింది కార్డులో పేస్ట్ చేయండి. అది నేరుగా లాక్ చేసిన స్టోర్‌కు వెళ్తుంది: ఈ చాట్‌లో ఉండదు, మళ్ళీ చూపించను (చివరి నాలుగు అక్షరాలు మాత్రమే), ఎవరికీ మెసేజ్ వెళ్ళదు.",
        "hi": "अपनी IndiaMART CRM key नीचे के कार्ड में पेस्ट करें। यह सीधे एक बंद स्टोर में जाती है: इस चैट में नहीं आती, दोबारा नहीं दिखती (सिर्फ़ आख़िरी चार अक्षर), और किसी को मैसेज नहीं जाता।",
        "kn": "ನಿಮ್ಮ IndiaMART CRM ಕೀಯನ್ನು ಕೆಳಗಿನ ಕಾರ್ಡ್‌ನಲ್ಲಿ ಪೇಸ್ಟ್ ಮಾಡಿ. ಅದು ನೇರವಾಗಿ ಲಾಕ್ ಮಾಡಿದ ಸ್ಟೋರ್‌ಗೆ ಹೋಗುತ್ತದೆ: ಈ ಚಾಟ್‌ನಲ್ಲಿ ಇರುವುದಿಲ್ಲ, ಮತ್ತೆ ತೋರಿಸುವುದಿಲ್ಲ (ಕೊನೆಯ ನಾಲ್ಕು ಅಕ್ಷರ ಮಾತ್ರ), ಯಾರಿಗೂ ಮೆಸೇಜ್ ಹೋಗುವುದಿಲ್ಲ.",
    },
    "key_owner_only": {
        "en": "Only the owner can add the business's IndiaMART key.",
        "te": "వ్యాపారం IndiaMART కీని యజమాని మాత్రమే చేర్చగలరు.",
        "hi": "बिज़नेस की IndiaMART key सिर्फ़ मालिक जोड़ सकते हैं।",
        "kn": "ವ್ಯಾಪಾರದ IndiaMART ಕೀಯನ್ನು ಮಾಲೀಕರು ಮಾತ್ರ ಸೇರಿಸಬಹುದು.",
    },
    "key_not_yet": {
        "en": "I can't take your own IndiaMART key here yet. Connectors shows how IndiaMART leads come in now.",
        "te": "మీ సొంత IndiaMART కీని ఇక్కడ ఇంకా తీసుకోలేను. IndiaMART లీడ్స్ ఇప్పుడు ఎలా వస్తాయో కనెక్టర్లలో చూడవచ్చు.",
        "hi": "आपकी अपनी IndiaMART key मैं यहाँ अभी नहीं ले सकती। IndiaMART लीड अभी कैसे आती हैं, यह कनेक्टर में दिखता है।",
        "kn": "ನಿಮ್ಮ ಸ್ವಂತ IndiaMART ಕೀಯನ್ನು ಇಲ್ಲಿ ಇನ್ನೂ ತೆಗೆದುಕೊಳ್ಳಲಾರೆ. IndiaMART ಲೀಡ್‌ಗಳು ಈಗ ಹೇಗೆ ಬರುತ್ತವೆ ಎಂದು ಕನೆಕ್ಟರ್ಸ್‌ನಲ್ಲಿ ನೋಡಬಹುದು.",
    },
    "setup": {
        "en": "Here are the steps for this, on the card. I set up what I can; the rest is a few taps on your side.",
        "te": "దీనికి స్టెప్స్ కార్డులో ఉన్నాయి. నేను చేయగలిగింది చేశాను; మిగతాది మీ వైపు కొన్ని ట్యాప్‌లు మాత్రమే.",
        "hi": "इसके स्टेप कार्ड पर हैं। जो मैं कर सकती थी, कर दिया; बाकी आपकी तरफ़ बस कुछ टैप हैं।",
        "kn": "ಇದಕ್ಕೆ ಹಂತಗಳು ಕಾರ್ಡ್‌ನಲ್ಲಿವೆ. ನಾನು ಮಾಡಬಹುದಾದ್ದನ್ನು ಮಾಡಿದ್ದೇನೆ; ಉಳಿದದ್ದು ನಿಮ್ಮ ಕಡೆ ಕೆಲವು ಟ್ಯಾಪ್‌ಗಳು ಮಾತ್ರ.",
    },
    "setup_screen": {
        "en": "That is done on its screen; the steps and the link are on the card.",
        "te": "అది దాని స్క్రీన్‌లో చేయాలి; స్టెప్స్, లింక్ కార్డులో ఉన్నాయి.",
        "hi": "यह उसकी स्क्रीन पर होता है; स्टेप और लिंक कार्ड पर हैं।",
        "kn": "ಅದು ಅದರ ಸ್ಕ್ರೀನ್‌ನಲ್ಲಿ ಆಗುತ್ತದೆ; ಹಂತಗಳು ಮತ್ತು ಲಿಂಕ್ ಕಾರ್ಡ್‌ನಲ್ಲಿವೆ.",
    },
    "setup_manager_only": {
        "en": "Only the owner or an admin can set that up.",
        "te": "దాన్ని యజమాని లేదా అడ్మిన్ మాత్రమే సెటప్ చేయగలరు.",
        "hi": "इसे सिर्फ़ मालिक या एडमिन सेट कर सकते हैं।",
        "kn": "ಅದನ್ನು ಮಾಲೀಕರು ಅಥವಾ ಅಡ್ಮಿನ್ ಮಾತ್ರ ಹೊಂದಿಸಬಹುದು.",
    },
    "no_record": {"en": "I could not find {name} in your records. Tell me who you mean (the number helps), or add them first.", "te": "{name} మీ రికార్డ్స్‌లో కనబడలేదు. ఎవరో చెప్పండి (నంబర్ ఉంటే మంచిది), లేదా ముందు చేర్చండి.", "hi": "{name} आपके रिकॉर्ड में नहीं मिला। बताइए किसकी बात है (नंबर हो तो अच्छा), या पहले जोड़ दीजिए।", "kn": "{name} ನಿಮ್ಮ ರೆಕಾರ್ಡ್‌ನಲ್ಲಿ ಸಿಗಲಿಲ್ಲ. ಯಾರೆಂದು ಹೇಳಿ (ನಂಬರ್ ಇದ್ದರೆ ಒಳ್ಳೆಯದು), ಅಥವಾ ಮೊದಲು ಸೇರಿಸಿ."},
    "no_visit": {"en": "{name} has no open visit to change.", "te": "{name} కి మార్చడానికి ఓపెన్ విజిట్ ఏదీ లేదు.", "hi": "{name} की कोई खुली विज़िट नहीं है।", "kn": "{name} ಅವರಿಗೆ ಬದಲಿಸಲು ತೆರೆದ ಭೇಟಿ ಇಲ್ಲ."},
    "which": {"en": "Which {name}? {options}", "te": "ఏ {name}? {options}", "hi": "कौन से {name}? {options}", "kn": "ಯಾವ {name}? {options}"},
    "which_many": {"en": "More than 3 match {name}. Which one? Say it again with the full name.", "te": "{name} పేరుతో 3 కంటే ఎక్కువ ఉన్నాయి. ఏది? పూర్తి పేరుతో మళ్ళీ చెప్పండి.",
                   "hi": "{name} नाम के 3 से ज़्यादा हैं। कौन सा? पूरे नाम के साथ फिर कहिए।", "kn": "{name} ಹೆಸರಿನಲ್ಲಿ 3 ಕ್ಕಿಂತ ಹೆಚ್ಚು ಇವೆ. ಯಾವುದು? ಪೂರ್ತಿ ಹೆಸರಿನೊಂದಿಗೆ ಮತ್ತೆ ಹೇಳಿ."},
    "did_you_mean": {"en": "I don't have exactly {name}. Did you mean {options}? Say it again with that name.", "te": "{name} అని సరిగ్గా లేదు. {options} అనా? ఆ పేరుతో మళ్ళీ చెప్పండి.",
                     "hi": "{name} ठीक उसी नाम से नहीं है। क्या आप {options} कह रहे हैं? उस नाम के साथ फिर कहिए।", "kn": "{name} ಅದೇ ಹೆಸರಿನಲ್ಲಿ ಇಲ್ಲ. {options} ಅಂತಾನಾ? ಆ ಹೆಸರಿನೊಂದಿಗೆ ಮತ್ತೆ ಹೇಳಿ."},
    "confirm_name": {"en": "Do you mean {options}? Say it again with the name.", "te": "{options} అనా? పేరుతో మళ్ళీ చెప్పండి.", "hi": "क्या आप {options} कह रहे हैं? नाम के साथ फिर कहिए।", "kn": "{options} ಅಂತಾನಾ? ಹೆಸರಿನೊಂದಿಗೆ ಮತ್ತೆ ಹೇಳಿ."},
    "done_it": {"en": "Done: {summary}. Tap Undo to put it back.", "te": "అయింది: {summary}. వెనక్కి తీసుకోవాలంటే Undo నొక్కండి.", "hi": "हो गया: {summary}। वापस करना हो तो Undo दबाइए।", "kn": "ಆಯಿತು: {summary}. ಹಿಂದಕ್ಕೆ ತೆಗೆದುಕೊಳ್ಳಲು Undo ಒತ್ತಿ."},
    "not_done": {"en": "It did not go through ({summary}). {why}", "te": "అది జరగలేదు ({summary}). {why}", "hi": "यह नहीं हो पाया ({summary})। {why}", "kn": "ಅದು ಆಗಲಿಲ್ಲ ({summary}). {why}"},
    "client_done": {"en": "Done.", "te": "సరే, చేశాను.", "hi": "हो गया।", "kn": "ಆಯಿತು."},
    "period_dropped": {"en": "Showing these leads; the date part is not available yet, so it shows all of them.", "te": "ఈ లీడ్స్ చూపిస్తున్నాను; తేదీ ఫిల్టర్ ఇంకా లేదు, అందుకే అన్నీ కనిపిస్తాయి.",
                       "hi": "ये लीड दिखा रहा हूँ; तारीख का फ़िल्टर अभी नहीं है, इसलिए सभी दिखेंगे।", "kn": "ಈ ಲೀಡ್‌ಗಳನ್ನು ತೋರಿಸುತ್ತಿದ್ದೇನೆ; ದಿನಾಂಕ ಫಿಲ್ಟರ್ ಇನ್ನೂ ಇಲ್ಲ, ಹಾಗಾಗಿ ಎಲ್ಲವೂ ಕಾಣುತ್ತವೆ."},
    "unavailable": {
        "en": "I can't change that from the chat right now. The screen can.",
        "te": "అది ఇప్పుడు చాట్ నుండి మార్చలేను. స్క్రీన్‌లో మార్చవచ్చు.",
        "hi": "यह अभी चैट से नहीं बदल सकती। स्क्रीन पर बदल सकते हैं।",
        "kn": "ಅದನ್ನು ಈಗ ಚಾಟ್‌ನಿಂದ ಬದಲಿಸಲಾರೆ. ಸ್ಕ್ರೀನ್‌ನಲ್ಲಿ ಬದಲಿಸಬಹುದು.",
    },
}


WHY: dict[str, dict[str, str]] = {   # why a routed step failed, by the error word the route gave
    "conflict": {"en": "That time is taken, or this person already has a visit then.", "te": "ఆ టైమ్ ఖాళీగా లేదు, లేదా వాళ్ళకి అప్పటికే విజిట్ ఉంది.", "hi": "वह समय भरा हुआ है, या उनकी उस समय पहले से विज़िट है।", "kn": "ಆ ಸಮಯ ಖಾಲಿ ಇಲ್ಲ, ಅಥವಾ ಅವರಿಗೆ ಆಗಲೇ ವಿಸಿಟ್ ಇದೆ."},
    "not_found": {"en": "It could not be found any more.", "te": "ఇది ఇప్పుడు కనిపించలేదు.", "hi": "यह अब नहीं मिला।", "kn": "ಇದು ಈಗ ಸಿಗಲಿಲ್ಲ."},
    "forbidden": {"en": "Only the Owner or an Admin can do this.", "te": "ఇది Owner లేదా Admin మాత్రమే చేయగలరు.", "hi": "यह सिर्फ़ Owner या Admin कर सकते हैं।", "kn": "ಇದನ್ನು Owner ಅಥವಾ Admin ಮಾತ್ರ ಮಾಡಬಹುದು."},
    "limit": {"en": "A limit was reached. Try again later.", "te": "ఒక లిమిట్ దాటింది. కొంచెం తర్వాత ప్రయత్నించండి.", "hi": "एक सीमा पूरी हो गई। थोड़ी देर बाद कोशिश कीजिए।", "kn": "ಒಂದು ಮಿತಿ ಮುಟ್ಟಿದೆ. ಸ್ವಲ್ಪ ಸಮಯದ ನಂತರ ಪ್ರಯತ್ನಿಸಿ."},
    "invalid": {"en": "The details were not accepted. The screen shows which.", "te": "వివరాలు ఒప్పుకోలేదు. ఏవో స్క్రీన్‌లో కనిపిస్తుంది.", "hi": "जानकारी स्वीकार नहीं हुई। स्क्रीन पर दिखेगा कौन सी।", "kn": "ವಿವರಗಳು ಒಪ್ಪಿಗೆಯಾಗಲಿಲ್ಲ. ಯಾವುದು ಎಂದು ಸ್ಕ್ರೀನ್‌ನಲ್ಲಿ ಕಾಣುತ್ತದೆ."},
    "down": {"en": "The service did not answer. Nothing was changed.", "te": "సర్వీస్ స్పందించలేదు. ఏమీ మారలేదు.", "hi": "सेवा ने जवाब नहीं दिया। कुछ नहीं बदला।", "kn": "ಸೇವೆ ಉತ್ತರಿಸಲಿಲ್ಲ. ಏನೂ ಬದಲಾಗಲಿಲ್ಲ."},
}


def w(key: str, language: Language, **kw: Any) -> str:
    return WORDS[key].get(language, WORDS[key]["en"]).format(**kw)


def hhmm(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def hours_words(hours: dict[str, Any] | None, language: str = "en") -> str:
    if not hours:
        return cw.OWN_HOURS.get(language, cw.OWN_HOURS["en"])
    days = sorted(int(d) for d in hours.get("days") or [])
    names = cw.DAYS.get(language, cw.DAYS["en"])
    span = f"{names[days[0] - 1]}-{names[days[-1] - 1]}" if days and days == list(range(days[0], days[-1] + 1)) else ", ".join(names[d - 1] for d in days)
    return f"{span} {hhmm(int(hours['from_minute']))}-{hhmm(int(hours['to_minute']))}"


class RouteTurn:
    """What the assistant answers for a routed request: (the sentence, the card)."""

    def __init__(self, store: WorkStore, tools: Tools, lead_sources: Any, secrets: Any = None) -> None:
        self.store, self.tools, self.lead_sources, self.secrets = store, tools, lead_sources, secrets

    def _read(self, tenant_id: uuid.UUID, token: str, tool: str, message_id: uuid.UUID) -> Any | None:
        got = asyncio.run(self.tools.run(tenant_id, token, executor.Call(tool=tool), message_id))
        return got.answer if got.ok else None

    def _plan(self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID, conversation_id: uuid.UUID | None, title: str, step: dict[str, Any] | list[dict[str, Any]], *, sensitive: str | None = None,
              owner_only: bool = False, second_factor: bool = False) -> dict[str, Any]:
        plan_id = uuid.uuid4()
        return self.store.plan_put(token, tenant_id, {
            "plan_id": str(plan_id), "message_id": str(message_id), "conversation_id": str(conversation_id) if conversation_id else None, "file_id": None, "title": title[:200],
            "file_name": None, "sensitive": sensitive, "owner_only": owner_only, "needs_second_factor": second_factor, "card": {"kind": "plan", "destination": "settings"},
            "steps": [{"status": "proposed", "error": None, **x} for x in ([step] if isinstance(step, dict) else step)],
        })

    def answer(self, token: str, tenant_id: uuid.UUID, routed: Routed, *, message_id: uuid.UUID, conversation_id: uuid.UUID | None, language: Language,
               manager: bool = True) -> tuple[str, dict[str, Any] | None]:
        sentence, card = self._answer(token, tenant_id, routed, message_id=message_id, conversation_id=conversation_id, language=language, manager=manager)
        return sentence, localize_card(card, language)

    def _answer(self, token: str, tenant_id: uuid.UUID, routed: Routed, *, message_id: uuid.UUID, conversation_id: uuid.UUID | None, language: Language,
                manager: bool = True) -> tuple[str, dict[str, Any] | None]:
        if routed.decision == "clarify":
            return routed.question or w("clarify", language), None
        if routed.decision == "cant_do":
            screen = routed.screen if routed.screen in SCREENS else "billing"
            what = SCREEN_WHAT[screen].get(language, SCREEN_WHAT[screen]["en"])
            return w("screen_only", language, what=what), cant_do("screen_only", what, SCREENS[screen])
        a = routed.action
        if a == "calling_hours":
            return self._calling_hours(token, tenant_id, routed.args, message_id, conversation_id, language)
        if a == "auto_reply":
            return self._auto_reply(token, tenant_id, bool(routed.args["on"]), message_id, conversation_id, language)
        if a in ("pause_source", "resume_source"):
            return self._source(token, tenant_id, a, str(routed.args["source"]), message_id, conversation_id, language)
        if a == "add_lead":
            return self._add_lead(token, tenant_id, routed.args, message_id, conversation_id, language)
        if a == "remove_example_data":
            return self._example(token, tenant_id, message_id, conversation_id, language)
        if a == "source_key":
            return self._source_key(token, tenant_id, message_id, language)
        if a == "setup":
            return self._setup(token, tenant_id, str(routed.args.get("setup") or ""), language, manager=manager)
        if a == "record":
            return self._record(token, tenant_id, str(routed.args["record_action"]), routed.args, message_id, conversation_id, language, manager=manager)
        if a == "client":
            from app.assistant_work import client_actions as ca

            if routed.args["client_action"] == "open_record":
                return self._open_record(token, tenant_id, dict(routed.args["client_args"]), message_id, language)
            if routed.args.get("note") == "period_dropped":
                said = w("period_dropped", language)
                return said, ca.card(str(routed.args["client_action"]), dict(routed.args["client_args"]), said)
            return w("client_done", language), ca.card(str(routed.args["client_action"]), dict(routed.args["client_args"]))
        if a == "setting" and routed.args.get("not_yet"):
            return w("setting_not_yet", language), None
        if a == "setting":
            return self._setting(token, tenant_id, str(routed.args["setting"]), dict(routed.args["changes"]), message_id, conversation_id, language)
        return w("clarify", language), None

    def _setting(self, token: str, tenant_id: uuid.UUID, name: str, changes: dict[str, Any], message_id: uuid.UUID, conversation_id: uuid.UUID | None, language: Language) -> tuple[str, dict[str, Any] | None]:
        """One saved setting from the table in settings_actions.py: read what is saved through the screen's own route, send only what the owner changed (a PUT keeps the rest), show old -> new, Undo puts it back."""
        from app.assistant_work import settings_actions as sa

        spec = sa.SETTINGS[name]
        if name == "call_speed":
            return self._call_speed(token, tenant_id, changes, message_id, conversation_id, language)
        if name == "assistant_voice":
            return self._assistant_voice(token, tenant_id, changes, message_id, conversation_id, language)
        if name == "opening_line":
            return self._call_greeting(token, tenant_id, changes, message_id, conversation_id, language)
        current = sa.current_of(spec, self._read(tenant_id, token, spec.get, message_id))
        if current is None:
            return w("unavailable", language), None
        if all(current.get(k) == v for k, v in changes.items()):
            return w("same", language, summary=sa.summary(spec, current, changes).split(": ", 1)[-1]), None
        text = sa.summary(spec, current, changes)
        plan = self._plan(token, tenant_id, message_id, conversation_id, text, {"tool": spec.put, "summary": text, "undoable": True, "call": {"path": {}, "body": sa.body_for(spec, current, changes)}},
                          sensitive=spec.sensitive, owner_only=True, second_factor=spec.second_factor)
        return w("offer", language, summary=text), card_of_plan(plan)

    def _call_greeting(self, token: str, tenant_id: uuid.UUID, changes: dict[str, Any], message_id: uuid.UUID, conversation_id: uuid.UUID | None, language: Language) -> tuple[str, dict[str, Any] | None]:
        """"Change what it says on calls: ..." (owner, 25 Dec 2026): the greeting incoming calls really speak (Voice & tone), in the language the shop's calls start in unless the owner names another or writes in
        another script. The rules of a save check the words BEFORE the card; the card shows the whole sentence a caller hears now and would hear (the AI mention and the recording notice stay in by themselves)."""
        from app.assistant_work import settings_actions as sa

        spec = sa.SETTINGS["opening_line"]
        said = str(changes.get("text") or "")

        def ask(tool: str, lang: str, body: dict[str, Any] | None = None) -> executor.Result:
            try:
                return asyncio.run(self.tools.run(tenant_id, token, executor.Call(tool=tool, path={"language": lang}, body=body), message_id))
            except Exception as exc:   # noqa: BLE001 - the answer then says where to change it, and claims nothing
                logger.warning("assistant call greeting: %s failed %s", tool, exc.__class__.__name__)
                return executor.Result(ok=False, status=503, error="down", answer=None, undo=None)

        now = ask(spec.get, "en")   # any language says where the shop's calls start
        if not now.ok or not isinstance(now.answer, dict):
            return w("greeting_screen", language), None
        starts_in = now.answer.get("line_language")
        lang = sa.greeting_language(said, changes.get("language"), starts_in)
        if lang != "en":
            now = ask(spec.get, lang)
        new = ask("talk-training.check_call_greeting", lang, {"text": said}) if now.ok else now
        if not new.ok or not isinstance(now.answer, dict) or not isinstance(new.answer, dict):
            error = new.answer.get("error") if isinstance(new.answer, dict) else None
            if new.error == "invalid" and isinstance(error, dict):
                return w("greeting_price" if error.get("reason") == "price_or_promise" else "greeting_long" if len(said) > 200 else "clarify", language), None
            return w("greeting_screen", language), None
        name = cw.word(cw.VOICE_LANGUAGES, lang, language)
        if now.answer.get("text") == new.answer.get("text"):
            return w("same", language, summary=f"\"{now.answer.get('spoken')}\""), None
        text = cw.say("greeting", language, language_name=name, old=now.answer.get("spoken"), new=new.answer.get("spoken"))
        plan = self._plan(token, tenant_id, message_id, conversation_id, cw.say("greeting_title", language, language_name=name),
                          {"tool": spec.put, "summary": text, "undoable": True, "call": {"path": {"language": lang}, "body": {"text": new.answer.get("text")}}}, sensitive=spec.sensitive, owner_only=True, second_factor=spec.second_factor)
        other = " " + w("greeting_other", language, starts_in=cw.word(cw.VOICE_LANGUAGES, starts_in, language), language_name=name) if starts_in and starts_in != lang else ""
        return w("offer", language, summary=text) + other, card_of_plan(plan)

    def _assistant_voice(self, token: str, tenant_id: uuid.UUID, changes: dict[str, Any], message_id: uuid.UUID, conversation_id: uuid.UUID | None, language: Language) -> tuple[str, dict[str, Any] | None]:
        """"Change your voice to Ramya" (owner, 26 Nov 2026): the voice is found BY NAME in the catalogue for the language (the owner's own, else the one the shop's calls start in, and the card says so: 25 Dec 2026); a card shows old -> new; the owner's OK
        saves it through the screen's own route (PUT /ai-assistant/voices). A voice that is not in the catalogue for that language is never guessed: the answer names what it could not find."""
        from app.assistant_work import settings_actions as sa
        from app.conversation.voices import default_config

        spec = sa.SETTINGS["assistant_voice"]
        starts_in = None
        if not changes.get("language"):
            training = self._read(tenant_id, token, "talk-training.get_talk_training", message_id)
            starts_in = training.get("line_language") if isinstance(training, dict) else None
        lang = str(changes.get("language") or starts_in or language)   # (no phone side here: the language of the chat, as before)
        wanted = " ".join(str(changes.get("voice") or "").split()).casefold()
        catalogue = default_config().catalogue
        found = [c for c in catalogue.values() if c.language == lang and wanted and (c.name.casefold() == wanted or c.id.casefold() == wanted)]
        if not found:
            return w("no_voice", language, name=str(changes.get("voice") or ""), language_name=cw.word(cw.VOICE_LANGUAGES, lang, language)), None
        current = sa.current_of(spec, self._read(tenant_id, token, spec.get, message_id))
        if current is None:
            return w("unavailable", language), None
        entries = current.get("languages")
        entry = next((e for e in entries if isinstance(e, dict) and e.get("language") == lang), None) if isinstance(entries, list) else None
        old_code = str((entry or {}).get("chosen_id") or "")
        new = found[0]
        if old_code == new.id:
            return w("same", language, summary=cw.say("voice_same", language, language_name=cw.word(cw.VOICE_LANGUAGES, lang, language), name=new.name)), None
        old_name = catalogue[old_code].name if old_code in catalogue else cw.say("standard_voice", language)
        text = cw.say("voice_calls" if starts_in else "voice", language, language_name=cw.word(cw.VOICE_LANGUAGES, lang, language), old=old_name, new=new.name)
        plan = self._plan(token, tenant_id, message_id, conversation_id, text, {"tool": spec.put, "summary": text, "undoable": True, "call": {"path": {}, "body": {"language": lang, "voice_id": new.id}}},
                          sensitive=spec.sensitive, owner_only=True, second_factor=spec.second_factor)
        return w("offer", language, summary=text), card_of_plan(plan)

    def _call_speed(self, token: str, tenant_id: uuid.UUID, changes: dict[str, Any], message_id: uuid.UUID, conversation_id: uuid.UUID | None, language: Language) -> tuple[str, dict[str, Any] | None]:
        """"Call new leads from Meta within 5 minutes": the minutes until the first call are a field of the standing rule of each source (`within_minutes`), so the EXISTING rule is saved again with the new number
        (a plan card, the Owner's second factor). A source named = that source's rule; none named ("new leads") = every active call rule, one step each. No rule for the source = it says so: a standing
        rule that starts calling people is made on its screen, never from a number in a sentence."""
        from app.assistant_work import settings_actions as sa

        minutes = changes.get("within_minutes")
        if not isinstance(minutes, int):
            return w("same", language, summary=cw.say("no_minutes", language)), None
        listed = self._read(tenant_id, token, "outreach.list_rules", message_id)
        raw = listed.get("items") if isinstance(listed, dict) else listed
        rules = [r for r in raw if isinstance(r, dict)] if isinstance(raw, list) else None
        if rules is None:
            return w("unavailable", language), None
        asked = str(changes.get("source") or "").strip()
        if asked:
            tag = sa.source_tag(asked)
            chosen = [r for r in rules if tag and r.get("source") == tag]
            if not chosen:
                return w("no_rule", language, source=asked), None
        else:
            chosen = [r for r in rules if r.get("active") and r.get("action") == "call_within_minutes"]
            if not chosen:
                return w("no_rule", language, source="new leads"), None
        steps, parts = [], []
        for r in chosen:
            old = int(r.get("within_minutes") or 0)
            if old == minutes:
                continue
            body = {k: r.get(k) for k in ("source", "action", "goal", "channel", "language", "questions", "wa_first_template", "wa_missed_template", "max_calls_per_day", "max_total_minutes")}
            body["rule_id"] = str(r["id"])
            body["within_minutes"] = minutes
            body["questions"] = r.get("questions") or []
            label = {v: k for k, v in reversed(sa.SOURCE_WORDS)}.get(str(r.get("source")), str(r.get("source"))).title()
            part = cw.say("first_call_part", language, source=label, old=old, new=minutes)
            parts.append(part)
            steps.append({"tool": "outreach.save_rule", "summary": part, "undoable": False, "call": {"path": {}, "body": body}})
        if not steps:
            return w("same", language, summary=cw.say("first_call_same", language, minutes=minutes)), None
        text = cw.say("first_call", language, parts="; ".join(parts))
        plan = self._plan(token, tenant_id, message_id, conversation_id, text, steps, sensitive="sending", owner_only=True, second_factor=True)
        return w("offer", language, summary=text), card_of_plan(plan)

    # ---- one named record (record_actions.py): find it through the screen's own read route, never guess
    def _read_q(self, tenant_id: uuid.UUID, token: str, tool: str, message_id: uuid.UUID, query: dict[str, str]) -> Any | None:
        got = asyncio.run(self.tools.run(tenant_id, token, executor.Call(tool=tool, query=query), message_id))
        return got.answer if got.ok else None

    def _find(self, tenant_id: uuid.UUID, token: str, message_id: uuid.UUID, tool: str, asked: str, name_key: str, *, query: dict[str, str] | None = None) -> tuple[list[dict[str, Any]], bool]:
        """(the best matches among the first rows of a list, whether one is clearly the best): the list asked with the name first, then without it (another script or spelling)."""
        from app.assistant_work import record_actions as ra

        for q in ({**(query or {}), "q": name_match.without_courtesy(asked), "limit": "20"}, {**(query or {}), "limit": "100"}):
            if tool.startswith("catalogue") or tool.startswith("campaigns"):
                q = {k: v for k, v in q.items() if k != "q"}
            listed = self._read_q(tenant_id, token, tool, message_id, q)
            items = [i for i in (listed or {}).get("items") or [] if isinstance(i, dict)] if isinstance(listed, dict) else []
            top, clear = ra.rank(asked, items, name_key)
            if top:
                full = tool.startswith("leads") and (len(items) >= int(q["limit"]) or bool((listed or {}).get("next_cursor")))   # more people may exist: none is certainly the one
                if clear and not full and tool.startswith("leads"):
                    top, clear = self._others_with_a_word(tenant_id, token, message_id, tool, asked, name_key, query, top)
                return top, clear and not full
        return [], False

    def _others_with_a_word(self, tenant_id: uuid.UUID, token: str, message_id: uuid.UUID, tool: str, asked: str, name_key: str, query: dict[str, str] | None, top: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], bool]:
        """The list's search is "these letters in a row": a name of several words that matched only PART of one contact is looked up again by one word, so "Test Two" also sees "Test Customer Two"."""
        words = name_match.without_courtesy(asked).split()
        if len(words) < 2 or name_match.score(asked, str(top[0].get(name_key) or "")) == 1.0:
            return top, True
        listed = self._read_q(tenant_id, token, tool, message_id, {**(query or {}), "q": max(words, key=len), "limit": "100"})
        items = [i for i in (listed or {}).get("items") or [] if isinstance(i, dict)] if isinstance(listed, dict) else []
        others = [i for i in items if i.get("id") != top[0].get("id") and name_match.score(asked, str(i.get(name_key) or "")) > 0]
        return [*top, *others], not others and len(items) < 100 and not bool((listed or {}).get("next_cursor"))

    def _open_record(self, token: str, tenant_id: uuid.UUID, args: dict[str, Any], message_id: uuid.UUID, language: Language) -> tuple[str, dict[str, Any] | None]:
        """"Show Kalyani's chat": the person is FOUND through the screen's own read route (any script or spelling), then the browser is asked to open that record (`open_record {type, id}`; a chat is keyed by the lead id)."""
        from app.assistant_work import client_actions as ca
        from app.assistant_work import record_actions as ra

        kind = str(args["type"])
        asked, details = ra.split_target(str(args["target"]))
        tool, key = ("campaigns.list_campaigns", "name") if kind == "campaign" else ("leads.list_leads", "display_name")
        top, clear = self._find(tenant_id, token, message_id, tool, asked, key)
        if not top:
            return w("no_record", language, name=asked), None
        if not clear and details:
            narrowed = ra.narrow(top, details, key)
            if len(narrowed) == 1:
                top, clear = narrowed, True
        if not clear and len(top) > 3:
            return w("which_many", language, name=asked), None
        if not clear and len(top) == 1:
            return w("did_you_mean", language, name=asked, options=ra.choice_labels(top, key)[0]), None
        if not clear:
            options = ra.choice_labels(top[:3], key)
            return w("which", language, name=asked, options="; ".join(options)), {"kind": "choose", "id": str(uuid.uuid4()), "question": w("which", language, name=asked, options="").strip(),
                                                                                  "options": [{"label": o, "value": f"{kind} {o}"} for o in options]}
        return w("client_done", language), ca.card("open_record", {"type": kind, "id": str(top[0]["id"])})

    def _record(self, token: str, tenant_id: uuid.UUID, action: str, args: dict[str, Any], message_id: uuid.UUID, conversation_id: uuid.UUID | None, language: Language,
                manager: bool = True) -> tuple[str, dict[str, Any] | None]:
        """One named record. A clear instruction is carried out AT ONCE and the card says "Done" with its Undo (owner, 14 Nov 2026): visits, a lead's status or fields, archive, consent, "stop messaging". Money (a
        catalogue price) and sending to many (starting or resuming a campaign) are one card and ONE tap; a second tap only for more than 50 people."""
        from app.assistant_work import prices as pr
        from app.assistant_work import record_actions as ra

        asked = str(args["target"])
        tool, key = ("leads.list_leads", "display_name") if action in ra.NEEDS_PERSON else ("catalogue.list_items", "name") if action == "price_set" else ("campaigns.list_campaigns", "name")
        asked, details = ra.split_target(asked)   # a choose button sends "Name · city · day" back: the name finds the people, the rest picks one of them
        top, clear = self._find(tenant_id, token, message_id, tool, asked, key)
        if not top:
            return w("no_record", language, name=asked), None
        guessed = bool(args.get("guessed"))   # the name came from earlier chat, not from this message
        if guessed:
            clear = False
        elif not clear and details:
            narrowed = ra.narrow(top, details, key)
            if len(narrowed) == 1:
                top, clear = narrowed, True
        if not clear and len(top) > 3:
            return w("which_many", language, name=asked), None
        if not clear and len(top) == 1:
            return w("confirm_name" if guessed else "did_you_mean", language, name=asked, options=ra.choice_labels(top, key)[0]), None
        if not clear:
            options = ra.choice_labels(top[:3], key)   # never three identical names: each carries its city, source or day
            return w("which", language, name=asked, options="; ".join(options)), {"kind": "choose", "id": str(uuid.uuid4()), "question": w("which", language, name=asked, options="").strip(),
                                                                                  "options": [{"label": o, "value": o} for o in options]}
        row = top[0]
        name = str(row.get(key) or asked)

        def plan(summary: str, steps: dict[str, Any] | list[dict[str, Any]], *, now: bool = False, **kw: Any) -> tuple[str, dict[str, Any] | None]:
            listed = [steps] if isinstance(steps, dict) else steps
            made = self._plan(token, tenant_id, message_id, conversation_id, summary, [{"summary": summary, **x} for x in listed], **kw)
            if not now:
                return w("offer", language, summary=summary), card_of_plan(made)
            done = asyncio.run(PlanRunner(self.store, self.tools).decide(token, tenant_id, uuid.UUID(str(made["plan_id"])), decision="do", confirmed=True, is_owner=manager))
            if done.get("status") in ("done", "partly_done"):
                return w("done_it", language, summary=summary), card_of_plan(done)
            failed: dict[str, Any] = next((x for x in done.get("steps") or [] if x.get("status") == "failed"), {})
            reasons = WHY.get(str(failed.get("error") or ""), WHY["invalid"])
            return w("not_done", language, summary=summary, why=reasons.get(language, reasons["en"])), card_of_plan(done)

        def call(tool_name: str, path: dict[str, str], body: dict[str, Any] | None = None, undo: dict[str, Any] | None = None) -> dict[str, Any]:
            spec: dict[str, Any] = {"path": path, **({"body": body} if body is not None else {}), **({"undo": undo} if undo else {})}
            return {"tool": tool_name, "undoable": undo is not None, "call": spec}

        if action == "lead_status":
            was = str(row.get("status") or "?")
            if was == args["status"]:
                return w("same", language, summary=cw.say("lead_status_same", language, name=name, status=cw.word(cw.LEAD_STATUS, was, language))), None
            return plan(cw.say("lead_status", language, name=name, old=cw.word(cw.LEAD_STATUS, was, language), new=cw.word(cw.LEAD_STATUS, args["status"], language)), call("leads.update_leads", {"row_id": str(row["id"])}, {"status": args["status"]},
                                                                           {"tool": "leads.update_leads", "path": {"row_id": str(row["id"])}, "body": {"status": was}}), now=True)
        if action == "lead_edit":
            fields = dict(args["fields"])
            raw_profile = row.get("profile")
            profile: dict[str, Any] = raw_profile if isinstance(raw_profile, dict) else {}
            steps: list[dict[str, Any]] = []
            if "name" in fields:
                steps.append(call("contacts.update_contacts", {"row_id": str(row["contact_id"])}, {"full_name": fields["name"]},
                                  {"tool": "contacts.update_contacts", "path": {"row_id": str(row["contact_id"])}, "body": {"full_name": name}}))
            mapped = {ra.PROFILE_FIELDS[k]: v for k, v in fields.items() if k in ra.PROFILE_FIELDS}
            if mapped.get("notes") and profile.get("notes"):
                mapped["notes"] = (str(profile["notes"]) + "\n" + mapped["notes"])[-2000:]   # a note is ADDED to what is there (the old text is the Undo)
            if mapped:
                steps.append(call("leads.fix_profile", {"lead_id": str(row["id"])}, mapped,
                                  {"tool": "leads.fix_profile", "path": {"lead_id": str(row["id"])}, "body": {k: profile.get(k) for k in mapped}}))
            summary = f"{name}: {cw.changes(fields, language)}"
            return plan(summary, steps, now=True)
        if action == "lead_archive":
            return plan(cw.say("lead_archive", language, name=name), {"tool": "leads.archive_leads", "undoable": True, "call": {"path": {"row_id": str(row["id"])}}}, now=True)
        if action == "visit_book":
            vid = str(uuid.uuid4())
            body = {"visit_id": vid, "lead_id": str(row["id"]), "date": args["date"], "slot_start": args["time"], "party_size": 1}
            return plan(cw.say("visit_book", language, name=name, date=args["date"], time=args["time"]), call("visits.book_visit", {}, body, {"tool": "visits.cancel_visit", "path": {"visit_id": vid}, "body": {}}), now=True)
        if action in ("visit_move", "visit_cancel"):
            listed = self._read_q(tenant_id, token, "visits.list_visits", message_id, {"lead_id": str(row["id"]), "open_only": "true", "from": ra.kolkata_today().isoformat(), "to": (ra.kolkata_today() + timedelta(days=60)).isoformat()})   # the list is TODAY only unless a range is asked
            visits = [v for v in (listed or {}).get("items") or [] if isinstance(v, dict)] if isinstance(listed, dict) else []
            if not visits:
                return w("no_visit", language, name=name), None
            if len(visits) > 1 and action == "visit_cancel":   # "cancel X's visit on Saturday at 11": the day and the time the owner named pick the visit (a move's date and time are the NEW ones)
                if args.get("date"):
                    visits = [v for v in visits if str(v.get("date")) == str(args["date"])] or visits
                if args.get("time"):
                    visits = [v for v in visits if ra.local_hhmm(v.get("starts_at")) == str(args["time"])] or visits
            if len(visits) > 1:
                options = [f"{v.get('date')} {ra.local_hhmm(v.get('starts_at'))}".strip() for v in visits[:3]]
                return w("which", language, name=cw.say("visit_of", language, name=name), options=", ".join(options)), None
            visit = visits[0]
            old_time = ra.local_hhmm(visit.get("starts_at"))
            if action == "visit_cancel":
                again = {"visit_id": str(uuid.uuid4()), "lead_id": str(row["id"]), "date": str(visit.get("date")), "slot_start": old_time, "party_size": int(visit.get("party_size") or 1)}
                return plan(cw.say("visit_cancel", language, name=name, date=visit.get("date")), call("visits.cancel_visit", {"visit_id": str(visit["id"])}, {}, {"tool": "visits.book_visit", "path": {}, "body": again}), now=True)
            return plan(cw.say("visit_move", language, name=name, old=f"{visit.get('date')} {old_time}", new=f"{args['date']} {args['time']}"),
                        call("visits.change_visit", {"visit_id": str(visit["id"])}, {"date": args["date"], "slot_start": args["time"]},
                             {"tool": "visits.change_visit", "path": {"visit_id": str(visit["id"])}, "body": {"date": str(visit.get("date")), "slot_start": old_time}}), now=True)
        if action in ("campaign_pause", "campaign_resume", "campaign_cancel", "campaign_approve"):
            verb = action.split("_", 1)[1]
            tool_name = {"pause": "campaigns.pause", "resume": "campaigns.resume", "cancel": "campaigns.cancel", "approve": "campaigns.approve"}[verb]
            big = int(row.get("recipients") or row.get("approved_recipients") or 0) > ra.BIG_CAMPAIGN
            sentence_summary = cw.say("campaign", language, name=name, old=cw.word(cw.CAMPAIGN_STATUS, row.get("status"), language), new=cw.word(cw.CAMPAIGN_STATUS, cw.CAMPAIGN_AFTER[verb], language))
            step = {"tool": tool_name, "undoable": verb in ("pause", "resume"), "call": {"path": {"campaign_id": str(row["id"])}, "body": {}}}
            if verb in ("pause", "cancel"):
                return plan(sentence_summary, step, now=True)
            return plan(sentence_summary, step, sensitive="sending" if big else None, owner_only=True)
        if action == "price_set":
            got = asyncio.run(self.tools.run(tenant_id, token, executor.Call(tool="catalogue.get_item", path={"item_id": str(row["id"])}), message_id))
            item = got.answer if got.ok and isinstance(got.answer, dict) else row
            new = int(args["price"]) * 100
            before = item.get("price_paise")
            if before == new:
                return w("same", language, summary=cw.say("price_same", language, name=name, price=pr.rupees(new))), None
            return plan(f"{name}: {pr.rupees(before) if before else cw.say('no_price', language)} -> {pr.rupees(new)}", {"tool": "catalogue.put_item", "undoable": True, "call": {"path": {"item_id": str(row["id"])}, "body": pr.put_body(item, new)}},
                        owner_only=True)   # one card, ONE tap (owner, 14 Nov 2026): no second factor, no second confirm
        if action == "consent_record":
            body = {"channel": args["channel"], "status": "granted", "basis": "explicit_consent", "evidence_type": "verbal", "evidence_ref": "owner:said-in-chat"}
            undo = {"tool": "contacts.record_consent", "path": {"row_id": str(row["contact_id"])}, "body": {"channel": args["channel"], "status": "withdrawn", "evidence_type": "verbal", "evidence_ref": "owner:undid-in-chat"}}
            return plan(cw.say("consent_phone" if args["channel"] == "phone" else "consent_whatsapp", language, name=name), call("contacts.record_consent", {"row_id": str(row["contact_id"])}, body, undo), now=True)
        undo_stop = {"tool": "contacts.lift_suppression", "path": {"row_id": str(row["contact_id"])}, "body": {"evidence_type": "verbal", "evidence_ref": "owner:undid-in-chat"}}
        return plan(cw.say("stop", language, name=name), call("contacts.suppress", {"row_id": str(row["contact_id"])}, {"reason": "opted_out", "evidence_type": "verbal", "evidence_ref": "owner:said-in-chat"}, undo_stop), now=True)

    def _source_key(self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID, language: Language) -> tuple[str, dict[str, Any] | None]:
        """The secure card (contract section 2, `secret`): a request the Owner's card sends the key to, good for 15 minutes and once. The key never comes back here."""
        sources = {"label": "Connectors", "href": "/lead-sources"}
        if self.secrets is None:
            return w("key_not_yet", language), cant_do("not_yet", "your own IndiaMART key", sources)
        from app.tenancy.repository import Forbidden

        try:
            opened = self.secrets.open(token, tenant_id, "indiamart_key", message_id)
        except Forbidden:
            return w("key_owner_only", language), None
        saved = opened.get("saved")
        return w("key_card", language), {
            "kind": "secret", "id": str(uuid.uuid4()), "request_id": str(opened["request_id"]), "secret": "indiamart_key", "title": "Your IndiaMART CRM key",
            "hint": "IndiaMART Lead Manager -> Settings -> CRM key (Import/Export Leads)", "expires_at": str(opened.get("expires_at") or ""),
            "saved": {"last4": saved.get("last4")} if isinstance(saved, dict) else None,
            "setup_id": str(setups.setup_id(tenant_id, "indiamart")), "test": "pull_now",   # the guided setup's test, run with POST /assistant/setups/{setup_id}/test once the key is saved
        }

    def _setup(self, token: str, tenant_id: uuid.UUID, kind: str, language: Language, *, manager: bool) -> tuple[str, dict[str, Any] | None]:
        """A guided setup card (contract section 2, `setup`). The two that need something made (the forwarding address, the website form) are made through the Lead sources service, the
        same call as the screen's (made on first use, the same one shown again after); the rest are the steps and the screen's link."""
        from app.errors import ApiError
        from app.tenancy.repository import Forbidden

        if kind not in setups.KINDS or kind == "indiamart":
            return w("clarify", language), None
        screen = setups.SCREENS[kind]
        if kind not in ("email_forward", "website_form"):
            return w("setup_screen", language), setups.card(tenant_id, kind)
        if not manager:   # the screen's own rule (Owner or Admin); the database refuses too
            return w("setup_manager_only", language), None
        if self.lead_sources is None:
            return w("unavailable", language), cant_do("not_yet", setups.TITLES[kind], screen)
        try:
            if kind == "email_forward":
                got = self.lead_sources.email_address(token, tenant_id)
                copy = [{"label": "Your lead address", "value": str(got["address"]), "code": False}]
                confirmation = got.get("gmail_confirmation")
                if isinstance(confirmation, dict) and confirmation.get("code"):
                    copy.append({"label": "Gmail's confirmation code", "value": str(confirmation["code"]), "code": False})
                steps = ["Copy your lead address below and set it as the lead e-mail in your portal account.", *[str(g["text"]) for g in got.get("gmail_filter_guide") or []], "Then press 'Check' after the next lead e-mail."]
                return w("setup", language), setups.card(tenant_id, kind, copy=copy, portals=setups.PORTALS, test="send_test_mail", steps=steps)
            got = self.lead_sources.website(token, tenant_id)
            copy = [{"label": "The form code", "value": str(got["snippet"]), "code": True}, {"label": "The form link (no website needed)", "value": str(got["form_link"]), "code": False},
                    {"label": "For your developer: the webhook address", "value": str(got["webhook_url"]), "code": False}]
            return w("setup", language), setups.card(tenant_id, kind, copy=copy, test="send_test_lead")
        except Forbidden:
            return w("setup_manager_only", language), None
        except ApiError as exc:
            if exc.status_code == 503:
                return w("unavailable", language), cant_do("not_yet", setups.TITLES[kind], screen)
            raise

    def _calling_hours(self, token: str, tenant_id: uuid.UUID, args: dict[str, Any], message_id: uuid.UUID, conversation_id: uuid.UUID | None, language: Language) -> tuple[str, dict[str, Any] | None]:
        read = self._read(tenant_id, token, "call-settings.get_settings", message_id)
        current = read.get("settings") if isinstance(read, dict) else None   # the read wraps the settings in force (what was saved, or the business type's defaults)
        if not isinstance(current, dict):
            return w("unavailable", language), None
        before = current.get("hours")
        days = args.get("days") or (before or {}).get("days") or [1, 2, 3, 4, 5, 6]
        after = {"days": sorted(int(d) for d in days), "from_minute": int(args["from_minute"]), "to_minute": int(args["to_minute"])}
        summary = cw.say("calling_hours", language, old=hours_words(before, language), new=hours_words(after, language))
        if before == after:
            return w("same", language, summary=hours_words(after, language)), None
        body = {**current, "hours": after}
        plan = self._plan(token, tenant_id, message_id, conversation_id, summary, {"tool": "call-settings.put_settings", "summary": summary, "undoable": True, "call": {"path": {}, "body": body}},
                          owner_only=True, second_factor=True)
        return w("offer", language, summary=summary), card_of_plan(plan)

    def _auto_reply(self, token: str, tenant_id: uuid.UUID, on: bool, message_id: uuid.UUID, conversation_id: uuid.UUID | None, language: Language) -> tuple[str, dict[str, Any] | None]:
        current = self._read(tenant_id, token, "ai-assistant.get_auto_reply", message_id)
        was = bool(current.get("enabled")) if isinstance(current, dict) else None
        before_word = "?" if was is None else cw.word(cw.ON_OFF, "on" if was else "off", language)
        summary = cw.say("auto_reply", language, old=before_word, new=cw.word(cw.ON_OFF, "on" if on else "off", language))
        if was is on:
            return w("same", language, summary=cw.say("auto_reply_same", language, state=cw.word(cw.ON_OFF, "on" if on else "off", language))), None
        plan = self._plan(token, tenant_id, message_id, conversation_id, summary, {"tool": "ai-assistant.put_auto_reply", "summary": summary, "undoable": True, "call": {"path": {}, "body": {"enabled": on}}},
                          sensitive="sending" if on else None, owner_only=True, second_factor=True)
        return w("offer", language, summary=summary), card_of_plan(plan)

    def _source(self, token: str, tenant_id: uuid.UUID, action: str, source: str, message_id: uuid.UUID, conversation_id: uuid.UUID | None, language: Language) -> tuple[str, dict[str, Any] | None]:
        listed = self._read(tenant_id, token, "lead-sources.list_sources", message_id)
        items = [i for i in (listed or {}).get("items") or [] if isinstance(i, dict)] if isinstance(listed, dict) else []
        key = "".join(ch for ch in source.casefold() if ch.isalnum())
        found = [i for i in items if key and (key in "".join(ch for ch in str(i.get("label") or "").casefold() if ch.isalnum()) or key == str(i.get("tag") or "").replace("_", ""))]
        if len(found) != 1:
            return w("no_source", language, source=source, names=", ".join(str(i.get("label") or "") for i in items) or "-"), None
        item = found[0]
        pause = action == "pause_source"
        summary = f"{item.get('label')}: {cw.word(cw.SOURCE_STATE, item.get('status'), language)} -> {cw.word(cw.SOURCE_STATE, 'paused' if pause else 'active', language)}"
        if item.get("status") == ("paused" if pause else "active"):
            return w("same", language, summary=cw.say("source_same", language, label=item.get("label"), state=cw.word(cw.SOURCE_STATE, item.get("status"), language))), None
        plan = self._plan(token, tenant_id, message_id, conversation_id, summary,
                          {"tool": "lead-sources.pause_source" if pause else "lead-sources.resume_source", "summary": summary, "undoable": True, "call": {"path": {"source_id": str(item["id"])}}})
        return w("offer", language, summary=summary), card_of_plan(plan)

    def _add_lead(self, token: str, tenant_id: uuid.UUID, args: dict[str, Any], message_id: uuid.UUID, conversation_id: uuid.UUID | None, language: Language) -> tuple[str, dict[str, Any] | None]:
        """One person, typed: the lead import's own preview and dedupe (a known number is merged, not doubled), the same import card and Undo as a file."""
        out = io.StringIO()
        csv.writer(out).writerows([["Name", "Phone", "Email", "City"], [args["name"], args.get("phone") or "", args.get("email") or "", args.get("city") or ""]])
        sheet_b64 = base64.b64encode(out.getvalue().encode("utf-8")).decode("ascii")
        kept = self.store.file_put(token, tenant_id, "typed lead.csv", "text/csv", "sheet", sheet_b64)
        turn = FileTurn(self.store, self.tools, self.lead_sources)
        return turn._lead_list(token, tenant_id, uuid.UUID(str(kept["file_id"])), f"{args['name']} (typed)", "sheet", sheet_b64, message_id=message_id, conversation_id=conversation_id, language=language)

    def _example(self, token: str, tenant_id: uuid.UUID, message_id: uuid.UUID, conversation_id: uuid.UUID | None, language: Language) -> tuple[str, dict[str, Any] | None]:
        status = self._read(tenant_id, token, "example-data.example_status", message_id)
        counts = status.get("counts") if isinstance(status, dict) else None
        total = sum(int(v or 0) for v in counts.values() if isinstance(v, int)) if isinstance(counts, dict) else 0
        if not (isinstance(status, dict) and status.get("loaded")) or not total:
            return w("no_example", language), None
        summary = f"Remove the example data ({total} example rows; your own data stays)"
        plan = self._plan(token, tenant_id, message_id, conversation_id, summary, {"tool": "example-data.example_remove", "summary": summary, "undoable": False, "call": {"path": {}}},
                          sensitive="deleting", owner_only=True)
        return w("offer", language, summary=summary), card_of_plan(plan)
