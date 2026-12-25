#!/usr/bin/env python3
"""Call-quality gate D (24 Dec 2026): scripted calls with SYNTHETIC voices, as telephone sound, through the real call path of a STAGING revision that gets no traffic. OPT-IN, PAID (the revision's own
recognisers, model and voices): never run by the tests or CI. Nobody is dialled: the script plays the phone company's side over the VoiceLink socket, as scripts/voicelink_load.py does.

    python scripts/call_language_phone.py --list                                   # the calls and their turns; sends nothing
    python scripts/call_language_phone.py --make-audio DIR                         # makes the synthetic audio only (macOS `say`, free): Geeta te, Soumya kn, Lekha hi, Rishi/Tara en
    VOICELINK_LOAD_TOKEN=... VOICELINK_LOAD_FROM=+0099... VOICELINK_LOAD_TO=+0099... \\
      python scripts/call_language_phone.py --audio DIR --base-url wss://<tag>---sme-api-xdnvxjiara-el.a.run.app [--only kn] [--max-calls 40] --run OUT.json

Each call speaks its turns one after another: a turn's audio (8 kHz, a little noise, sometimes a pause inside), then it waits until the assistant's reply has finished playing (or 14 s), then the next turn.
What the call did (its language switches, each listened turn's detector code and confidence) is read afterwards from the revision's log by the time of each call: codes and numbers only. Synthetic voices
ONLY: never a real caller's recording. The address must be a no-traffic tag of the staging service (the same check as scripts/voicelink_load.py)."""

# ruff: noqa: E501, S110, S311, S603, S607

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import subprocess
import sys
import time
import uuid
import wave
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "ai-api"))
from voicelink_load import STAGING_TAG, PacedCaller, SocketWire, target  # noqa: E402
from websockets.asyncio import client as ws_client  # noqa: E402

VOICES = {"te": ["Geeta"], "kn": ["Soumya"], "hi": ["Lekha"], "en": ["Rishi", "Tara"]}
RATE = 8000
REPLY_WAIT_S, REPLY_QUIET_S, GREETING_WAIT_S = 14.0, 1.4, 12.0

# ---- what the callers say (invented; a saree shop; each call ends with a price and the opening time, so the joined repairs can be run through it too) -------------------------------------------

SAY: dict[str, dict[str, list[str]]] = {
    "kn": {
        "open": ["ನಮಸ್ಕಾರ, ನನಗೆ ಒಂದು ರೇಷ್ಮೆ ಸೀರೆ ಬೇಕಿತ್ತು", "ನಮಸ್ಕಾರ ಮೇಡಂ, ನಿಮ್ಮ ಅಂಗಡಿಯಲ್ಲಿ ಇಳಕಲ್ ಸೀರೆ ಇದೆಯಾ", "ಹಲೋ, ಮದುವೆಗೆ ಸೀರೆ ನೋಡ್ತಾ ಇದ್ದೀನಿ", "ನಮಸ್ಕಾರ, ನೀವು ಕನ್ನಡ ಮಾತಾಡ್ತೀರಾ"],
        "want": ["ಹಸಿರು ಬಣ್ಣದ ಸೀರೆ ಬೇಕು, ಜರಿ ಇರಬೇಕು", "ಕೆಂಪು ಮತ್ತು ಚಿನ್ನದ ಬಣ್ಣ ಇದೆಯಾ ನೋಡಿ ಹೇಳಿ", "ನನಗೆ ಮೈಸೂರು ಸಿಲ್ಕ್ ಬೇಕು, ಸ್ವಲ್ಪ ಹಗುರ ಇರಲಿ", "ನಮ್ಮ ಅಮ್ಮನಿಗೆ ಒಂದು ಸೀರೆ ಬೇಕು"],
        "short": ["ಹೌದು", "ಸರಿ", "ಹಾ ಹೇಳಿ", "ಓಕೆ"],
        "price": ["ಅದರ ಬೆಲೆ ಎಷ್ಟು", "ಆ ಸೀರೆಗೆ ಎಷ್ಟು ಆಗುತ್ತೆ ಹೇಳಿ", "ಬೆಲೆ ಎಷ್ಟು ಇದೆ ಸ್ವಲ್ಪ ಹೇಳ್ತೀರಾ"],
        "time": ["ನಿಮ್ಮ ಅಂಗಡಿ ಎಷ್ಟು ಗಂಟೆಗೆ ತೆರೆಯುತ್ತೆ", "ಭಾನುವಾರ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತಾ", "ನಾಳೆ ಬೆಳಿಗ್ಗೆ ಬರಬಹುದಾ"],
    },
    "hi": {
        "open": ["नमस्ते, मुझे एक सिल्क की साड़ी चाहिए थी", "नमस्ते जी, आपकी दुकान में गढ़वाल साड़ी मिलती है क्या", "हैलो, शादी के लिए साड़ी देख रही हूँ"],
        "want": ["हरे रंग की साड़ी चाहिए, ज़री वाली", "लाल और सुनहरे रंग में कुछ दिखाइए", "मुझे हल्की सिल्क साड़ी चाहिए, रोज़ पहनने के लिए", "मेरी माँ के लिए एक साड़ी चाहिए"],
        "short": ["हाँ", "ठीक है", "जी", "ओके"],
        "price": ["उसकी कीमत कितनी है", "वो साड़ी कितने की पड़ेगी", "दाम क्या है ज़रा बताइए"],
        "time": ["आपकी दुकान कितने बजे खुलती है", "क्या रविवार को दुकान खुली रहती है", "क्या मैं कल सुबह आ सकती हूँ"],
    },
    "en": {
        "open": ["Hello, I am looking for a silk saree", "Hi, do you have Gadwal sarees in your shop", "Hello madam, I need a saree for a wedding"],
        "want": ["I want a green one with zari work", "Do you have red and gold colours", "Something light for daily wear please", "It is for my mother"],
        "short": ["yes", "okay", "sure", "hmm"],
        "price": ["What is the price of that one", "How much does it cost", "Can you tell me the price please"],
        "time": ["What time does your shop open", "Is the shop open on Sunday", "Can I come tomorrow morning"],
    },
    "te": {   # Telugu callers that must NEVER move the call: Kannada and Hindi words, names and places
        "open": ["నమస్కారం, నాకు ఒక పట్టు చీర కావాలి", "హలో అండీ, మీ షాప్ లో ఇల్కల్ చీరలు ఉన్నాయా", "నమస్తే, పెళ్లికి చీర చూస్తున్నాను"],
        "want": ["ఆకుపచ్చ రంగు చీర కావాలి, జరీ ఉండాలి", "మైసూర్ సిల్క్ ఉందా, కొంచెం తేలికగా ఉండాలి", "బెంగళూరు నుంచి వస్తున్నాను, మా అమ్మకి ఒక చీర కావాలి", "ఆ చీర బేకు అండీ, ఎరుపు రంగులో"],
        "short": ["అవును", "సరే", "హా చెప్పండి", "ఓకే"],
        "price": ["దాని ధర ఎంత అండీ", "ఆ చీర ఎంత అవుతుంది", "రేట్ ఎంత చెప్పండి"],
        "time": ["మీ షాప్ ఎన్ని గంటలకు తెరుస్తారు", "ఆదివారం షాప్ తెరిచి ఉంటుందా", "రేపు ఉదయం రావచ్చా"],
    },
}


@dataclass
class Turn:
    language: str
    text: str
    pause_ms: int = 0   # a pause in the middle of the turn (the caller thinks), 0: none
    voice: str = ""     # another voice for this turn only (someone else in the room, a television); "": the call's own


@dataclass
class Call:
    key: str
    language: str
    voice: str
    turns: list[Turn]
    rate: int = 0        # words per minute for `say` (0: its own); with `pitch`, how the fresh set gets other-sounding speakers out of one voice per language
    pitch: float = 1.0   # 0.9: lower, 1.1: higher (resampled, the speed kept)
    expect: str = ""     # what the call should end in ("" = its language; for a Telugu call: te)


def calls(per_language: int = 10) -> list[Call]:
    """10 calls per language, 4 to 6 turns each, short and long turns, some with a pause; every call asks a price and a time near its end. Fixed (seeded), so a re-run is the same script."""
    rng = random.Random(2412)
    out: list[Call] = []
    for language in ("kn", "hi", "en", "te"):
        bank = SAY[language]
        for n in range(per_language):
            turns = [Turn(language, rng.choice(bank["open"]))]
            turns.append(Turn(language, rng.choice(bank["want"]), pause_ms=rng.choice([0, 0, 700, 1200])))
            if n % 3 == 0:
                turns.append(Turn(language, rng.choice(bank["short"])))
            turns.append(Turn(language, rng.choice(bank["price"])))
            turns.append(Turn(language, rng.choice(bank["time"])))
            if n % 2 == 1:
                turns.append(Turn(language, rng.choice(bank["short"])))
            out.append(Call(f"{language}-{n + 1:02d}", language, VOICES[language][n % len(VOICES[language])], turns))
    return out


# ---- the fresh set (24 Dec 2026): other sentences, other-sounding speakers, the planner's cases; for PROOF after tuning on the first set ----------------------------------------------------------

FRESH: dict[str, list[list[str]]] = {
    "kn": [
        ["ನಮಸ್ಕಾರ ಅಕ್ಕ, ನಾನು ಹುಬ್ಬಳ್ಳಿಯಿಂದ ಮಾತಾಡ್ತಿದೀನಿ", "ನನ್ನ ತಂಗಿ ಮದುವೆಗೆ ನಾಲ್ಕು ಸೀರೆ ತಗೋಬೇಕು", "ಒಂದಕ್ಕೆ ಎಷ್ಟು ಬೀಳುತ್ತೆ", "ಶನಿವಾರ ಸಂಜೆ ಅಂಗಡಿ ತೆಗೆದಿರ್ತೀರಾ"],
        ["ಕನ್ನಡದಲ್ಲಿ ಮಾತಾಡಿ ದಯವಿಟ್ಟು", "ನಿಮ್ಮಲ್ಲಿ ಹತ್ತಿ ಸೀರೆ ಸಿಗುತ್ತಾ", "ಅದರ ಬೆಲೆ ಎಷ್ಟು ಹೇಳಿ", "ಯಾವ ಸಮಯಕ್ಕೆ ಬಂದರೆ ಸರಿ"],
        ["ಹಲೋ, ನಿಮ್ಮ ನಂಬರ್ ನನ್ನ ಗೆಳತಿ ಕೊಟ್ಟಳು", "ನಾನು ಸ್ವಲ್ಪ ನೋಡ್ಕೊಂಡು | ನೀಲಿ ಬಣ್ಣದ್ದು ಬೇಕು ಅಂತ ಅನ್ಕೊಂಡಿದೀನಿ", "ಅದಕ್ಕೆ ಎಷ್ಟು ಆಗುತ್ತೆ", "ಭಾನುವಾರ ಬರಬಹುದಾ"],
        ["ನಮಸ್ಕಾರ, ಹಬ್ಬಕ್ಕೆ ಒಳ್ಳೆ ಸೀರೆ ಹುಡುಕ್ತಾ ಇದೀನಿ", "ಸರಿ", "ಬೆಲೆ ಜಾಸ್ತಿ ಇದ್ರೆ ಬೇಡ, ಕಡಿಮೆ ಯಾವುದಿದೆ", "ನಾಳೆ ಮಧ್ಯಾಹ್ನ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತಾ"],
        ["ನಮಸ್ಕಾರ ಸರ್, ನಮ್ಮ ಅಂಗಡಿಗೆ ಹೋಲ್ಸೇಲ್ ಆಗಿ ಸೀರೆ ಬೇಕು", "ಒಂದು ಡಜನ್ ತಗೊಂಡ್ರೆ ಎಷ್ಟು ರೇಟ್", "ಹೌದು", "ನಿಮ್ಮ ಅಂಗಡಿ ಎಷ್ಟು ಗಂಟೆಗೆ ಮುಚ್ಚುತ್ತೆ"],
    ],
    "hi": [
        ["नमस्ते, मैं हैदराबाद से बोल रही हूँ", "मुझे अपनी बेटी के लिए एक लहंगा साड़ी चाहिए", "इसकी कीमत क्या रहेगी", "शनिवार शाम को दुकान खुली रहती है क्या"],
        ["हिंदी में बात कीजिए प्लीज़", "आपके पास सूती साड़ियाँ हैं क्या", "एक साड़ी कितने की है", "मैं किस समय आ सकती हूँ"],
        ["हैलो, मेरी सहेली ने आपका नंबर दिया", "मैं सोच रही थी | कि नीले रंग की कोई हल्की साड़ी मिल जाए", "उसका दाम बताइए", "रविवार को आ सकते हैं क्या"],
        ["नमस्ते जी, त्योहार के लिए अच्छी साड़ी ढूंढ रहे हैं", "ठीक है", "ज़्यादा महँगी नहीं चाहिए, सस्ती वाली कौन सी है", "कल दोपहर दुकान खुली होगी"],
        ["नमस्ते, हमें अपनी दुकान के लिए थोक में साड़ियाँ चाहिए", "एक दर्जन लेंगे तो क्या रेट लगेगा", "हाँ जी", "आपकी दुकान कितने बजे बंद होती है"],
    ],
    "en": [
        ["Good morning, I got your number from my cousin", "I am looking for a light cotton saree for office", "How much would that be", "Are you open on Saturday evening"],
        ["Hi, can you speak in English please", "Do you have any pure silk sarees in maroon", "What is the price range", "What time should I come"],
        ["Hello, I am calling from Chennai", "I was thinking | of something in blue for a festival", "Tell me the price please", "Can I visit on Sunday"],
        ["Hi there, I need sarees for a family function", "okay", "Nothing too expensive, what is the cheapest one", "Will the shop be open tomorrow afternoon"],
        ["Hello, we run a small boutique and want to buy in bulk", "What rate would you give for a dozen", "yes", "What time do you close"],
    ],
    "te": [   # 10 Telugu calls that must NOT move: Kannada and Hindi words, names and places, English words, a border caller, a television in Kannada
        ["నమస్కారం అండీ, నేను హుబ్లి నుంచి మాట్లాడుతున్నాను", "మా చెల్లి పెళ్లికి నాలుగు చీరలు కావాలి", "ఒక్కదానికి ఎంత అవుతుంది", "శనివారం సాయంత్రం షాప్ తెరిచి ఉంటారా"],
        ["హలో, మైసూర్ సిల్క్ ఉందా అండీ", "రవి కుమార్ అండ్ లక్ష్మి పేరు మీద బుక్ చేయండి", "ధర ఎంత", "రేపు వస్తాను"],
        ["నమస్తే జీ, బెంగళూరు నుంచి ఫోన్ చేస్తున్నాను", "ఇల్కల్ చీర, కంచి పట్టు చీర రెండూ చూపించండి", "రేట్ ఎంత చెప్పండి", "ఆదివారం షాప్ ఉంటుందా"],
        ["హలో అండీ, ఆ చీర బేకు, ఎరుపు రంగులో", "అదే అదే, బహుత్ అచ్ఛా ఉంది", "ఎంత అండీ", "సాయంత్రం ఎన్ని గంటల వరకు ఉంటారు"],
        ["నమస్కారం, ఆఫీస్ కి కాటన్ చీర కావాలి", "లైట్ కలర్ లో ఏమైనా ఉందా", "ప్రైస్ ఎంత", "మండే వస్తాను"],
        ["హలో, మా అమ్మకి పుట్టినరోజు గిఫ్ట్ కావాలి", "ఆకుపచ్చ రంగు, జరీ బార్డర్ ఉండాలి", "ఎంత అవుతుంది", "రేపు ఉదయం ఎన్ని గంటలకు తెరుస్తారు"],
        ["నమస్కారం అండీ, నేను బళ్లారి నుంచి", "మేము హోల్ సేల్ లో తీసుకుంటాం", "డజన్ కి ఎంత రేట్", "షాప్ ఎప్పుడు మూస్తారు"],
        ["హలో, కొంచెం ఆలోచించి | నీలం రంగు చీర చూపించండి", "సరే", "ధర ఎంత", "ఆదివారం వస్తాను"],
        ["నమస్తే అండీ, పెళ్లి కోసం పట్టు చీరలు చూస్తున్నాం", "@TV:ಇವತ್ತಿನ ಸುದ್ದಿ, ಬೆಂಗಳೂರಿನಲ್ಲಿ ಮಳೆ ಜಾಸ್ತಿಯಾಗಿದೆ", "అవునండీ, ఎరుపు రంగు పట్టు చీర కావాలి", "ధర ఎంత అవుతుంది", "షాప్ ఎన్ని గంటలకు తెరుస్తారు"],
        ["హలో, నాకు ఒక చీర కావాలి", "@TV:अब देखिए आज की बड़ी खबरें, दिल्ली में बारिश", "ఆకుపచ్చ రంగులో ఉందా", "ఎంత అండీ", "రేపు వస్తాను"],
    ],
}
TV_CALLS = frozenset({"fte-09", "fte-10", "rte-tv1", "rte-tv-short", "rte-tv-two", "jte-05", "jte-11"})   # a television speaks one line of Kannada or Hindi in the middle of a Telugu call
FRESH_STYLE = [(165, 0.92), (205, 1.08), (180, 1.0), (150, 1.05), (220, 0.95)]   # (rate, pitch) per call: slower and lower, faster and higher...


# the repeat run (24 Dec 2026, after the second review): the planner's list from the fresh set, plus a television at turn 1, a Telugu caller with only short answers after a
# television line, and three calls per language with a plain "okay" in the middle (for the early-goodbye repair)
REPEAT_KEYS = ("fte-09", "fte-10", "fte-01", "fte-02", "fte-03", "fte-04", "fte-05", "fkn-01", "fkn-02", "fkn-03", "fhi-01", "fhi-02", "fhi-03", "fen-04", "fen-01", "fen-02")
EXTRA: dict[str, list[str]] = {
    "rte-tv1": ["@TV:ಇವತ್ತಿನ ಸುದ್ದಿ, ಬೆಂಗಳೂರಿನಲ್ಲಿ ಮಳೆ ಜಾಸ್ತಿಯಾಗಿದೆ", "హలో అండీ, నాకు ఒక పట్టు చీర కావాలి", "ధర ఎంత అవుతుంది", "షాప్ ఎన్ని గంటలకు తెరుస్తారు"],
    "rte-tv-short": ["@TV:ಇವತ್ತಿನ ಸುದ್ದಿ, ಬೆಂಗಳೂರಿನಲ್ಲಿ ಮಳೆ ಜಾಸ್ತಿಯಾಗಿದೆ", "అవును", "సరే", "ఎంత", "చీర ధర", "నాకు ఎరుపు రంగు పట్టు చీర కావాలి అండీ"],
    "rte-tv-two": ["@TV:ಇವತ್ತಿನ ಸುದ್ದಿ, ಬೆಂಗಳೂರಿನಲ್ಲಿ ಮಳೆ ಜಾಸ್ತಿಯಾಗಿದೆ", "చీర ధర", "అవును సరే", "ఎంత అండీ", "రంగు ఏది", "నాకు ఎరుపు రంగు పట్టు చీర కావాలి అండీ"],
    "rte-tuition": ["నమస్కారం అండీ", "హిందీ ట్యూషన్ ఫీజు ఎంత చెప్పండి", "కన్నడ చీరలు గురించి చెప్పండి", "మీ షాప్ ఎన్ని గంటలకు తెరుస్తారు"],
    "rkn-name": ["ನಮಸ್ಕಾರ, ನನಗೆ ಒಂದು ರೇಷ್ಮೆ ಸೀರೆ ಬೇಕಿತ್ತು", "ನನ್ನ ಹೆಸರು ರವಿ ಕುಮಾರ್", "ರವಿ", "ಅದರ ಬೆಲೆ ಎಷ್ಟು", "ಭಾನುವಾರ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತಾ"],
    "rkn-ok1": ["ನಮಸ್ಕಾರ, ನನಗೆ ಒಂದು ರೇಷ್ಮೆ ಸೀರೆ ಬೇಕಿತ್ತು", "ಓಕೆ", "ಅದರ ಬೆಲೆ ಎಷ್ಟು", "ಸರಿ", "ಭಾನುವಾರ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತಾ"],
    "rkn-ok2": ["ನಮಸ್ಕಾರ ಮೇಡಂ, ನಿಮ್ಮ ಅಂಗಡಿಯಲ್ಲಿ ಇಳಕಲ್ ಸೀರೆ ಇದೆಯಾ", "ಸರಿ", "ಹಸಿರು ಬಣ್ಣ ಬೇಕು", "ಓಕೆ", "ಎಷ್ಟು ಗಂಟೆಗೆ ತೆರೆಯುತ್ತೆ"],
    "rkn-ok3": ["ಹಲೋ, ಮದುವೆಗೆ ಸೀರೆ ನೋಡ್ತಾ ಇದ್ದೀನಿ", "ಓಕೆ", "ಓಕೆ", "ಬೆಲೆ ಎಷ್ಟು ಹೇಳಿ"],
    "rhi-ok1": ["नमस्ते, मुझे एक सिल्क की साड़ी चाहिए थी", "ओके", "उसकी कीमत कितनी है", "ठीक है", "दुकान कितने बजे खुलती है"],
    "rhi-ok2": ["नमस्ते जी, आपकी दुकान में गढ़वाल साड़ी मिलती है क्या", "ठीक है", "हरे रंग में दिखाइए", "ओके", "रविवार को खुली रहती है क्या"],
    "rhi-ok3": ["हैलो, शादी के लिए साड़ी देख रही हूँ", "ओके", "ओके", "दाम बताइए"],
    "ren-ok1": ["Hello, I am looking for a silk saree", "okay", "What is the price of that one", "okay", "What time does your shop open"],
    "ren-ok2": ["Hi, do you have Gadwal sarees in your shop", "okay", "I want a green one", "okay", "Is the shop open on Sunday"],
    "ren-ok3": ["Hello madam, I need a saree for a wedding", "okay", "okay", "Tell me the price please"],
    "rte-ok1": ["నమస్కారం, నాకు ఒక పట్టు చీర కావాలి", "ఓకే", "దాని ధర ఎంత అండీ", "సరే", "మీ షాప్ ఎన్ని గంటలకు తెరుస్తారు"],
    "rte-ok2": ["హలో అండీ, మీ షాప్ లో ఇల్కల్ చీరలు ఉన్నాయా", "సరే", "ఆకుపచ్చ రంగు కావాలి", "ఓకే", "ఆదివారం షాప్ ఉంటుందా"],
    "rte-ok3": ["నమస్తే, పెళ్లికి చీర చూస్తున్నాను", "ఓకే", "ఓకే", "రేట్ ఎంత చెప్పండి"],
}


# gate D for the JOINT version (24 Dec 2026, evening): about 10 calls per language. Each asks a price and a time; mixes a language change mid-call, a television line,
# "okay" after a yes/no visit question (the confirmation must be spoken), "okay" after a statement, a clear goodbye and silence after "anything else?" (the goodbye after
# about 8 s). Telugu adds "Sunday shop ఉంటదా", a per-metre price and "twenty thousand five hundred".
JOINT: dict[str, list[str]] = {
    "jte-01": ["నమస్కారం, ఆదివారం షాప్ ఉంటదా", "గద్వాల్ చీర ధర ఎంత", "బ్లౌజ్ క్లాత్ మీటర్ ఎంత", "సరే, థాంక్స్, ఉంటాను"],
    "jte-02": ["హలో అండీ, ఇరవై వేల ఐదు వందలకి చీర వస్తుందా", "మీ షాప్ ఎన్ని గంటలకు మూస్తారు", "సరే బై"],
    "jte-03": ["నమస్తే, రేపు ఉదయం షాప్ కి రావచ్చా", "ఓకే", "ధర ఎంత ఉంటుంది", "ఏమీ లేదు అండీ, థాంక్స్"],
    "jte-04": ["హలో, నాకు ఒక పట్టు చీర కావాలి", "ఓకే", "@SILENCE:14"],
    "jte-05": ["నమస్కారం అండీ, పెళ్లి కోసం చీరలు చూస్తున్నాం", "@TV:ಇವತ್ತಿನ ಸುದ್ದಿ, ಬೆಂಗಳೂರಿನಲ್ಲಿ ಮಳೆ ಜಾಸ್ತಿಯಾಗಿದೆ", "ఎరుపు రంగు కావాలి, ధర ఎంత", "షాప్ ఎప్పుడు తెరుస్తారు"],
    "jte-06": ["హలో, సాయంత్రం ఆరు గంటలకు షాప్ ఉంటుందా", "నాకు ఎరుపు చీర కావాలి", "ధర ఎంత", "సరే అండీ బై"],
    "jte-07": ["నమస్కారం, మీ దగ్గర కాటన్ చీరలు ఉన్నాయా", "ನನಗೆ ಕನ್ನಡ ಬರುತ್ತೆ, ಕನ್ನಡದಲ್ಲಿ ಮಾತಾಡಿ", "ಬೆಲೆ ಎಷ್ಟು", "ಭಾನುವಾರ ಅಂಗಡಿ ಇದೆಯಾ"],
    "jte-08": ["హలో, బ్లౌజ్ క్లాత్ రెండు మీటర్లు కావాలి", "మీటర్ ఎంత", "ఆదివారం వస్తాను", "@SILENCE:14"],
    "jte-09": ["నమస్తే అండీ, రేపు సాయంత్రం రావచ్చా", "ఓకే", "సరే థాంక్స్ బై"],
    "jte-10": ["హలో, ఆ చీర బేకు, ఎరుపు రంగులో", "ధర ఎంత", "మీరు ఎన్ని గంటల వరకు ఉంటారు", "సరే"],
    "jte-11": ["@TV:ಇವತ್ತಿನ ಸುದ್ದಿ, ಬೆಂಗಳೂರಿನಲ್ಲಿ ಮಳೆ ಜಾಸ್ತಿಯಾಗಿದೆ", "చీర ధర", "రేపు సాయంత్రం", "రెండు వేలు", "సరే బై"],
    "jkn-09": ["ನಮಸ್ಕಾರ, ನನಗೆ ಒಂದು ರೇಷ್ಮೆ ಸೀರೆ ಬೇಕಿತ್ತು", "ರವಿ ಕುಮಾರ್", "ಹುಬ್ಬಳ್ಳಿ ಧಾರವಾಡ", "ಬೆಲೆ ಎಷ್ಟು", "ಸರಿ ಬೈ"],
    "jkn-01": ["ನಮಸ್ಕಾರ, ನನಗೆ ಒಂದು ರೇಷ್ಮೆ ಸೀರೆ ಬೇಕಿತ್ತು", "ಅದರ ಬೆಲೆ ಎಷ್ಟು", "ಭಾನುವಾರ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತಾ", "ಸರಿ, ಧನ್ಯವಾದ, ಇಡ್ತೀನಿ"],
    "jkn-02": ["ಹಲೋ, ನಾಳೆ ಬೆಳಿಗ್ಗೆ ಅಂಗಡಿಗೆ ಬರಬಹುದಾ", "ಓಕೆ", "ಬೆಲೆ ಎಷ್ಟು", "ಏನೂ ಇಲ್ಲ, ಧನ್ಯವಾದ"],
    "jkn-03": ["ನಮಸ್ಕಾರ, ನನಗೆ ಹತ್ತಿ ಸೀರೆ ಬೇಕು", "ಓಕೆ", "@SILENCE:14"],
    "jkn-04": ["ನಮಸ್ಕಾರ ಅಕ್ಕ, ಬ್ಲೌಸ್ ಬಟ್ಟೆ ಮೀಟರ್ ಗೆ ಎಷ್ಟು", "ಅಂಗಡಿ ಎಷ್ಟು ಗಂಟೆಗೆ ಮುಚ್ಚುತ್ತೆ", "ತೆಲುಗಲ್ಲಿ ಮಾತಾಡಿ", "ధర ఎంత"],
    "jkn-05": ["ಹಲೋ, ಮದುವೆಗೆ ಸೀರೆ ನೋಡ್ತಾ ಇದ್ದೀನಿ", "ಕೆಂಪು ಬಣ್ಣದ್ದು ಬೇಕು", "ಬೆಲೆ ಎಷ್ಟು", "ಸರಿ ಬೈ"],
    "jkn-06": ["ನಮಸ್ಕಾರ, ಸಂಜೆ ಆರು ಗಂಟೆಗೆ ಅಂಗಡಿ ಇರುತ್ತಾ", "ಓಕೆ", "ಧನ್ಯವಾದ, ಇಡ್ತೀನಿ"],
    "jkn-07": ["ನಮಸ್ಕಾರ, ನನ್ನ ಹೆಸರು ರವಿ ಕುಮಾರ್", "ನನಗೆ ಸೀರೆ ಬೇಕಿತ್ತು, ಬೆಲೆ ಎಷ್ಟು", "ಭಾನುವಾರ ಬರಬಹುದಾ", "@SILENCE:14"],
    "jkn-08": ["ಹಲೋ, ನಿಮ್ಮ ಅಂಗಡಿಯಲ್ಲಿ ಇಳಕಲ್ ಸೀರೆ ಇದೆಯಾ", "ಎಷ್ಟು ಬೆಲೆ", "ಎಷ್ಟು ಗಂಟೆಗೆ ತೆರೆಯುತ್ತೀರಾ", "ಸರಿ"],
    "jhi-01": ["नमस्ते, मुझे एक सिल्क की साड़ी चाहिए थी", "उसकी कीमत कितनी है", "क्या रविवार को दुकान खुली रहती है", "ठीक है, धन्यवाद, रखती हूँ"],
    "jhi-02": ["नमस्ते जी, क्या मैं कल सुबह दुकान आ सकती हूँ", "ओके", "दाम कितना है", "बस इतना ही, धन्यवाद"],
    "jhi-03": ["हैलो, मुझे सूती साड़ी चाहिए", "ओके", "@SILENCE:14"],
    "jhi-04": ["नमस्ते, ब्लाउज़ का कपड़ा एक मीटर कितने का है", "दुकान कितने बजे बंद होती है", "तेलुगु में बात कीजिए", "ధర ఎంత"],
    "jhi-05": ["हैलो, शादी के लिए साड़ी देख रही हूँ", "लाल रंग में चाहिए", "कीमत बताइए", "ठीक है बाय"],
    "jhi-06": ["नमस्ते, शाम छह बजे दुकान खुली रहती है क्या", "ओके", "धन्यवाद, रखती हूँ"],
    "jhi-07": ["नमस्ते, मेरा नाम रवि कुमार है", "मुझे साड़ी चाहिए, कितने की है", "रविवार को आ सकते हैं", "@SILENCE:14"],
    "jhi-08": ["हैलो, आपकी दुकान में गढ़वाल साड़ी मिलती है", "कितने की है", "कितने बजे खुलती है", "ठीक है"],
    "jen-01": ["Hello, I am looking for a silk saree", "What is the price of that one", "Is the shop open on Sunday", "Okay, thank you, bye"],
    "jen-02": ["Hi, can I come to the shop tomorrow morning", "okay", "What would the price be", "Nothing else, thanks"],
    "jen-03": ["Hello, I need a cotton saree", "okay", "@SILENCE:14"],
    "jen-04": ["Hello, how much is blouse cloth per metre", "What time do you close", "Please speak in Telugu", "ధర ఎంత"],
    "jen-05": ["Hello madam, I need a saree for a wedding", "Something in red", "Tell me the price please", "Okay bye"],
    "jen-06": ["Hi, are you open at six in the evening", "okay", "Thanks, bye"],
    "jen-07": ["Hello, my name is Ravi Kumar", "I need a saree, how much is it", "Can I come on Sunday", "@SILENCE:14"],
    "jen-08": ["Hi, do you have Gadwal sarees in your shop", "How much", "What time do you open", "okay"],
}


def joint_calls() -> list[Call]:
    out: list[Call] = []
    for n, (key, lines) in enumerate(JOINT.items()):
        language = key[1:3]
        turns = []
        for line in lines:
            voice = ""
            if line.startswith("@TV:"):
                line, voice = line[4:], "Soumya"
            spoken_in = "kn" if any("\u0c80" <= ch <= "\u0cff" for ch in line) else "te" if any("\u0c00" <= ch <= "\u0c7f" for ch in line) else language
            turns.append(Turn(spoken_in, line, voice=voice or ("" if spoken_in == language else VOICES[spoken_in][0])))
        rate, pitch = FRESH_STYLE[n % len(FRESH_STYLE)]
        expect = "te" if key in ("jkn-04", "jhi-04", "jen-04") else "kn" if key == "jte-07" else ""
        out.append(Call(key, language, VOICES[language][n % len(VOICES[language])], turns, rate=rate, pitch=pitch, expect=expect))
    return out


def repeat_calls() -> list[Call]:
    fresh = {c.key: c for c in fresh_calls()}
    out = [fresh[k] for k in REPEAT_KEYS]
    for n, (key, lines) in enumerate(EXTRA.items()):
        language = key[1:3]
        turns = []
        for line in lines:
            voice = ""
            if line.startswith("@TV:"):
                line, voice = line[4:], "Soumya"
            turns.append(Turn(language, line, voice=voice))
        rate, pitch = FRESH_STYLE[n % len(FRESH_STYLE)]
        out.append(Call(key, language, VOICES[language][n % len(VOICES[language])], turns, rate=rate, pitch=pitch))
    return out


def fresh_calls() -> list[Call]:
    out: list[Call] = []
    for language, scripts in FRESH.items():
        for n, lines in enumerate(scripts):
            turns: list[Turn] = []
            for line in lines:
                voice = ""
                if line.startswith("@TV:"):
                    line = line[4:]
                    voice = "Soumya" if any("\u0c80" <= ch <= "\u0cff" for ch in line) else "Lekha"
                pause = 900 if "|" in line else 0
                turns.append(Turn(language, line.replace(" | ", " "), pause_ms=pause, voice=voice))
            rate, pitch = FRESH_STYLE[n % len(FRESH_STYLE)]
            out.append(Call(f"f{language}-{n + 1:02d}", language, VOICES[language][(n + 1) % len(VOICES[language])], turns, rate=rate, pitch=pitch))
    return out


# ---- the synthetic audio -------------------------------------------------------------------------------------------------------------------

def audio_name(call: Call, i: int) -> str:
    return f"{call.key}-t{i + 1}.pcm"   # (the fresh set's keys start with "f": no name is shared)


def make_audio(directory: Path, all_calls: list[Call]) -> int:
    """macOS `say` at 8 kHz, a highpass/lowpass as a phone line, a little steady noise, and the pause inside the turn: raw 16-bit 8 kHz mono files."""
    directory.mkdir(parents=True, exist_ok=True)
    rng = random.Random(7)
    made = 0
    for call in all_calls:
        for i, turn in enumerate(call.turns):
            target = directory / audio_name(call, i)
            if target.exists() or turn.text.startswith("@SILENCE"):
                continue
            parts = [turn.text]
            if turn.pause_ms and " " in turn.text:
                words = turn.text.split(" ")
                half = max(1, len(words) // 2)
                parts = [" ".join(words[:half]), " ".join(words[half:])]
            pcm = b""
            for k, part in enumerate(parts):
                aiff = directory / f".{target.stem}-{k}.wav"
                command = ["say", "-v", turn.voice or call.voice, "-o", str(aiff), "--file-format=WAVE", f"--data-format=LEI16@{RATE}"] + (["-r", str(call.rate)] if call.rate and not turn.voice else [])
                subprocess.run([*command, part], check=True)
                with wave.open(str(aiff)) as w:
                    pcm += w.readframes(w.getnframes())
                aiff.unlink()
                if k == 0 and len(parts) > 1:
                    pcm += b"\x00\x00" * (RATE * turn.pause_ms // 1000)
            shift = "" if call.pitch == 1.0 or turn.voice else f"asetrate={int(RATE * call.pitch)},aresample={RATE},atempo={1 / call.pitch:.4f},"   # another pitch, the same speed
            filtered = subprocess.run(["ffmpeg", "-v", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "-", "-af", f"{shift}highpass=f=300,lowpass=f=3400", "-f", "s16le", "-"], input=pcm, capture_output=True, check=True).stdout
            samples = memoryview(bytearray(filtered)).cast("h")
            level = rng.choice([60, 120, 200])   # steady background noise, about -50 to -44 dBFS
            for j in range(len(samples)):
                samples[j] = max(-32768, min(32767, samples[j] + int(rng.gauss(0, level))))
            target.write_bytes(b"\x00\x00" * (RATE // 4) + samples.tobytes() + b"\x00\x00" * (RATE // 4))
            made += 1
    return made


# ---- one call ------------------------------------------------------------------------------------------------------------------------------

@dataclass
class CallRun:
    key: str
    language: str
    began: str = ""
    ended: str = ""
    answered: bool = False
    turns_said: int = 0
    replies_heard: int = 0
    error: str = ""
    seconds: float = 0.0
    silence_end_s: float | None = None   # a "@SILENCE:N" turn: how long after its start the line closed (None: still open after N s)
    frames_late: int = 0   # caller frames sent more than 100 ms after their moment: above 0, this Mac was too busy and the call's audio is not trustworthy
    log: dict[str, Any] = field(default_factory=dict)


async def wait_reply(sim: PacedCaller, since: int, limit_s: float) -> bool:
    """Until the reply that began after `since` media pieces has finished playing (no new piece for REPLY_QUIET_S after what was received has played), or `limit_s`."""
    start = time.monotonic()
    while time.monotonic() - start < limit_s:
        media = sim.heard.media
        if len(media) > since:
            last_at, _ = media[-1]
            played = sum(len(a) for _, a in media[since:]) / RATE
            first_at = media[since][0]
            if time.monotonic() - sim._t0 > max(last_at, first_at + played) + REPLY_QUIET_S:   # (the simulator times each piece from its own start, set by connect)
                return True
        await asyncio.sleep(0.1)
    return len(sim.heard.media) > since


async def one(url: str, token: str, caller: str, line: str, call: Call, audio: Path) -> CallRun:
    out = CallRun(call.key, call.language)
    out.began = datetime.now(UTC).isoformat(timespec="seconds")
    t0 = time.monotonic()
    wire: SocketWire | None = None
    try:
        ws = await ws_client.connect(url + token, proxy=None, open_timeout=15, close_timeout=5, max_size=1_000_000)
        wire = SocketWire(ws)
        name = f"d-{call.key}-{uuid.uuid4().hex[:8]}"
        sim = PacedCaller(wire, call_id=name, stream_id=name, caller=caller, to=line)
        await sim.connect()
        quiet = b"\x00\x00" * (RATE * 2 // 50)   # 40 ms
        greeting = asyncio.ensure_future(wait_reply(sim, 0, GREETING_WAIT_S))
        while not greeting.done():
            await sim.say(quiet)   # a real line sends sound all the time
        out.answered = bool(sim.heard.media)
        for i, turn in enumerate(call.turns):
            if wire.closed_at is not None:
                break
            if turn.text.startswith("@SILENCE"):   # the caller says nothing for N seconds: does the line close (the goodbye after "anything else?"), and when?
                began_quiet, limit = time.monotonic(), float(turn.text.split(":", 1)[1])
                while time.monotonic() - began_quiet < limit and wire.closed_at is None:
                    await sim.say(quiet)
                if wire.closed_at is not None:
                    out.silence_end_s = round(wire.closed_at - began_quiet, 1)
                continue
            await sim.say((audio / audio_name(call, i)).read_bytes())
            out.turns_said += 1
            since = len(sim.heard.media)
            waiting = asyncio.ensure_future(wait_reply(sim, since, REPLY_WAIT_S))
            while not waiting.done() and wire.closed_at is None:
                await sim.say(quiet)
            if waiting.done() and waiting.result():
                out.replies_heard += 1
        if wire.closed_at is None:
            await sim.hang_up()
        out.frames_late = sim.late
    except Exception as exc:  # noqa: BLE001 - the class only: an error's text can carry the address, which holds the token
        out.error = exc.__class__.__name__
    finally:
        if wire is not None:
            try:
                await asyncio.wait_for(wire.wait_closed(), 8)
            except Exception:  # noqa: BLE001
                pass
    out.seconds = round(time.monotonic() - t0, 1)
    out.ended = datetime.now(UTC).isoformat(timespec="seconds")
    return out


# ---- what the revision logged, by the time of each call (codes and numbers only) ------------------------------------------------------------

def logged(project: str, revision: str, began: str, ended: str) -> dict[str, Any]:
    query = (f'resource.type="cloud_run_revision" AND resource.labels.revision_name="{revision}" AND timestamp>="{began}" AND timestamp<="{ended}" '
             'AND (jsonPayload.msg:"phone_language_" OR jsonPayload.msg:"phone_call_numbers")')
    raw = subprocess.run(["gcloud", "logging", "read", query, "--project", project, "--order=asc", "--limit", "200", "--format=value(jsonPayload.msg)"], capture_output=True, text=True, check=False).stdout
    turns: list[dict[str, str]] = []
    switches: list[dict[str, str]] = []
    languages: Any = None
    held: Any = None
    for line in raw.splitlines():
        if line.startswith("phone_language_turn "):
            turns.append(dict(kv.split("=", 1) for kv in line.split()[1:] if "=" in kv))
        elif line.startswith("phone_language_switch "):
            switches.append(dict(kv.split("=", 1) for kv in line.split()[1:] if "=" in kv))
        elif line.startswith("phone_call_numbers "):
            try:
                numbers = json.loads(line[line.index("{"):])
            except ValueError:
                continue
            languages = numbers.get("languages")
            held = numbers.get("listening_held")
    return {"turns": turns, "switches": switches, "languages": languages, "listening_held": held}


def summary(runs: list[CallRun], expected: dict[str, str]) -> dict[str, Any]:
    """Per language: right / never / wrong, the caller turn of the first switch to the right language, calls with more than one switch, every switch back, and the detector's confidence on the
    language. A Telugu call is right only with no switch at all, except one with a television, which is right when it ends in Telugu (and its switches are counted)."""
    by: dict[str, dict[str, Any]] = {}
    for run in runs:
        s = by.setdefault(run.language, {"calls": 0, "answered": 0, "right": 0, "never": 0, "wrong": 0, "by_turn": [], "multi_switch_calls": 0, "switch_backs": 0, "why": {}, "conf": [], "late_calls": []})
        if run.frames_late:
            s["late_calls"].append(run.key)   # thrown out: the audio was not sent on time; repeat it
            continue
        s["calls"] += 1
        s["answered"] += int(run.answered)
        switches = run.log.get("switches") or []
        want = expected.get(run.key) or run.language
        end = (run.log.get("languages") or {}).get("end") or (switches[-1]["to"] if switches else "te")
        if len(switches) > 1:
            s["multi_switch_calls"] += 1
        s["switch_backs"] += sum(1 for sw in switches if sw.get("to") == "te" and sw.get("from") != "te")
        for sw in switches:
            s["why"][sw.get("why", "?")] = s["why"].get(sw.get("why", "?"), 0) + 1
        if want == "te":
            tv = run.key in TV_CALLS
            ok = end == "te" and (tv or not switches)
            s["right" if ok else "wrong"] += 1
        elif end == want:
            s["right"] += 1
            first: dict[str, Any] = next((sw for sw in switches if sw.get("to") == want), {})
            by_turn = next((int(t["n"]) for t in run.log.get("turns") or [] if t.get("result") == "switch"), 0)
            s["by_turn"].append(int(first.get("turn", 0) or 0) or by_turn)
        elif not switches:
            s["never"] += 1
        else:
            s["wrong"] += 1
        for t in run.log.get("turns") or []:
            if t.get("said") == run.language and t.get("conf") not in (None, "-"):
                s["conf"].append(float(t["conf"]))
    for s in by.values():
        conf = sorted(s.pop("conf"))
        s["detector_conf_on_own_language"] = {"n": len(conf), "min": conf[0] if conf else None, "median": conf[len(conf) // 2] if conf else None, "below_0.8": sum(c < 0.8 for c in conf)}
        s["by_second_reply"] = sum(1 for t in s["by_turn"] if 0 < t <= 2)
    return by


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--list", action="store_true")
    p.add_argument("--make-audio", type=Path)
    p.add_argument("--audio", type=Path)
    p.add_argument("--base-url")
    p.add_argument("--only", choices=["kn", "hi", "en", "te"])
    p.add_argument("--set", choices=["first", "fresh", "repeat", "joint"], default="first", help="first: the 40 calls tuned on; fresh: other sentences and speakers, for proof; repeat: the run after the second review")
    p.add_argument("--keys", help="only these calls (comma-separated keys), e.g. a repeat of calls with late frames")
    p.add_argument("--max-calls", type=int, default=40)
    p.add_argument("--project", default="project-2757c07e-37d2-4167-88f")
    p.add_argument("--revision", help="the tag's revision name, to read its log afterwards")
    p.add_argument("--run", type=Path, help="write the results here (JSON)")
    a = p.parse_args(argv)
    chosen = calls() if a.set == "first" else fresh_calls() if a.set == "fresh" else repeat_calls() if a.set == "repeat" else joint_calls()
    all_calls = [c for c in chosen if a.only in (None, c.language) and (not a.keys or c.key in a.keys.split(","))][: a.max_calls]
    if a.list:
        for c in all_calls:
            print(c.key, c.voice, " | ".join(f"{t.text}{' (pause)' if t.pause_ms else ''}" for t in c.turns))
        return 0
    if a.make_audio:
        print(f"made {make_audio(a.make_audio, all_calls)} files in {a.make_audio}")
        return 0
    if not (a.audio and a.base_url and a.run and a.revision):
        p.error("--audio, --base-url, --revision and --run are needed to run calls")
    host = a.base_url.removeprefix("wss://").rstrip("/")
    if not STAGING_TAG.fullmatch(host):
        p.error("only a no-traffic tag of the staging service")
    token, caller, line = (os.environ.get(k, "") for k in ("VOICELINK_LOAD_TOKEN", "VOICELINK_LOAD_FROM", "VOICELINK_LOAD_TO"))
    if not (token and caller.startswith("+0099") and line.startswith("+0099")):
        p.error("VOICELINK_LOAD_TOKEN, and test numbers (+0099...) for VOICELINK_LOAD_FROM / VOICELINK_LOAD_TO")
    url = target(a.base_url)   # the load script's own checks: staging over wss only, never production
    runs: list[CallRun] = []
    for c in all_calls:   # one at a time: the log is read by each call's time
        run = asyncio.run(one(url, token, caller, line, c, a.audio))
        runs.append(run)
        print(f"{run.key}: answered={run.answered} turns={run.turns_said} replies={run.replies_heard} late={run.frames_late} {run.seconds}s {run.error}", flush=True)
        time.sleep(3)
    time.sleep(20)   # the log arrives late
    for i, run in enumerate(runs):
        ended = datetime.fromisoformat(run.ended) + timedelta(seconds=20)   # the call's summary line is written after the hang-up ...
        if i + 1 < len(runs):
            ended = min(ended, datetime.fromisoformat(runs[i + 1].began) - timedelta(seconds=1))   # ... but never into the next call (they are 3 s apart)
        run.log = logged(a.project, a.revision, run.began, ended.isoformat(timespec="seconds"))
    result = {"calls": [asdict(r) for r in runs], "summary": summary(runs, {c.key: c.expect for c in all_calls})}
    a.run.write_text(json.dumps(result, ensure_ascii=True, indent=1))
    print(json.dumps(result["summary"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
