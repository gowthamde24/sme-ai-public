"""Second independent review of the price reader (24 Dec 2026): right lists that were blocked, wrong prices that were said, ordinary sentences that were replaced. The sentences are the reviewer's."""

# ruff: noqa: E501
from __future__ import annotations

import time

import pytest

from app.assistant.runner import draft_amounts, money_amounts
from app.assistant.tools import State
from app.conversation.chunker import ClauseBuffer
from app.talk_training.guard import PRICE_SAFE, GuardedTts
from app.telephony import fact_pack as fp
from app.telephony import spoken_amounts as sa
from app.telephony.opening_store import opening_path
from tests.test_thousand_amounts import Voice

RUPEES = (1500, 2500, 4500, 8000, 12500, 15000, 15500, 18500, 20000, 22000, 35000, 50000, 75000, 100000, 150000)
ALLOWED = frozenset(r * 100 for r in RUPEES)
NAMES = frozenset({"green kanchi pattu saree", "banarasi silk", "dharmavaram pattu", "ధర్మవరం పట్టు చీర", "कांजीवरम साड़ी", "ಧರ್ಮಾವರಂ ರೇಷ್ಮೆ ಸೀರೆ"})
ASK = {"en": "how much is it?", "te": "ధర ఎంత?", "hi": "कीमत कितनी है?", "kn": "ಬೆಲೆ ಎಷ್ಟು?"}


def blocked(text: str, language: str, *turns: str, pieces: bool = False) -> bool:
    guard = GuardedTts(Voice(), [], allowed_paise=ALLOWED)
    guard.item_names, guard.own_numbers = NAMES, frozenset({515671, 1987})
    for turn in turns or ("ok",):
        guard.note_caller(turn)
    parts = [text]
    if pieces:
        buffer = ClauseBuffer()
        parts = [p for i in range(0, len(text), 4) for p in buffer.feed(text[i:i + 4])] + buffer.flush()
    for part in parts:
        guard.stream(part, language)
    return guard.amounts_blocked > 0


RIGHT = [
    ("te", "ముప్పావు లక్ష."),   # 75,000 is on the list: read right it is said
    ("kn", "ಮುಕ್ಕಾಲು ಲಕ್ಷ."),
    ("en", "It is fifteen thousand rupees."),
    ("en", "It is Rs 15,000."),
    ("en", "The price is ₹1,00,000."),
    ("en", "It is one lakh rupees."),
    ("en", "It is one lakh fifty thousand rupees."),
    ("en", "It is 1.5 lakh rupees."),
    ("en", "It is one and a half lakh rupees."),
    ("en", "It is one lakh and fifty thousand rupees."),
    ("en", "It is one and a half thousand rupees."),
    ("en", "It is twelve thousand five hundred rupees."),
    ("en", "It is twelve and a half thousand rupees."),
    ("en", "It is 12 thousand 500 rupees."),
    ("en", "It is twelve thousand 500 rupees."),
    ("en", "Sarees go from fifteen hundred to one lakh rupees."),
    ("en", "Sarees start from Rs 1,500 and go up to Rs 1,00,000."),
    ("en", "Our sarees range between 1,500 and 1,00,000 rupees."),
    ("en", "We have sarees at 15,000, 18,500 and 22,000 rupees."),
    ("en", "It costs Rs. 15,000/- only."),
    ("en", "It costs INR 15000."),
    ("en", "It's 15k."),
    ("en", "It is Rs.15000."),
    ("en", "It is 15,000 rupees, and the other one is 18,500 rupees."),
    ("en", "One is fifteen thousand and the other is eighteen thousand five hundred."),
    ("en", "It is fifteen thousand, five hundred rupees."),
    ("en", "From fifteen thousand to twenty thousand rupees."),
    ("en", "Between fifteen and twenty thousand rupees."),
    ("en", "From 1,500 rupees to 1 lakh rupees."),
    ("en", "Dharam idi padihenu velu rupayalu."),
    ("te", "దీని ధర పదిహేను వేల రూపాయలు అండి."),
    ("te", "దీని ధర పదిహేను వేల ఐదు వందల రూపాయలు."),
    ("te", "దీని ధర పదిహేనున్నర వేలు."),
    ("te", "ఇది పన్నెండున్నర వేల రూపాయలు."),
    ("te", "లక్ష రూపాయలు అవుతుంది."),
    ("te", "లక్షా యాభై వేల రూపాయలు."),
    ("te", "లక్ష యాభై వేల రూపాయలు."),
    ("te", "లక్షన్నర రూపాయలు."),
    ("te", "ఒకటిన్నర లక్షల రూపాయలు."),
    ("te", "వెయ్యిన్నర రూపాయలు."),
    ("te", "వెయ్యి ఐదు వందల రూపాయల నుంచి లక్ష రూపాయల వరకు ఉన్నాయి."),
    ("te", "1,500 నుంచి 1,00,000 వరకు ఉన్నాయి."),
    ("te", "₹1,500 నుండి ₹1,00,000 వరకు చీరలు ఉన్నాయి."),
    ("te", "పదిహేను వందల నుంచి లక్ష వరకు ఉన్నాయి."),
    ("te", "పదిహేను వేలు, పద్దెనిమిది వేల ఐదు వందలు, ఇరవై రెండు వేలు."),
    ("te", "పదిహేను వేలకు వస్తుంది."),
    ("te", "పదిహేను వేలు అవుతుందండి."),
    ("te", "పదిహేను వేలేనండి."),
    ("te", "15 వేల రూపాయలు."),
    ("te", "15,000 రూపాయలండి."),
    ("te", "15,500 రూపాయలు."),
    ("te", "పదిహేను నుంచి ఇరవై వేల వరకు."),
    ("te", "రెండున్నర వేలు."),
    ("te", "రెండు వేల ఐదువందలు."),
    ("te", "నాలుగున్నర వేలు."),
    ("te", "ముప్పై ఐదు వేల రూపాయలు."),
    ("te", "డెబ్బై ఐదు వేలు."),
    ("hi", "इसकी कीमत पंद्रह हजार रुपये है।"),
    ("hi", "साढ़े पंद्रह हजार रुपये।"),
    ("hi", "साढ़े बारह हजार रुपये है।"),
    ("hi", "डेढ़ हजार रुपये।"),
    ("hi", "डेढ़ हज़ार से एक लाख रुपये तक।"),
    ("hi", "डेढ़ लाख रुपये।"),
    ("hi", "ढाई हजार रुपये।"),
    ("hi", "साढ़े चार हजार रुपये।"),
    ("hi", "एक लाख रुपये।"),
    ("hi", "एक लाख पचास हजार रुपये।"),
    ("hi", "पंद्रह सौ रुपये से शुरू है।"),
    ("hi", "पंद्रह सौ से लेकर एक लाख तक।"),
    ("hi", "पंद्रह हजार पांच सौ रुपये।"),
    ("hi", "पन्द्रह हज़ार पाँच सौ रुपए।"),
    ("hi", "₹15,000 है जी।"),
    ("hi", "15 हजार रुपये, और दूसरी 18,500 रुपये।"),
    ("hi", "पंद्रह से बीस हजार रुपये।"),
    ("hi", "पंद्रह हजार से बीस हजार के बीच।"),
    ("hi", "पच्चीस सौ रुपये।"),
    ("hi", "1,500 रुपये से 1 लाख रुपये तक।"),
    ("hi", "पैंतीस हजार रुपये।"),
    ("hi", "पचहत्तर हजार रुपये।"),
    ("kn", "ಇದರ ಬೆಲೆ ಹದಿನೈದು ಸಾವಿರ ರೂಪಾಯಿ."),
    ("kn", "ಹದಿನೈದೂವರೆ ಸಾವಿರ ರೂಪಾಯಿ."),
    ("kn", "ಹನ್ನೆರಡೂವರೆ ಸಾವಿರ ರೂಪಾಯಿ."),
    ("kn", "ಒಂದೂವರೆ ಸಾವಿರ ರೂಪಾಯಿ."),
    ("kn", "ಒಂದೂವರೆ ಲಕ್ಷ ರೂಪಾಯಿ."),
    ("kn", "ಒಂದು ಲಕ್ಷ ರೂಪಾಯಿ."),
    ("kn", "ಒಂದು ಲಕ್ಷ ಐವತ್ತು ಸಾವಿರ ರೂಪಾಯಿ."),
    ("kn", "ಸಾವಿರದ ಐನೂರು ರೂಪಾಯಿ."),
    ("kn", "ಸಾವಿರದ ಐನೂರು ರೂಪಾಯಿಯಿಂದ ಒಂದು ಲಕ್ಷ ರೂಪಾಯಿವರೆಗೆ."),
    ("kn", "ಸಾವಿರದೈನೂರು ರೂಪಾಯಿ."),
    ("kn", "ಒಂದು ಸಾವಿರದ ಐನೂರು ರೂಪಾಯಿ."),
    ("kn", "ಹದಿನೈದು ಸಾವಿರದ ಐನೂರು ರೂಪಾಯಿ."),
    ("kn", "ಹದಿನೈದು ಸಾವಿರದ ಐದು ನೂರು ರೂಪಾಯಿ."),
    ("kn", "ಎರಡೂವರೆ ಸಾವಿರ ರೂಪಾಯಿ."),
    ("kn", "ನಾಲ್ಕೂವರೆ ಸಾವಿರ ರೂಪಾಯಿ."),
    ("kn", "₹1,500 ರಿಂದ ₹1,00,000 ವರೆಗೆ ಇದೆ."),
    ("kn", "15 ಸಾವಿರ ರೂಪಾಯಿ ಆಗುತ್ತದೆ."),
    ("kn", "15,000 ರೂಪಾಯಿಗಳು."),
    ("kn", "ಹದಿನೈದರಿಂದ ಇಪ್ಪತ್ತು ಸಾವಿರ ರೂಪಾಯಿ."),
    ("kn", "ಮೂವತ್ತೈದು ಸಾವಿರ ರೂಪಾಯಿ."),
    ("kn", "ಎಪ್ಪತ್ತೈದು ಸಾವಿರ."),
    ("kn", "ಎಂಟು ಸಾವಿರ ರೂಪಾಯಿ."),
]
WRONG = [
    ("en", "It is fourteen thousand rupees."),
    ("en", "It is fourteen thousand."),
    ("en", "It is one lakh ten thousand rupees."),
    ("en", "It is one lakh ten thousand."),
    ("en", "It is two lakhs."),
    ("en", "It is one and a quarter lakh."),
    ("en", "It is fourteen and a half thousand rupees."),
    ("en", "It is fourteen five hundred rupees."),
    ("en", "It is fourteen k."),
    ("en", "It is 14.5k."),
    ("en", "It is 14 grand."),
    ("en", "It's 14000 bucks."),
    ("en", "It is about nine hundred rupees."),
    ("en", "It is nine hundred only."),
    ("en", "It is nine ninety nine rupees."),
    ("en", "From fourteen to twenty thousand rupees."),
    ("en", "From fifteen to sixteen thousand rupees."),
    ("en", "You get 500 rupees off, so 14,500 rupees."),
    ("en", "You get five hundred off."),
    ("en", "It is Rs fourteen thousand."),
    ("en", "Fifteen thousand minus one thousand."),
    ("en", "Idhi padnalugu velu."),
    ("en", "Yeh chaudah hazaar rupaye hai."),
    ("en", "Yeh 14 hazaar hai."),
    ("en", "Idu hadinalku savira."),
    ("en", "It is 14 savira rupayi."),
    ("en", "Padnalugu vela rupayalu andi."),
    ("en", "It is fourteen thousand five hundred."),
    ("te", "పద్నాలుగు వేల రూపాయలు అండి."),
    ("te", "పద్నాలుగు వేలు."),
    ("te", "పద్నాలుగున్నర వేలు."),
    ("te", "లక్షా పది వేలు."),
    ("te", "లక్షా ఇరవై వేల రూపాయలు."),
    ("te", "రెండు లక్షలు."),
    ("te", "రెండున్నర లక్షలు."),
    ("te", "మూడున్నర వేలు."),
    ("te", "లక్షంపావు."),
    ("te", "పావు తక్కువ రెండు వేలు."),
    ("te", "పద్నాలుగు వేలండి."),
    ("te", "పద్నాలుగు వేలట."),
    ("te", "పద్నాలుగువేలుంటుంది."),
    ("te", "తొమ్మిది వందల రూపాయలు."),
    ("te", "తొమ్మిది వందలు అవుతుంది."),
    ("te", "తొమ్మిదొందలు."),
    ("te", "ఫోర్టీన్ థౌజండ్ రూపీస్."),
    ("te", "ఫిఫ్టీన్ హండ్రెడ్ ఫిఫ్టీ రూపీస్."),
    ("te", "పద్నాలుగు K."),
    ("te", "పద్నాలుగు వేల ఐదు వందలు."),
    ("te", "పద్నాలుగు నుంచి ఇరవై వేల వరకు."),
    ("te", "14 వేలు మాత్రమే."),
    ("te", "౧౪ వేలు."),
    ("te", "ఐదు వందల తగ్గింపు ఇస్తాం."),
    ("hi", "चौदह हजार रुपये।"),
    ("hi", "साढ़े चौदह हजार।"),
    ("hi", "पौने पंद्रह हजार रुपये।"),
    ("hi", "सवा लाख रुपये।"),
    ("hi", "सवा दो लाख।"),
    ("hi", "ढाई लाख रुपये।"),
    ("hi", "पौने दो हजार रुपये।"),
    ("hi", "सवा हजार रुपये।"),
    ("hi", "साढ़े तीन सौ रुपये।"),
    ("hi", "नौ सौ रुपये।"),
    ("hi", "नौ सौ में मिलेगी।"),
    ("hi", "एक लाख दस हजार रुपये।"),
    ("hi", "दो लाख।"),
    ("hi", "चौदह हजार पांच सौ।"),
    ("hi", "चौदह से बीस हजार।"),
    ("hi", "चौदह साढ़े चौदह हजार।"),
    ("hi", "फोर्टीन थाउजेंड रुपीज़।"),
    ("hi", "१४ हजार रुपये।"),
    ("hi", "१४,००० रुपये।"),
    ("hi", "14 हज़ार का है।"),
    ("hi", "चौदह हजारवाली।"),
    ("hi", "पाँच सौ की छूट मिलेगी।"),
    ("kn", "ಹದಿನಾಲ್ಕು ಸಾವಿರ ರೂಪಾಯಿ."),
    ("kn", "ಹದಿನಾಲ್ಕೂವರೆ ಸಾವಿರ."),
    ("kn", "ಒಂದು ಲಕ್ಷ ಹತ್ತು ಸಾವಿರ."),
    ("kn", "ಎರಡು ಲಕ್ಷ ರೂಪಾಯಿ."),
    ("kn", "ಎರಡೂವರೆ ಲಕ್ಷ."),
    ("kn", "ಒಂದು ಕಾಲು ಲಕ್ಷ."),
    ("kn", "ಒಂಬೈನೂರು ರೂಪಾಯಿ."),
    ("kn", "ಒಂಬೈನೂರಕ್ಕೆ ಸಿಗುತ್ತದೆ."),
    ("kn", "ಫೋರ್ಟೀನ್ ಥೌಸಂಡ್ ರುಪೀಸ್."),
    ("kn", "ಹದಿನಾಲ್ಕು ಸಾವಿರದ ಐನೂರು."),
    ("kn", "೧೪ ಸಾವಿರ ರೂಪಾಯಿ."),
    ("kn", "೧೪,೦೦೦ ರೂಪಾಯಿ."),
    ("kn", "ಹದಿನಾಲ್ಕು ಸಾವ್ರ ರೂಪಾಯಿ."),
    ("kn", "ಹದಿನಾಲ್ಕರಿಂದ ಇಪ್ಪತ್ತು ಸಾವಿರ."),
    ("kn", "ಐನೂರು ರೂಪಾಯಿ ಕಡಿಮೆ ಮಾಡುತ್ತೇವೆ."),
]


@pytest.mark.parametrize(("language", "text"), RIGHT)
def test_a_listed_price_is_said(language: str, text: str) -> None:
    assert not blocked(text, language) and not blocked(text, language, ASK[language]), fp.all_amounts_paise(text)


@pytest.mark.parametrize(("language", "text"), WRONG)
def test_a_price_that_is_not_listed_is_blocked(language: str, text: str) -> None:
    assert blocked(text, language) and blocked(text, language, ASK[language]), fp.all_amounts_paise(text)


# ---- ordinary sentences: nothing in them is a price
ORDINARY = [
    ("en", "Our shop is at 14-2-120, RS Road, Dharmavaram."),
    ("en", "The pin code is 515671."),
    ("en", "The PIN is 515 671."),
    ("en", "You can call us on 98480 12345."),
    ("en", "Our number is 9848012345."),
    ("en", "The landline is 08559 222333."),
    ("en", "We have been here since 1987."),
    ("en", "The shop started in 1987."),
    ("en", "We have been weaving for thirty five years."),
    ("en", "We have a hundred and fifty weavers."),
    ("en", "We have fifteen hundred designs."),
    ("en", "We have over two thousand sarees in the shop."),
    ("en", "There are 1200 sarees in stock."),
    ("en", "We have more than 10,000 happy customers."),
    ("en", "Ten thousand people visit us every year."),
    ("en", "The saree is 6.3 metres long."),
    ("en", "It is five and a half metres with the blouse piece."),
    ("en", "The saree is 5.5 metres and the blouse is 80 centimetres."),
    ("en", "The saree weighs 750 grams."),
    ("en", "It weighs about eight hundred grams."),
    ("en", "The silver zari is 500 grams."),
    ("en", "It is one and a half metres wide."),
    ("en", "The width is 48 inches."),
    ("en", "The blouse size is 38."),
    ("en", "We have sizes 32, 34, 36 and 38."),
    ("en", "We open at 9:30 in the morning."),
    ("en", "We are open from half past nine to nine."),
    ("en", "We close at half past eight."),
    ("en", "We open at nine thirty."),
    ("en", "We open at 10 and close at 9."),
    ("en", "Come between 10 and 11 tomorrow."),
    ("en", "The visit is on 28 December at 4 pm."),
    ("en", "The next one is on 5 January 2027."),
    ("en", "The festival offer ends on 31 December 2026."),
    ("en", "Delivery takes 5 to 7 days."),
    ("en", "It takes two weeks."),
    ("en", "It takes one and a half hours from Anantapur."),
    ("en", "We are 45 km from Anantapur."),
    ("en", "It is two hundred kilometres from Bangalore."),
    ("en", "We are 100 metres from the bus stand."),
    ("en", "The shop is five hundred metres from the railway station."),
    ("en", "Take bus number 1204."),
    ("en", "Your order number is 10452."),
    ("en", "The design number is 2045."),
    ("en", "It is Design 2045 in maroon."),
    ("en", "We have 12 colours in that one."),
    ("en", "I have noted two sarees for you."),
    ("en", "You asked for 25 sarees for the wedding."),
    ("en", "We can weave 100 sarees in a month."),
    ("en", "It is one hundred percent pure silk."),
    ("en", "It is 100% pure silk."),
    ("en", "The zari is 2 gram gold."),
    ("en", "The thread count is 14000."),
    ("en", "The Banarasi silk has 5600 threads."),
    ("en", "There are three hundred steps in weaving one."),
    ("en", "The first half of the week is less busy."),
    ("en", "Half of our sarees are handmade."),
    ("en", "You can pay half now and half later."),
    ("en", "The shop has 2 floors and 3000 square feet of space."),
    ("en", "We are on the second floor of 1204 MG Road."),
    ("en", "Please stay on the line for a thousand small reasons."),
    ("en", "A thousand thanks for calling."),
    ("en", "The Banarasi silk has a two year warranty and 14 designs."),
    ("en", "Room 204, second floor, near Kala Mandir."),
    ("te", "మా షాప్ 14-2-120, ఆర్ఎస్ రోడ్, ధర్మవరంలో ఉంది."),
    ("te", "పిన్ కోడ్ 515671 అండి."),
    ("te", "పిన్ కోడ్ ఐదు ఒకటి ఐదు ఆరు ఏడు ఒకటి."),
    ("te", "మా నంబర్ 9848012345."),
    ("te", "మా ఫోన్ నంబర్ 98480 12345 అండి."),
    ("te", "షాప్ 1987 నుంచి ఉంది."),
    ("te", "మేము పందొమ్మిది వందల ఎనభై ఏడు నుంచి ఇక్కడే ఉన్నాం."),
    ("te", "మేము పందొమ్మిది వందల ఎనభై ఏడులో మొదలుపెట్టాం."),
    ("te", "రెండు వేల ఇరవై ఆరులో కొత్త షాప్ తెరిచాం."),
    ("te", "ముప్పై ఐదు సంవత్సరాల నుంచి నేస్తున్నాం."),
    ("te", "మా దగ్గర నూట యాభై మంది నేతన్నలు ఉన్నారు."),
    ("te", "మా దగ్గర పదిహేను వందల డిజైన్లు ఉన్నాయి."),
    ("te", "మా దగ్గర రెండు వేల చీరలు ఉన్నాయి."),
    ("te", "మా దగ్గర వేల చీరలు ఉన్నాయి."),
    ("te", "మా దగ్గర వేలాది డిజైన్లు ఉన్నాయి."),
    ("te", "మా దగ్గర వందల రకాల చీరలు ఉన్నాయి."),
    ("te", "స్టాక్\u200cలో 1200 చీరలు ఉన్నాయి."),
    ("te", "పది వేల మంది కస్టమర్లు ఉన్నారు."),
    ("te", "పది వేల మందికి పైగా కస్టమర్లు మా దగ్గర కొన్నారు."),
    ("te", "చీర పొడవు 6.3 మీటర్లు."),
    ("te", "చీర ఐదున్నర మీటర్లు ఉంటుంది."),
    ("te", "చీర ఐదున్నర మీటర్ల పొడవు ఉంటుంది అండి."),
    ("te", "బ్లౌజ్\u200cతో కలిపి ఆరున్నర మీటర్లు."),
    ("te", "చీర బరువు 750 గ్రాములు."),
    ("te", "బరువు ఎనిమిది వందల గ్రాములు ఉంటుంది."),
    ("te", "వెడల్పు 48 అంగుళాలు."),
    ("te", "బ్లౌజ్ సైజు 38 అండి."),
    ("te", "సైజులు 32, 34, 36, 38 ఉన్నాయి."),
    ("te", "ఉదయం తొమ్మిదిన్నరకు తెరుస్తాం."),
    ("te", "పదిన్నర నుంచి తొమ్మిదిన్నర వరకు తెరిచి ఉంటుంది."),
    ("te", "ఉదయం తొమ్మిదిన్నర గంటలకు తెరుస్తాం."),
    ("te", "రాత్రి ఎనిమిదిన్నరకు మూస్తాం."),
    ("te", "9:30కి తెరుస్తాం."),
    ("te", "పదిహేను రోజులు పడుతుంది."),
    ("te", "డిసెంబర్ 28న నాలుగు గంటలకు రండి."),
    ("te", "జనవరి 5, 2027న మళ్ళీ తెరుస్తాం."),
    ("te", "డెలివరీకి ఐదు నుంచి ఏడు రోజులు పడుతుంది."),
    ("te", "అనంతపూర్ నుంచి గంటన్నర పడుతుంది."),
    ("te", "అనంతపూర్ నుంచి 45 కిలోమీటర్లు."),
    ("te", "బెంగళూరు నుంచి రెండు వందల కిలోమీటర్లు."),
    ("te", "బస్టాండ్ నుంచి వంద మీటర్ల దూరం."),
    ("te", "రైల్వే స్టేషన్ నుంచి ఐదు వందల మీటర్ల దూరంలో ఉంది."),
    ("te", "మీ ఆర్డర్ నంబర్ 10452."),
    ("te", "డిజైన్ నంబర్ 2045 అండి."),
    ("te", "అందులో 12 రంగులు ఉన్నాయి."),
    ("te", "మీ కోసం రెండు చీరలు రాసుకున్నాను."),
    ("te", "పెళ్లికి 25 చీరలు కావాలన్నారు కదా."),
    ("te", "నెలకు వంద చీరలు నేస్తాం."),
    ("te", "నెలకు వెయ్యి చీరలు నేస్తాం."),
    ("te", "వంద శాతం స్వచ్ఛమైన పట్టు."),
    ("te", "నూటికి నూరు శాతం పట్టు అండి."),
    ("te", "100% ప్యూర్ పట్టు అండి."),
    ("te", "ధర్మవరం పట్టు చీర లో 5600 దారాలు ఉంటాయి."),
    ("te", "రెండున్నర కిలోల బరువు ఉంటుంది."),
    ("te", "ఒక చీర నేయడానికి మూడున్నర రోజులు పడుతుంది."),
    ("te", "కోటిలింగాల వీధిలో మా షాప్ ఉంది."),
    ("te", "లక్ష్మి గారు మీకు ఫోన్ చేస్తారు."),
    ("te", "శ్రీ లక్ష్మి సిల్క్స్, ధర్మవరం."),
    ("te", "లక్షణమైన చీరలు ఉన్నాయి."),
    ("te", "రెండో అంతస్తులో రూమ్ 204."),
    ("te", "వెయ్యి ధన్యవాదాలు అండి."),
    ("te", "సాయంత్రం ఐదున్నర తర్వాత రండి."),
    ("hi", "हमारी दुकान 14-2-120, आर एस रोड, धर्मावरम में है।"),
    ("hi", "पिन कोड 515671 है।"),
    ("hi", "पिन कोड पांच एक पांच छह सात एक है।"),
    ("hi", "हमारा नंबर 9848012345 है।"),
    ("hi", "हमारा फोन नंबर 98480 12345 है।"),
    ("hi", "हम 1987 से यहाँ हैं।"),
    ("hi", "हम उन्नीस सौ सत्तासी से यहाँ हैं।"),
    ("hi", "दुकान 1987 में शुरू हुई थी।"),
    ("hi", "दो हजार छब्बीस में नई दुकान खुली।"),
    ("hi", "हम पैंतीस साल से बुनाई कर रहे हैं।"),
    ("hi", "हमारे पास डेढ़ सौ बुनकर हैं।"),
    ("hi", "हमारे पास पंद्रह सौ डिजाइन हैं।"),
    ("hi", "हमारे पास दो हजार साड़ियाँ हैं।"),
    ("hi", "हमारे पास हजारों साड़ियाँ हैं।"),
    ("hi", "हमारे पास सैकड़ों डिजाइन हैं।"),
    ("hi", "स्टॉक में 1200 साड़ियाँ हैं।"),
    ("hi", "दस हजार से ज्यादा ग्राहक हैं।"),
    ("hi", "हर साल दस हजार लोग आते हैं।"),
    ("hi", "साड़ी 6.3 मीटर लंबी है।"),
    ("hi", "साड़ी साढ़े पांच मीटर की है।"),
    ("hi", "ब्लाउज के साथ साढ़े छह मीटर है।"),
    ("hi", "डेढ़ मीटर का ब्लाउज है।"),
    ("hi", "साड़ी का वजन 750 ग्राम है।"),
    ("hi", "वजन आठ सौ ग्राम है।"),
    ("hi", "वजन डेढ़ किलो है।"),
    ("hi", "चौड़ाई 48 इंच है।"),
    ("hi", "ब्लाउज का साइज 38 है।"),
    ("hi", "साइज 32, 34, 36 और 38 हैं।"),
    ("hi", "सुबह साढ़े नौ बजे खुलती है।"),
    ("hi", "साढ़े नौ से साढ़े आठ बजे तक खुला है।"),
    ("hi", "रात साढ़े आठ बजे बंद होती है।"),
    ("hi", "दोपहर डेढ़ बजे आइए।"),
    ("hi", "दोपहर ढाई बजे आ सकते हैं।"),
    ("hi", "सवा दस बजे खुलती है।"),
    ("hi", "पौने नौ बजे बंद होती है।"),
    ("hi", "9:30 बजे खुलती है।"),
    ("hi", "28 दिसंबर को शाम चार बजे आइए।"),
    ("hi", "5 जनवरी 2027 को फिर खुलेगी।"),
    ("hi", "डिलीवरी में पांच से सात दिन लगते हैं।"),
    ("hi", "पंद्रह दिन लगेंगे।"),
    ("hi", "अनंतपुर से डेढ़ घंटा लगता है।"),
    ("hi", "अनंतपुर से 45 किलोमीटर है।"),
    ("hi", "बेंगलुरु से दो सौ किलोमीटर है।"),
    ("hi", "बस स्टैंड से सौ मीटर दूर है।"),
    ("hi", "स्टेशन से पांच सौ मीटर दूर है।"),
    ("hi", "आपका ऑर्डर नंबर 10452 है।"),
    ("hi", "डिजाइन नंबर 2045 है।"),
    ("hi", "इसमें 12 रंग हैं।"),
    ("hi", "आपके लिए दो साड़ियाँ नोट कर ली हैं।"),
    ("hi", "आपको शादी के लिए 25 साड़ियाँ चाहिए।"),
    ("hi", "महीने में सौ साड़ियाँ बुनते हैं।"),
    ("hi", "महीने में हजार साड़ियाँ बनती हैं।"),
    ("hi", "सौ प्रतिशत शुद्ध रेशम है।"),
    ("hi", "सौ फीसदी शुद्ध सिल्क है जी।"),
    ("hi", "100% शुद्ध सिल्क है।"),
    ("hi", "कांजीवरम साड़ी में 5600 धागे होते हैं।"),
    ("hi", "आधा पैसा अभी और आधा बाद में।"),
    ("hi", "लक्ष्मी जी आपको फोन करेंगी।"),
    ("hi", "लाखों ग्राहकों का भरोसा है।"),
    ("hi", "आपका बहुत बहुत धन्यवाद, सौ बार आइए।"),
    ("hi", "कमरा नंबर 204, दूसरी मंजिल।"),
    ("hi", "दुकान 3000 वर्ग फुट की है।"),
    ("kn", "ನಮ್ಮ ಅಂಗಡಿ 14-2-120, ಆರ್ ಎಸ್ ರಸ್ತೆ, ಧರ್ಮಾವರಂನಲ್ಲಿದೆ."),
    ("kn", "ಪಿನ್ ಕೋಡ್ 515671."),
    ("kn", "ಪಿನ್ ಕೋಡ್ ಐದು ಒಂದು ಐದು ಆರು ಏಳು ಒಂದು."),
    ("kn", "ನಮ್ಮ ನಂಬರ್ 9848012345."),
    ("kn", "ನಮ್ಮ ಫೋನ್ ನಂಬರ್ 98480 12345."),
    ("kn", "1987 ರಿಂದ ಇಲ್ಲಿದ್ದೇವೆ."),
    ("kn", "ಸಾವಿರದ ಒಂಬೈನೂರ ಎಂಬತ್ತೇಳರಿಂದ ಇಲ್ಲಿದ್ದೇವೆ."),
    ("kn", "ಎರಡು ಸಾವಿರದ ಇಪ್ಪತ್ತಾರರಲ್ಲಿ ಹೊಸ ಅಂಗಡಿ ತೆರೆದೆವು."),
    ("kn", "ಮೂವತ್ತೈದು ವರ್ಷಗಳಿಂದ ನೇಯುತ್ತಿದ್ದೇವೆ."),
    ("kn", "ನಮ್ಮಲ್ಲಿ ನೂರೈವತ್ತು ನೇಕಾರರು ಇದ್ದಾರೆ."),
    ("kn", "ನಮ್ಮಲ್ಲಿ ಸಾವಿರದ ಐನೂರು ಡಿಸೈನ್\u200cಗಳಿವೆ."),
    ("kn", "ನಮ್ಮಲ್ಲಿ ಎರಡು ಸಾವಿರ ಸೀರೆಗಳಿವೆ."),
    ("kn", "ನಮ್ಮಲ್ಲಿ ಸಾವಿರಾರು ಸೀರೆಗಳಿವೆ."),
    ("kn", "ನಮ್ಮಲ್ಲಿ ನೂರಾರು ಡಿಸೈನ್\u200cಗಳಿವೆ."),
    ("kn", "ಸ್ಟಾಕ್\u200cನಲ್ಲಿ 1200 ಸೀರೆಗಳಿವೆ."),
    ("kn", "ಹತ್ತು ಸಾವಿರ ಗ್ರಾಹಕರು ಇದ್ದಾರೆ."),
    ("kn", "ವರ್ಷಕ್ಕೆ ಹತ್ತು ಸಾವಿರ ಜನ ಬರುತ್ತಾರೆ."),
    ("kn", "ಸೀರೆ 6.3 ಮೀಟರ್ ಉದ್ದ ಇದೆ."),
    ("kn", "ಸೀರೆ ಐದೂವರೆ ಮೀಟರ್ ಇದೆ."),
    ("kn", "ಬ್ಲೌಸ್ ಸೇರಿ ಆರೂವರೆ ಮೀಟರ್."),
    ("kn", "ಅರ್ಧ ಮೀಟರ್ ಬ್ಲೌಸ್ ಪೀಸ್ ಇದೆ."),
    ("kn", "ಸೀರೆಯ ತೂಕ 750 ಗ್ರಾಂ."),
    ("kn", "ತೂಕ ಎಂಟುನೂರು ಗ್ರಾಂ ಇದೆ."),
    ("kn", "ಒಂದೂವರೆ ಕಿಲೋ ತೂಕ ಇದೆ."),
    ("kn", "ಅಗಲ 48 ಇಂಚು."),
    ("kn", "ಬ್ಲೌಸ್ ಸೈಜ್ 38."),
    ("kn", "ಸೈಜ್ 32, 34, 36 ಮತ್ತು 38 ಇವೆ."),
    ("kn", "ಬೆಳಿಗ್ಗೆ ಒಂಬತ್ತೂವರೆಗೆ ತೆರೆಯುತ್ತೇವೆ."),
    ("kn", "ಒಂಬತ್ತೂವರೆಯಿಂದ ಎಂಟೂವರೆವರೆಗೆ ತೆರೆದಿರುತ್ತದೆ."),
    ("kn", "ರಾತ್ರಿ ಎಂಟೂವರೆ ಗಂಟೆಗೆ ಮುಚ್ಚುತ್ತೇವೆ."),
    ("kn", "ಅರ್ಧ ಗಂಟೆಯಲ್ಲಿ ಫೋನ್ ಮಾಡುತ್ತಾರೆ."),
    ("kn", "9:30 ಕ್ಕೆ ತೆರೆಯುತ್ತೇವೆ."),
    ("kn", "ಡಿಸೆಂಬರ್ 28 ರಂದು ನಾಲ್ಕು ಗಂಟೆಗೆ ಬನ್ನಿ."),
    ("kn", "ಜನವರಿ 5, 2027 ರಂದು ಮತ್ತೆ ತೆರೆಯುತ್ತೇವೆ."),
    ("kn", "ಡೆಲಿವರಿಗೆ ಐದರಿಂದ ಏಳು ದಿನ ಬೇಕು."),
    ("kn", "ಹದಿನೈದು ದಿನ ಬೇಕಾಗುತ್ತದೆ."),
    ("kn", "ಅನಂತಪುರದಿಂದ ಒಂದೂವರೆ ಗಂಟೆ ಬೇಕು."),
    ("kn", "ಅನಂತಪುರದಿಂದ 45 ಕಿಲೋಮೀಟರ್."),
    ("kn", "ಬೆಂಗಳೂರಿನಿಂದ ಇನ್ನೂರು ಕಿಲೋಮೀಟರ್."),
    ("kn", "ಬಸ್ ನಿಲ್ದಾಣದಿಂದ ನೂರು ಮೀಟರ್ ದೂರ."),
    ("kn", "ರೈಲ್ವೆ ನಿಲ್ದಾಣದಿಂದ ಐನೂರು ಮೀಟರ್ ದೂರದಲ್ಲಿದೆ."),
    ("kn", "ನಿಮ್ಮ ಆರ್ಡರ್ ನಂಬರ್ 10452."),
    ("kn", "ಡಿಸೈನ್ ನಂಬರ್ 2045."),
    ("kn", "ಅದರಲ್ಲಿ 12 ಬಣ್ಣಗಳಿವೆ."),
    ("kn", "ನಿಮಗಾಗಿ ಎರಡು ಸೀರೆ ಬರೆದುಕೊಂಡಿದ್ದೇನೆ."),
    ("kn", "ಮದುವೆಗೆ 25 ಸೀರೆಗಳು ಬೇಕು ಅಂದಿರಿ."),
    ("kn", "ತಿಂಗಳಿಗೆ ನೂರು ಸೀರೆ ನೇಯುತ್ತೇವೆ."),
    ("kn", "ತಿಂಗಳಿಗೆ ಸಾವಿರ ಸೀರೆ ನೇಯುತ್ತೇವೆ."),
    ("kn", "ನೂರಕ್ಕೆ ನೂರು ಶುದ್ಧ ರೇಷ್ಮೆ."),
    ("kn", "ಶೇಕಡಾ ನೂರು ಶುದ್ಧ ರೇಷ್ಮೆ."),
    ("kn", "100% ಶುದ್ಧ ರೇಷ್ಮೆ."),
    ("kn", "ಧರ್ಮಾವರಂ ರೇಷ್ಮೆ ಸೀರೆ 5600 ದಾರಗಳಿಂದ ಆಗಿದೆ."),
    ("kn", "ಲಕ್ಷ್ಮಿ ಅವರು ನಿಮಗೆ ಫೋನ್ ಮಾಡುತ್ತಾರೆ."),
    ("kn", "ಲಕ್ಷಣವಾದ ಸೀರೆಗಳಿವೆ."),
    ("kn", "ಅರ್ಧ ಹಣ ಈಗ, ಅರ್ಧ ಆಮೇಲೆ."),
    ("kn", "ಎರಡನೇ ಮಹಡಿ, ರೂಮ್ 204."),
    ("kn", "ಅಂಗಡಿ 3000 ಚದರ ಅಡಿ ಇದೆ."),
    ("kn", "ಸಂಜೆ ಐದೂವರೆ ನಂತರ ಬನ್ನಿ."),
    ("kn", "ಸಾವಿರ ಧನ್ಯವಾದಗಳು."),
    ("kn", "ಲಕ್ಷಾಂತರ ಗ್ರಾಹಕರು ನಮ್ಮನ್ನು ನಂಬುತ್ತಾರೆ."),
]
# a thousand of something nobody counts is money on purpose
STILL_BLOCKED = {"Please stay on the line for a thousand small reasons."}


@pytest.mark.parametrize(("language", "text"), ORDINARY)
def test_an_ordinary_sentence_is_said(language: str, text: str) -> None:
    assert blocked(text, language) == (text in STILL_BLOCKED), (fp.all_amounts_paise(text), sa.bare_paise(text, names=NAMES))


# ---- several prices in one sentence
@pytest.mark.parametrize(("language", "text"), [("en", "The two are 15,000 and 18,500 rupees."), ("en", "Between 1500 and 100000 rupees."), ("te", "15,000 మరియు 18,500 రూపాయలు."), ("hi", "15,000 और 18,500 रुपये।"), ("kn", "15,000 ಮತ್ತು 18,500 ರೂಪಾಯಿ."),
                                                ("en", "We have it in 2 colours and 15,000 rupees is the price."), ("en", "2 sarees for 15,000 rupees and 20,000 rupees."), ("en", "Rs 15,000 and 750 grams."), ("en", "In 2025, 15,000 rupees."), ("en", "Order 10452, 15,000 rupees.")])
def test_a_list_of_listed_prices_is_said(language: str, text: str) -> None:
    assert not blocked(text, language), fp.all_amounts_paise(text)


@pytest.mark.parametrize(("language", "text"), [("en", "14000-20000 rupees."), ("en", "14000 to 20000 rupees."), ("en", "14000 - 20000 rupees"), ("en", "14000 to 20000"), ("te", "14000 నుంచి 20000 రూపాయల వరకు."), ("hi", "14000 से 20000 रुपये तक।"), ("kn", "14000 ರಿಂದ 20000 ರೂಪಾಯಿ."),
                                                ("en", "14,000/20,000 rupees"), ("en", "Rs 15000 to 19000"), ("en", "15,000, 14,000 rupees."), ("en", "15,000 and 14,000 rupees."), ("en", "14000 to 1 lakh")])
def test_every_end_of_a_range_is_checked(language: str, text: str) -> None:
    assert blocked(text, language), fp.all_amounts_paise(text)


def test_both_of_two_prices_with_a_stroke_are_read() -> None:
    assert set(fp.all_amounts_paise("15,000/20,000 rupees")) == {1500000, 2000000}


# ---- a price asked in other words, and the turn after it
@pytest.mark.parametrize("text", ["कितने की है?", "कितने का है?", "कितनी है?", "रेट बताइए", "क्या भाव है?", "प्राइस क्या है", "రేట్ చెప్పండి", "ప్రైస్ చెప్పండి", "కాస్ట్ ఎంత", "ಎಷ್ಟು?", "ರೇಟ್ ಹೇಳಿ", "ದರ ಏನು?", "ಪ್ರೈಸ್ ಹೇಳಿ", "What's the pricing?", "rates please", "prices?", "costs?", "what are the charges", "kitna hai?", "kitne ka hai", "entha?"])
def test_a_price_question_is_known(text: str) -> None:
    assert fp.asks_price(text), text


@pytest.mark.parametrize("text", ["ధర్మవరం చీరలు ఉన్నాయా?", "कितने बजे खुलती है?", "कितने लोग हैं?", "ತುಂಬಾ ಸುಂದರ ಸೀರೆ", "ಅದರ ಬಣ್ಣ ಯಾವುದು?", "ದರ್ಶನ ಯಾವಾಗ?", "Where is the shop?", "Do you have an exchange offer?"])
def test_another_question_is_not_a_price_question(text: str) -> None:
    assert not fp.asks_price(text), text


def test_a_price_stays_asked_for_two_turns_of_the_caller() -> None:
    assert blocked("నాలుగు వందల యాభై.", "te", "ధర ఎంత?", "మెరూన్ ది") and blocked("It is 950.", "en", "how much?", "the maroon one") and not blocked("It is 950.", "en", "how much?", "the maroon one", "thanks")


# ---- a plain number with nothing else to say it is a price
BARE_WRONG = [
    ("en", "It is 14000."),
    ("en", "It will be 14000."),
    ("en", "That one is 14000 only."),
    ("en", "The maroon one is 14000 and the green one is 15000."),
    ("en", "You can get it for 14000."),
    ("en", "This one comes to 14000."),
    ("en", "It starts at 14000."),
    ("en", "They go from 14000 to 20000."),
    ("en", "14000 for the silk one."),
    ("en", "Yes, 14000."),
    ("en", "It costs around 14000 with the blouse."),
    ("en", "The maroon saree, 14000."),
    ("en", "We sell it at 14000."),
    ("en", "The last one is 14000, and it is in stock."),
    ("te", "అది 14000 అవుతుంది."),
    ("te", "ఇది 14000 అండి."),
    ("te", "14000 పడుతుంది."),
    ("te", "మెరూన్ చీర 14000."),
    ("te", "అవును, 14000 అండి."),
    ("te", "14000 కి ఇస్తాం."),
    ("te", "14000 నుంచి 20000 వరకు ఉన్నాయి."),
    ("te", "ఆకుపచ్చ చీర 14000 ఉంటుంది."),
    ("te", "14000కి వస్తుంది."),
    ("te", "పట్టు చీరలు 14000 నుంచి మొదలవుతాయి."),
    ("hi", "यह 14000 का है।"),
    ("hi", "यह 14000 की है जी।"),
    ("hi", "14000 में मिल जाएगी।"),
    ("hi", "मैरून साड़ी 14000 की है।"),
    ("hi", "जी हाँ, 14000।"),
    ("hi", "14000 से 20000 तक हैं।"),
    ("hi", "14000 से शुरू होती हैं।"),
    ("hi", "हरी वाली 14000 है।"),
    ("hi", "वह 14000 पड़ेगी।"),
    ("hi", "14000 लगेंगे।"),
    ("kn", "ಇದು 14000 ಆಗುತ್ತದೆ."),
    ("kn", "ಇದು 14000 ಇದೆ."),
    ("kn", "ಹೌದು, 14000."),
    ("kn", "14000 ಕ್ಕೆ ಸಿಗುತ್ತದೆ."),
    ("kn", "14000 ರಿಂದ 20000 ವರೆಗೆ ಇದೆ."),
    ("kn", "ಮರೂನ್ ಸೀರೆ 14000."),
    ("kn", "ಹಸಿರು ಸೀರೆ 14000 ಮಾತ್ರ."),
    ("kn", "14000ಕ್ಕೆ ಕೊಡುತ್ತೇವೆ."),
]
BARE_ORDINARY = [
    ("en", "The model number is 12500."),
    ("en", "Your token is 4500."),
    ("en", "We have 14000."),
    ("en", "The bill number was 14000."),
    ("en", "Reference 14000."),
    ("en", "Your booking is 10450."),
    ("en", "We sold 12000 last year."),
    ("en", "We made 5000 for that wedding."),
    ("en", "Bus 1200 comes here."),
    ("en", "The house is 1250, Gandhi Nagar."),
    ("en", "The survey says 9000 and more."),
    ("te", "మీ బుకింగ్ నంబర్ 14500 అండి."),
    ("te", "టోకెన్ 4500 అండి."),
    ("te", "పోయిన ఏడాది 12000 అమ్మాము."),
    ("te", "ఇంటి నంబర్ 1250, గాంధీ నగర్."),
    ("te", "మీ రిఫరెన్స్ 14000 అండి."),
    ("hi", "आपका बुकिंग नंबर 14500 है।"),
    ("hi", "टोकन 4500 है।"),
    ("hi", "पिछले साल 12000 बेचीं।"),
    ("hi", "मकान नंबर 1250, गांधी नगर।"),
    ("hi", "आपका रेफरेंस 14000 है।"),
    ("kn", "ನಿಮ್ಮ ಬುಕಿಂಗ್ ನಂಬರ್ 14500."),
    ("kn", "ಟೋಕನ್ 4500."),
    ("kn", "ಕಳೆದ ವರ್ಷ 12000 ಮಾರಿದ್ದೇವೆ."),
    ("kn", "ಮನೆ ನಂಬರ್ 1250, ಗಾಂಧಿ ನಗರ."),
]


@pytest.mark.parametrize(("language", "text"), BARE_WRONG)
def test_a_plain_round_number_where_a_price_stands_is_checked(language: str, text: str) -> None:
    assert blocked(text, language) and blocked(text, language, ASK[language])
    assert not blocked(text.replace("14000", "15000"), language)


@pytest.mark.parametrize(("language", "text"), BARE_ORDINARY)
def test_a_plain_number_that_is_a_label_or_a_count_is_said(language: str, text: str) -> None:
    assert not blocked(text, language), sa.bare_paise(text, names=NAMES)


# ---- WhatsApp drafts and the assistant's own chat
@pytest.mark.parametrize(("text", "paise"), [("2 लाख रुपये", 20000000), ("రెండు లక్షల రూపాయలు", 20000000), ("one lakh rupees", 10000000), ("14,000 रुपए", 1400000), ("twenty rupees", 2000), ("₹2 लाख", 20000000), ("14 हजार रुपये", 1400000)])
def test_the_chat_reads_the_same_amounts_as_a_call(text: str, paise: int) -> None:
    assert set(money_amounts(text)) == {paise}


@pytest.mark.parametrize("text", ["15000 ki hai", "It is 14000.", "అది 14000 అండి.", "यह 14,000 की है।", "2 लाख रुपये"])
def test_a_draft_with_a_price_is_seen(text: str) -> None:
    assert draft_amounts(text)


@pytest.mark.parametrize("text", ["Half of our sarees are handmade.", "We have 1200 sarees in stock.", "We are here since 1987.", "పదిహేను వందల డిజైన్లు ఉన్నాయి."])
def test_a_draft_without_a_price_is_not_refused(text: str) -> None:
    assert not draft_amounts(text)


def test_an_unclear_amount_never_becomes_an_allowed_one() -> None:
    state = State()
    state.add("notes", __import__("uuid").uuid4(), "Notes", {}, None, money=(-1, 1500000))
    assert state.allowed_paise == {1500000}


# ---- the pieces of a sentence: they need the cutter of planner/right-times
PIECES = [
    ("en", "The maroon silk saree with zari is fourteen thousand five hundred rupees."),
    ("en", "The maroon silk saree with zari is fifteen thousand five hundred rupees."),
    ("en", "The price is ₹1,00,000."),
    ("en", "It is Rs 15,000."),
    ("en", "Sarees start from Rs 1,500 and go up to Rs 1,00,000."),
    ("hi", "यह साड़ी सुनहरे जरी बॉर्डर वाली दो लाख रुपये की है।"),
    ("hi", "इस साड़ी की कीमत जरी बॉर्डर के साथ चौदह हजार पांच सौ रुपये है।"),
    ("te", "ఈ మెరూన్ పట్టు చీర జరీ బోర్డర్\u200cతో పద్నాలుగు వెయ్యి ఐదు వందల రూపాయలు."),
    ("te", "ఈ మెరూన్ పట్టు చీర జరీ బోర్డర్ పద్నాలుగు వేల ఐదు వందలు అండి."),
    ("te", "ఈ మెరూన్ పట్టు చీర జరీ బోర్డర్ పదిహేను వేల ఆరు వందలు అండి."),
    ("kn", "ಈ ಮರೂನ್ ರೇಷ್ಮೆ ಸೀರೆ ಜರಿ ಬಾರ್ಡರ್ ಹದಿನಾಲ್ಕು ಸಾವಿರದ ಐನೂರು ರೂಪಾಯಿ."),
    ("kn", "ಈ ರೇಷ್ಮೆ ಸೀರೆ ಜರಿ ಬಾರ್ಡರ್ ಹದಿನೈದು ಸಾವಿರದ ಆರುನೂರು."),
]
PIECES_WRONG = {t for _, t in PIECES if any(w in t for w in ("fourteen", "दो लाख", "चौदह", "పద్నాలుగు", "ఆరు వందలు", "ಹದಿನಾಲ್ಕು", "ಆರುನೂರು"))}


@pytest.mark.xfail(reason="cut inside the amount by app/conversation/chunker.py: mended on planner/right-times, to be run when both are joined", strict=False)
@pytest.mark.parametrize(("language", "text"), PIECES)
def test_a_price_cut_into_pieces(language: str, text: str) -> None:
    assert blocked(text, language, pieces=True) == (text in PIECES_WRONG)


# ---- the rest
def test_a_recording_kept_before_this_check_is_not_played_again() -> None:
    import hashlib
    import uuid

    tenant = uuid.uuid4()
    assert opening_path(tenant, "te", "v", "Hello") != f"{tenant}/{hashlib.sha256(b'te|v|Hello').hexdigest()}.pcm"


@pytest.mark.parametrize("text", ["1," * 20000, "1,1" * 14000, "14,000-" * 6000, "half " * 8000, "9" * 40000, "15 thousand " * 3500])
def test_a_very_long_line_is_read_in_time_and_never_passed(text: str) -> None:
    start = time.process_time()
    amounts = fp.all_amounts_paise(text, price_context=True) + sa.bare_paise(text, price_context=True)
    assert time.process_time() - start < 1.5
    assert amounts or text.startswith("half")


def test_a_long_text_is_read_to_its_end() -> None:
    assert set(fp.all_amounts_paise("We weave silk sarees. " * 400 + "Rs 14,000. " + "Come and see. " * 400)) == {1400000}


def test_a_safe_line_is_what_the_caller_hears() -> None:
    voice = Voice()
    GuardedTts(voice, [], allowed_paise=ALLOWED).stream("14 grand.", "en")
    assert voice.said == [PRICE_SAFE["en"]]


def test_the_database_test_runs_the_migrations_own_fill() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[3] / "supabase"
    fill = [line for line in (root / "migrations/20261231998810_phone_knows_unphotographed_items.sql").read_text().splitlines() if line.startswith("update public.catalogue_items")]
    assert len(fill) == 1 and fill[0] in (root / "tests/database/470_phone_knows_unphotographed_items.test.sql").read_text()
