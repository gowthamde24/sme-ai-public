"""(24 Dec 2026, gate C: 2 of 197 replies) The model spoke its own notes: "Caller is asking in Hindi, so I reply in Hindi. The facts say ...". They are taken out before the voice, the caption and the transcript."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.autoreply.drafter import AnthropicDrafter, build_prompt
from app.conversation import own_thoughts
from app.telephony import persona
from app.telephony.phone_llm import PhoneLlm

RAW = json.loads((Path(__file__).parent / "fixtures/gate_c_replies.json").read_text(encoding="utf-8"))
HINDI = "ज़रूर अंडीऽ, एक लाख तक की साड़ियाँ हमारे पास हैं"
REPLY_1 = "Saturday ఉదయం పదిన్నర నుంచి రాత్రి ఎనిమిదిన్నర వరకు తెరిచి ఉంటాం అండీ."


def through(text: str, language: str, size: int = 3, *, owner: bool = False) -> tuple[str, int]:
    cuts: list[int] = []

    async def pieces() -> AsyncIterator[str]:
        for i in range(0, len(text), size):
            yield text[i : i + size]

    async def go() -> str:
        return "".join([p async for p in own_thoughts.only_spoken(pieces(), language, lambda: cuts.append(1), owner=owner)])

    return asyncio.run(go()), len(cuts)


@pytest.mark.parametrize("size", [1, 3, 1000])
def test_of_all_replies_of_gate_c_and_d_only_the_two_with_thoughts_change(size: int) -> None:
    changed = []
    for language, reply in RAW["gate_c"]:
        said, cuts = through(reply, language, size)
        assert (said == reply) is (cuts == 0)
        if cuts:
            changed.append((language, said.strip()))
    assert len(RAW["gate_c"]) >= 197 and len(changed) == 2, changed
    assert changed[0][0] == "te" and changed[0][1].startswith(REPLY_1) and changed[1][1].startswith(HINDI)
    for reply in RAW["gate_d"]:   # (whatever the call's language was)
        assert all(through(reply, language, size) == (reply, 0) for language in ("te", "hi", "kn", "en")), reply


@pytest.mark.parametrize("language", ["te", "hi", "kn", "en"])
@pytest.mark.parametrize("thought", [
    "Caller is asking in Hindi, so I reply in Hindi.", "The caller asked about the price, which I do not have.", "The user wants to know the timings.", "The facts say sarees range from Rs. 1,500 to Rs. 1,00,000 depending on zari.",
    "So I must not say it is there.", "Also I should keep it short.", "I should reply in Telugu.", "Reply in Telugu.", "Telugu requested, and the caller asked in Telugu.", "wait, the caller asked in Telugu script.",
    "Wait, the facts do not say that.", "Customer is asking for a discount, which I cannot give.", "According to the facts the shop is closed on Sunday.", "I need to keep the reply short.",
    "The person is asking about Sunday.", "They asked about the price in Telugu.", "No price is given in the facts.", "The language is Telugu so answer in Telugu.", "Responding in Hindi as requested.", "(The caller seems upset, be gentle.)",
])
def test_a_sentence_about_the_call_is_left_out(thought: str, language: str) -> None:
    answer = {"te": "ధర 900 అండీ.", "hi": "दाम 900 रुपये है।", "kn": "ಬೆಲೆ 900 ರೂಪಾಯಿ.", "en": "The price is Rs. 900."}[language]
    assert through(f"{thought} {answer}", language)[0].strip() == answer
    assert through(f"{answer} {thought}", language)[0].strip() == answer
    assert through(f"{thought}\n\n{answer}", language)[0].strip() == answer
    assert through(thought, language) == ("", 1)


@pytest.mark.parametrize("language", ["te", "hi", "kn", "en"])
@pytest.mark.parametrize("line", [
    "Would you like to plan a visit?", "Temple border Gadwal silk saree.", "I should tell you that we are closed on Sunday.", "Please wait a moment, the owner will call you.", "No need to wait, the shop is open now.",
    "Shall I reply in Telugu or in English?", "I can speak in Telugu if you like.", "The owner will reply to you on WhatsApp.", "Our customers like the Kanjivaram sarees most.", "I'll check with the owner and get back to you.",
    "I should not guess, so the owner will confirm it.", "You must not worry about the blouse piece.", "The price depends on design, colour, threads and zari.", "Sorry, I don't have that here.", "Okay, thank you.", "Rs. 1,500 to Rs. 1,00,000.",
    "I am an AI assistant of the shop.", "I must be honest, I am an AI assistant.", "I must say, that is a lovely choice.", "I should be able to help with that.", "I need to know which colour suits.", "Wait, the shop is closed on Sunday.",
    "No problem, we can keep it short.", "If the customer wants a fall, we stitch it.", "One customer asked for the same design last week.", "I should also mention the zari border.", "From the facts I have, silk starts at Rs. 1,500.",
    "The customer needs to bring the bill.", "The customer has to pay the delivery charge.", "The instructions say dry clean only.", "Each user has their own login.", "We can print the name in Telugu script.",
    "The customer must show the receipt.", "The customer may exchange it within seven days.", "The caller has to come with the bill.", "The customer should come before eight.", "The customer is responsible for the courier cost.",
    "Every customer has a different taste.", "The rules say no returns on cut pieces.", "I'll answer that now.", "We are open Monday to Saturday, from 10:30 in the morning to 8:30 in the evening.",
])
def test_ordinary_english_for_the_customer_passes(line: str, language: str) -> None:
    assert through(line, language) == (line, 0) and through(line + " " + line, language) == (line + " " + line, 0)


def test_a_thought_that_quotes_the_caller_goes_too_and_words_of_two_languages_pass() -> None:
    assert through("The caller asked రేపు సెలవా, so I reply in Telugu. రేపు తెరిచి ఉంటాం అండీ.", "te")[0].strip() == "రేపు తెరిచి ఉంటాం అండీ."
    assert through("The caller asks in Telugu: రేపు తెరిచి ఉంటాం అండీ.", "te")[0].strip() == "రేపు తెరిచి ఉంటాం అండీ."
    for line in ("Customer గారు, ధర 900 అండీ.", "Monday నుంచి Saturday వరకు తెరిచి ఉంటాం అండీ.", "Owner గారు call చేస్తారు."):
        assert through(line, "te") == (line, 0)


def test_the_first_words_of_an_indian_sentence_are_not_held_back() -> None:
    async def go() -> int:
        read = 0

        async def pieces() -> AsyncIterator[str]:
            nonlocal read
            for piece in ("Saturday ", "ఉ", "దయం ", "పదిన్నర ", "నుంచి."):
                read += 1
                yield piece

        async for _ in own_thoughts.only_spoken(pieces(), "te", lambda: None):
            return read
        return -1

    assert asyncio.run(go()) == 2, "with the first Indian letter the words flow"


def test_the_owner_may_hear_about_customers_and_callers_but_not_the_models_notes() -> None:
    for line in ("The customer asked about the red Gadwal saree yesterday.", "Two callers asked for the timings today."):
        assert through(line, "en", owner=True) == (line, 0)
    assert through("The user is asking in Telugu, so I reply in Telugu. నిన్న రెండు calls వచ్చాయి.", "te", owner=True)[0].strip() == "నిన్న రెండు calls వచ్చాయి."


# ---- on the phone ---------------------------------------------------------------------------------------------------------------------------------------

class Model:
    def __init__(self, *replies: str) -> None:
        self.replies, self.asked = list(replies), 0

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        reply = self.replies[min(self.asked, len(self.replies) - 1)]
        self.asked += 1
        if reply == "BROKEN":
            raise RuntimeError("no model")
        for i in range(0, len(reply), 4):
            yield reply[i : i + 4]


THOUGHT = "Caller is asking in Telugu, so I reply in Telugu. Also I should keep it short."


def says(model: Model, *, goal: bool = False, caller: str = "ధర ఎంత?") -> tuple[str, PhoneLlm, list[str]]:
    events: list[str] = []
    llm = PhoneLlm(model, "Shop", lambda: "te", on_event=events.append)
    llm.goal_call = goal

    async def go() -> str:
        return "".join([p async for p in llm.stream("S", [{"role": "user", "content": caller}], "m")]).strip()

    return asyncio.run(go()), llm, events


def test_on_a_call_the_answer_stays_and_the_model_is_asked_once() -> None:
    model = Model(THOUGHT + " ధర 900 అండీ.")
    said, llm, _ = says(model)
    assert said == "ధర 900 అండీ." and model.asked == 1 and llm.counts().endswith(" thoughts_cut=2")


def test_nothing_left_asks_the_model_once_more() -> None:
    model = Model(THOUGHT + " [END]", "ధర 900 అండీ.")
    said, llm, events = says(model)
    assert said == "ధర 900 అండీ." and model.asked == 2 and "end" not in events and "thoughts_cut=2" in llm.counts()


@pytest.mark.parametrize("second", [THOUGHT, "", "BROKEN"])
def test_twice_nothing_is_the_honest_line_never_silence(second: str) -> None:
    from app.talk_training import follow_up

    model = Model(THOUGHT, second)
    said, _, _ = says(model)
    assert model.asked == 2 and said == follow_up.deflect_line("te", follow_up.TEAM).strip()


def test_a_goal_call_promises_nothing_when_nothing_is_left() -> None:
    from app.telephony import apology

    assert says(Model(THOUGHT), goal=True)[0] == apology.lines_of("te")[0]


def test_an_empty_reply_without_thoughts_is_as_before() -> None:
    model = Model("")
    assert says(model)[0] == "" and model.asked == 1


# ---- the rule in the instructions, and the other ways the model's words reach a person ------------------------------------------------------------------

def test_the_rule_stands_at_the_end_of_every_instruction() -> None:
    from app.browser_voice.routes import system_prompt as owner_prompt

    call = persona.system_prompt(business="Shop", assistant=None, language="te", purpose="inbound", facts=[], customer_first_name=None)
    goal = persona.outbound_goal_prompt(business="Shop", assistant=None, language="te", goal="Say hello.")
    talk = owner_prompt(business="Shop", assistant="Asha", language="te", opening_line="Hello", mention_ai=True)
    assert all(text.rstrip().endswith(own_thoughts.RULE) for text in (call, goal, talk))
    assert own_thoughts.RULE in build_prompt({"text": "price?"}, "en")[0]


def test_talk_now_leaves_them_out_and_asks_once_more() -> None:
    async def go(model: Model) -> str:
        return "".join([p async for p in own_thoughts.WithoutThoughts(model, lambda: "en").stream("S", [], "m")]).strip()

    assert asyncio.run(go(Model("The user is asking for sales. I must not say a number. I can't look that up here."))) == "I can't look that up here."
    model = Model("I must not say a number.", "I can't look that up here.")
    assert asyncio.run(go(model)) == "I can't look that up here." and model.asked == 2
    assert asyncio.run(go(Model("I must not say a number."))) != ""
    assert asyncio.run(go(Model("I must not say a number.", "BROKEN"))) != ""


def test_talk_now_is_built_with_it() -> None:
    from app.browser_voice import routes

    assert "WithoutThoughts" in routes.build_parts.__code__.co_names


@pytest.mark.parametrize(("texts", "want", "asked"), [
    (["The customer asked in English, so I reply in English. We are closed on Sunday.", "We are closed on Sunday."], "We are closed on Sunday.", 2),
    (["We are closed on Sunday."], "We are closed on Sunday.", 1),
    (["The customer asked in English, so I reply in English. We are closed on Sunday."] * 2, None, 2),
])
def test_a_written_automatic_reply_with_thoughts_is_asked_again_and_never_sent(texts: list[str], want: str | None, asked: int) -> None:
    seen: list[Any] = []

    def answer(request: httpx.Request) -> httpx.Response:
        text = texts[min(len(seen), len(texts) - 1)]
        seen.append(request)
        body = json.dumps({"text": text, "gloss_en": text, "confidence": 0.9})
        return httpx.Response(200, json={"content": [{"type": "text", "text": body}]})

    draft = AnthropicDrafter("k", "m", client=httpx.Client(transport=httpx.MockTransport(answer))).draft({"text": "Are you open on Sunday?", "business": "Shop"})
    assert (draft.text if draft else None) == want and len(seen) == asked


# ---- 25 Dec 2026, gate D (jkn-04): notes no phrase knew, in front of the answer. There the SCRIPT decides ----------------------------------------------------

JKN_04 = "Blouse fabric price per metre isn't in my facts, so I should say I'll ask the owner. Also we don't stitch blouses ourselves. Keep to two short sentences."
ANSWER = {"te": "నమస్కారం అండీ. బ్లౌజ్ బట్ట మీటర్ ధర owner గారిని అడిగి చెప్తాం.", "hi": "नमस्ते जी। दाम owner जी से पूछकर बताते हैं।", "kn": "ನಮಸ್ಕಾರ ರೀ. ಬೆಲೆ owner ಅವರನ್ನ ಕೇಳಿ ಹೇಳ್ತೀವಿ."}
OF_A_SHOP = ["Pochampally pattu saree.", "Sarees, all collections.", "Okay andi.", "Monday to Saturday.", "Monday to Saturday, 10:30 in the morning to 8:30 in the evening.", "Monday to Saturday, 10:30 am to 8:30 pm.",
             "Monday to Saturday, 10:30 AM to 8:30 PM.", 
             "Rs. 1,500 to Rs. 1,00,000.", "Thank you for calling us.", "Sri Lakshmi Silks and Sarees, Dharmavaram.", "Cash, card or UPI.", "Next to the bus stand, near the temple, Dharmavaram.",
             "UPI ID is shop@ybl."]
# (25 Dec 2026, final6) five words and more, no name, price, opening days or address: beside an answer in Indian letters they go (no real reply has one), alone they are spoken
LONG_ONES = ["Open 10 am to 8 pm, Sunday closed.", "Sale from 12 May to 20 May.", "Exhibition on 12 May at Dharmavaram.", "Sale from May 12 to May 20.", "Can can skirts for girls.", "Gadwal silk saree with temple border."]
IN_ENGLISH = ["We are open from Monday to Saturday. I will ask the owner about the price.", "The price is 900 rupees.", "Cotton sarees start at 900 rupees. We have them in many colours.", "I will ask the owner about the price. Okay andi.",
              "Our website is www.srilakshmi.com.", "Sorry, I did not catch that."]


def on_a_call(language: str, reply: str, size: int, caller: str = "ధర ఎంత?") -> tuple[str, int, int]:
    class Sized(Model):
        async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
            self.asked += 1
            for i in range(0, len(reply), size):
                yield reply[i : i + size]

    model = Sized()
    llm = PhoneLlm(model, "Shop", lambda: language)

    async def go() -> str:
        return "".join([p async for p in llm.stream("S", [{"role": "user", "content": caller}], "m")]).strip()

    return asyncio.run(go()), llm.thoughts_cut, model.asked


@pytest.mark.parametrize("size", [1, 4, 17, 1000])
@pytest.mark.parametrize("language", ["te", "hi", "kn"])
def test_the_notes_of_the_gate_call_are_not_spoken(language: str, size: int) -> None:
    for gap in (" ", "\n\n"):
        assert on_a_call(language, f"{JKN_04}{gap}{ANSWER[language]}", size) == (ANSWER[language], 3, 1)
    assert on_a_call(language, f"Okay andi. {JKN_04} Gadwal silk saree. {ANSWER[language]}", size) == (f"Okay andi. {ANSWER[language]}", 4, 1), "the opening stays; what waited together with notes goes with them"


@pytest.mark.parametrize("size", [1, 5, 1000])
@pytest.mark.parametrize("language", ["te", "hi", "kn"])
def test_the_voice_says_only_the_answer_through_the_whole_path(language: str, size: int) -> None:
    from tests.test_never_silence import OTHER, call

    said = " ".join(call(language, OTHER[language], f"{JKN_04} {ANSWER[language]}", size=size))
    assert ANSWER[language].split()[0] in said and "owner" in said and not any(w in said for w in ("Blouse", "stitch", "Keep", "facts"))


@pytest.mark.parametrize("language", ["te", "hi", "kn"])
@pytest.mark.parametrize("line", OF_A_SHOP)
def test_names_items_prices_dates_and_days_in_english_are_spoken_also_before_the_answer(language: str, line: str) -> None:
    for size in (1, 4, 1000):
        for reply in (line, f"{ANSWER[language]} {line}", f"{line} {ANSWER[language]}"):
            assert on_a_call(language, reply, size) == (reply, 0, 1)
    mixed = "So the price is, 900 అండీ."
    assert on_a_call("te", mixed, 4) == (mixed, 0, 1), "an Indian letter in it: an answer"


@pytest.mark.parametrize("language", ["te", "hi", "kn", "en"])
@pytest.mark.parametrize("line", IN_ENGLISH)
def test_a_reply_that_is_english_to_its_end_is_spoken_unchanged_whatever_the_caller_said(language: str, line: str) -> None:
    for caller in ("ధర ఎంత?", "price please", "cotton sarees", "ప్రైస్ ఏంటి అంటే?"):
        for size in (1, 4, 1000):
            assert on_a_call(language, line, size, caller) == (line, 0, 1)
    if language != "en":
        after = f"{ANSWER[language]} {line}"
        assert on_a_call(language, after, 4) == (after, 0, 1), "English after the answer: as before"


@pytest.mark.parametrize("reply", ["We are open on Monday. [END] సరే అండీ.", "We are open on Monday [END]. సరే అండీ."])
def test_the_end_mark_among_the_notes_is_kept(reply: str) -> None:
    async def go() -> str:
        async def pieces() -> AsyncIterator[str]:
            for ch in reply:
                yield ch

        return "".join([p async for p in own_thoughts.only_spoken(pieces(), "te", lambda: None, keep=persona.END_MARK, phone=True)])

    assert persona.END_MARK in asyncio.run(go()) and "Monday" not in asyncio.run(go())


def test_only_a_reply_that_begins_with_an_english_sentence_waits() -> None:
    async def read_before(reply: list[str], language: str) -> int:
        read = 0

        async def pieces() -> AsyncIterator[str]:
            nonlocal read
            for piece in reply:
                read += 1
                yield piece

        async for _ in own_thoughts.only_spoken(pieces(), language, lambda: None, phone=True):
            break
        return read

    assert asyncio.run(read_before(["Saturday ", "ఉ", "దయం ", "పదిన్నర."], "te")) == 2, "the first Indian letter"
    assert asyncio.run(read_before(["Okay ", "andi. ", "We ", "are ", "open. ", "రండి."], "te")) == 2, "no English sentence: as before"
    assert asyncio.run(read_before(["We ", "are ", "open now. ", "Please ", "come. ", "ర", "ండి."], "te")) == 6, "the answer's first letter"
    assert asyncio.run(read_before(["We ", "are ", "open now. ", "Please ", "come."], "te")) == 5, "English to its end: the end"


@pytest.mark.parametrize("size", [1, 4, 17, 1000])
@pytest.mark.parametrize("thought", ["Blouse fabric price per metre isn't in my facts, so I should say I'll ask the owner.", "So I should say I\u2019ll ask the owner.", "So I should say that the owner will confirm.",
                                     "Keep to two short sentences.", "Keep it to two short sentences.", "Also keep to short sentences."])
def test_two_notes_go_on_an_english_call(thought: str, size: int) -> None:
    said, cuts, _ = on_a_call("en", f"{thought} The price is Rs. 900.", size)
    assert (said, cuts) == ("The price is Rs. 900.", 1)


FOR_THE_OWNER = ["That is not in my facts yet, please add it.", "Okay, I'll keep it to two short sentences.", "So I should say 900 rupees when they ask?", "So I will say that the shop is closed on Sunday, is that right?",
                 "So I should say that the shop is closed?", "Keep to two short sentences."]


@pytest.mark.parametrize("line", ["That colour isn't in the facts I have.", "It is not in my facts, but the owner can tell you.", "So I will say it again, we close at 8.", "One short sentence can be printed on the box.", "The price isn't in my facts.",
                                  "Keep to the left after the bus stand.", "Keep it in two bags.", "Say it in two words.", "So I will ask the owner to call you.", *FOR_THE_OWNER[:5]])
def test_ordinary_english_near_those_notes_is_spoken_on_an_english_call(line: str) -> None:
    for size in (1, 4, 1000):
        assert on_a_call("en", line, size) == (line, 0, 1)


@pytest.mark.parametrize("language", ["te", "hi", "kn", "en"])
@pytest.mark.parametrize("line", FOR_THE_OWNER)
def test_talk_now_with_the_owner_is_as_before(language: str, line: str) -> None:
    for reply in (line, f"{line} {ANSWER['te']}"):
        assert through(reply, language, owner=True) == (reply, 0)


# ---- 25 Dec 2026, final6 (jhi-10): notes in telegram style, without a verb. A Hindi caller heard them. Now the SCRIPT decides ---------------------------------

FINAL6_A = "[Hindi call. free slots offered only for Friday 25 Dec 17:00/19:00, Saturday 26 Dec 10:30/12:00/17:00/19:00. "
FINAL6_B = "Hindi reply in Devanagari. Free slots: Fri 17:00, Fri 19:00 today. 6 pm not exactly available; offer 5 pm or 7 pm? Free times listed: Fri 25 Dec 17:00 and 19:00. Offer 17:00 (5 pm) and 19:00 (7 pm)."
FINAL6_E = "Hindi caller; reply in Hindi (Devanagari). Today is Friday 25 Dec evening. Tomorrow Saturday 26 Dec: open 10:30 to 20:30. Evening visit: offer 17:00 or 19:00 on Saturday. "
SAID = {"hi": "जी, आज शाम 6 बजे की जगह पाँच बजे या सात बजे आ सकती हैं। कौन सा ठीक लगेगा?", "te": "అండీ, ఈరోజు ఆరు గంటలకు కాకుండా ఐదు లేదా ఏడు గంటలకు రండి. ఏది బాగుంటుంది?", "kn": "ರೀ, ಇವತ್ತು ಆರು ಗಂಟೆ ಬದಲು ಐದು ಅಥವಾ ಏಳು ಗಂಟೆಗೆ ಬನ್ನಿ. ಯಾವುದು ಸರಿ?"}
SIZES = pytest.mark.parametrize("size", [1, 3, 4, 17, 1000])
SCRIPTS = pytest.mark.parametrize("language", ["te", "hi", "kn"])


@SIZES
@SCRIPTS
@pytest.mark.parametrize("notes", [FINAL6_A, FINAL6_B, FINAL6_B + " ", FINAL6_B + "\n\n", FINAL6_E, JKN_04 + " ", "Hindi reply, offer five or seven today, six not in list ", "[Hindi call] ", "Free slots. Fri 17:00, 19:00. ", "Evening slots available: five and seven, not six. "])
def test_notes_in_telegram_style_are_not_spoken_before_behind_or_inside_the_answer(notes: str, language: str, size: int) -> None:
    answer = SAID[language]
    said, cuts, asked = on_a_call(language, notes + answer, size)
    assert said == answer and cuts and asked == 1
    said, cuts, _ = on_a_call(language, f"{answer} {notes}", size)
    assert said == answer and cuts, "at the end"
    said, cuts, _ = on_a_call(language, f"{answer} {notes}{answer}", size)
    assert " ".join(said.split()) == f"{answer} {answer}" and cuts, "in the middle"


@SIZES
@SCRIPTS
def test_the_voice_is_given_none_of_the_final6_notes(language: str, size: int) -> None:
    from tests.test_never_silence import OTHER, call

    for notes in (FINAL6_A, FINAL6_B):
        said = " ".join(call(language, OTHER[language], notes + ANSWER[language], size=size))
        assert ANSWER[language].split()[0] in said and not any(w in said for w in ("slots", "Hindi", "17:00", "Offer", "listed", "["))


@pytest.mark.parametrize("size", [1, 4, 1000])
@SCRIPTS
@pytest.mark.parametrize("line", ["Okay,", "Okay.", "Yes,", "Sure!", "Hello.", "Hello, thank you for calling.", "Thank you.", "Sri Lakshmi Silks,", "Sri Lakshmi Silks and Sarees, Dharmavaram.", "Kanchi pattu saree.", "Rs 1,500.", "Rs. 1,500 to Rs. 1,00,000.",
                                  "Gadwal, Kanchi pattu, Banarasi silk", "Saturday", "Price:", "Monday to Saturday 10:30 in the morning to 8:30 in the evening"])
def test_short_openings_names_and_prices_stay_in_front_of_the_answer(line: str, language: str, size: int) -> None:
    reply = f"{line} {SAID[language]}"
    assert on_a_call(language, reply, size) == (reply, 0, 1)


@pytest.mark.parametrize("line", LONG_ONES)
@SCRIPTS
def test_a_long_english_line_goes_beside_an_answer_and_is_spoken_alone(line: str, language: str) -> None:
    for size in (1, 4, 1000):
        assert on_a_call(language, line, size) == (line, 0, 1)
        for reply in (f"{line} {ANSWER[language]}", f"{ANSWER[language]} {line}"):
            assert on_a_call(language, reply, size) == (ANSWER[language], 1, 1)


FINAL6_D = 'Morning 10:30 is within hours. Offer only the free slots on Saturday: 10:30, 12:00, 17:00, 19:00. Two sentences max, about 25 words. Begin with the answer.Reply in Devanagari Hindi, plain spoken, polite "जी".'
D_ANSWER = "Yes, you can come tomorrow morning. We are open from 10:30 to 8:30. Would 10:30 or 12:00 suit you?"


@SIZES
@SCRIPTS
def test_a_plan_before_an_answer_that_is_english_itself_goes_and_the_answer_stays(language: str, size: int) -> None:
    for gap in ("", " ", "\n"):
        said, cuts, asked = on_a_call(language, FINAL6_D + gap + D_ANSWER, size)
        assert (said, asked) == (D_ANSWER, 1) and cuts >= 5
        assert on_a_call(language, FINAL6_D + gap + SAID[language], size)[0] == SAID[language]


@SIZES
@SCRIPTS
def test_a_reply_that_is_only_a_plan_asks_the_model_again_and_is_never_silence(language: str, size: int) -> None:
    for notes in (FINAL6_A, FINAL6_B, FINAL6_D):
        said, cuts, asked = on_a_call(language, notes, size)
        assert said and asked == 2 and cuts and not any(w in said for w in ("slots", "Offer", "Hindi", "17:00"))


@SIZES
def test_english_without_a_sure_note_is_spoken_whole_and_an_english_call_is_as_before(size: int) -> None:
    for line in (*IN_ENGLISH, D_ANSWER, "The shop closes at 17:00.", "We are open until 20:30. Would you like to come?"):
        for language in ("te", "hi", "kn", "en"):
            assert on_a_call(language, line, size) == (line, 0, 1), "never silence"
    for notes in (FINAL6_A.strip(), FINAL6_B):
        assert on_a_call("en", f"{notes} We are open at five.", size)[0] == f"{notes} We are open at five."


def test_a_stop_without_a_blank_changes_no_answer() -> None:
    for language, reply in (("te", "డా.Reddy గారు ఉన్నారు.రేపు రండి."), ("te", "M.రెడ్డి గారు owner అండీ. Rs.900 అండీ."), ("hi", "ठीक है।Saturday को आइए। WhatsApp पर भेजूँ? Okay जी।"), ("kn", "ಸರಿ.Monday ಬನ್ನಿ. ಬೆಲೆ Rs 900.")):
        for size in (1, 3, 1000):
            assert on_a_call(language, reply, size) == (reply, 0, 1)


@pytest.mark.parametrize("reply", ["Saturday ఉదయం పదిన్నర నుంచి.", "Okay అండీ, రండి.", "Gadwal, Kanchi pattu సారీస్ ఉన్నాయి.", "సరే అండీ. Saturday రండి."])
def test_an_answer_starts_with_the_letter_it_started_with(reply: str) -> None:
    async def go() -> int:
        read = 0

        async def letters() -> AsyncIterator[str]:
            nonlocal read
            for ch in reply:
                read += 1
                yield ch

        async for _ in own_thoughts.only_spoken(letters(), "te", lambda: None, phone=True):
            return read
        return -1

    first = next(i for i, ch in enumerate(reply, 1) if "\u0c00" <= ch <= "\u0c7f")
    assert asyncio.run(go()) == first
