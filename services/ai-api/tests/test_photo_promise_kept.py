"""No empty promise about photos (26 Dec 2026, a real call: "the photos go to this number", and nothing went, nothing was even tried). Whole turns through the phone's own order, the voice's guard, and that call from its first line to its outcome line."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import functools
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

import pytest

from app.talk_training import follow_up
from app.talk_training.guard import GuardedTts
from app.telephony import call_samples as cs
from app.telephony import photo_claims
from app.telephony.phone_llm import PhoneLlm
from tests.test_call_samples import Db, item, ready
from tests.test_photo_claims import Voice

SAREES = [item("Maroon saree with extra wide gold border", "m1", "maroon"), item("Green peacock design saree with red border", "g1", "green"), item("Black saree with silver zari", "b1", "black")]
FLATS = [item("2 BHK Flat Whitefield", "f1"), item("Villa Sarjapur", "f3")]


def arun(test: Callable[..., Awaitable[None]]) -> Callable[..., None]:
    @functools.wraps(test)
    def run(*args: Any, **kwargs: Any) -> None:
        asyncio.run(test(*args, **kwargs))  # type: ignore[arg-type]

    return run


class Script:
    """The model: says the next line of the script, in pieces, as a model does."""

    def __init__(self, *lines: str) -> None:
        self.lines, self.asked = list(lines), 0

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        self.asked += 1
        for word in self.lines.pop(0).split(" "):
            yield word + " "


class Phone:
    """One call: the phone's rules, the voice's guard, and the history the next turn is read with."""

    def __init__(self, samples: cs.CallSamples | None, language: str, *lines: str) -> None:
        self.model, self.voice, self.language, self.history = Script(*lines), Voice(), language, []  # type: ignore[var-annotated]
        self.tts = GuardedTts(self.voice, [])
        self.llm = PhoneLlm(self.model, "Test Business", lambda: language)
        self.llm.samples = samples
        self.tts.follow_up = self.llm.follow_up = follow_up.FollowUp("owner")
        if samples is not None:
            self.tts.photo_state = samples.state
        self.llm.photo_line, self.llm.code_says = self.tts.photo_line, self.tts.code_says

    async def says(self, text: str) -> str:
        """What the caller hears back."""
        from app.telephony.phone_llm import SENTENCE_END

        self.tts.note_caller(text)
        self.history.append({"role": "user", "content": text})
        self.voice.said.clear()
        buf = ""
        async for piece in self.llm.stream("SYSTEM", self.history, "m"):
            buf += piece
            while (end := SENTENCE_END.search(buf)) is not None and end.end() < len(buf):
                await self._speak(buf[: end.end()])
                buf = buf[end.end():]
        await self._speak(buf)
        heard = " ".join(s.strip() for s in self.voice.said if s.strip())
        self.history.append({"role": "assistant", "content": heard})
        return heard

    async def _speak(self, text: str) -> None:
        if text.strip():
            async for _ in self.tts.stream(text.strip(), self.language):
                pass


def outcomes(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.getMessage().startswith("call_samples outcome=")]


GO = "సరేనండీ, photos WhatsApp లో ఈ నంబర్‌కి వెళ్తాయి. మీకు ఏ budget లో కావాలి?"
CALL = [   # the caller of that call, and what the model wrote back where it was asked
    ("హలో, మీ దగ్గర మెరూన్ బ్లాక్ సారీస్ ఉన్నాయా?", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి."), ("ఆ ఏదున్నా ఒకసారి వాట్సాప్ లో పంపుతారా?", "అవునండీ, WhatsApp లో photos పంపమంటారా? ఈ నంబర్‌కే పంపుతాం."), ("అవునండి పంపండి.", GO),
    ("బడ్జెట్ ఏం లేదండి, ఏ రేట్ అయినా ఓకే.", "సరే అండీ. ఇది ఏ function కోసం?"), ("ఆ మ్యాప్ అండి.", "మా shop మెయిన్ రోడ్ లో ఉంది అండీ."), ("మేము సోమవారం 11 గంటలకు రావాలనుకుంటున్నాం.", "సోమవారం 11 గంటలకు రాసుకున్నాను అండీ."),
]


@arun
async def test_the_call_of_26_december_from_its_first_line_to_the_outcome(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    db = Db(items=SAREES, outcomes=("sending", "already"))
    samples, notes = await ready(db)
    phone = Phone(samples, "te", CALL[0][1], CALL[3][1], CALL[4][1], CALL[5][1])
    await phone.says(CALL[0][0])
    assert outcomes(caplog) == []
    heard = await phone.says(CALL[1][0])
    assert len(outcomes(caplog)) == 1 and phone.model.asked == 1, "the wish itself is seen: the model is not asked"
    assert "వెళ్తాయి" not in heard and heard.startswith(cs.LINES["te"]["first"])
    for says, _ in CALL[3:]:
        heard = await phone.says(says)
        assert "photos" not in heard.lower()
    assert len(outcomes(caplog)) == 1 and len(db.sent) + len(notes) == 1


@arun
async def test_that_yes_sends_the_maroon_one_when_the_offer_was_the_models(caplog: pytest.LogCaptureFixture) -> None:
    """The same call from the offer on, exactly as it was said: the yes reached nobody because one more sentence stood behind the offer."""
    caplog.set_level(logging.INFO)
    db = Db(items=SAREES)
    samples, _ = await ready(db)
    phone = Phone(samples, "te")
    phone.history = [{"role": "user", "content": "మీ దగ్గర మెరూన్ సారీస్ ఉన్నాయా?"}, {"role": "assistant", "content": CALL[0][1]}, {"role": "user", "content": CALL[1][0]}, {"role": "assistant", "content": CALL[1][1]}]
    heard = await phone.says(CALL[2][0])
    assert outcomes(caplog) == ["call_samples outcome=sending photos=1"] and [m["photos"] for m in db.sent] == [["m1"]] and phone.model.asked == 0
    assert heard == f"{cs.LINES['te']['first']} {cs.LINES['te']['sending']}"


@arun
@pytest.mark.parametrize("outcome", ["sending", "later", "greeting", "greeting_later"])
async def test_the_time_that_is_promised_is_the_one_of_the_quiet_hours(outcome: str) -> None:
    samples, _ = await ready(Db(items=SAREES, outcomes=(outcome,)))
    assert (await Phone(samples, "te").says("ఏదైనా మెరూన్ సారీస్ వాట్సాప్ కి పంపించండి")).endswith(cs.LINES["te"][outcome])


NO_PHOTOS_ASKED = [
    ("en", "food", ["do you have chicken biryani", "Yes, chicken biryani is available."], "send one chicken biryani", "Sure, I will send it. What is your address?"),
    ("en", "food", ["do you have chicken biryani", "Yes, chicken biryani is available."], "send it fast", "Okay, we will send it right away."),
    ("te", "food", ["చికెన్ బిర్యానీ ఉందా", "అవునండీ, chicken biryani ఉంది."], "రెండు పంపండి", "సరేనండీ, పంపిస్తాను. మీ address చెప్పండి."),
    ("te", "food", ["చికెన్ బిర్యానీ ఉందా", "అవునండీ, chicken biryani ఉంది."], "సరే పంపండి", "సరేనండీ, మీ address చెప్పండి."),
    ("hi", "food", ["चिकन बिरयानी है", "जी, chicken biryani है।"], "जल्दी भेजिए", "जी, भेज देंगे। पता बताइए।"),
    ("hi", "food", ["चिकन बिरयानी है", "जी, chicken biryani है।"], "भेज दो", "जी, पता बताइए।"),
    ("en", "sofa", ["do you have a sofa", "Yes, we have the L shape sofa in grey."], "send the sofa tomorrow", "Okay, we will send it tomorrow."),
    ("en", "sofa", ["do you have a sofa", "Yes, we have the L shape sofa in grey."], "send it tomorrow", "Which address?"),
    ("en", "saree", ["where is your shop", "We are on Main Road, near the temple."], "send it on WhatsApp", "Sure, I will send it on WhatsApp."),
    ("te", "saree", ["మీ shop ఎక్కడ", "మా shop మెయిన్ రోడ్ లో ఉంది అండీ."], "వాట్సాప్ లో పంపండి", "సరేనండీ, WhatsApp లో పంపిస్తాను."),
    ("en", "saree", ["maroon sarees?", "Yes, we have maroon sarees."], "send it on WhatsApp after Diwali", "Sure, we will send it on WhatsApp after Diwali."),
    ("hi", "saree", ["maroon साड़ी है", "जी, maroon साड़ी है।"], "व्हाट्सएप पर बाद में भेजना", "जी, बाद में WhatsApp पर भेज देंगे।"),
    ("en", "saree", ["maroon sarees?", "We have maroon sarees. Shall I send photos on WhatsApp? Or would you like to visit the shop tomorrow?"], "yes I will come tomorrow", "Great, see you tomorrow. The photos will come to this number."),
    ("en", "saree", ["maroon sarees?", "We have maroon sarees. Shall I send photos on WhatsApp? Or would you like to visit the shop tomorrow?"], "yes I will come tomorrow", "Great, see you tomorrow at the shop."),
    ("te", "saree", ["మెరూన్ ఉందా", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి."], "మెరూన్ చీర పక్కన పెట్టండి", "సరేనండీ, పక్కన పెడతాను."),
    ("te", "saree", ["మెరూన్ ఉందా", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి."], "మెరూన్ చీర తీసి పెట్టండి", "సరేనండీ, తీసి పెడతాను."),
    ("en", "saree", ["maroon sarees?", "Yes, we have maroon sarees."], "send the maroon saree with my brother", "Okay, we will send it."),
    ("hi", "saree", ["maroon साड़ी है", "जी, maroon साड़ी है।"], "साड़ी मेरे घर भिजवा दीजिए", "जी, भेज देंगे।"),
    ("en", "saree", ["maroon sarees?", "Yes, we have maroon sarees."], "can I WhatsApp you the design I want", "Yes, please send it on WhatsApp."),
    ("en", "saree", ["maroon sarees?", "Yes, we have them. Shall I send photos on WhatsApp?"], "send me the address", "The shop is on Main Road."),
    ("en", "saree", ["maroon sarees?", "Yes, we have them. Shall I send photos on WhatsApp? They will come to this number."], "yes send me the location", "The shop is on Main Road."),
    ("te", "saree", ["మెరూన్ ఉందా", "WhatsApp లో photos పంపమంటారా? ఈ నంబర్‌కే పంపుతాం."], "తర్వాత పంపండి", "సరే అండీ."),
    ("en", "saree", ["maroon sarees?", "Yes, we have maroon sarees."], "WhatsApp me if new sarees come", "Sure."),
    ("en", "saree", ["do you have maroon sarees", "Yes, we have maroon sarees.", "where is your shop", "We are on Main Road, near the temple."], "ok send it on WhatsApp", "Sure."),
    ("te", "saree", ["మెరూన్ సారీస్ ఉన్నాయా", "అవునండీ, మెరూన్ సారీస్ ఉన్నాయి.", "షాప్ ఎక్కడ ఉంది", "మా shop మెయిన్ రోడ్ లో ఉంది అండీ."], "వాట్సాప్ లో పంపండి", "సరే."),
    ("hi", "saree", ["maroon साड़ी है", "जी, maroon साड़ी है।", "दुकान कहाँ है", "हमारी दुकान मेन रोड पर है।"], "व्हाट्सएप पर भेज दीजिए", "जी।"),
    ("kn", "saree", ["ಮರೂನ್ ಸೀರೆ ಇದೆಯಾ", "ಹೌದು, ಮರೂನ್ ಸೀರೆ ಇದೆ.", "ಅಂಗಡಿ ಎಲ್ಲಿದೆ", "ನಮ್ಮ ಅಂಗಡಿ ಮೈನ್ ರೋಡ್ ನಲ್ಲಿದೆ."], "ವಾಟ್ಸಾಪ್ ಮಾಡಿ", "ಸರಿ."),
    ("en", "saree", ["do you have maroon sarees", "Yes, we have maroon sarees."], "thank you, WhatsApp me", "Sure."),
]


@arun
@pytest.mark.parametrize("language,kind,said,turn,reply", NO_PHOTOS_ASKED)
async def test_nothing_goes_out_and_no_to_do_is_written(language: str, kind: str, said: list[str], turn: str, reply: str) -> None:
    """The whole turns of the review of 26 Dec 2026: an order, an address, later, a visit."""
    db = Db(items={"saree": SAREES, "food": [item("Chicken biryani", "b1"), item("Paneer tikka", "p1")], "sofa": [item("L shape sofa grey", "s1")]}[kind])
    samples, notes = await ready(db)
    phone = Phone(samples, language, reply)
    phone.history = [{"role": "assistant" if n % 2 else "user", "content": line} for n, line in enumerate(said)]
    heard = await phone.says(turn)
    assert db.sent == [] and notes == [] and phone.model.asked == 1
    assert not any(photo_claims.claims(line) == "ours" or photo_claims.says_they_go(line) for line in photo_claims.sentences(heard))


SENDS_NONE = [
    ("en", ["where is the clinic", "We are on Main Road."], "please send it on WhatsApp", "Okay, I will send it on WhatsApp."),
    ("en", ["can I book for tomorrow", "Yes, tomorrow at 10 is free."], "ok whatsapp me", "Sure, we will WhatsApp you."),
    ("te", ["రేపు డాక్టర్ ఉంటారా", "ఉంటారు అండీ, పది గంటలకు."], "వాట్సాప్ లో పంపండి", "సరేనండీ, WhatsApp లో పంపిస్తాము."),
    ("hi", ["कल डॉक्टर हैं", "जी, दस बजे।"], "व्हाट्सएप कर दीजिए", "जी, WhatsApp पर भेज देंगे।"),
    ("en", ["fees for class 5", "The office tells you the fees."], "can you WhatsApp me", "The office will send it to you on WhatsApp."),
    ("en", ["fees for class 5", "The office tells you the fees."], "are you on WhatsApp", "Yes, we are on WhatsApp. It is sent every Monday."),
    ("kn", ["ನಾಳೆ ಡಾಕ್ಟರ್ ಇರ್ತಾರಾ", "ಇರ್ತಾರೆ."], "ವಾಟ್ಸಾಪ್ ಮಾಡಿ", "ಸರಿ, ಕಳಿಸ್ತೀವಿ."),
    ("en", ["is doctor there", "Yes."], "I wrote on WhatsApp", "It will come to the doctor. We will send it to him."),
    ("kn", ["ಪಾಸ್ ಪೋರ್ಟ್ ಫೋಟೋ ಎಷ್ಟು", "ನೂರು ರೂಪಾಯಿ."], "ಫೋಟೋ ಯಾವಾಗ ಸಿಗುತ್ತೆ", "ಫೋಟೋ ನಿಮಗೆ ಹತ್ತು ನಿಮಿಷದಲ್ಲಿ ಅಂಗಡಿಯಲ್ಲಿ ಸಿಗುತ್ತೆ."),
    ("en", ["do you do prints", "Yes."], "how do wedding photos work", "The photos are going to be printed here. The photos go to the album first."),
    ("te", ["ఆల్బమ్ చేస్తారా", "చేస్తాము."], "ఫోటోలు ఎలా", "Photos ముందు album కి వెళ్తాయి అండీ."),
    ("en", ["is doctor there", "Not today."], "ok can you ask him to WhatsApp me", "I will note it, and the owner will WhatsApp you."),
    ("en", ["is doctor there", "Not today."], "I am on WhatsApp", "I have noted it. I will send it to the doctor."),
]


@arun
@pytest.mark.parametrize("language,said,turn,reply", SENDS_NONE)
async def test_a_business_that_sends_no_photos_is_as_it_was(language: str, said: list[str], turn: str, reply: str) -> None:
    for samples in (None, (await ready(Db(choice="todo")))[0], (await ready(Db(items=[])))[0]):
        phone = Phone(samples, language, reply)
        phone.history = [{"role": "assistant" if n % 2 else "user", "content": line} for n, line in enumerate(said)]
        phone.tts.note_caller(said[0])
        heard = await phone.says(turn)
        assert phone.tts.photo_claims_replaced == 0 and heard.split()[-3:] == reply.split()[-3:]


NOT_ASKED = [("te", "మా అడ్రస్ చెప్పండి", GO), ("en", "What time do you open?", "We open at ten. I'll send you the photos on WhatsApp."), ("hi", "फोटो मत भेजिए", "ठीक है, photos आपके WhatsApp पर भेज दूँगी।"), ("kn", "ಸೋಮವಾರ ಬರ್ತೀನಿ", "ಫೋಟೋಸ್ ನಿಮ್ಮ ವಾಟ್ಸಾಪ್ ಗೆ ಹೋಗುತ್ತೆ.")]


@arun
@pytest.mark.parametrize("language,turn,reply", NOT_ASKED)
async def test_a_promise_nobody_asked_for_is_replaced_by_the_true_line(language: str, turn: str, reply: str) -> None:
    db = Db(items=SAREES)
    samples, notes = await ready(db)
    heard = await Phone(samples, language, reply).says(turn)
    assert db.sent == [] and notes == [] and cs.LINES[language]["not_yet"] in heard
    assert not any(photo_claims.claims(s) == "ours" for s in photo_claims.sentences(heard))


@arun
@pytest.mark.parametrize("language,reply", [("te", "Photos ఈ నంబర్‌కి వస్తాయి."), ("en", "The photos will come to your WhatsApp."), ("hi", "Photos आपके WhatsApp पर आ जाएँगे।"), ("kn", "ಫೋಟೋಸ್ ನಿಮ್ಮ ವಾಟ್ಸಾಪ್ ಗೆ ಬರುತ್ತೆ.")])
async def test_a_business_that_sends_nothing_from_a_call_never_promises_it(language: str, reply: str) -> None:
    for samples in (None, (await ready(Db(choice="todo")))[0], (await ready(Db(items=[])))[0]):
        heard = await Phone(samples, language, reply).says("WhatsApp")
        assert follow_up.photo_line(language, follow_up.FollowUp("owner")) in heard and not any(photo_claims.claims(s) == "ours" for s in photo_claims.sentences(heard))


GOES = ["photos WhatsApp లో ఈ నంబర్‌కి వెళ్తాయి.", "Photos మీ WhatsApp కి వెళతాయి అండీ.", "The photos will go to your WhatsApp.", "The photos go to this number.", "Photos इसी नंबर पर जाएँगे।", "Photos आपके WhatsApp पर चले जाएंगे।", "ಫೋಟೋಸ್ ಇದೇ ನಂಬರ್ ಗೆ ಹೋಗುತ್ತೆ.", "ಫೋಟೋಸ್ ನಿಮ್ಮ ವಾಟ್ಸಾಪ್ ಗೆ ಹೋಗ್ತವೆ.",
        "I will send the photos on WhatsApp, is it for a wedding?", "ఫోటోలు పంపిస్తాను, పెళ్లి కోసమా?"]
STAYS = ["The photos are going to help you choose.", "The photos are going to look good on your phone.", "The photos go to the album first.", "Photos ముందు album కి వెళ్తాయి అండీ.", "If you like, the photos will go to this number.", "The photos go well with the album.", "Photos పంపమంటారా?", "I can send photos on WhatsApp, shall I?", "క్లినిక్ కి ఎలా వెళ్తాయి బస్సులు అంటే మెయిన్ రోడ్ మీదుగా.", "क्या photos WhatsApp पर भेज दूँ, ठीक है?", "Which photos would you like, maroon or green?"]


@pytest.mark.parametrize("line", GOES)
def test_that_photos_go_is_a_promise(line: str) -> None:
    assert photo_claims.says_they_go(line)


@pytest.mark.parametrize("line", STAYS)
def test_these_are_none(line: str) -> None:
    assert photo_claims.claims(line) is None and not photo_claims.says_they_go(line)


@arun
async def test_a_slow_answer_is_known_when_they_ask_again() -> None:
    before, cs.SEND_WAIT_S = cs.SEND_WAIT_S, 0.05
    try:
        samples, _ = await ready(Db(items=SAREES, outcomes=("later",), slow=0.2))
        lines: list[Any] = [line async for line in samples.lines(["send photos"], [], "en")]
        assert lines[-1] == cs.LINES["en"]["slow"]
        await samples.settle()
        assert samples.state("en") == cs.LINES["en"]["later"]
    finally:
        cs.SEND_WAIT_S = before


TWO_FLATS = [item("2 BHK flat Hebbal", "f1"), item("3 BHK flat Yelahanka", "f2"), item("Villa Sarjapur", "f3")]


@arun
@pytest.mark.parametrize(("ours", "turn", "sent"), [
    ("We have a 2 BHK flat in Hebbal and a 3 BHK flat in Yelahanka. Shall I send photos on WhatsApp?", "yes, both", [["f1", "f2"]]),
    ("2 BHK flat Hebbal और 3 BHK flat Yelahanka है। Photos WhatsApp पर भेज दूँ?", "हाँ दोनों भेज दो", [["f1", "f2"]]),
    ("Yes, we have some. Shall I send photos on WhatsApp?", "yes, both", []),   # not clear which two: the model answers
])
async def test_both_sends_the_two_we_named_or_the_model_answers(ours: str, turn: str, sent: list[list[str]]) -> None:
    db = Db(items=TWO_FLATS)
    samples, notes = await ready(db)
    phone = Phone(samples, "hi" if "है" in ours else "en", "Which two do you mean?")
    phone.history = [{"role": "user", "content": "what do you have?"}, {"role": "assistant", "content": ours}]
    heard = await phone.says(turn)
    assert [sorted(m["photos"]) for m in db.sent] == sent and not notes
    assert phone.model.asked == (0 if sent else 1) and "cannot" not in heard


@arun
@pytest.mark.parametrize(("language", "turn", "rest"), [
    ("te", "ఫోటోలు పంపండి, లొకేషన్ పంపండి", "లొకేషన్ పంపండి"), ("hi", "फोटो भेजो और ऑर्डर करना है", "ऑर्डर करना है"), ("kn", "ಫೋಟೋ ಕಳಿಸಿ, ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬುಕ್ ಮಾಡಿ", "ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬುಕ್ ಮಾಡಿ"), ("en", "send photos, any discount?", "any discount?"),
])
async def test_the_model_answers_the_second_request_after_the_photo_line(language: str, turn: str, rest: str) -> None:
    samples, _ = await ready(Db(items=SAREES))
    phone = Phone(samples, language, "Certainly.")
    asked: list[str] = []
    stream = phone.model.stream

    def listen(system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        asked.append(messages[-1]["content"])
        return stream(system, messages, model)

    phone.model.stream = listen  # type: ignore[method-assign]
    heard = await phone.says(turn)
    assert heard.startswith(cs.LINES[language]["first"]) and heard.endswith("Certainly.")
    assert len(asked) == 1 and asked[0].startswith(rest)


BOTH_ORDERS = [
    ("te", "ఫోటోలు పంపండి, లొకేషన్ పంపండి"), ("te", "లొకేషన్ పంపండి, ఫోటోలు పంపండి"), ("te", "ఫోటోలు పంపండి లొకేషన్ పంపండి"), ("te", "లొకేషన్ మరియు ఫోటోలు పంపండి"), ("te", "ఫోటోలు పంపండి, ఆర్డర్ చేయాలి"), ("te", "ఆర్డర్ చేయాలి, ఫోటోలు పంపండి"),
    ("te", "ఫోటోలు పంపండి, సోమవారం వస్తాను"), ("te", "సోమవారం వస్తాను, ఫోటోలు పంపండి"), ("te", "ఫోటోలు పంపండి, అపాయింట్‌మెంట్ బుక్ చేయండి"), ("te", "ధర ఎంత, ఫోటోలు పంపండి"),
    ("hi", "फोटो भेजो और लोकेशन भेजो"), ("hi", "लोकेशन भेजो और फोटो भेजो"), ("hi", "फोटो भेजो और ऑर्डर करना है"), ("hi", "ऑर्डर करना है, फोटो भेजो"), ("hi", "फोटो भेजो, मैं कल आऊंगा"), ("hi", "मैं सोमवार आऊंगा, फोटो भेजो"), ("hi", "फोटो भेजो, रेट क्या है"),
    ("kn", "ಫೋಟೋ ಕಳಿಸಿ, ಲೊಕೇಶನ್ ಕಳಿಸಿ"), ("kn", "ಲೊಕೇಶನ್ ಕಳಿಸಿ, ಫೋಟೋ ಕಳಿಸಿ"), ("kn", "ಫೋಟೋ ಕಳಿಸಿ, ಆರ್ಡರ್ ಮಾಡಬೇಕು"), ("kn", "ಆರ್ಡರ್ ಮಾಡಬೇಕು, ಫೋಟೋ ಕಳಿಸಿ"), ("kn", "ಫೋಟೋ ಕಳಿಸಿ, ನಾಳೆ ಬರ್ತೀನಿ"), ("kn", "ನಾಳೆ ಬರ್ತೀನಿ, ಫೋಟೋ ಕಳಿಸಿ"), ("kn", "ಬೆಲೆ ಎಷ್ಟು, ಫೋಟೋ ಕಳಿಸಿ"),
    ("en", "send me the photos and the location"), ("en", "send me the location and the photos"), ("en", "send photos, I want to order"), ("en", "I want to order, send photos"), ("en", "send photos, I will come on Monday"), ("en", "I will come on Monday, send photos"),
]


@arun
@pytest.mark.parametrize(("language", "turn"), BOTH_ORDERS)
async def test_the_photos_go_and_the_model_answers_the_other_request(language: str, turn: str) -> None:
    db = Db(items=SAREES)
    samples, notes = await ready(db)
    phone = Phone(samples, language, "Certainly.")
    heard = await phone.says(turn)
    assert [sorted(m["photos"]) for m in db.sent] == [["b1", "g1", "m1"]] and not notes and heard.endswith("Certainly.") and phone.model.asked == 1


@arun
@pytest.mark.parametrize(("language", "turn"), [("te", "మెరూన్ చీర ఫోటోలు పంపండి, లొకేషన్ పంపండి"), ("hi", "लोकेशन भेजो, मरून साड़ी की फोटो भेजो"), ("kn", "ಮರೂನ್ ಸೀರೆ ಫೋಟೋ ಕಳಿಸಿ, ಆರ್ಡರ್ ಮಾಡಬೇಕು"), ("en", "send photos of the maroon saree and the location")])
async def test_the_item_that_was_named_still_decides(language: str, turn: str) -> None:
    db = Db(items=SAREES)
    samples, _ = await ready(db)
    await Phone(samples, language, "Certainly.").says(turn)
    assert [m["photos"] for m in db.sent] == [["m1"]]


@arun
@pytest.mark.parametrize(("language", "turn"), [
    ("en", "send photos of the blue one and the location"), ("en", "send me the location and photos of the blue one"), ("te", "బ్లూ చీర ఫోటోలు పంపండి, లొకేషన్ పంపండి"), ("te", "లొకేషన్ పంపండి, బ్లూ చీర ఫోటోలు పంపండి"),
    ("hi", "नीली साड़ी की फोटो भेजो, लोकेशन भेजो"), ("kn", "ನೀಲಿ ಸೀರೆ ಫೋಟೋ ಕಳಿಸಿ, ಲೊಕೇಶನ್ ಕಳಿಸಿ"),
    ("en", "send photos, what is the price of the paithani"), ("te", "ఫోటోలు పంపండి, పైఠానీ ధర ఎంత"), ("hi", "फोटो भेजो, पैठणी का रेट क्या है"), ("kn", "ಫೋಟೋ ಕಳಿಸಿ, ಪೈಠಣಿ ಬೆಲೆ ಎಷ್ಟು"),   # one we do not know, in the other request
])
async def test_an_item_we_do_not_have_still_gets_the_honest_line(language: str, turn: str) -> None:
    db = Db(items=SAREES)
    samples, notes = await ready(db)
    await Phone(samples, language, "Certainly.").says(turn)
    assert not db.sent and len(notes) == 1


MENU = [item("Chicken biryani", "biryani"), item("Paneer tikka", "paneer"), item("Birthday cake chocolate", "cake"), item("Box of 6 cupcakes", "cup")]


@pytest.mark.parametrize(("rows", "turn", "rest"), [   # an order beside the wish for photos is never mere talk
    (MENU, "I want one biryani, send photos", "I want one biryani"), (MENU, "ఒక బిర్యానీ కావాలి, ఫోటోలు పంపండి", "ఒక బిర్యానీ కావాలి"), (MENU, "फोटो भेजिए, दो बिरयानी चाहिए", "दो बिरयानी चाहिए"), (MENU, "ಒಂದು ಬಿರಿಯಾನಿ ಬೇಕು, ಫೋಟೋ ಕಳಿಸಿ", "ಒಂದು ಬಿರಿಯಾನಿ ಬೇಕು"),
    (MENU, "send photos, I need 6 cupcakes", "I need 6 cupcakes"), (MENU, "send photos. I want one biryani.", "I want one biryani."), (SAREES, "I want 3 green sarees, send photos", "I want 3 green sarees"), (SAREES, "send photos, I want 2 of the maroon one", "I want 2 of the maroon one"),
    (SAREES, "మెరూన్ చీర ఒకటి కావాలి, ఫోటోలు పంపండి", "మెరూన్ చీర ఒకటి కావాలి"), (SAREES, "मुझे दो मरून साड़ी चाहिए, फोटो भेजिए", "मुझे दो मरून साड़ी चाहिए"),
    (MENU, "send photos and one biryani", "one biryani"), (MENU, "send photos and 2 paneer tikka", "2 paneer tikka"), (MENU, "ఫోటోలు పంపండి, ఒక బిర్యానీ పంపండి", "ఒక బిర్యానీ పంపండి"), (MENU, "ఫోటోలు పంపండి రెండు బిర్యానీ పంపండి", "రెండు బిర్యానీ పంపండి"),
    (MENU, "फोटो भेजिए और एक बिरयानी भेज दीजिए", "एक बिरयानी भेज दीजिए"), (MENU, "ಫೋಟೋ ಕಳಿಸಿ, ಒಂದು ಬಿರಿಯಾನಿ ಕಳಿಸಿ", "ಒಂದು ಬಿರಿಯಾನಿ ಕಳಿಸಿ"),
])
def test_an_order_beside_the_photos_stays_over(rows: list[dict[str, Any]], turn: str, rest: str) -> None:
    assert cs.rest_of(turn, cs._Shop(rows).names_item) == rest


@pytest.mark.parametrize(("rows", "turn"), [
    (SAREES, "I want the maroon one, send photos"), (SAREES, "send photos, I want the maroon one"), (SAREES, "మెరూన్ ది కావాలి, ఫోటోలు పంపండి"), (FLATS, "I want a 2 BHK, send photos"), (SAREES, "good evening, can you send me some photos"),
    (SAREES, "ఫోటోలు పంపండి థాంక్యూ అండి బై"), (SAREES, "when will you send the photos"), (SAREES, "send photos to this address"), (SAREES, "फोटो भेज दो"), (SAREES, "फोटो भेज दो मरून साड़ी"),
])
def test_an_item_a_greeting_or_the_same_question_is_mere_talk(rows: list[dict[str, Any]], turn: str) -> None:
    assert cs.rest_of(turn, cs._Shop(rows).names_item) is None


@arun
@pytest.mark.parametrize(("language", "turn"), [
    ("en", "send a photo of the price list"), ("en", "send me a photo of the price list please"), ("en", "send photo of the discount offer"), ("en", "send photo of the price list and the location"), ("en", "send photo of the location board and the price list"), ("en", "send the price list photo"),
    ("te", "price list ఫోటో పంపండి"), ("te", "ధరల లిస్ట్ ఫోటో పంపండి"), ("te", "ప్రైస్ లిస్ట్ ఫోటో పంపండి, లొకేషన్ పంపండి"), ("te", "లొకేషన్ పంపండి, బిల్ ఫోటో పంపండి"), ("hi", "प्राइस लिस्ट की फोटो भेजिए"), ("hi", "रेट कार्ड की फोटो भेज दो और लोकेशन भेज दो"),
    ("kn", "ಪ್ರೈಸ್ ಲಿಸ್ಟ್ ಫೋಟೋ ಕಳಿಸಿ"), ("kn", "ಬಿಲ್ ಫೋಟೋ ಕಳಿಸಿ, ಲೊಕೇಶನ್ ಕಳಿಸಿ"),
])
async def test_a_photo_of_something_else_never_sends_an_item(language: str, turn: str) -> None:
    db = Db(items=SAREES)
    samples, notes = await ready(db)
    await Phone(samples, language, "Certainly.").says(turn)
    assert not db.sent and len(notes) == 1


NO_COMMA = [   # an order without a comma, "I want one" of the photos' item, and whether we have something
    (MENU, "ఒక బిర్యానీ కావాలి ఫోటోలు పంపండి", "ఒక బిర్యానీ కావాలి"),
    (MENU, "రెండు చికెన్ బిర్యానీ కావాలండి కేక్ ఫోటోలు పంపండి", "రెండు చికెన్ బిర్యానీ కావాలండి"),
    (MENU, "నాకు ఒక బిర్యానీ పార్సెల్ చేయండి ఫోటోలు పంపండి", "నాకు ఒక బిర్యానీ పార్సెల్ చేయండి"),
    (MENU, "ఒక బిర్యానీ పంపండి ఫోటోలు పంపండి", "ఒక బిర్యానీ పంపండి"),
    (MENU, "ఫోటోలు పంపండి ఒక బిర్యానీ కావాలి", "ఒక బిర్యానీ కావాలి"),
    (MENU, "दो पनीर टिक्का चाहिए फोटो भेजिए", "दो पनीर टिक्का चाहिए"),
    (MENU, "मुझे एक बिरयानी चाहिए जी फोटो भेज दीजिए", "मुझे एक बिरयानी चाहिए जी"),
    (MENU, "एक बिरयानी भेज दो फोटो भी भेज दो", "एक बिरयानी भेज दो"),
    (MENU, "दो बिरयानी पार्सल कर दो फोटो भेजिए", "दो बिरयानी पार्सल कर दो"),
    (MENU, "एक बिरयानी चाहिए और फोटो भेजिए", "एक बिरयानी चाहिए"),
    (MENU, "ಒಂದು ಬಿರಿಯಾನಿ ಬೇಕು ಫೋಟೋ ಕಳಿಸಿ", "ಒಂದು ಬಿರಿಯಾನಿ ಬೇಕು"),
    (MENU, "ಎರಡು ಬಿರಿಯಾನಿ ಕೊಡಿ ಫೋಟೋ ಕಳಿಸಿ", "ಎರಡು ಬಿರಿಯಾನಿ ಕೊಡಿ"),
    (MENU, "ನನಗೆ ಒಂದು ಬಿರಿಯಾನಿ ಬೇಕು ರೀ ಕೇಕ್ ಫೋಟೋ ಕಳಿಸಿ", "ನನಗೆ ಒಂದು ಬಿರಿಯಾನಿ ಬೇಕು ರೀ"),
    (MENU, "I want one biryani send photos", "I want one biryani"),
    (MENU, "I need 2 paneer tikka please send me the photos", "I need 2 paneer tikka"),
    (MENU, "give me one biryani and send photos", "give me one biryani"),
    (MENU, "send one biryani send photos", "send one biryani"),
    (MENU, "send photos I want one biryani", "I want one biryani"),
    (MENU, "send me the photos and I want 2 biryani", "I want 2 biryani"),
    (MENU, "oka biryani kavali photos pampandi", "oka biryani kavali"),
    (MENU, "ek biryani chahiye photo bhejo", "ek biryani chahiye"),
    (MENU, "ondu biryani beku photo kalisi", "ondu biryani beku"),
    (MENU, "please send photos of the cake, I want one", "I want one"),
    (MENU, "send photos of the cake, give me two", "give me two"),
    (MENU, "కేక్ ఫోటో పంపండి, నాకు ఒకటి కావాలి", "నాకు ఒకటి కావాలి"),
    (MENU, "కేక్ ఫోటో పంపండి, రెండు కావాలి", "రెండు కావాలి"),
    (MENU, "केक की फोटो भेजिए, मुझे एक चाहिए", "मुझे एक चाहिए"),
    (MENU, "ಕೇಕ್ ಫೋಟೋ ಕಳಿಸಿ, ನನಗೆ ಒಂದು ಬೇಕು", "ನನಗೆ ಒಂದು ಬೇಕು"),
    (SAREES, "send photos, do you have green", "do you have green"),
    (SAREES, "send photos, is the green one there", "is the green one there"),
    (SAREES, "do you have green sarees, send photos", "do you have green sarees"),
    (SAREES, "ఫోటోలు పంపండి, గ్రీన్ ఉన్నాయా", "గ్రీన్ ఉన్నాయా"),
    (SAREES, "फोटो भेजिए, हरी साड़ी है क्या", "हरी साड़ी है क्या"),
    (SAREES, "ಫೋಟೋ ಕಳಿಸಿ, ಹಸಿರು ಸೀರೆ ಇದೆಯಾ", "ಹಸಿರು ಸೀರೆ ಇದೆಯಾ"),
    (SAREES, "రెండు మెరూన్ చీరలు కావాలి ఫోటోలు పంపండి", "రెండు మెరూన్ చీరలు కావాలి"),
    (SAREES, "I want 3 green sarees please send photos", "I want 3 green sarees"),
]
PURE = [   # no order: so many photos, one item, no number
    (MENU, "ఒక బిర్యానీ ఫోటో పంపండి"),
    (MENU, "రెండు ఫోటోలు పంపండి"),
    (MENU, "send me two photos"),
    (MENU, "send one photo of the biryani"),
    (MENU, "I want one photo please send"),
    (MENU, "I want photos of one biryani"),
    (MENU, "बिरयानी की एक फोटो भेजिए"),
    (MENU, "एक बार फोटो भेजिए"),
    (MENU, "मुझे एक बार फोटो चाहिए भेज दो"),
    (MENU, "ఒకసారి ఫోటోలు పంపండి ప్లీజ్"),
    (MENU, "బిర్యానీ కావాలి ఫోటోలు పంపండి"),
    (MENU, "ಒಂದು ಫೋಟೋ ಕಳಿಸಿ"),
    (MENU, "ಒಂದು ಸಲ ಫೋಟೋ ಕಳಿಸಿ"),
    (MENU, "ಬಿರಿಯಾನಿ ಬೇಕು ಫೋಟೋ ಕಳಿಸಿ"),
    (MENU, "can you please send me one or two photos of the cake"),
    (SAREES, "I want the maroon one send photos"),
    (SAREES, "I want this one, send photos"),
    (SAREES, "మెరూన్ చీర కావాలి ఫోటోలు పంపండి"),
    (SAREES, "మెరూన్ ది ఒకటి ఫోటో పంపండి"),
    (SAREES, "मरून वाली चाहिए फोटो भेजिए"),
    (SAREES, "फोटो भेज दो मरून साड़ी"),
    (SAREES, "फोटो भेज दो चाहिए"),
    (SAREES, "मरून साड़ी चाहिए फोटो भेज दो"),
    (SAREES, "do you have photos, send"),
    (SAREES, "send photos of whatever you have"),
    (SAREES, "మీ దగ్గర ఉన్న చీరల ఫోటోలు పంపండి"),
    (SAREES, "send photos, any black one"),
    (SAREES, "photos bhej do maroon saree chahiye"),
    (SAREES, "ನನಗೆ ಮರೂನ್ ಸೀರೆ ಬೇಕು ಫೋಟೋ ಕಳಿಸಿ"),
    (FLATS, "I want a 2 BHK send photos"),
    (FLATS, "2 BHK కావాలి ఫోటోలు పంపండి"),
    (FLATS, "3 BHK चाहिए फोटो भेजिए"),
]


@pytest.mark.parametrize(("rows", "turn", "rest"), NO_COMMA)
def test_an_order_without_a_comma_and_a_question_whether_we_have_it_stay_over(rows: list[dict[str, Any]], turn: str, rest: str) -> None:
    names = cs._Shop(rows).names_item
    assert cs.wish(turn, names) == "send" and cs.rest_of(turn, names) == rest


@pytest.mark.parametrize(("rows", "turn"), PURE)
def test_a_pure_wish_leaves_nothing_over(rows: list[dict[str, Any]], turn: str) -> None:
    names = cs._Shop(rows).names_item
    assert cs.wish(turn, names) and cs.rest_of(turn, names) is None
