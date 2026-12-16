"""The words of the setup, secure-box and "can't do" cards in the language of the chat (9 Dec 2026): titles, steps, portal steps, the labels of what can be copied, and the name of the screen a card links to.

DRAFT te / hi / kn: written on 9 Dec 2026, no native speaker has read them. Where the web has a reviewed word for a screen or a button (apps/web/i18n/strings/app.json: nav.item.*, settings.tab.*, bv.work.setup.test.*, asst.hear) the same
word is used here. Telugu is the spoken kind with English business words (docs: Telugu wording rule).

The cards are made in English by `setups.py`, `routed.py` and `service.py`; `localize_card` swaps each English sentence for its translation by exact text, so a sentence with no translation stays English (never half a sentence)
and the card builders stay as they are. A sentence a person's own data makes (a lead address, a code, the Gmail steps read from the lead-sources service) is not touched. tests/test_setup_words.py fails when a
sentence in `setups.py` has no translation here.
"""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any

Row = dict[str, str]


def _r(te: str, hi: str, kn: str) -> Row:
    return {"te": te, "hi": hi, "kn": kn}


# the parts of a screen's name ("Settings -> Members" is two parts)
PARTS: dict[str, Row] = {
    "Lead sources": _r("లీడ్ సోర్సులు", "लीड के स्रोत", "ಲೀಡ್ ಮೂಲಗಳು"),
    "Settings": _r("సెట్టింగ్స్", "सेटिंग्स", "ಸೆಟ್ಟಿಂಗ್ಸ್"),
    "Members": _r("సభ్యులు", "सदस्य", "ಸದಸ್ಯರು"),
    "Team": _r("టీమ్", "टीम", "ಟೀಮ್"),
    "AI assistant": _r("AI అసిస్టెంట్", "AI असिस्टेंट", "AI ಅಸಿಸ್ಟೆಂಟ್"),
    "Lead Desk": _r("లీడ్ డెస్క్", "लीड डेस्क", "ಲೀಡ್ ಡೆಸ್ಕ್"),
    "Rules": _r("నియమాలు", "नियम", "ನಿಯಮಗಳು"),
    "Google Sheet": _r("Google షీట్", "गूगल शीट", "ಗೂಗಲ್ ಶೀಟ್"),
    "Plans": _r("ప్లాన్‌లు", "प्लान", "ಪ್ಲಾನ್‌ಗಳು"),
    "Data": _r("డేటా", "डेटा", "ಡೇಟಾ"),
    "Privacy": _r("ప్రైవసీ", "प्राइवेसी", "ಪ್ರೈವೆಸಿ"),
    "Catalogue": _r("క్యాటలాగ్", "कैटलॉग", "ಕ್ಯಾಟಲಾಗ್"),
    "About my business": _r("నా వ్యాపారం గురించి", "मेरे व्यापार के बारे में", "ನನ್ನ ವ್ಯಾಪಾರದ ಬಗ್ಗೆ"),
    "Enquiries": _r("ఎంక్వయిరీలు", "इन्क्वायरी", "ಎನ್‌ಕ್ವೈರಿಗಳು"),
    "Orders": _r("ఆర్డర్లు", "ऑर्डर", "ಆರ್ಡರ್‌ಗಳು"),
    "Follow-ups": _r("ఫాలో-అప్‌లు", "फ़ॉलो-अप", "ಫಾಲೋ-ಅಪ್‌ಗಳು"),
}

SENTENCES: dict[str, Row] = {
    # titles
    "Connect IndiaMART with your own key": _r("మీ సొంత కీతో IndiaMART కనెక్ట్ చేయండి", "अपनी खुद की कुंजी से IndiaMART जोड़ें", "ನಿಮ್ಮದೇ ಕೀಯಿಂದ IndiaMART ಕನೆಕ್ಟ್ ಮಾಡಿ"),
    "Get your portal lead e-mails here": _r("పోర్టల్ లీడ్ ఇ-మెయిల్స్ ఇక్కడికి వచ్చేలా చేయండి", "पोर्टल की लीड ई-मेल यहाँ पाएँ", "ಪೋರ್ಟಲ್ ಲೀಡ್ ಇ-ಮೇಲ್‌ಗಳು ಇಲ್ಲಿಗೆ ಬರುವಂತೆ ಮಾಡಿ"),
    "A lead form for your website": _r("మీ వెబ్‌సైట్ కోసం లీడ్ ఫారం", "आपकी वेबसाइट के लिए लीड फ़ॉर्म", "ನಿಮ್ಮ ವೆಬ್‌ಸೈಟ್‌ಗೆ ಲೀಡ್ ಫಾರ್ಮ್"),
    "Invite your team": _r("మీ టీమ్‌ని ఇన్వైట్ చేయండి", "अपनी टीम को बुलाएँ", "ನಿಮ್ಮ ಟೀಮ್ ಅನ್ನು ಆಹ್ವಾನಿಸಿ"),
    "Your assistant's voice and language": _r("మీ అసిస్టెంట్ వాయిస్, భాష", "आपके असिस्टेंट की आवाज़ और भाषा", "ನಿಮ್ಮ ಅಸಿಸ್ಟೆಂಟ್‌ನ ಧ್ವನಿ ಮತ್ತು ಭಾಷೆ"),
    "Follow-up rules": _r("ఫాలో-అప్ నియమాలు", "फ़ॉलो-अप नियम", "ಫಾಲೋ-ಅಪ್ ನಿಯಮಗಳು"),
    "Leads from a Google Sheet": _r("Google షీట్ నుంచి లీడ్‌లు", "गूगल शीट से लीड", "ಗೂಗಲ್ ಶೀಟ್‌ನಿಂದ ಲೀಡ್‌ಗಳು"),
    "your own IndiaMART key": _r("మీ సొంత IndiaMART కీ", "आपकी अपनी IndiaMART कुंजी", "ನಿಮ್ಮದೇ IndiaMART ಕೀ"),
    # the secure box
    "Your IndiaMART CRM key": _r("మీ IndiaMART CRM కీ", "आपकी IndiaMART CRM कुंजी", "ನಿಮ್ಮ IndiaMART CRM ಕೀ"),
    "IndiaMART Lead Manager -> Settings -> CRM key (Import/Export Leads)": _r("IndiaMART Lead Manager -> సెట్టింగ్స్ -> CRM కీ (Import/Export Leads)", "IndiaMART Lead Manager -> सेटिंग्स -> CRM कुंजी (Import/Export Leads)", "IndiaMART Lead Manager -> ಸೆಟ್ಟಿಂಗ್ಸ್ -> CRM ಕೀ (Import/Export Leads)"),
    # steps
    "Open IndiaMART Lead Manager on a computer.": _r("కంప్యూటర్‌లో IndiaMART Lead Manager ఓపెన్ చేయండి.", "कंप्यूटर पर IndiaMART Lead Manager खोलें।", "ಕಂಪ್ಯೂಟರ್‌ನಲ್ಲಿ IndiaMART Lead Manager ತೆರೆಯಿರಿ."),
    "Go to Settings, then 'CRM key' (Import/Export Leads), and copy the key.": _r("సెట్టింగ్స్‌లోకి వెళ్లి, 'CRM కీ' (Import/Export Leads) దగ్గర ఉన్న కీని కాపీ చేయండి.", "सेटिंग्स में जाएँ, फिर 'CRM कुंजी' (Import/Export Leads) खोलकर कुंजी कॉपी करें।", "ಸೆಟ್ಟಿಂಗ್ಸ್‌ಗೆ ಹೋಗಿ, 'CRM ಕೀ' (Import/Export Leads) ನಲ್ಲಿರುವ ಕೀಯನ್ನು ಕಾಪಿ ಮಾಡಿ."),
    "Paste it in the box below. It goes straight to a locked store; nobody sees it again.": _r("కింద ఉన్న బాక్స్‌లో పేస్ట్ చేయండి. అది నేరుగా తాళం వేసిన స్టోర్‌కి వెళ్తుంది; ఇంకెవరికీ కనిపించదు.", "इसे नीचे के बॉक्स में पेस्ट करें। यह सीधे ताले वाले स्टोर में जाती है; दोबारा किसी को नहीं दिखती।", "ಕೆಳಗಿನ ಬಾಕ್ಸ್‌ನಲ್ಲಿ ಪೇಸ್ಟ್ ಮಾಡಿ. ಇದು ನೇರವಾಗಿ ಬೀಗ ಹಾಕಿದ ಸ್ಟೋರ್‌ಗೆ ಹೋಗುತ್ತದೆ; ಯಾರಿಗೂ ಮತ್ತೆ ಕಾಣಿಸುವುದಿಲ್ಲ."),
    "Press 'Pull now' to check it.": _r("'ఇప్పుడే తీసుకురండి' నొక్కి చెక్ చేయండి.", "'अभी लाएँ' दबाकर जाँच लें।", "'ಈಗಲೇ ತನ್ನಿ' ಒತ್ತಿ ಪರಿಶೀಲಿಸಿ."),
    "Copy the form code below into any page of your website (it is plain HTML: no script).": _r("కింద ఉన్న ఫారం కోడ్‌ని మీ వెబ్‌సైట్‌లో ఏ పేజీలోనైనా పెట్టండి (ఇది సాదా HTML; స్క్రిప్ట్ లేదు).", "नीचे का फ़ॉर्म कोड अपनी वेबसाइट के किसी भी पेज में लगाएँ (यह सादा HTML है; स्क्रिप्ट नहीं)।", "ಕೆಳಗಿನ ಫಾರ್ಮ್ ಕೋಡ್ ಅನ್ನು ನಿಮ್ಮ ವೆಬ್‌ಸೈಟ್‌ನ ಯಾವುದೇ ಪುಟದಲ್ಲಿ ಹಾಕಿ (ಇದು ಸಾದಾ HTML; ಸ್ಕ್ರಿಪ್ಟ್ ಇಲ್ಲ)."),
    "No website? Share the form link instead: it opens a ready form.": _r("వెబ్‌సైట్ లేదా? అయితే ఫారం లింక్ షేర్ చేయండి; అది రెడీ ఫారం ఓపెన్ చేస్తుంది.", "वेबसाइट नहीं है? तो फ़ॉर्म का लिंक शेयर करें; वह तैयार फ़ॉर्म खोलता है।", "ವೆಬ್‌ಸೈಟ್ ಇಲ್ಲವೇ? ಹಾಗಿದ್ದರೆ ಫಾರ್ಮ್ ಲಿಂಕ್ ಶೇರ್ ಮಾಡಿ; ಅದು ಸಿದ್ಧ ಫಾರ್ಮ್ ತೆರೆಯುತ್ತದೆ."),
    "Fill the form once yourself, then press 'Check'.": _r("ఫారం ఒకసారి మీరే నింపి, తర్వాత 'చెక్' నొక్కండి.", "फ़ॉर्म एक बार खुद भरें, फिर 'जाँचें' दबाएँ।", "ಫಾರ್ಮ್ ಒಮ್ಮೆ ನೀವೇ ತುಂಬಿ, ನಂತರ 'ಚೆಕ್' ಒತ್ತಿ."),
    "Open Team.": _r("టీమ్ ఓపెన్ చేయండి.", "टीम खोलें।", "ಟೀಮ್ ತೆರೆಯಿರಿ."),
    "Press 'Make an invitation code' and choose their role (Admin, Sales or Viewer).": _r("'కోడ్ తయారు చేయండి' నొక్కి, వారి రోల్ ఎంచుకోండి (అడ్మిన్, సేల్స్ లేదా చూసేవారు).", "'न्योते का कोड बनाएँ' दबाएँ और उसकी भूमिका चुनें (एडमिन, सेल्स या देखने वाला)।", "'ಆಹ್ವಾನ ಕೋಡ್ ಮಾಡಿ' ಒತ್ತಿ, ಅವರ ಪಾತ್ರ ಆರಿಸಿ (ಅಡ್ಮಿನ್, ಸೇಲ್ಸ್ ಅಥವಾ ನೋಡುವವರು)."),
    "Give the one-time code to the person yourself. They sign in, type the code and join.": _r("ఒక్కసారే పనిచేసే కోడ్‌ని మీరే ఆ వ్యక్తికి ఇవ్వండి. వాళ్ళు సైన్ ఇన్ అయ్యి, కోడ్ టైప్ చేసి చేరతారు.", "एक बार चलने वाला कोड उस व्यक्ति को खुद दें। वह साइन इन करके कोड लिखता है और जुड़ जाता है।", "ಒಮ್ಮೆ ಮಾತ್ರ ಕೆಲಸ ಮಾಡುವ ಕೋಡ್ ಅನ್ನು ನೀವೇ ಆ ವ್ಯಕ್ತಿಗೆ ಕೊಡಿ. ಅವರು ಸೈನ್ ಇನ್ ಆಗಿ ಕೋಡ್ ಬರೆದು ಸೇರುತ್ತಾರೆ."),
    "Open Settings -> AI assistant.": _r("సెట్టింగ్స్ -> AI అసిస్టెంట్ ఓపెన్ చేయండి.", "सेटिंग्स -> AI असिस्टेंट खोलें।", "ಸೆಟ್ಟಿಂಗ್ಸ್ -> AI ಅಸಿಸ್ಟೆಂಟ್ ತೆರೆಯಿರಿ."),
    "Pick the main language and the voice; press 'Hear it' to listen.": _r("ముఖ్య భాష, వాయిస్ ఎంచుకోండి; వినడానికి 'వినండి' నొక్కండి.", "मुख्य भाषा और आवाज़ चुनें; सुनने के लिए 'सुनें' दबाएँ।", "ಮುಖ್ಯ ಭಾಷೆ ಮತ್ತು ಧ್ವನಿ ಆರಿಸಿ; ಕೇಳಲು 'ಕೇಳಿ' ಒತ್ತಿ."),
    "Save (your second sign-in step is asked).": _r("సేవ్ చేయండి (మీ రెండో సైన్-ఇన్ స్టెప్ అడుగుతాం).", "सेव करें (आपसे दूसरा साइन-इन स्टेप माँगा जाएगा)।", "ಸೇವ್ ಮಾಡಿ (ನಿಮ್ಮ ಎರಡನೇ ಸೈನ್-ಇನ್ ಹಂತ ಕೇಳಲಾಗುತ್ತದೆ)."),
    "Open Lead Desk -> Rules.": _r("లీడ్ డెస్క్ -> నియమాలు ఓపెన్ చేయండి.", "लीड डेस्क -> नियम खोलें।", "ಲೀಡ್ ಡೆಸ್ಕ್ -> ನಿಯಮಗಳು ತೆರೆಯಿರಿ."),
    "Choose the lead source and 'call within N minutes' (calling hours apply).": _r("లీడ్ సోర్స్, 'N నిమిషాల్లో కాల్' ఎంచుకోండి (కాల్ చేసే టైమ్ వర్తిస్తుంది).", "लीड का स्रोत और 'N मिनट में कॉल' चुनें (कॉल का समय लागू रहेगा)।", "ಲೀಡ್ ಮೂಲ ಮತ್ತು 'N ನಿಮಿಷಗಳಲ್ಲಿ ಕರೆ' ಆರಿಸಿ (ಕರೆ ಮಾಡುವ ಸಮಯ ಅನ್ವಯಿಸುತ್ತದೆ)."),
    "Approve once (your second sign-in step is asked).": _r("ఒకసారి ఓకే చేయండి (మీ రెండో సైన్-ఇన్ స్టెప్ అడుగుతాం).", "एक बार मंज़ूर करें (आपसे दूसरा साइन-इन स्टेप माँगा जाएगा)।", "ಒಮ್ಮೆ ಒಪ್ಪಿಗೆ ನೀಡಿ (ನಿಮ್ಮ ಎರಡನೇ ಸೈನ್-ಇನ್ ಹಂತ ಕೇಳಲಾಗುತ್ತದೆ)."),
    "Open Lead sources -> Google Sheet.": _r("లీడ్ సోర్సులు -> Google షీట్ ఓపెన్ చేయండి.", "लीड के स्रोत -> गूगल शीट खोलें।", "ಲೀಡ್ ಮೂಲಗಳು -> ಗೂಗಲ್ ಶೀಟ್ ತೆರೆಯಿರಿ."),
    "Share your sheet as 'anyone with the link can view' and paste the link.": _r("మీ షీట్‌ని 'లింక్ ఉన్న ఎవరైనా చూడొచ్చు' అని షేర్ చేసి, లింక్ పేస్ట్ చేయండి.", "अपनी शीट को 'लिंक वाला कोई भी देख सकता है' के रूप में शेयर करें और लिंक पेस्ट करें।", "ನಿಮ್ಮ ಶೀಟ್ ಅನ್ನು 'ಲಿಂಕ್ ಇರುವ ಯಾರಾದರೂ ನೋಡಬಹುದು' ಎಂದು ಶೇರ್ ಮಾಡಿ ಮತ್ತು ಲಿಂಕ್ ಪೇಸ್ಟ್ ಮಾಡಿ."),
    "Match the columns once; new rows become leads every 15 minutes.": _r("కాలమ్స్ ఒకసారి మ్యాచ్ చేయండి; కొత్త లైన్లు ప్రతి 15 నిమిషాలకు లీడ్‌లు అవుతాయి.", "कॉलम एक बार मिला दें; नई पंक्तियाँ हर 15 मिनट में लीड बन जाती हैं।", "ಕಾಲಮ್‌ಗಳನ್ನು ಒಮ್ಮೆ ಹೊಂದಿಸಿ; ಹೊಸ ಸಾಲುಗಳು ಪ್ರತಿ 15 ನಿಮಿಷಕ್ಕೆ ಲೀಡ್‌ಗಳಾಗುತ್ತವೆ."),
    # the e-mail forwarding card (its middle steps, the Gmail rule, come from the lead-sources service and stay as they are)
    "Copy your lead address below and set it as the lead e-mail in your portal account.": _r("కింద ఉన్న మీ లీడ్ అడ్రస్ కాపీ చేసి, మీ పోర్టల్ అకౌంట్‌లో లీడ్ ఇ-మెయిల్‌గా పెట్టండి.", "नीचे अपना लीड पता कॉपी करें और अपने पोर्टल अकाउंट में लीड ई-मेल के रूप में लगाएँ।", "ಕೆಳಗಿನ ನಿಮ್ಮ ಲೀಡ್ ವಿಳಾಸ ಕಾಪಿ ಮಾಡಿ, ನಿಮ್ಮ ಪೋರ್ಟಲ್ ಅಕೌಂಟ್‌ನಲ್ಲಿ ಲೀಡ್ ಇ-ಮೇಲ್ ಆಗಿ ಹೊಂದಿಸಿ."),
    "Then press 'Check' after the next lead e-mail.": _r("తర్వాత ఇంకో లీడ్ ఇ-మెయిల్ వచ్చాక 'చెక్' నొక్కండి.", "फिर अगली लीड ई-मेल आने के बाद 'जाँचें' दबाएँ।", "ನಂತರ ಮುಂದಿನ ಲೀಡ್ ಇ-ಮೇಲ್ ಬಂದ ಮೇಲೆ 'ಚೆಕ್' ಒತ್ತಿ."),
    # what can be copied
    "Your lead address": _r("మీ లీడ్ అడ్రస్", "आपका लीड पता", "ನಿಮ್ಮ ಲೀಡ್ ವಿಳಾಸ"),
    "Gmail's confirmation code": _r("Gmail కన్ఫర్మేషన్ కోడ్", "Gmail का पुष्टि कोड", "Gmail ಖಚಿತಪಡಿಸುವ ಕೋಡ್"),
    "The form code": _r("ఫారం కోడ్", "फ़ॉर्म कोड", "ಫಾರ್ಮ್ ಕೋಡ್"),
    "The form link (no website needed)": _r("ఫారం లింక్ (వెబ్‌సైట్ అవసరం లేదు)", "फ़ॉर्म का लिंक (वेबसाइट ज़रूरी नहीं)", "ಫಾರ್ಮ್ ಲಿಂಕ್ (ವೆಬ್‌ಸೈಟ್ ಬೇಡ)"),
    "For your developer: the webhook address": _r("మీ డెవలపర్ కోసం: వెబ్‌హుక్ అడ్రస్", "आपके डेवलपर के लिए: वेबहुक पता", "ನಿಮ್ಮ ಡೆವಲಪರ್‌ಗೆ: ವೆಬ್‌ಹುಕ್ ವಿಳಾಸ"),
    # portals
    "IndiaMART e-mail": _r("IndiaMART ఇ-మెయిల్", "IndiaMART ई-मेल", "IndiaMART ಇ-ಮೇಲ್"),
    "In JustDial's 'Business' app or site, open Settings -> Lead e-mails and add the address above.": _r("JustDial 'Business' యాప్ లేదా సైట్‌లో సెట్టింగ్స్ -> లీడ్ ఇ-మెయిల్స్ ఓపెన్ చేసి పైన ఉన్న అడ్రస్ యాడ్ చేయండి.", "JustDial के 'Business' ऐप या साइट पर सेटिंग्स -> लीड ई-मेल खोलकर ऊपर का पता जोड़ें।", "JustDial 'Business' ಆ್ಯಪ್ ಅಥವಾ ಸೈಟ್‌ನಲ್ಲಿ ಸೆಟ್ಟಿಂಗ್ಸ್ -> ಲೀಡ್ ಇ-ಮೇಲ್‌ಗಳು ತೆರೆದು ಮೇಲಿನ ವಿಳಾಸ ಸೇರಿಸಿ."),
    "IndiaMART sends each enquiry by e-mail: add the address above as a lead e-mail in your IndiaMART settings, or make the Gmail rule below once (or connect your IndiaMART key instead).": _r("IndiaMART ప్రతి ఎంక్వయిరీని ఇ-మెయిల్‌లో పంపుతుంది: పైన ఉన్న అడ్రస్‌ని మీ IndiaMART సెట్టింగ్స్‌లో లీడ్ ఇ-మెయిల్‌గా యాడ్ చేయండి, లేదా కింద ఉన్న Gmail రూల్ ఒకసారి పెట్టండి (లేదా బదులుగా మీ IndiaMART కీ కనెక్ట్ చేయండి).", "IndiaMART हर इन्क्वायरी ई-मेल से भेजता है: ऊपर का पता अपनी IndiaMART सेटिंग्स में लीड ई-मेल के रूप में जोड़ें, या नीचे का Gmail नियम एक बार बनाएँ (या इसके बजाय अपनी IndiaMART कुंजी जोड़ें)।", "IndiaMART ಪ್ರತಿ ವಿಚಾರಣೆಯನ್ನು ಇ-ಮೇಲ್‌ನಲ್ಲಿ ಕಳುಹಿಸುತ್ತದೆ: ಮೇಲಿನ ವಿಳಾಸವನ್ನು ನಿಮ್ಮ IndiaMART ಸೆಟ್ಟಿಂಗ್ಸ್‌ನಲ್ಲಿ ಲೀಡ್ ಇ-ಮೇಲ್ ಆಗಿ ಸೇರಿಸಿ, ಅಥವಾ ಕೆಳಗಿನ Gmail ನಿಯಮ ಒಮ್ಮೆ ಮಾಡಿ (ಅಥವಾ ಬದಲಾಗಿ ನಿಮ್ಮ IndiaMART ಕೀ ಕನೆಕ್ಟ್ ಮಾಡಿ)."),
    "In 99acres, open My 99acres -> Responses -> e-mail settings and add the address above.": _r("99acresలో My 99acres -> Responses -> e-mail settings ఓపెన్ చేసి పైన ఉన్న అడ్రస్ యాడ్ చేయండి.", "99acres में My 99acres -> Responses -> e-mail settings खोलकर ऊपर का पता जोड़ें।", "99acresನಲ್ಲಿ My 99acres -> Responses -> e-mail settings ತೆರೆದು ಮೇಲಿನ ವಿಳಾಸ ಸೇರಿಸಿ."),
}
for _p in ("JustDial", "99acres"):   # the same sentence for the portals that mail a person's own Gmail
    SENTENCES[f"Only if {_p} mails your own Gmail: make the Gmail rule below once."] = _r(
        f"{_p} మీ సొంత Gmailకి మెయిల్ చేస్తేనే: కింద ఉన్న Gmail రూల్ ఒకసారి పెట్టండి.", f"सिर्फ़ अगर {_p} आपके अपने Gmail पर मेल भेजता है: नीचे का Gmail नियम एक बार बना लें।",
        f"{_p} ನಿಮ್ಮ ಸ್ವಂತ Gmailಗೆ ಮೇಲ್ ಕಳುಹಿಸಿದರೆ ಮಾತ್ರ: ಕೆಳಗಿನ Gmail ನಿಯಮ ಒಮ್ಮೆ ಮಾಡಿ.")
for _p, _what in (("MagicBricks", "lead"), ("Sulekha", "lead"), ("TradeIndia", "inquiry")):
    SENTENCES[f"Add the address above as the {_what} e-mail in your {_p} account, or make the Gmail rule below once."] = _r(
        f"పైన ఉన్న అడ్రస్‌ని మీ {_p} అకౌంట్‌లో {'లీడ్' if _what == 'lead' else 'ఎంక్వయిరీ'} ఇ-మెయిల్‌గా యాడ్ చేయండి, లేదా కింద ఉన్న Gmail రూల్ ఒకసారి పెట్టండి.",
        f"ऊपर का पता अपने {_p} अकाउंट में {'लीड' if _what == 'lead' else 'इन्क्वायरी'} ई-मेल के रूप में जोड़ें, या नीचे का Gmail नियम एक बार बनाएँ।",
        f"ಮೇಲಿನ ವಿಳಾಸವನ್ನು ನಿಮ್ಮ {_p} ಅಕೌಂಟ್‌ನಲ್ಲಿ {'ಲೀಡ್' if _what == 'lead' else 'ವಿಚಾರಣೆ'} ಇ-ಮೇಲ್ ಆಗಿ ಸೇರಿಸಿ, ಅಥವಾ ಕೆಳಗಿನ Gmail ನಿಯಮ ಒಮ್ಮೆ ಮಾಡಿ.")


def _say(text: Any, language: str) -> Any:
    if not isinstance(text, str) or language not in ("te", "hi", "kn"):
        return text
    row = SENTENCES.get(text)
    return row[language] if row else text


def screen_label(label: str, language: str) -> str:
    """"Settings -> Members" in the language: each part by its word; a part with no word stays as it is."""
    if language not in ("te", "hi", "kn"):
        return label
    return " -> ".join(PARTS[p][language] if p in PARTS else p for p in label.split(" -> "))


def localize_card(card: dict[str, Any] | None, language: str) -> dict[str, Any] | None:
    """The card with its fixed English sentences in the language of the chat (the card is changed in place and returned)."""
    if card is None or language not in ("te", "hi", "kn"):
        return card
    screen = card.get("screen")
    if isinstance(screen, dict) and isinstance(screen.get("label"), str):
        card["screen"] = {**screen, "label": screen_label(screen["label"], language)}
    kind = card.get("kind")
    if kind == "setup":
        card["title"] = _say(card.get("title"), language)
        card["steps"] = [_say(s, language) for s in card.get("steps") or []]
        card["copy"] = [{**c, "label": _say(c.get("label"), language)} if isinstance(c, dict) else c for c in card.get("copy") or []]
        card["portals"] = [{**p, "name": _say(p.get("name"), language), "steps": [_say(s, language) for s in p.get("steps") or []]} if isinstance(p, dict) else p for p in card.get("portals") or []]
    elif kind == "secret":
        card["title"], card["hint"] = _say(card.get("title"), language), _say(card.get("hint"), language)
    elif kind == "cant_do":
        card["what"] = _say(card.get("what"), language)
    return card
