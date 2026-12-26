"""An English word inside a Telugu, Hindi or Kannada sentence is understood in Latin letters as it is in the sentence's own (26 Dec 2026: a newer recogniser may write either)."""

# ruff: noqa: E501

from __future__ import annotations

import pytest

from app.autoreply.location import asks_for_location
from app.borrowed_words import in_its_letters
from app.conversation import fillers, turntaking
from app.conversation.providers import closing_pace
from app.not_answered import questions
from app.send_on_request import matcher
from app.send_on_request.request import request_kind
from app.telephony import (
    call_session,
    clock_words,
    closing,
    fact_pack,
    language_ear,
    language_rule,
    line,
    visit_question,
)
from app.telephony.language_ear import caller_backs
from app.telephony.triggers import person_requested, refusal_kind, stop_requested, wants_call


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
    "నన్ను డిస్టర్బ్ చేయొద్దు", "నన్ను disturb చేయొద్దు", "డిస్టర్బ్ చేయొద్దు", "disturb చేయొద్దు", "నేను busy, నన్ను disturb చేయకండి", "ఇంక disturb చేయకండి",
    "ನನ್ನ ಡಿಸ್ಟರ್ಬ್ ಮಾಡಬೇಡಿ", "ನನ್ನ disturb ಮಾಡಬೇಡಿ", "ನನ್ನನ್ನು ಡಿಸ್ಟರ್ಬ್ ಮಾಡಬೇಡಿ", "ನನ್ನನ್ನು disturb ಮಾಡಬೇಡಿ", "ಡಿಸ್ಟರ್ಬ್ ಮಾಡಬೇಡಿ", "disturb ಮಾಡಬೇಡಿ",
])
def test_do_not_disturb_the_caller_is_a_refusal(text: str) -> None:
    assert stop_requested(text)
