"""What kind of turn is this? (job EA, the conversational assistant.) THE ROUTER DECIDES; the client never says "Ask" or "Do it".

Four kinds: `smalltalk` (a greeting, a feeling, thanks, a joke), `general` (help from general knowledge: write, translate, explain, advise), `business` (a question about THIS business's records: the
tool path, with sources) and `action` (do something to people: call, message, remind; the task planner, then the owner's yes).

Rules in code, no model call, no clock, no randomness (the same words give the same kind, so a test can pin each example). Order, first match wins:
  0. a request to FIND NEW businesses ("find new retailers in Jayanagar", "జయనగర్‌లో కొత్త రీటైలర్లను వెతకండి"; app/lead_finder/intent.py `is_find_request`) -> action, reason `find_new_customers` (the Lead Finder's
     plan card, app/turns/lead_finder.py; a business without the Lead Finder, such as a school, is decided again without this rule);
  1. an OUTREACH verb at the start of the message (call, phone, message, WhatsApp, remind, follow up with ...) or, in Telugu, Hindi and Kannada, a channel word together with a "do/send" verb -> action;
  2. a short greeting, feeling, thanks or joke -> smalltalk;
  3. a word about the business's own records (enquiry, lead, customer, quote, order, due, stock, today, how many ...) -> business;
  4. a general-help verb or question word (write, translate, explain, how do I, what is ...) -> general;
  5. a short follow-up ("and yesterday?", "make it shorter") continues the kind of the turn before it;
  6. nothing matched: a message in an Indian script or naming someone (a capitalised word that does not start the sentence, a number) is `business` (the cited path is the safe one: it can say "no record");
     plain English with no names is `general`.
A business word beats a general verb: "write a follow-up for Ramesh" is the follow-up draft tool, not a poem. The lists are data below, one per language, and every entry is pinned by a test.

Matching: lower-cased, NFC, zero-width joiners removed. A Latin word matches at a word start ("lead" finds "leads"); a word ending in `$` must end there; an Indian-language word matches anywhere inside a word
(those languages put endings on the word)."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

from app.lead_finder.intent import is_find_request
from app.text_rules import hindi_spellings

Kind = Literal["smalltalk", "general", "business", "action"]
KINDS: tuple[Kind, ...] = ("smalltalk", "general", "business", "action")

_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿"))
SMALLTALK_WORDS = 8   # a longer message is never "just small talk"
FOLLOW_UP_WORDS = 6   # a message this short, with no other signal, continues the turn before it

# ---- 1. action: a verb of reaching people at the START of the message (after "please", "can you" ...)
_POLITE = r"(?:(?:please|pls|kindly|can you|could you|would you|will you|i want you to|i need you to|go and|just|now|also|then|and)\s+)*"
_NOT_NOUN = r"(?!\s+(?:from|history|log|logs|count|volume|rate|rates|is|was|are|were|me|us|back)\b)"   # "message from Ramesh", "call log" are not instructions
# Tenglish instructions ("Ravi ki call cheyyi", "customers ki message pampu")
_ACTION_TENGLISH = re.compile(r"\b(?:call|phone|message|whatsapp|msg)\s+(?:cheyyi|cheyandi|cheyyandi|chey|pettu|pettandi|pampu|pampandi|pamp)\b")
_ACTION_START = re.compile(
    rf"^{_POLITE}(?:call|phone|ring|whatsapp|message|text|ping|remind|follow[ -]?up(?: with| on)?|reach out(?: to)?|send (?:a |the )?(?:message|whatsapp|reminder)s?)\b{_NOT_NOUN}"
)
# "WhatsApp chats दिखाइए", "whatsapp settings": words about WhatsApp itself, not "send a WhatsApp to somebody" (9 Dec 2026)
_ABOUT_WHATSAPP = re.compile(rf"^{_POLITE}whatsapp\s+(?:chats?|messages|templates?|settings?|connection|account|status)\b(?!\s*[:,])")
# "send Kalyani: how are you?", "text Ravi, call me back" (owner, 14 Nov 2026): a send verb, one to four words for the person, then a colon or a comma and the words to send. The words after it may sound like
# anything (a greeting is exactly what is being sent), so this rule comes before small talk.
_ACTION_SEND = re.compile(rf"^{_POLITE}(?:send|text|whatsapp|message|msg)\s+(?!(?:me|us|a|an|the|my|our)\b)[^\s:,]+(?:\s+[^\s:,]+){{0,3}}\s*[:,]\s*\S")
# "send me: test", "WhatsApp me: hello", "send a message to my number: hi" (owner, 14 Nov 2026): the owner messages THEMSELF (their own number from the profile). "send me the price list" is not this: it asks the business for
# something, it has no colon with the words to send.
_ACTION_SELF = re.compile(
    rf"^{_POLITE}(?:(?:send|text|whatsapp|message|msg|ping)\s+(?:me|myself)\b(?:\s+(?:a|an|the)?\s*(?:whatsapp|message|text|msg)s?)?\s*[:,]\s*\S"
    r"|send\s+(?:a\s+|the\s+)?(?:whatsapp|message|msg|text)?\s*to\s+(?:me|myself|my\s+(?:own\s+)?(?:number|phone|whatsapp|mobile))\s*[:,]\s*\S)"
)
_SELF_INDIAN = ("నాకు", "నాకే", "నన్ను", "मुझे", "मुझको", "ನನಗೆ", "ನನ್ನ ನಂಬರ್", "मेरे नंबर", "నా నంబర్", "నా నెంబర్")
_SEND_INDIAN = ("పంపు", "పంపండి", "పంపించు", "పంపిస్తావా", "भेज", "ಕಳುಹಿಸ", "ಕಳಿಸ")
# "send kalyani a whatsapp", "send Anitha Hegde a message", "message Ravi on whatsapp" (owner, 14 Nov 2026): a send verb, one to three words for the person, then the thing sent. Not "me"/"us"/"a quote".
_ACTION_SEND_TO = re.compile(rf"^{_POLITE}send\s+(?!(?:me|us|a|an|the|my|our|it|this|that|them)\b)[^\s:,]+(?:\s+[^\s:,]+){{0,2}}\s+(?:a |the )?(?:whatsapp|message|msg|text|reminder)s?\b")
# "ask Ravi if he is interested in the 2BHK and wants a site visit", "find out from Anita whether she got the sarees" (owner, 14 Nov 2026): find something out FROM a named person = a call plan.
_ACTION_ASK = re.compile(rf"^{_POLITE}(?:ask|check with|find out from|find out with|get in touch with)\s+(?!(?:me|us|you|my|our|the|a|an|how|what|why|when|where|who|which)\b)[^\s:,?]+(?:\s+[^\s:,?]+){{0,3}}\s+(?:if|whether|about|how|what|when|why|to|for)\b")
# "start a campaign for the new silk collection", "launch an offer campaign to my customers" (owner, 14 Nov 2026): a NEW campaign is a group message plan (audience with consent, the words, WhatsApp and/or calls,
# the schedule): the task planner makes it and the owner sees the plan card. Naming an existing campaign to pause or cancel is the work router's.
_ACTION_CAMPAIGN = re.compile(rf"^{_POLITE}(?:start|launch|run|create|make|begin|do|send out)\s+(?:a |an |the |my |our )?(?:new |festival |offer |diwali |promotional |marketing )*campaign\b\s+(?:for|about|to|on|with|of)\b")
# "ask <name> ..." in Telugu, Hindi and Kannada (owner, 14 Nov 2026, eval #24): find something out FROM a person is a call plan
_ASK_INDIAN = ("అడగండి", "అడుగు", "అడిగి", "पूछो", "पूछिए", "पूछें", "ಕೇಳಿ", "ಕೇಳು")
# the channel words and the "do it" verbs of the other languages: a message with BOTH is an instruction to reach people
_ACTION_CHANNEL = {
    "te": ("కాల్", "ఫోన్", "ఫోను", "మెసేజ్", "వాట్సాప్", "గుర్తు చేయ", "గుర్తుచేయ"),
    "hi": ("कॉल", "फोन", "मैसेज", "व्हाट्सऐप", "व्हाट्सएप", "याद दिला"),
    "kn": ("ಕಾಲ್", "ಕರೆ", "ಫೋನ್", "ಮೆಸೇಜ್", "ವಾಟ್ಸಾಪ್", "ನೆನಪಿಸ"),
}
_ACTION_DO = {
    "te": ("చేయ", "చెయ్", "చేసి", "చేస్తా", "చేద్దాం", "పంపు", "పంపండి", "చేసెయ్"),
    "hi": ("कर", "भेज", "दिला", "करो", "कीजिए"),
    "kn": ("ಮಾಡಿ", "ಮಾಡು", "ಕಳುಹಿಸಿ", "ಕಳುಹಿಸು"),
}
# "WhatsApp" is usually typed in English letters inside the sentence ("रवि को WhatsApp करें", the app's own button text): an order only when the "do / send" verb follows it directly, so
# "WhatsApp कनेक्ट करें" (a setting) is not one (8 Dec 2026)
_ACTION_WHATSAPP = re.compile(
    r"whatsapp\s*(?:(?:पर|पे)\s+)?(?:करें|करो|करिए|करिये|कीजिए|कीजिये|कर\s+(?:दो|दें|दीजिए)|भेज)"
    r"|whatsapp\s*(?:లో\s+)?(?:చేయండి|చేయి|చెయ్|చెయ్యండి|చేసెయ్|పంపు|పంపండి|పంపించ)"
    r"|whatsapp\s*(?:ನಲ್ಲಿ\s+)?(?:ಮಾಡಿ|ಮಾಡು|ಕಳುಹಿಸ|ಕಳಿಸ)"
)
# a question about a call or a message is not an instruction ("how many calls today?"). Owner bug 31 Oct 2026: "ఈ రోజు ఎన్ని విచారణలు వచ్చాయి, నేను ఎవరికి ముందు కాల్ చేయాలి" (how many enquiries came today, who should I call
# first) was read as "call" + "do" and became a plan to approve: only an explicit request to reach people is an action, a question never is.
_ACTION_NOT = re.compile(
    r"\b(how many|how much|which|who|whom|what|when|why|where|show|list|count|did|have|has|was|were|should i|shall i|do i|need to call|whom to|who to"
    r"|enni|entha|enta|evaru|evariki|evarini|ekkada|eppudu|enduku|emiti|emi|ye|ela|kitne|kitni|kaun|kisko|kise|kab|kahan|kyun|kaise|kya|yaar[ui]|yaarige|eshtu|yavaga|yelli)\b|\?\s*$|\?"
)
# the same in the scripts (an Indian-language word matches anywhere inside a word): a question word, a question mark, or "should I/we do it" (the -ā ending, "चाहिए", "करूँ", "ಮಾಡಬೇಕು")
_QUESTION_INDIAN = (
    "?", "？",
    "ఎన్ని", "ఎంత", "ఎవరు", "ఎవరి", "ఎవరు", "ఎవరిని", "ఎప్పుడు", "ఎక్కడ", "ఏమి", "ఏం ", "ఏది", "ఏవి", "ఎలా", "ఎందుకు", "ఏంటి", "ఏ ", "ఎంతమంది", "చేయాలా", "పంపాలా", "చేయవచ్చా", "చేయమంటారా", "చేయనా", "పంపనా",
    "कितने", "कितनी", "कितना", "कौन", "किसे", "किसको", "किसकी", "किसका", "कब", "कहाँ", "कहां", "क्यों", "कैसे", "क्या", "कौन सा", "कौन सी", "चाहिए", "करूँ", "करूं", "करें क्या", "भेजूँ", "भेजूं", "करना है",
    "ಎಷ್ಟು", "ಯಾರು", "ಯಾರಿಗೆ", "ಯಾರನ್ನು", "ಯಾವಾಗ", "ಯಾವ", "ಎಲ್ಲಿ", "ಏನು", "ಹೇಗೆ", "ಯಾಕೆ", "ಏಕೆ", "ಮಾಡಬೇಕು", "ಮಾಡಲಾ", "ಕಳುಹಿಸಲಾ",
)

# ---- 2. small talk
_SMALLTALK_LATIN = (
    r"^(?:hi+|hello+|hey+|hola|namaste|namaskaram|namaskar|namaskara|vanakkam|good (?:morning|afternoon|evening|night)|gm|gn)\b",
    r"\bhow are you\b", r"\bhow('s| is) it going\b", r"\bwhat'?s up\b", r"\bhow('s| is) your day\b", r"\bwho are you\b", r"\bwhat'?s your name\b",
    r"^(?:ok(?:ay)? )?(?:thanks|thank you|thx|ty|cheers)\b", r"^(?:bye|good ?bye|see you|ttyl|take care)\b", r"^(?:lol|haha+|hehe+|nice|cool|great|awesome|wow)\b",
    r"\btell me a joke\b", r"^joke\b", r"\bi(?:'m| am)\s+(?:so |very |really |a bit )?(?:tired|happy|sad|stressed|bored|worried|excited|fine|good|great|angry|upset|sleepy|hungry)\b",
    r"\b(?:i feel|feeling)\s+(?:tired|low|sad|stressed|happy|bad)\b", r"\bhow do you do\b",
    r"\b(?:ela ?(?:unnaru|unnav)|bagunnara|baagunnara|baagunnava|bagunnava)\b",
    # Kannada and Hindi spoken to a recogniser that writes them in Latin letters ("Namaskara, Hegiddeeri?", 15 Nov: the speech-to-text of a Kannada greeting came back romanised, no word matched, the capital letter looked like a name, the turn went to the strong model: 2.7 s to the first word instead of 0.7 s)
    r"\b(?:h[ae]g+id+(?:e+r[iea]+|i+r[iea]+|a)|h[ae]g+ide|chenn?ag+id+(?:e+r[iea]+|i+r[iea]+|a)|chenn?ag+id+i?y[ae]|chenn?ag+ide|dh?anyav[aā]d(?:a|agalu)|kaise ho|kaisi ho|aap kaise hain|aap kaisi hain|kya haal)\b",
    # Tenglish feelings and chat ("chala tired ga undi", "bore kodutondi", "nenu happy ga unna", "em chestunnav", "bhojanam chesara")
    r"\b(?:tired|happy|sad|bored|sleepy|hungry|stressed|upset|busy)\s+ga\b", r"\bbore\s+kod", r"\b(?:nenu|nen)\s+(?:chala\s+)?(?:happy|tired|sad|bored|fine|good)\b",
    r"\bbhojanam\s+chesara\b", r"\btiffin\s+chesara\b", r"\bcoffee\s+tagara\b", r"\bnuvvu\s+ela\b", r"\bsubhodayam\b", r"\bsubha\s*ratri\b",
    r"\bmee\s+peru\b", r"\bnavvinchu\b", r"\bjoke\s+cheppu\b", r"\bkaise\s+ho\b", r"\bkya\s+haal\b", r"\bthak\s+gaya\b",
)
_SMALLTALK_INDIAN = (
    "నమస్కారం", "నమస్తే", "హలో", "హాయ్", "ఎలా ఉన్నారు", "ఎలా ఉన్నావు", "బాగున్నారా", "బాగున్నావా", "ధన్యవాదాలు", "థాంక్స్", "థాంక్యూ", "అలసిపోయా", "అలిసిపోయా", "జోక్ చెప్పు", "జోక్",
    "नमस्ते", "हेलो", "हैलो", "कैसे हो", "कैसी हो", "आप कैसे हैं", "आप कैसी हैं", "धन्यवाद", "शुक्रिया", "थैंक", "थक गया", "थक गई", "चुटकुला", "जोक सुना",
    "ನಮಸ್ಕಾರ", "ಹಲೋ", "ಹಾಯ್", "ಹೇಗಿದ್ದೀರಿ", "ಹೇಗಿದ್ದೀಯ", "ಧನ್ಯವಾದ", "ಥ್ಯಾಂಕ್ಸ್", "ಸುಸ್ತಾಗಿದೆ", "ಜೋಕ್",
    "வணக்கம்", "நன்றி", "எப்படி இருக்கிறீர்கள்", "നമസ്കാരം", "നന്ദി", "സുഖമാണോ",
    # feelings, food and everyday chat (te, hi, kn, ta, ml): the owner talking, not asking about the business
    "అలసిపోయాన", "అలిసిపోయాన", "అలసట", "బోర్ కొడ", "బోరు కొడ", "సంతోషంగా ఉన్నా", "బాధగా ఉంది", "ఆకలిగా", "నిద్ర వస్తోంది", "నిద్రగా", "కాఫీ తాగ", "టీ తాగ", "భోజనం చేశారా", "తిన్నారా", "తిన్నావా",
    "ఎలా ఉన్నావ్", "బాగున్నావా", "థాంక్యూ", "థాంక్ యూ", "శుభోదయం", "శుభ సాయంత్రం", "శుభరాత్రి", "గుడ్ మార్నింగ్", "గుడ్ నైట్", "గుడ్ ఈవినింగ్", "బాగున్నాను", "బాగున్నా", "నవ్వించ", "మీ పేరు", "ఎవరు మీరు",
    "ఎలా గడిచింది", "మీకు ఇష్టమైన", "కాఫీ తాగారా",
    "थकान", "थकी", "बोर हो", "खाना खा", "आपका नाम", "शुभ प्रभात", "गुड मॉर्निंग", "गुड नाइट", "कैसा रहा", "मज़ाक", "हंसाओ",
    "ಸುಸ್ತು", "ಬೇಜಾರು", "ಬೋರ್", "ಗುಡ್ ಮಾರ್ನಿಂಗ್", "ಊಟ ಆಯ್ತಾ", "ನಿಮ್ಮ ಹೆಸರು",
    "சோர்வாக", "காலை வணக்கம்", "என்ன செய்கிறீர்கள்", "உங்கள் பெயர்", "ക്ഷീണം", "എന്തു ചെയ്യുന്നു", "ശുഭ രാത്രി", "നിങ്ങളുടെ പേര്",
)

# "What are you doing?" to the assistant (23 Dec 2026) is small talk only when it is the WHOLE message, give or take a greeting or a filler word: "ರವಿಗೆ ಏನ್ ಮಾಡ್ತಿದ್ದೀರಾ?" (what are you doing for Ravi?) names somebody or
# something and stays on the records. Kannada: the second person only (ದ್ದೀ-), so "what is Ravi doing" (ದ್ದಾನೆ) never matches; Telugu and Hindi use the same respectful form for both, so there the name decides.
_DOING = re.compile(
    r"ಏನು?್?\s*ಮಾಡ(?:್ತಿದ್ದೀ|ುತ್ತಿದ್ದೀ|್ತಾ\s*ಇದ್ದೀ|ುತ್ತಾ\s*ಇದ್ದೀ)\S*"
    r"|ఏ(?:ం|మి|ంటి|మిటి)\s*చేస్తున్నా(?:వ్|వు|వా|వో|రు|రా|ం)\S*|\b(?:em|emi|enti)\s+chestunn\S*"
    r"|क्या\s+कर\s+रह[ेी]\S*"
)
_DOING_FILLERS = frozenset(
    "ನೀವು ನೀನು ನೀವ್ ನೀನ್ ಈಗ ಇವಾಗ ಸದ್ಯ ಇವತ್ತು ಇಂದು ಮತ್ತೆ ಸರಿ ರೀ ಹೇಳಿ ಹೇಳು ಅಲ್ಲಿ ಓಕೆ ಹಾಯ್ ಹಲೋ ನಮಸ್ಕಾರ ನಮಸ್ತೆ "
    "నువ్వు నువ్ నీవు మీరు ఇప్పుడు ఇపుడు ప్రస్తుతం ఈరోజు ఈ రోజు ఇంకా మరి సరే అయితే అండి అండీ రా చెప్పు చెప్పండి అక్కడ ఓకే హాయ్ హలో నమస్తే నమస్కారం "
    "आप तुम तू अभी इस समय आज और फिर तो अच्छा अरे जी यार भाई हो हैं है बताओ बताइए वहाँ ओके हाय हेलो हैलो नमस्ते नमस्कार "
    "nuvvu nuvu meeru ippudu inka mari andi ra ok okay hi hello hey so and now assistant stack19".split()
)

# ---- 3. the business's own records
_BUSINESS_LATIN = (
    "enquir", "inquir", "lead", "customer", "client", "quote", "quotation", "order", "invoice", "payment", "paid", "unpaid", "due$", "dues$", "outstanding", "overdue", "stock", "inventory",
    "catalog", "follow-up", "followup", "follow up", "repl(?:y|ied|ies)", "chat$", "chats$", "pending", "waiting",
    "visit", "appointment", "walk-in", "sales", "revenue", "collection", "fees$", "fee$", "admission", "parent", "delivery", "deliveries", "price list", "price of", "rate of", "rates of",
    "how many", "how much (?:did|have|is|are)", "who (?:didn't|did not|hasn't|has not|haven't|have not|paid|called|wrote|replied|messaged|visited|owes)", "which customers", "my business", "our (?:customers|leads|orders|sales|stock|team)",
    "my (?:customers|leads|orders|sales|stock|quotes|enquiries|payments|messages|chats|numbers|day)", "what needs me", "what do i need to do", "what should i do (?:first|today|now|next|this week|tomorrow)", "what should i (?:focus|work) on", "(?:my|the) priorities", "what(?:'s| is) (?:on|going on|happening)(?: today)?", "need(?:s)? my attention",
    "whatsapp chat", "missed call", "gst invoice", "bill$", "bills$", "outbox", "approval",
    # the shop's own hours are in the business's records, not general knowledge (15 Nov, Talk check: a Kannada shop-hours question went to the fast chat, which said "I'll check" and then "I don't have the hours")
    "shop (?:hours|timings?|times?)", "(?:opening|closing|business|working|store) (?:hours|times?|timings?)", "what time (?:does|do|will) (?:the |our |my )?(?:shop|store|office)", "when (?:does|do|will) (?:we|you|the shop|the store|our shop|our store|my shop|my store|the office) (?:open|close)",
    # the same words an Indian-language speech recogniser writes in Latin letters (Kannada, Telugu, Hindi)
    "angadi", "dukaan", "dukan", "dukanam", "duknam", "grahak", "grahaka", "customerlu", "enquirylu",
)
# a time word alone is a business signal only when nothing else decided ("I'm tired today" is small talk; "and yesterday?" is a follow-up on the records)
_WEAK_TIME = ("today", "yesterday", "tomorrow", "this week", "this month", "last week", "last month", "ఈరోజు", "ఈ రోజు", "నిన్న", "రేపు", "ఈ వారం", "ఈ నెల", "आज", "कल", "इस हफ्ते", "इस हफ़्ते", "इस महीने", "ಇಂದು", "ನಿನ್ನೆ", "ನಾಳೆ", "ಈ ವಾರ", "ಈ ತಿಂಗಳು")
_BUSINESS_INDIAN = (
    "ఎంక్వైరీ", "ఎంక్వయిరీ", "లీడ్", "కస్టమర్", "వినియోగదారు", "కొటేషన్", "ఆర్డర్", "ఇన్వాయిస్", "చెల్లింపు", "బకాయి", "స్టాక్", "ఫాలో", "పెండింగ్", "ఎంత మంది",
    "ఎంతమంది", "విచారణ", "ధర", "రేటు", "అమ్మకాలు", "విజిట్", "అపాయింట్", "ఫీజు", "విద్యార్థ", "అడ్మిషన్", "డెలివరీ", "నా వ్యాపార", "నా బిజినెస్", "రిప్లై", "పేమెంట్", "కాల్ బ్యాక్", "కాల్బ్యాక్", "తిరిగి కాల్", "మిస్డ్ కాల్", "మిస్ కాల్",
    "पूछताछ", "इंक्वायरी", "एनक्वायरी", "लीड", "ग्राहक", "कस्टमर", "कोटेशन", "ऑर्डर", "इनवॉइस", "भुगतान", "बकाया", "स्टॉक", "फॉलो", "पेंडिंग", "कितने", "कितनी", "कीमत", "रेट",
    "बिक्री", "विज़िट", "अपॉइंटमेंट", "फीस", "छात्र", "एडमिशन", "डिलीवरी", "मेरा बिजनेस", "मेरे ग्राहक", "रिप्लाई", "जवाब",
    "पेमेंट", "डिलिवरी", "कॉल बैक", "कॉलबैक", "वापस कॉल", "मिस्ड कॉल", "मिस कॉल",
    "ಎನ್‌ಕ್ವೈರಿ", "ಎನ್ಕ್ವೈರಿ", "ಲೀಡ್", "ಗ್ರಾಹಕ", "ಕಸ್ಟಮರ್", "ಕೊಟೇಶನ್", "ಆರ್ಡರ್", "ಇನ್‌ವಾಯ್ಸ್", "ಪಾವತಿ", "ಬಾಕಿ", "ಸ್ಟಾಕ್", "ಫಾಲೋ", "ಎಷ್ಟು", "ಬೆಲೆ", "ದರ", "ಮಾರಾಟ", "ಶುಲ್ಕ", "ವಿದ್ಯಾರ್ಥಿ", "ರಿಪ್ಲೈ",
    "ಪೇಮೆಂಟ್", "ಡೆಲಿವರಿ", "ಕಾಲ್ ಬ್ಯಾಕ್", "ಕಾಲ್ಬ್ಯಾಕ್", "ವಾಪಸ್ ಕಾಲ್", "ವಾಪಸ್ ಕರೆ", "ಮಿಸ್ಡ್ ಕಾಲ್", "ಮಿಸ್ ಕಾಲ್", "ವಿಚಾರಣೆ", "ಇನ್ವಾಯ್ಸ್", "ಪೆಂಡಿಂಗ್", "ವಿಸಿಟ್", "ಅಪಾಯಿಂಟ್", "ಫೀಸ್", "ಅಡ್ಮಿಷನ್", "ನನ್ನ ವ್ಯಾಪಾರ", "ನನ್ನ ಬಿಸಿನೆಸ್",
)

# ---- 4. general help
# looking a person up in the owner's own contacts (owner, 14 Nov 2026: "check if kalyani's contact is there or not?" went to the step that has NO records and was answered "I'll check"). Checked AFTER general
# help, so "write a message to my contacts about Diwali" stays a drafting request.
# "find kalyani", "search Ravi Teja", "open anitha": a short look-up of ONE name or two (not "find a supplier for sarees")
_FIND_PERSON = re.compile(r"^(?:please |pls |can you |could you )?(?:find|search(?: for)?|look for|show me|open)\s+(?!new\b|a\b|an\b|the\b|some\b|more\b|me\b|best\b|good\b|my\b|all\b)\S+(?:\s+\S+)?[?.!]*$")
_LOOKUP_LATIN = (
    "contact", "phone number", "whatsapp number", "mobile number", "check if", "check whether", "check that", "look ?up", "is there", "are there", "do i have", "have i got", "have we got", "saved",
    r"(?:\bis\s+\S+\s+(?:in|there|saved)\b)", r"(?:\bin my (?:contacts|leads|chats|list)\b)",
)
_LOOKUP_INDIAN = ("కాంటాక్ట్", "కాంటాక్టు", "ఫోన్ నంబర్", "ఫోన్ నెంబర్", "सेव", "कॉन्टैक्ट", "कांटैक्ट", "फ़ोन नंबर", "फोन नंबर", "ಕಾಂಟ್ಯಾಕ್ಟ್", "ಫೋನ್ ನಂಬರ್")
_GENERAL_LATIN = (
    r"^(?:please |pls |can you |could you |kindly )?(?:write|compose|draft|create|make|rewrite|rephrase|translate|explain|summari[sz]e|suggest|recommend|give me|teach|tell me (?:about|how|why|what)|help me (?:write|plan|understand|with|think)|brainstorm|proofread|correct|shorten|improve)\b",
    r"^(?:how (?:do|can|should|to|does|would)|what (?:is|are|does|do|should)|what'?s (?:a|an|the)|why (?:is|are|do|does|did|should)|when (?:should|do|is it)|is it (?:ok|okay|legal|allowed|true)|should i|can i|which is better|difference between|meaning of|define)\b",
    r"\b(?:capital of|population of|weather|news|recipe|history of|who (?:is|was) the (?:prime minister|president|ceo|founder|inventor)|how far|how old|time zone)\b",
    r"\b(?:idea|ideas|tips?|advice|strategy|template|slogan|caption|greeting|poem|story|speech|post|offer message|festival|diwali|sankranti|ugadi|dasara|eid|christmas)\b",
    # Tenglish: "Dharmavaram silk gurinchi cheppu", "difference enti", "meaning enti", "enduku"
    r"\b(?:gurinchi|gurunchi|bagge|ke baare mein|ke bare mein)\s+(?:cheppu|cheppandi|chepandi|cheppava|chepu|batao|bataiye|tell|explain|ardham)", r"\b(?:difference|meaning|ardham)\b", r"\benduku\b", r"\benti\b\s*[?.!]?$",
)
_GENERAL_INDIAN = (
    # asking about a topic or a reason, in conversation ("ధర్మవరం పట్టు గురించి చెప్పండి", "ఆకాశం ఎందుకు నీలం")
    "గురించి చెప్ప", "గురించి చెప్పు", "గురించి వివరించ", "ఎందుకు", "ఎలా ఉంటుంది", "ఎవరు కనిపెట్టారు", "ఎక్కడ ఉంది", "తేడా ఏమిటి", "తేడా ఏంటి", "అర్థం ఏమిటి", "ఏంటి",
    "के बारे में बता", "क्यों", "फर्क क्या", "मतलब क्या", "ಬಗ್ಗೆ ಹೇಳಿ", "ಯಾಕೆ", "ಏಕೆ", "ವ್ಯತ್ಯಾಸ ಏನು", "பற்றி சொல்", "ஏன்", "வித்தியாசம் என்ன", "കുറിച്ച് പറ", "എന്തുകൊണ്ട്", "വ്യത്യാസം എന്താണ്",
    "రాయి", "రాయండి", "రాసి", "అనువదించ", "వివరించ", "ఎలా రాయాలి", "ఎలా చేయాలి", "ఏమిటి", "అంటే ఏమిటి", "ఐడియా", "సలహా", "చిట్కా",
    "लिखो", "लिखिए", "लिख दो", "अनुवाद", "समझाओ", "समझाइए", "क्या है", "कैसे करें", "आइडिया", "सलाह", "सुझाव",
    "ಬರೆ", "ಅನುವಾದ", "ವಿವರಿಸಿ", "ಎಂದರೇನು", "ಹೇಗೆ", "ಐಡಿಯಾ", "ಸಲಹೆ",
)

# ---- 3b. "what can you do?" (13 Nov 2026): a question about the assistant itself. A general kind (no records are read) with its own reason, answered at once from fixed words (app/turns/words.py ABOUT_ASSISTANT)
# in the written chat and in Talk live. Asked in Telugu this used to count as `business` (an Indian-script message with no other signal) and took 15 s of tool path; asked in English it fell to a model call.
_ABOUT_LATIN = (
    r"\b(?:what|how) (?:can|could|do|all can) you (?:do|help|assist|support)\b", r"\bwhat (?:are|r) you (?:able|capable|for)\b", r"\bwhat do you do\b", r"\bwhat you (?:can|could) (?:do|help)\b",
    r"\bhow (?:do|can|should) i (?:use|talk to|work with|get started with) (?:you|this|the assistant)\b", r"\bwhat (?:else )?can i (?:ask|say|tell) (?:you|the assistant)\b", r"\b(?:your|ur) (?:features|abilities|capabilities|skills)\b",
    r"\bwhat (?:all )?(?:things|tasks|jobs) can you\b", r"^(?:help|help me|menu|options)[?.! ]*$",
    # Tenglish / Hinglish
    r"\b(?:emi|em|enti)\s+(?:cheya(?:gal|lar)(?:aru|avu|ava)|chestaru|chestav)\b", r"\b(?:aap|tum)\s+kya\s+(?:kar\s+sakte|karte)\b",
)
# "do you have access to my contacts?" (17 Nov 2026): a question about what the assistant can reach. It names a kind of record, not a person, so the business-word rule below must not turn it into a look-up that comes back
# "nothing to show"; it is answered from the same fixed words.
_CAPABILITY_Q = re.compile(r"\b(?:do|can|could|are) you (?:have |get |able to |be able to )?(?:access|see|read|view|open|look at|reach|check)(?: to)? (?:my|our|the) (?:contacts?|customers?|leads?|whatsapp|records?|chats?|messages?|numbers?|data|enquiries)[?.! ]*$")
_ABOUT_INDIAN = (
    "ఏమి చేయగలరు", "ఏం చేయగలరు", "ఏమి చేయగలవు", "ఏం చేయగలవు", "ఏం చేయగలవ్", "నీకు ఏం వచ్చు", "మీకు ఏం వచ్చు", "ఏం చేస్తావ్", "ఏం చేస్తావు", "నువ్వేం చేస్తావ్", "ఏమి చేస్తారు", "ఏం చేస్తారు", "ఏమి చేయగలుగుతారు", "ఎలా వాడాలి", "ఎలా ఉపయోగించాలి", "ఏ సహాయం చేయగలరు", "ఏమి సహాయం",
    "ಏನು ಮಾಡಬಲ್ಲಿರಿ", "ಏನು ಮಾಡಬಹುದು", "ಏನು ಮಾಡುತ್ತೀರಿ", "ಹೇಗೆ ಬಳಸಬೇಕು", "ಹೇಗೆ ಉಪಯೋಗಿಸ", "ಏನು ಸಹಾಯ ಮಾಡ",
    "क्या कर सकते", "क्या कर सकती", "क्या कर पाते", "क्या करते हो", "क्या करते हैं", "कैसे इस्तेमाल", "कैसे उपयोग", "क्या मदद कर",
)
# who the assistant is and what Stack19 is (owner, 19 Nov 2026): "who are you", "what is Stack19", "what does this app do". These name no record, but "స్టాక్19" holds the business word "stock", so the business-word rule below must not
# send them to the records ("nothing to show"): they are answered from the chat prompt that knows Stack19.
_IDENTITY_LATIN = (
    r"\bwho (?:made|built|created|developed) (?:you|this)\b", r"\bwhat(?:'s| is| are) (?:stack ?19|this (?:app|assistant|application)|you)\b", r"\bwhat does (?:stack ?19|this (?:app|assistant|application)) do\b",
    r"\btell me about (?:stack ?19|yourself|this (?:app|assistant|application))\b", r"\b(?:nuvvu|meeru|nee?vu) evaru\b", r"\baap kaun\b", r"\bstack ?19 kya hai\b",
)
_IDENTITY_INDIAN = (
    "నువ్వు ఎవరు", "నీవు ఎవరు", "మీరు ఎవరు", "నువ్ ఎవరు", "ఈ యాప్ ఏం చేస్తుంది", "ఈ యాప్ ఏమి చేస్తుంది", "ఈ యాప్ అంటే", "ఈ యాప్ ఏమిటి", "స్టాక్19", "స్టాక్ 19", "స్టాక్\u200c19", "స్టాక్ నైన్‌టీన్",
    "आप कौन हो", "आप कौन हैं", "तुम कौन हो", "तू कौन है", "यह ऐप क्या करता", "ये ऐप क्या करता", "यह ऐप क्या है", "stack19 అంటే", "stack 19 అంటే", "stack19 ఏమిటి", "stack19 ఏంటి", "stack19 ఎవరు", "stack19 क्या", "stack 19 क्या", "stack19 ಅಂದರೆ", "stack19 ಏನು", "stack 19 ಅಂದರೆ", "स्टैक19", "स्टैक 19", "स्टैक१९", "स्टैक १९", "स्टैक क्या",
    "ನೀವು ಯಾರು", "ನೀನು ಯಾರು", "ಈ ಆಪ್ ಏನು ಮಾಡುತ್ತದೆ", "ಈ ಆಪ್ ಏನು", "ಸ್ಟ್ಯಾಕ್19", "ಸ್ಟ್ಯಾಕ್ 19", "ಸ್ಟ್ಯಾಕ್",
)
_FOR_MY_BUSINESS = re.compile(r"\b(?:for|help) (?:my|our) (?:business|shop|store|company)\b|\bfor me\b|\bhere\b")

_NAME_TOKEN = re.compile(r"(?<!^)(?<![.!?]\s)\b[A-Z][a-z]{2,}\b")
_NUMBER_TOKEN = re.compile(r"\b\d{3,}\b")
_YES_NO = re.compile(r"^(?:yes|yeah|yep|y|ok(?:ay)?|sure|go ahead|do it|confirm|no|nope|n|cancel|don'?t|stop|ho|avunu|kaadu|haan|nahi|illa)\b[.! ]*$")


@dataclass(frozen=True)
class Intent:
    kind: Kind
    reason: str   # a closed word for the log and the tests: why this kind


def normalise(text: str) -> str:
    return unicodedata.normalize("NFC", text).translate(_ZERO_WIDTH).lower().strip()


def _latin(patterns: tuple[str, ...], text: str) -> bool:
    for p in patterns:
        if p.startswith("^") or p.startswith("\\b") or p.startswith("(?"):
            if re.search(p, text):
                return True
        elif re.search(rf"\b{p}" if not p.endswith("$") else rf"\b{p[:-1]}\b", text):
            return True
    return False


def _indian(words: tuple[str, ...], text: str) -> bool:
    return any(w in text for w in words)


def _word_count(text: str) -> int:
    # words are what the person separated with spaces: a regex of \w runs would cut an Indian-script word at every vowel sign and count a short Telugu sentence as long
    return len([w for w in re.split(r"[\s,;:.!?()\"'“”‘’।]+", text) if w and not set(w) <= {"-", "_"}])


def is_yes_no(text: str) -> bool:
    """A bare yes or no (the owner answering a plan that waits): the router of the voice socket uses it."""
    return bool(_YES_NO.match(normalise(text)))


def _is_action(norm: str) -> bool:
    if _ABOUT_WHATSAPP.match(norm):
        return False
    if _ACTION_SELF.match(norm) or (_indian(_SELF_INDIAN, norm) and _indian(_SEND_INDIAN, norm) and not _indian(_QUESTION_INDIAN, norm) and not _ACTION_NOT.search(norm)):
        return True
    if _ACTION_START.match(norm) or _ACTION_SEND.match(norm) or _ACTION_SEND_TO.match(norm) or _ACTION_ASK.match(norm) or _ACTION_CAMPAIGN.match(norm) or (_ACTION_TENGLISH.search(norm) and not _ACTION_NOT.search(norm)):
        return True
    if any(w in norm for w in _ASK_INDIAN) and not _indian(_QUESTION_INDIAN, norm) and not _ACTION_NOT.search(norm):
        return True
    asked = norm.replace("ఎవరికైనా", " ")   # "to anyone" (an instruction: "ఎవరికైనా కాల్ చెయ్యి") is not the question word "ఎవరికి" (to whom)
    if ":" in asked and asked.split(":", 1)[1].strip():
        asked = asked.split(":", 1)[0]   # "అనిత హెగ్డేకి మెసేజ్ పంపు: ఎలా ఉన్నారు?": the words to SEND are not the owner's question (15 Nov eval 26)
    if _ACTION_NOT.search(asked) or _indian(_QUESTION_INDIAN, asked):
        return False
    if _ACTION_WHATSAPP.search(norm):
        return True
    return any(_indian(_ACTION_CHANNEL[lang], spelled) and _indian(_ACTION_DO[lang], spelled) for spelled in hindi_spellings(norm) for lang in ("te", "hi", "kn"))


# Indian-language words match anywhere inside a word (those languages put endings on it), so a place or a common word that merely CONTAINS a business word is blanked first:
# "ధర్మవరం" (Dharmavaram, a town and its silk) holds "ధర" (price), "ధరించ" (to wear) too.
_FALSE_FRIENDS = ("ధర్మవరం", "ధర్మ", "ధరించ", "ధరణి", "बकायदा", "జవాబుదారీ")


def _has_business(norm: str) -> bool:
    masked = norm
    for word in _FALSE_FRIENDS:
        masked = masked.replace(word, " ")
    return _latin(_BUSINESS_LATIN, norm) or _indian(_BUSINESS_INDIAN, masked)


def _has_time_word(norm: str) -> bool:
    return _latin(tuple(w for w in _WEAK_TIME if w.isascii()), norm) or _indian(tuple(w for w in _WEAK_TIME if not w.isascii()), norm)


def _doing_about_something(norm: str) -> bool:
    """"What are you doing" with something left that is no greeting and no filler: a person or a thing is named."""
    if not _DOING.search(norm):
        return False
    rest = _DOING.sub(" ", norm)
    for words in _SMALLTALK_INDIAN:   # "కాఫీ తాగారా, ఏం చేస్తున్నారు?": both are talk
        rest = re.sub(rf"{re.escape(words)}\S*", " ", rest)
    return any(w not in _DOING_FILLERS for w in re.split(r"[\s,;:.!?()\"'“”‘’।]+", rest) if w)


def _is_smalltalk(norm: str) -> bool:
    if _doing_about_something(norm):
        return False
    if _DOING.search(norm):
        return _word_count(norm) <= SMALLTALK_WORDS
    return _word_count(norm) <= SMALLTALK_WORDS and (_latin(_SMALLTALK_LATIN, norm) or _indian(_SMALLTALK_INDIAN, norm))


def is_identity_question(norm: str) -> bool:
    """"Who are you / what is Stack19": answered with who the assistant is, not with what it can do."""
    return _latin(_IDENTITY_LATIN, norm) or _indian(_IDENTITY_INDIAN, norm)


def is_about_assistant(norm: str) -> bool:
    """A question about the assistant itself ("what can you do?"). A business word makes it a question about the records ("what can you do about Ramesh's order?"), except the plain "...for my business"."""
    if _CAPABILITY_Q.search(norm):
        return True
    if is_identity_question(norm):
        return True
    asks = _latin(_ABOUT_LATIN, norm) or _indian(_ABOUT_INDIAN, norm)
    if not asks:
        return False
    if _has_business(norm) and not _FOR_MY_BUSINESS.search(norm):
        return False
    return not (_NAME_TOKEN.search(norm) or _NUMBER_TOKEN.search(norm))


def _is_general(norm: str) -> bool:
    return _latin(_GENERAL_LATIN, norm) or _indian(_GENERAL_INDIAN, norm)


def _has_indian_script(text: str) -> bool:
    return any(ord(ch) >= 0x0900 and unicodedata.category(ch).startswith(("L", "M")) for ch in text)


_WHO_TO_REACH = re.compile(r"^(?:so |and |ok |okay )?(?:who|whom)\b.{0,20}\b(?:call|ring|phone|contact|message|follow up)\b")


def classify(text: str, previous: Kind | None = None, *, find: bool = True) -> Intent:
    """The kind of this turn. `previous` is the kind of the turn before it in the same conversation (None for the first). `find=False`: without rule 0 (a business that has no Lead Finder)."""
    norm = normalise(text)
    if find and is_find_request(text):
        return Intent("action", "find_new_customers")
    if _is_action(norm):
        return Intent("action", "outreach_verb")
    if is_about_assistant(norm):
        return Intent("general", "about_assistant")
    if _WHO_TO_REACH.match(norm):   # "Who should I call first?" (a suggested question) is about the owner's own people, never general advice
        return Intent("business", "records_word")
    strong = _has_business(norm)
    if _is_smalltalk(norm) and not strong:
        return Intent("smalltalk", "greeting_or_feeling")
    if strong:
        return Intent("business", "records_word")
    if _doing_about_something(norm):
        return Intent("business", "names_or_numbers")   # (before the follow-up rule: after a greeting it is still about somebody)
    if _has_time_word(norm) and not _is_general(norm):
        return Intent("business", "time_word")
    if _is_general(norm):
        return Intent("general", "general_help")
    if _latin(_LOOKUP_LATIN, norm) or _indian(_LOOKUP_INDIAN, norm) or _FIND_PERSON.match(norm):
        return Intent("business", "lookup_word")
    if previous is not None and _word_count(norm) <= FOLLOW_UP_WORDS:
        return Intent(previous if previous != "action" else "business", "follow_up")
    if _has_indian_script(text) or _NAME_TOKEN.search(text) or _NUMBER_TOKEN.search(text):
        return Intent("business", "names_or_numbers")
    return Intent("general", "default")
