"""An English word inside a Telugu, Hindi or Kannada sentence is understood in Latin letters as it is in the sentence's own (26 Dec 2026: a newer recogniser may write either)."""

# ruff: noqa: E501

from __future__ import annotations

import re

import pytest

from app.autoreply.location import asks_for_location
from app.borrowed_words import _BORROWED, in_its_letters, without_hyphens
from app.conversation import fillers, turntaking
from app.conversation.providers import closing_pace
from app.not_answered import questions
from app.send_on_request import matcher
from app.send_on_request.request import request_kind
from app.telephony import (
    call_samples,
    call_session,
    clock_words,
    closing,
    fact_pack,
    language_ear,
    language_rule,
    line,
    spoken_amounts,
    visit_question,
)
from app.telephony.language_ear import about_calls, caller_backs
from app.telephony.triggers import person_requested, refusal_kind, stop_requested, wants_call
from tests import test_do_not_call_on_calls as calls


@pytest.mark.parametrize("text", ["call मत करना", "Call मत करो", "phone मत करना", "दोबारा call मत करना", "number हटा दो", "call చేయకండి", "ఇంక call చేయకండి", "number తీసేయండి", "call ಮಾಡಬೇಡಿ", "ಮತ್ತೆ phone ಮಾಡಬೇಡಿ"])
def test_do_not_call_me(text: str) -> None:
    assert stop_requested(text) and not wants_call(text)


@pytest.mark.parametrize("text", ["call మత్", "मेरी call मत काटना", "call कीजिए", "call చేయండి", "call ಮಾಡಿ", "shop से call आया था", "owner ने call किया", "ఇప్పుడు call చేయకుండా message పంపండి"])
def test_other_calls_are_no_refusal(text: str) -> None:
    assert refusal_kind(text) is None


@pytest.mark.parametrize("text", ["owner తో మాట్లాడాలి", "ownerతో మాట్లాడాలి", "manager తో మాట్లాడాలి", "owner से बात करनी है", "Manager से बात करनी है", "owner ಜೊತೆ ಮಾತಾಡಬೇಕು", "manager ಜೊತೆ ಮಾತಾಡಬೇಕು"])
def test_wants_a_person(text: str) -> None:
    assert person_requested(text)


@pytest.mark.parametrize("text", ["నేను మా owner తో మాట్లాడాలి", "मेरे owner से बात करनी है", "house owner తో మాట్లాడాలి", "owner से बात करके बताऊंगा", "owner ఎవరు", "owner నంబర్ ఇవ్వండి"])
def test_their_own_owner_is_not_ours(text: str) -> None:
    assert not person_requested(text)


@pytest.mark.parametrize("text", ["address చెప్పండి", "location పంపండి", "shop address చెప్పండి", "మీ address ఏంటి", "shop ఎక్కడ ఉంది", "address भेजो", "दुकान का address बताइए", "shop कहां है", "location ಕಳಿಸಿ", "address ಹೇಳಿ"])
def test_where_is_the_shop(text: str) -> None:
    assert asks_for_location(text)


@pytest.mark.parametrize("text", ["నా address పంపండి", "my address పంపండి", "order address చెప్పండి", "address 12 పంపండి", "delivery address चेप्पండి"])
def test_another_address_is_not_the_shops(text: str) -> None:
    assert not asks_for_location(text)


@pytest.mark.parametrize(("text", "half"), [("Monday eleven बजे आऊंगा", ""), ("Monday eleven ಗಂಟೆಗೆ ಬರ್ತೀನಿ", ""), ("Monday eleven గంటలకి వస్తాను", ""), ("सुबह eleven बजे", "am"), ("ఉదయం Eleven గంటలకి", "am")])
def test_the_hour_is_read(text: str, half: str) -> None:
    (time,) = clock_words.read(text)
    assert (time.minute, time.role, time.half, time.clear) == (660, "at", half, True)


def test_a_length_of_time_is_no_hour() -> None:
    assert clock_words.read("eleven గంటలు పడుతుంది") == [] == clock_words.read("two ಗಂಟೆಗಳು ಬೇಕು")


@pytest.mark.parametrize("text", ["Monday 11 కి రండి", "సోమవారం 11 కి రండి", "Monday morning 11 కి రండి", "Monday eleven కి రండి", "Tuesday 5 ಗೆ ಬನ್ನಿ", "सोमवार 11 को आइए", "రేపు 11కి రండి", "ನಾಳೆ 11 ಕ್ಕೆ ಬನ್ನಿ"])
def test_a_day_and_an_hour_are_no_amount(text: str) -> None:
    assert fact_pack.amounts_said(text) == []


@pytest.mark.parametrize("text", ["saree 11 కి ఇస్తాం", "Monday 500 కి ఇస్తాం", "Monday 11 వేలకి ఇస్తాం", "Monday 11 రూపాయలకి ఇస్తాం", "Monday 11", "సోమవారం 1100 కి", "Monday 11 కి, saree 900"])
def test_an_amount_beside_a_day_is_still_one(text: str) -> None:
    assert fact_pack.amounts_said(text)


def test_an_asked_price_is_never_hidden() -> None:
    assert clock_words.without_times("Monday 11 కి", price_asked=True) == "Monday 11 కి"


def test_the_letters_of_the_sentence() -> None:
    assert in_its_letters("Owner से call") == "ओनर से कॉल" and in_its_letters("ownerతో") == "ఓనర్తో"
    for same in ("call the owner", "recall చేయండి", "phones ఉన్నాయా", "", "கால் call"):
        assert in_its_letters(same) == same


# the same sentence as a recogniser writes it: (its own letters, English words in Latin letters)
_SAME = [
    ("te", "గ్రీన్ కలర్ సారీస్ ఉన్నాయా", "green colour sarees ఉన్నాయా"), ("te", "ఫోటోస్ వాట్సాప్ చేయండి", "photos WhatsApp చేయండి"), ("te", "కాల్ బ్యాక్ చేయండి", "call back చేయండి"), ("te", "డెలివరీ అవైలబుల్ ఉందా", "delivery available ఉందా"),
    ("te", "అపాయింట్‌మెంట్ బుక్ చేయండి", "appointment book చేయండి"), ("te", "టుమారో వస్తాను", "tomorrow వస్తాను"), ("te", "ప్రైస్ ఎంత", "price ఎంత"), ("te", "డిస్కౌంట్ ఉందా", "discount ఉందా"),
    ("hi", "फोटो व्हाट्सएप कर दीजिए", "photo WhatsApp कर दीजिए"), ("hi", "कॉल मत करना", "call मत करना"), ("hi", "ओनर से बात करनी है", "owner से बात करनी है"), ("kn", "ಫೋಟೋ ವಾಟ್ಸಾಪ್ ಮಾಡಿ", "photo WhatsApp ಮಾಡಿ"), ("kn", "ಡೆಲಿವರಿ ಇದೆಯಾ", "delivery ಇದೆಯಾ"),
]


@pytest.mark.parametrize(("language", "own", "mixed"), _SAME)
def test_both_spellings_say_the_same_about_the_language(language: str, own: str, mixed: str) -> None:
    assert caller_backs(own, language) and caller_backs(mixed, language)
    for current in ("te", "hi", "kn"):
        assert language_rule.decide(current, own) == language_rule.decide(current, mixed)
    assert language_ear.about_calls(own) is None or language_ear.about_calls(mixed) is not None


@pytest.mark.parametrize("text", ["green colour sarees", "wedding collection photos", "Monday morning appointment", "home delivery available"])
def test_english_things_alone_are_no_english_speaker(text: str) -> None:
    streak: tuple[str | None, int] = (None, 0)
    for _ in range(3):
        decision = language_rule.decide("te", text, streak)
        assert decision.switch_to is None
        streak = decision.streak


def test_an_english_speaker_still_moves_the_call() -> None:
    first = language_rule.decide("te", "do you have green sarees")
    assert language_rule.decide("te", "what is the price", first.streak).switch_to == "en"


def test_an_english_name_backs_no_other_script() -> None:
    assert not caller_backs("thank you bye", "te") and not caller_backs("okay", "kn") and not caller_backs("photos పంపండి", "kn")


@pytest.mark.parametrize("text", ["ఓకే", "okay", "ఓకే అండి", "okay అండి", "ओके जी", "okay जी", "ಓಕೆ", "okay"])
def test_okay_does_not_stop_the_assistant(text: str) -> None:
    assert line.only_backchannel(text)


@pytest.mark.parametrize("text", ["థాంక్ యూ", "thank you", "ओके थैंक यू", "okay thank you", "ಓಕೆ ಥ್ಯಾಂಕ್ ಯೂ", "okay thank you", "థ్యాంక్ యూ అండి", "thank you అండి"])
def test_thank_you(text: str) -> None:
    assert closing.polite_only(text) and closing.thanks_only(text) and closing.nothing_more(text) and visit_question.acknowledges(text) and closing_pace(text) < 1.0
    assert questions.clean(text) is None


@pytest.mark.parametrize("text", ["ఓకే", "okay", "హలో", "hello", "thank you", "ओके", "ಹಲೋ"])
def test_no_question_was_asked(text: str) -> None:
    assert questions.clean(text) is None


@pytest.mark.parametrize("text", ["డెలివరీ ఉందా", "delivery ఉందా", "okay delivery ఉందా", "price ఎంత", "1000?"])
def test_a_question_is_kept(text: str) -> None:
    assert questions.clean(text) == text


@pytest.mark.parametrize(("language", "text"), [("te", "కాల్ చేయకండి"), ("te", "call చేయకండి"), ("te", "call చేయొద్దు"), ("hi", "कॉल मत करना"), ("hi", "call मत करना"), ("kn", "ಕಾಲ್ ಮಾಡ್ಬೇಡಿ"), ("kn", "call ಮಾಡ್ಬೇಡಿ")])
def test_do_not_call_is_no_order_to_call(language: str, text: str) -> None:
    assert not turntaking.is_command(text, language)
    assert not call_session.filler_wanted(text)
    if language != "te":   # (Telugu "కాల్" has always been answered with "సరే అండీ")
        assert fillers.situation(text) is None


@pytest.mark.parametrize("text", ["call చేయండి", "send it to లక్ష్మి", "message లక్ష్మి కు", "call करो ना", "book appointment for రమేష్"])
def test_an_order_is_still_one(text: str) -> None:
    assert turntaking.is_command(text) and fillers.situation(text) == fillers.ACK


@pytest.mark.parametrize("pin", ["te", "hi", "kn"])
@pytest.mark.parametrize("text", ["thank you bye", "okay thank you", "hello good morning", "one minute"])
def test_a_goodbye_in_latin_letters_is_not_the_television(pin: str, text: str) -> None:
    assert not turntaking.foreign_to_pin(text, pin)
    assert turntaking.foreign_to_pin("this is the news of the day", pin)


@pytest.mark.parametrize("text", ["ఫోటోలు పంపండి", "photoలు పంపండి", "photos పంపండి", "फोटो भेजिए", "photo भेजिए", "ಫೋಟೋಗಳು ಕಳಿಸಿ", "photoಗಳು ಕಳಿಸಿ"])
def test_photos_asked_for_in_writing(text: str) -> None:
    assert request_kind(text) == "photos" and matcher.residue(text) == []


@pytest.mark.parametrize("text", ["photoలు వద్దు", "photoలు మళ్ళీ పంపండి", "photoలు ఎప్పుడు పంపండి"])
def test_photos_not_asked_for(text: str) -> None:
    assert request_kind(text) is None


@pytest.mark.parametrize(("text", "minute"), [
    ("half past two గంటలకి", 150), ("half past two बजे", 150), ("half past two ಗಂಟೆಗೆ", 150), ("quarter past five बजे", 315), ("quarter to five గంటలకి", 285), ("ten forty five ಗಂಟೆಗೆ", 645), ("eleven thirty बजे", 690), ("పొద్దున half past ten గంటలకి", 630)])
def test_an_hour_with_its_minutes(text: str, minute: int) -> None:
    assert [t.minute for t in clock_words.read(text)] == [minute]


@pytest.mark.parametrize("text", ["साढ़े five बजे", "सवा five बजे", "पौने six बजे", "twenty five గంటలకి", "one two గంటలకి", "one గంట పడుతుంది", "one ಗಂಟೆ ಆಗುತ್ತೆ"])
def test_a_number_that_is_not_the_hour_is_not_read(text: str) -> None:
    assert clock_words.read(text) == []


@pytest.mark.parametrize("text", ["calls చేయకండి", "కాల్స్ చేయకండి", "calls मत करो", "कॉल्स मत करो", "calls ಮಾಡಬೇಡಿ", "ಕಾಲ್ಸ್ ಮಾಡಬೇಡಿ", "నన్ను disturb చేయకండి", "నన్ను డిస్టర్బ్ చేయకండి", "मुझे disturb मत करो", "मुझे डिस्टर्ब मत करो", "ನನಗೆ disturb ಮಾಡಬೇಡಿ", "ನನಗೆ ಡಿಸ್ಟರ್ಬ್ ಮಾಡಬೇಡಿ"])
def test_do_not_disturb(text: str) -> None:
    assert stop_requested(text)


@pytest.mark.parametrize("text", ["calls రావట్లేదు", "disturb చేసినందుకు sorry", "మీ calls వచ్చాయి", "आपके calls आए थे"])
def test_other_calls_and_disturbances_are_no_refusal(text: str) -> None:
    assert refusal_kind(text) is None


@pytest.mark.parametrize("text", [
    "bank manager తో మాట్లాడాలి", "బ్యాంక్ మేనేజర్ తో మాట్లాడాలి", "bank manager से बात करनी है", "बैंक मैनेजर से बात करनी है", "owner से बात हो गई", "ओनर से बात हो गई", "manager से बात हो चुकी है", "owner से बात नहीं करनी", "ओनर से बात नहीं करनी है",
    "manager से बात करने की जरूरत नहीं", "owner తో మాట్లాడాల్సిన అవసరం లేదు", "owner ಜೊತೆ ಮಾತಾಡಿದೆ"])
def test_no_wish_for_our_owner(text: str) -> None:
    assert not person_requested(text)


@pytest.mark.parametrize("text", ["owner से बात हो सकती है क्या, owner से बात करनी है", "bank manager से बात हो गई, अब owner से बात करनी है", "आपके owner से बात करनी है"])
def test_a_wish_beside_it_still_counts(text: str) -> None:
    assert person_requested(text)


SHOP_NAMES = frozenset({"mutton curry", "paneer tikka"})


@pytest.mark.parametrize("text", [
    "2 chicken biryani", "1 chocolate cake", "2 chicken biryani, 1 mutton biryani parcel కావాలి.", "1 red velvet cake and 2 paneer biryanis please.", "One red velvet cake and. 2 Paneer Biryani.", "2 చికెన్ బిర్యానీ, ఒక మటన్ బిర్యానీ పార్సెల్ కావాలి.",
    "1 चॉकलेट cake और पनीर बिरयानी दें।", "2 ಚಿಕನ್ ಬಿರಿಯಾನಿ ಪಾರ್ಸೆಲ್ ಬೇಕು.", "నాకు 3 చీరలు కావాలి", "I want 3 green sarees", "2 mutton curry", "and 4 paneer tikka",
])
def test_so_many_of_a_thing_is_no_amount(text: str) -> None:
    assert fact_pack.amounts_said(text, SHOP_NAMES) == []


@pytest.mark.parametrize(("text", "rupees"), [
    ("1500 saree", 1500), ("saree 1500", 1500), ("Rs 12", 12), ("Rs 12 biryani", 12), ("biryani 90", 90), ("chai 10, 20 biryani", 20), ("tea 20 biryani 90", 20), ("biryani is 90", 90), ("2 chicken biryani 500", 500), ("2 biryani 90", 90), ("for 90 biryani", 90),
    ("90 rupees biryani", 90), ("It is 90. Biryani is fresh", 90), ("90 only cake", 90), ("150 biryani", 150), ("50 for one cake", 50), ("price 50 cake", 50), ("బిర్యానీ 90", 90), ("कीमत 90 बिरयानी", 90), ("2 बिरयानी 180", 180), ("ಬಿರಿಯಾನಿ 90", 90), ("1 biryani is 90", 90),
])
def test_a_real_price_beside_a_thing_stays_one(text: str, rupees: int) -> None:
    assert rupees * 100 in fact_pack.amounts_said(text, SHOP_NAMES)


# ---- the review of 27 Dec 2026: in doubt a wish is a wish, and "do not disturb" somebody else is no refusal of calls -------------------------------------


@pytest.mark.parametrize("text", [
    "మీ స్కూల్ మేనేజర్ తో మాట్లాడాలి", "మీ school manager తో మాట్లాడాలి", "स्कूल मैनेजर से बात कराइए", "school manager से बात कराइए", "ನಿಮ್ಮ ಅಪಾರ್ಟ್‌ಮೆಂಟ್ ಮ್ಯಾನೇಜರ್ ಜೊತೆ ಮಾತಾಡಬೇಕು", "ನಿಮ್ಮ apartment manager ಜೊತೆ ಮಾತಾಡಬೇಕು",
    "అ మీ కాలేజీ ఓనర్ తో మాట్లాడాలి", "అ మీ college owner తో మాట్లాడాలి", "अपार्टमेंट मालिक से बात करनी है", "apartment owner से बात करनी है", "building owner से बात करनी है",
    "मालिक से बात हो गई थी, उनसे दोबारा बात करनी है", "owner से बात हो गई थी, उनसे दोबारा बात करनी है", "ಮಾಲೀಕರ ಜೊತೆ ಮಾತಾಡಿದೆ, ಮತ್ತೆ ಮಾತಾಡಬೇಕು", "owner ಜೊತೆ ಮಾತಾಡಿದೆ, ಮತ್ತೆ ಮಾತಾಡಬೇಕು", "ಮಾಲೀಕರ ಜೊತೆ ಮಾತಾಡಿದೆ. ಮತ್ತೆ ಮಾತಾಡಬೇಕು",
    "मालिक से बात हुई थी, उनसे बात करनी है", "owner से बात नहीं करनी, manager से बात करनी है", "फिर से owner से बात हो गई तो अच्छा",
    "మీ బ్యాంక్ మేనేజర్ తో మాట్లాడాలి", "మీ bank manager తో మాట్లాడాలి", "आपके बैंक मैनेजर से बात करनी है", "आपके bank manager से बात करनी है", "ನಿಮ್ಮ ಬ್ಯಾಂಕ್ ಮ್ಯಾನೇಜರ್ ಜೊತೆ ಮಾತಾಡಬೇಕು", "ನಿಮ್ಮ bank manager ಜೊತೆ ಮಾತಾಡಬೇಕು",
])
def test_in_doubt_a_person_is_wished_for(text: str) -> None:
    assert person_requested(text)


@pytest.mark.parametrize("text", ["ಬ್ಯಾಂಕ್ ಮ್ಯಾನೇಜರ್ ಜೊತೆ ಮಾತಾಡಬೇಕು", "bank manager ಜೊತೆ ಮಾತಾಡಬೇಕು", "मालिक से बात हो गई थी", "ಮಾಲೀಕರ ಜೊತೆ ಮಾತಾಡಿದೆ", "మేనేజర్ తో మాట్లాడాల్సిన అవసరం లేదు"])
def test_a_bank_and_a_talk_that_was_had(text: str) -> None:
    assert not person_requested(text)


@pytest.mark.parametrize("text", [
    "डॉक्टर को डिस्टर्ब मत करो, बाद में बात करूँगा", "doctor को disturb मत करो, बाद में बात करूँगा", "डॉक्टर को disturb मत करना", "मेरे बच्चे को डिस्टर्ब मत करो", "मेरे बच्चे को disturb मत करो",
    "మా పాపని డిస్టర్బ్ చేయొద్దు", "మా పాపని disturb చేయొద్దు", "మా పాప disturb చేయొద్దు", "manager ని disturb చేయకండి", "manager-ని disturb చేయొద్దు",
    "ಡಾಕ್ಟರ್‌ಗೆ ಡಿಸ್ಟರ್ಬ್ ಮಾಡಬೇಡಿ", "doctor ಗೆ disturb ಮಾಡಬೇಡಿ", "ನನ್ನ ಮಗಳನ್ನು ಡಿಸ್ಟರ್ಬ್ ಮಾಡಬೇಡಿ", "ನನ್ನ ಮಗಳನ್ನು disturb ಮಾಡಬೇಡಿ",
    "मुझे अभी डिस्टर्ब मत करो, बाद में कॉल करना", "मुझे अभी disturb मत करो, बाद में call करना",
])
def test_do_not_disturb_somebody_else_or_now_is_no_refusal_of_calls(text: str) -> None:
    assert refusal_kind(text) is None


@pytest.mark.parametrize("text", [
    "मुझे डिस्टर्ब मत करो", "मुझे disturb मत करो", "मुझ को disturb मत करो", "डिस्टर्ब मत करो", "disturb मत करो", "please disturb मत करना", "रात को disturb मत करो",
    "నన్ను డిస్టర్బ్ చేయొద్దు", "నన్ను డిస్టర్బ్ చేయకండి", "మా పాపని డిస్టర్బ్ చేయకండి", "నన్ను ఇప్పుడు డిస్టర్బ్ చేయకండి", "డిస్టర్బ్ చేయకండి", "నన్ను disturb చేయొద్దు", "డిస్టర్బ్ చేయొద్దు", "disturb చేయొద్దు", "నేను busy, నన్ను disturb చేయకండి", "ఇంక disturb చేయకండి",
    "ನನ್ನ ಡಿಸ್ಟರ್ಬ್ ಮಾಡಬೇಡಿ", "ನನ್ನ disturb ಮಾಡಬೇಡಿ", "ನನ್ನನ್ನು ಡಿಸ್ಟರ್ಬ್ ಮಾಡಬೇಡಿ", "ನನ್ನನ್ನು disturb ಮಾಡಬೇಡಿ", "ಡಿಸ್ಟರ್ಬ್ ಮಾಡಬೇಡಿ", "disturb ಮಾಡಬೇಡಿ",
])
def test_do_not_disturb_the_caller_is_a_refusal(text: str) -> None:
    assert stop_requested(text)


# ---- "do not call now, call me tomorrow" is a wish for a call (27 Dec 2026) -------------------------------------------------------------------------------


@pytest.mark.parametrize("text", [
    "don't call now, call me tomorrow", "Do not call me now, call me in the evening.", "Please don't call right now, call later", "No, don't call me now. Call me again tomorrow", "Call me tomorrow, don't call now",
    "ఇప్పుడు కాల్ చేయకండి, సాయంత్రం చేయండి", "ఇప్పుడు call చేయకండి, సాయంత్రం చేయండి", "ఇప్పుడు కాల్ చేయొద్దు, రేపు చేయండి", "ఇప్పుడు call చేయొద్దు రేపు చేయండి", "ఇప్పుడు నాకు ఫోన్ చేయకండి, రేపు ఉదయం పది గంటలకి కాల్ చేయండి",
    "ఇప్పుడు బిజీగా ఉన్నాను, call చేయకండి, తర్వాత చేయండి", "call చేయకండి ఇప్పుడు, మళ్ళీ రేపు చేయండి", "అ ఇప్పుడు కాల్ చేయొద్దు, రేపు చేయండి",
    "I am driving, don't call now, call me at 6 in the evening", "I'm in a meeting. Don't call now. Call back tomorrow morning please",
    "अभी कॉल मत करो, शाम को करना", "अभी call मत करो, शाम को करना", "अभी मुझे फोन मत कीजिए, कल सुबह कीजिएगा", "नहीं, अभी call मत करना, बाद में करना", "call मत करो अभी, शाम को पाँच बजे करना",
    "ಈಗ ಕಾಲ್ ಮಾಡಬೇಡಿ, ಸಂಜೆ ಮಾಡಿ", "ಈಗ call ಮಾಡಬೇಡಿ, ಸಂಜೆ ಮಾಡಿ", "ಈಗ ಫೋನ್ ಮಾಡಬೇಡಿ ನಾಳೆ ಮಾಡಿ", "ಈಗ phone ಮಾಡಬೇಡಿ, ನಾಳೆ ಬೆಳಿಗ್ಗೆ call ಮಾಡಿ",
])
def test_not_now_but_later_is_no_refusal(text: str) -> None:
    assert refusal_kind(text) is None
    assert refusal_kind(about_calls(text) or "") is None   # (several turns joined: the shorter ends lose the "now")


@pytest.mark.parametrize("text", [
    "don't call me any more", "don't call me any more, not now, not tomorrow", "Don't call me now or tomorrow", "don't call now, never call me again", "from now on don't call me", "don't call me from now, call my office tomorrow",
    "Don't call me now. I told you tomorrow also do not call", "stop calling me now", "don't call me again, call somebody else tomorrow", "don't call now", "if you call me tomorrow I will complain, don't call me now",
    "don't call me now, morning call evening call", "अभी कॉल मत करो, कल कॉल करना है", "don't call me tomorrow, call me now", "రేపు కాల్ చేయకండి, ఇప్పుడు చేయండి", "don't disturb me now, call me later",
    "don't call me now, I will call you later", "don't call now, you people call every morning", "don't call now, call my lawyer tomorrow", "अभी कॉल मत करो, मैं कल कॉल करूँगा", "अभी call मत करो, कल मेरे भाई को call करो", "ఇప్పుడు కాల్ చేయకండి, నేనే రేపు కాల్ చేస్తాను", "ఇప్పుడు call చేయకండి, రేపు మా అన్నకి చేయండి", "ಈಗ ಕಾಲ್ ಮಾಡಬೇಡಿ, ನಾನೇ ನಾಳೆ ಮಾಡ್ತೀನಿ",
    "ఇక నుంచి కాల్ చేయకండి", "ఇక నుంచి call చేయకండి", "ఇప్పటి నుంచి కాల్ చేయకండి", "ఇప్పుడు కాల్ చేయకండి, రేపు కూడా చేయకండి", "ఇప్పుడు కాల్ చేయకండి, ఇక ఎప్పుడూ చేయకండి", "రేపు నుంచి call చేయకండి", "నాకు ఏమీ వద్దు, ఇప్పుడు కాల్ చేయకండి, రేపు చేయండి", "ఇప్పుడు మళ్ళీ కాల్ చేయకండి",
    "अब से कॉल मत करना", "अब से call मत करना", "इस नंबर पर अभी कभी कॉल मत करना", "इस number पर अभी कभी call मत करना", "अभी से कॉल मत करो", "अब कॉल मत करना, कल भी मत करना", "अभी कॉल मत करो, शाम को भी मत करना", "कल से कॉल मत करना", "अभी कॉल मत करना, दोबारा कभी मत करना",
    "ಇನ್ನು ಮುಂದೆ ಕಾಲ್ ಮಾಡಬೇಡಿ", "ಇನ್ನು ಮುಂದೆ call ಮಾಡಬೇಡಿ", "ಈಗಿನಿಂದ ಕಾಲ್ ಮಾಡಬೇಡಿ", "ಈಗ ಕಾಲ್ ಮಾಡಬೇಡಿ, ನಾಳೆನೂ ಮಾಡಬೇಡಿ",
])
def test_a_clear_stop_with_a_time_word_stays_a_stop(text: str) -> None:
    assert stop_requested(text)


# ---- what the code-mix recogniser writes, heard on 27 Dec 2026 --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("text", [
    "మీ manager-తో మాట్లాడొచ్చా?", "మీ manager తో మాట్లాడొచ్చా?", "మీ మేనేజర్ తో మాట్లాడొచ్చా?", "మీ మేనేజర్‌తో మాట్లాడొచ్చా?", "owner తో ఒకసారి మాట్లాడవచ్చా", "ఓనర్ గారితో మాట్లాడించండి",
    "owner से मेरी बात करवा दो", "ओनर से मेरी बात करवा दो", "मालिक से मेरी बात करा दीजिए", "manager से मेरी बात हो सकती है?",
    "ನಿಮ್ಮ manager ಜೊತೆ ಮಾತಾಡಬಹುದಾ?", "ನಿಮ್ಮ ಮ್ಯಾನೇಜರ್ ಜೊತೆ ಮಾತಾಡಬಹುದಾ?",
])
def test_a_talk_asked_for_as_a_question_is_a_hand_over(text: str) -> None:
    assert person_requested(without_hyphens(text))


@pytest.mark.parametrize("text", ["మా manager తో మాట్లాడొచ్చా", "మా మేనేజర్ తో మాట్లాడొచ్చా", "मेरे owner से मेरी बात करवा दो", "bank manager से मेरी बात हो सकती है?", "owner से मेरी बात हो गई"])
def test_their_own_people_are_no_hand_over(text: str) -> None:
    assert not person_requested(without_hyphens(text))


@pytest.mark.parametrize(("text", "said"), [("one గంటలకి", True), ("రేపు one గంటలకి వస్తాను", True), ("one గంటలకు", True), ("one గంటకి", True), ("one ಗಂಟೆಗೆ", True), ("one గంట పడుతుంది", False), ("one గంటలో వస్తాను", False), ("one ಗಂಟೆ ಆಗುತ್ತೆ", False)])
def test_one_o_clock_in_two_scripts(text: str, said: bool) -> None:
    assert [t.minute % 720 for t in clock_words.read(text)] == ([60] if said else [])


# ---- the reviewer's stops (27 Dec 2026): each is a clear stop on the live version, and must stay one -------------------------------------------------------


@pytest.mark.parametrize("text", [
    "ఇక నుంచి కాల్ చేయకండి",
    "अब से कॉल मत करना",
    "don't call me any more",
    "never call me again, not tomorrow either",
    "stop calling me now",
    "रोज कॉल मत करो",
    "ఈ రోజు నుంచి కాల్ చేయొద్దు",
    "నాకు పని ఉంది డిస్టర్బ్ చేయకండి",
    "పని లో ఉన్నాను డిస్టర్బ్ చేయకండి",
    "ఇప్పుడు డిస్టర్బ్ చేయకండి",
    "ఇప్పుడు నన్ను డిస్టర్బ్ చేయకండి",
    "నన్ను అనవసరంగా డిస్టర్బ్ చేయకండి",
    "దయచేసి మీరు డిస్టర్బ్ చేయకండి",
    "మీ వాళ్ళు డిస్టర్బ్ చేయకండి",
    "మీ కాల్స్ తో డిస్టర్బ్ చేయకండి",
    "నా టైమ్ వేస్ట్, డిస్టర్బ్ చేయకండి",
    "నా పనిలో డిస్టర్బ్ చేయకండి",
    "మా ఇంట్లో డిస్టర్బ్ చేయకండి",
    "ఎందుకని డిస్టర్బ్ చేస్తారు, డిస్టర్బ్ చేయకండి",
    "మళ్ళీ మళ్ళీ డిస్టర్బ్ చేయకండి",
    "డిస్టర్బ్ చేయకండి ప్లీజ్",
    "రాత్రిపూట డిస్టర్బ్ చేయకండి",
    "మా ఫ్యామిలీని డిస్టర్బ్ చేయకండి",
    "ఆదివారం డిస్టర్బ్ చేయకండి",
    "డిస్టర్బ్ చేయకండి నన్ను",
    "నన్నుడిస్టర్బ్ చేయకండి",
    "ఈ నంబర్ ని డిస్టర్బ్ చేయకండి",
    "ఇక డిస్టర్బ్ చేయకండి అని చెప్పాను",
    "మీరు రోజూ డిస్టర్బ్ చేయకండి",
    "don't call me today, tomorrow or any day",
    "don't call me now, don't call me later",
    "don't call today or tomorrow",
    "don't call me now, call other people tomorrow",
    "don't call me now, call your other customers in the evening",
    "don't call now, I don't want calls in the evening",
    "don't call me now or in the evening, remove my number",
    "don't call me today, I will call tomorrow",
    "don't call now, call centre people call every evening",
    "don't call me now, why do you call every morning",
    "don't call me now, you call me every evening",
    "don't call me now, every evening you call",
    "don't call me now, calling tomorrow also is useless",
    "don't call me now, please call nobody tomorrow",
    "don't call me now, last night also you called and tomorrow you will call",
    "don't call me now, my wife will call tomorrow",
    "don't call me today, delete my number, call later is no use",
    "don't call me now, try somebody else tomorrow",
    "don't call me now, morning call evening call I am tired",
    "ఇప్పుడు కాల్ చేయకండి, రేపు కూడా వద్దు",
    "ఇప్పుడు కాల్ చేయకండి, సాయంత్రం కూడా చేయకండి",
    "ఇప్పుడు కాల్ చేయకండి, రాత్రి కాల్ చేస్తే ఊరుకోను, కంప్లైంట్ చేయి",
    "ఇప్పుడు కాల్ చేయకండి, నా నంబర్ రేపు డిలీట్ చేయండి",
    "ఇప్పుడు కాల్ చేయకండి, రేపు నంబర్ తీసేయండి",
    "ఇప్పుడు కాల్ చేయకండి, సాయంత్రం లోపు నంబర్ డిలీట్ చేయండి",
    "ఇప్పుడు కాల్ చేయకండి, రేపు వేరే వాళ్ళకి చేయండి",
    "ఇప్పుడు కాల్ చేయకండి, రోజూ సాయంత్రం కాల్ చేస్తున్నారు",
    "ఇప్పుడు కాల్ చేయకండి, ఇక రేపు కూడా కాల్ చేయకండి",
    "ఈరోజు కాల్ చేయకండి, ఎప్పుడూ చేయకండి",
    "ఇప్పుడు కాల్ చేయకండి, రేపటి నుంచి కాల్స్ ఆపేయండి",
    "ఇప్పుడు కాల్ చేయకండి, రేపు పొద్దున లోపు లిస్ట్ నుంచి తీసేయడం చేయండి",
    "ఇప్పుడు కాల్ చేయొద్దు, రేపు ఆర్డర్ క్యాన్సిల్ చేయండి",
    "अभी कॉल मत करो, कल मेरा नंबर डिलीट करो",
    "अभी कॉल मत करो, कल नंबर हटा देना",
    "अभी कॉल मत करो, रोज सुबह कॉल करते हो",
    "अभी कॉल मत करो, रोज शाम को परेशान करो यही काम है",
    "अभी कॉल मत करो, कल किसी और को करना",
    "अभी कॉल मत करो, कल शिकायत करना पड़ेगा",
    "अभी कॉल मत करो, कल मुझे शिकायत करनी पड़ेगी",
    "अभी कॉल मत करो, सुबह शाम कॉल करना बंद करो",
    "अभी कॉल मत करो, रात को कॉल करना बंद करो",
    "आज कॉल मत करो, कल कॉल करना बंद करो",
    "अभी कॉल मत करो, कल नंबर ब्लॉक करना है",
    "आज के बाद कॉल मत करना",
    "आज से कॉल मत करना, कल भी नहीं",
    "अभी के अभी कॉल मत करो, बाद में कंप्लेंट करें",
    "ಈಗ ಕಾಲ್ ಮಾಡಬೇಡಿ, ನಾಳೆ ನಂಬರ್ ಡಿಲೀಟ್ ಮಾಡಿ",
    "ಈಗ ಕಾಲ್ ಮಾಡಬೇಡಿ, ಸಂಜೆ ಕಾಲ್ ಮಾಡೋದು ಬಂದ್ ಮಾಡಿ",
    "ಈಗ ಕಾಲ್ ಮಾಡಬೇಡಿ, ಬೇರೆಯವರಿಗೆ ನಾಳೆ ಮಾಡಿ",
    "ಇವತ್ತಿನಿಂದ ಕಾಲ್ ಮಾಡಬೇಡಿ",
    "ಇವತ್ತು ಕಾಲ್ ಮಾಡಬೇಡಿ, ಯಾವತ್ತೂ ಮಾಡಬೇಡಿ",
    "ಈಗ ಕಾಲ್ ಮಾಡಬೇಡಿ, ನಾಳೆ ದಿನ ನಂಬರ್ ತೆಗೆದುಹಾಕಿ",
    "don't call me now, delete my number tomorrow",
    "don't call me now, take me off the call list tomorrow",
    "don't call me now, remove this number from your call list tonight",
    "don't call me now, call me tomorrow and I will report you",
])
def test_the_reviewers_stops_stay_stops(text: str) -> None:
    assert stop_requested(text)


@pytest.mark.parametrize("text", [
    "don't call me now, call me tomorrow",
    "not now, call me in the evening",
    "please don't call now, call after lunch",
    "don't call now, call me after 6",
    "don't call me now, please call back in the evening",
    "don't phone me today, phone me on Monday",
    "I'm driving, don't call now, call me later",
    "not now, tomorrow please",
    "call me after lunch, not now",
    "don't call me now call tomorrow",
    "do not call right now, you can call at night",
    "ఇప్పుడు కాదు, సాయంత్రం కాల్ చేయండి",
    "ఇప్పుడు వద్దు, రేపు చేయండి",
    "ఇప్పుడు call వద్దు, రేపు చేయండి",
    "ఇప్పుడు కాల్ వద్దండి, సాయంత్రం చేయండి",
    "ఇప్పుడు కాల్ చేయకండి, భోజనం తర్వాత చేయండి",
    "ఇప్పుడు కాల్ చేయకండి రేపు చేయండి",
    "ఇప్పుడు ఫోన్ చేయకండి, లంచ్ తర్వాత ఫోన్ చేయండి",
    "నేను డ్రైవింగ్ లో ఉన్నాను ఇప్పుడు కాల్ చేయకండి, తర్వాత చేయండి",
    "ఇప్పుడు మీటింగ్ లో ఉన్నాను కాల్ చేయకండి, సాయంత్రం చేయండి",
    "ఈరోజు call చేయకండి, రేపు call చేయండి",
    "सुनिए, अभी नहीं, शाम को कॉल करना",
    "अभी कॉल मत कीजिए, लंच के बाद कीजिए",
    "अभी call मत करो, कल सुबह करना",
    "अभी नहीं, कल कॉल कीजिए",
    "आज फोन मत करो, कल करना",
    "मैं ड्राइव कर रहा हूँ, अभी कॉल मत करो, बाद में करना",
    "अभी मीटिंग में हूँ कॉल मत करो, शाम को करना",
    "अभी कॉल मत कीजिए, शाम को छह बजे कीजिए",
    "ಈಗ ಬೇಡ, ನಾಳೆ ಕಾಲ್ ಮಾಡಿ",
    "ಈಗ ಕಾಲ್ ಮಾಡಬೇಡಿ, ಊಟ ಆದ್ಮೇಲೆ ಮಾಡಿ",
    "ಈಗ call ಮಾಡಬೇಡಿ, ನಾಳೆ ಮಾಡಿ",
    "ಈಗ ಕಾಲ್ ಮಾಡ್ಬೇಡಿ, ಆಮೇಲೆ ಮಾಡಿ",
    "ಇವತ್ತು ಫೋನ್ ಮಾಡಬೇಡಿ, ನಾಳೆ ಬೆಳಿಗ್ಗೆ ಮಾಡಿ",
])
def test_the_reviewers_later_calls_are_no_refusal(text: str) -> None:
    assert refusal_kind(text) is None and refusal_kind(about_calls(text) or "") is None


# ---- the second review of 27 Dec 2026 ---------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("text", [
    "मालिक से मेरी बात करवाने की ज़रूरत नहीं है", "owner से मेरी बात करवाने की ज़रूरत नहीं है", "मैनेजर से मेरी बात करवाई थी कल", "manager से मेरी बात करवाई थी कल", "मैनेजर से मेरी बात करा दी थी, धन्यवाद", "manager से मेरी बात करा दी थी, धन्यवाद",
    "मालिक से मेरी बात करवाना मत", "owner से मेरी बात करवाना मत", "manager से मेरी बात करवा दो मत", "मैनेजर से मेरी बात हो सकती थी",
    "మేనేజర్ తో మాట్లాడించండి అని నేను అనలేదు", "manager తో మాట్లాడించండి అని నేను అనలేదు", "ఓనర్ తో మాట్లాడొచ్చా అని అడిగాను", "manager తో మాట్లాడించండి వద్దు",
    "ಮ್ಯಾನೇಜರ್ ಜೊತೆ ಮಾತಾಡಿಸಬೇಡಿ", "manager ಜೊತೆ ಮಾತಾಡಿಸಬೇಡಿ", "ಮ್ಯಾನೇಜರ್ ಜೊತೆ ಮಾತಾಡಿಸೋದು ಬೇಡ", "owner ಜೊತೆ ಮಾತಾಡಿಸಿ ಅಂತ ನಾನು ಹೇಳಿಲ್ಲ",
])
def test_a_talk_not_wanted_or_had_is_no_hand_over(text: str) -> None:
    assert not person_requested(text)


@pytest.mark.parametrize("text", [
    "मालिक से मेरी बात करवा दीजिए", "owner से मेरी बात करवा दें", "मैनेजर से मेरी बात करवाइए", "manager से मेरी बात कराइए", "manager से मेरी बात करा सकते हैं?", "नहीं, owner से मेरी बात करवा दो",
    "మేనేజర్ తో మాట్లాడించండి ప్లీజ్", "manager తో మాట్లాడిస్తారా?", "ಮ್ಯಾನೇಜರ್ ಜೊತೆ ಮಾತಾಡಿಸಿ", "manager ಜೊತೆ ಮಾತಾಡಿಸಿ",
])
def test_a_talk_asked_for_is_a_hand_over(text: str) -> None:
    assert person_requested(text)


@pytest.mark.parametrize(("text", "rupees"), [
    ("जी, 90 प्लेट मिलेगी.", [90]), ("అవునండీ, 60 ప్లేట్ అండీ.", [60]), ("సరే, 80 saree fall.", [80]), ("Okay, 50 blouse stitching.", [50]), ("The cake is 99 and 80 biryani.", [99, 80]), ("The cake is 99 and 2 biryani.", [99]), ("13 plate", [13]),
])
def test_a_larger_number_before_a_thing_is_an_amount(text: str, rupees: list[int]) -> None:
    assert fact_pack.amounts_said(text) == [r * 100 for r in rupees]


@pytest.mark.parametrize("text", ["Okay, 10 plate.", "2 chicken biryani", "जी, 90 प्लेट मिलेगी.", "సరే, 80 saree fall."])
def test_where_a_price_was_asked_no_number_is_a_count(text: str) -> None:
    assert spoken_amounts.possible_prices(text, asked=True)


@pytest.mark.parametrize("text", [
    "ఇప్పుడు నన్ను disturb చేయకండి", "ఇక disturb చేయకండి అని చెప్పాను", "నాకు పని ఉంది disturb చేయకండి", "మీ calls తో disturb చేయకండి", "మా ఇంట్లో disturb చేయకండి", "ఈ number ని disturb చేయకండి", "ఈ నంబర్ ని disturb చేయకండి", "నన్ను Disturb చేయకండి", "మా ఫ్యామిలీని disturb చేయకండి",
])
def test_disturb_in_latin_letters_is_the_same_stop(text: str) -> None:
    assert stop_requested(text)


@pytest.mark.parametrize("text", ["పాపని disturb చేయకండి", "డాక్టర్ గారిని disturb చేయకండి", "నాన్నని disturb చేయకండి", "మా doctor ని disturb చేయకండి"])
def test_another_person_right_before_it_is_not(text: str) -> None:
    assert refusal_kind(text) is None


@pytest.mark.parametrize(("mixed", "own"), [
    ("report చేస్తాను", "రిపోర్ట్ చేస్తాను"), ("block చేస్తాను", "బ్లాక్ చేస్తాను"), ("block చేస్తా", "బ్లాక్ చేస్తా"), ("report कर दूँगा", "रिपोर्ट कर दूँगा"), ("block कर दूँगा", "ब्लॉक कर दूँगा"), ("report ಮಾಡ್ತೀನಿ", "ರಿಪೋರ್ಟ್ ಮಾಡ್ತೀನಿ"), ("block ಮಾಡ್ತೀನಿ", "ಬ್ಲಾಕ್ ಮಾಡ್ತೀನಿ"),
])
def test_a_threat_in_both_scripts(mixed: str, own: str) -> None:
    assert refusal_kind(mixed) == refusal_kind(own) == "unsure"


@pytest.mark.parametrize("text", ["report వచ్చిందా?", "blood report ready ఉందా", "room block करना है", "report ಬಂದಿದೆಯಾ"])
def test_a_report_or_a_blocked_room_is_no_threat(text: str) -> None:
    assert refusal_kind(text) is None


_LATIN = {own: word for word, owns in (*_BORROWED.items(), ("disturb", ("డిస్టర్బ్", "डिस्टर्ब", "ಡಿಸ್ಟರ್ಬ್")), ("block", ("బ్లాక్", "ब्लॉक", "ಬ್ಲಾಕ್"))) for own in owns}
_OWN = re.compile("(?<![\u0900-\u0cff])(?:" + "|".join(sorted(_LATIN, key=len, reverse=True)) + ")(?![\u0900-\u0cff])")


def test_every_stop_sentence_is_the_same_in_both_scripts() -> None:
    lists = [m.args[1] for t in (test_a_clear_stop_with_a_time_word_stays_a_stop, test_the_reviewers_stops_stay_stops, test_do_not_disturb_the_caller_is_a_refusal, test_disturb_in_latin_letters_is_the_same_stop) for m in t.pytestmark]   # type: ignore[attr-defined]
    own = [in_its_letters(text) for text in [*calls.STOP, *calls.UNSURE, *(text for one in lists for text in one)]]
    pairs = [(text, mixed) for text in own if (mixed := _OWN.sub(lambda m: _LATIN[m.group()], text)) != text]
    assert len(pairs) > 100
    # (another person before "disturb": the list of the stops has it in Telugu letters, whoever is meant)
    assert [p for p in pairs if refusal_kind(p[0]) != refusal_kind(p[1])] == [("మా పాపని డిస్టర్బ్ చేయకండి", "మా పాపని disturb చేయకండి")]


def _photo_shop(*names: str) -> call_samples._Shop:
    return call_samples._Shop([{"item_id": n, "photo_id": n, "name": n, "fabric": "other", "colours": ["black"] if "Black" in n else []} for n in names])


@pytest.mark.parametrize(("shop", "text", "photo"), [
    (("B Block flat", "A Block 3 BHK", "Villa"), "B block flat photo పంపండి", "B Block flat"), (("B Block flat", "A Block 3 BHK", "Villa"), "B block flat photo ಕಳಿಸಿ", "B Block flat"),
    (("B Block flat", "A Block 3 BHK", "Villa"), "A block 3 BHK photo పంపండి", "A Block 3 BHK"), (("Block print saree", "Black silk saree"), "block saree photo పంపండి", "Block print saree"),
])
def test_a_block_is_not_the_colour_black(shop: tuple[str, ...], text: str, photo: str) -> None:
    items = _photo_shop(*shop)
    assert call_samples.wish(text, items.names_item) == "send" and call_samples.choose([text], [], items).photo_ids == (photo,)
