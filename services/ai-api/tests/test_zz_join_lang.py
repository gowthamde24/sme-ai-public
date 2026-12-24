"""Joint behaviour: language switch + hours + price + anything else."""
# ruff: noqa
from __future__ import annotations
import asyncio
from typing import Any
from app.conversation.fakes import FakeAudioSource, FakeLlm, FakePlayout, FakeStt, FakeTts
from app.conversation.pipeline import Conversation
from app.conversation.parts import Session
from app.talk_training.guard import SAFE, GuardedTts
from app.telephony import fact_pack as fp, hours_guard, persona, shop_hours
from app.telephony.language_ear import script_of
from app.telephony.phone_llm import PhoneLlm
from tests.test_zz_join import NAMES, NOW, WEEK

HOURS: Any = shop_hours.of({"hours": {"weekly": WEEK, "closed_dates": []}, "notes": "", "faqs": []})
PACK = fp.FactPack((), frozenset({1500000}), 0, names=NAMES, shop_hours=HOURS)
def run(caller: str, language: str, *deltas: str, phone: bool = False, before: tuple[Any, ...] = ()) -> tuple[list[str], list[str | None], list[tuple[str, str]], Any]:
    async def go() -> Any:
        voice = FakeTts(); said: list[tuple[str, str]] = []
        inner = voice.stream
        def rec(text: str, lang: str, *a: Any, **k: Any) -> Any:
            said.append((lang, text)); return inner(text, lang, *a, **k)
        voice.stream = rec  # type: ignore
        tts = GuardedTts(voice, [], allowed_paise=PACK.allowed_paise); tts.hours_guard = hours_guard.Guard(HOURS, lambda: NOW); tts.knows(PACK); tts.note_caller(caller)
        llm: Any = FakeLlm(deltas)
        if phone:
            llm = PhoneLlm(llm, "Shop", lambda: language); llm.code_says = tts.code_says; llm.asks_again = tts.asks_again
        conv = Conversation(stt=FakeStt(text=caller), llm=llm, tts=tts, playout=FakePlayout(), session=Session(system="s", language=language), models={"fast": "f", "strong": "s"})
        conv.session.history = list(before)
        seen: list[str | None] = []
        def look(t: str) -> str | None:
            seen.append(script_of(t)); return seen[-1]
        conv.on_reply_text = look
        tm = await conv.run_turn(FakeAudioSource())
        return [m["content"] for m in conv.session.history if m["role"] == "assistant"], seen, said, llm
    out: tuple[list[str], list[str | None], list[tuple[str, str]], Any] = asyncio.run(go())
    return out
def test_a_kannada_hours_question_on_a_telugu_call() -> None:
    kept, seen, said, _ = run("ಭಾನುವಾರ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತಾ?", "te", "ಇಲ್ಲ ರೀ, ಭಾನುವಾರ ರಜೆ. ", "ಸೋಮವಾರ ಬನ್ನಿ ರೀ.")
    print("\nKN:", seen, said)
    assert seen[-1] == "kn" and all(l == "kn" for l, _ in said)
def test_a_telugu_lettered_kannada_price_and_hours_reply() -> None:
    kept, seen, said, _ = run("సీరె ఎష్టు", "te", "ಕಂಚಿ ಸೀರೆ 15,000 ರೂಪಾಯಿ, ", "ಅಂಗಡಿ ಬೆಳಿಗ್ಗೆ ಒಂಬತ್ತು ಗಂಟೆಯಿಂದ ತೆರೆದಿರುತ್ತದೆ.")
    print("\nKN2:", seen, said); assert seen[-1] == "kn" and SAFE["te"] not in " ".join(kept) and "ಒಂಬತ್ತು" not in " ".join(kept)
def test_hours_answer_then_model_closes() -> None:
    for lang, q, r in (("te", "ఆదివారం షాపు తెరిచి ఉంటుందా?", "ఆదివారం సెలవు అండి. సరే అండి, thank you. "), ("en", "Are you open on Sunday?", "No, we are closed on Sunday. Thank you, bye. "), ("hi", "रविवार को दुकान खुली है?", "नहीं जी, रविवार को बंद है। धन्यवाद। "), ("kn", "ಭಾನುವಾರ ಅಂಗಡಿ ತೆರೆದಿರುತ್ತಾ?", "ಇಲ್ಲ, ಭಾನುವಾರ ರಜೆ. ಧನ್ಯವಾದ. ")):
        kept, seen, said, llm = run(q, lang, r, persona.END_MARK, phone=True)
        print("\nMORE", lang, said, "kept", kept, llm.awaiting_more)
        assert persona.ANYTHING_ELSE[lang] in " ".join(t for _, t in said) and llm.awaiting_more
def test_price_answer_then_model_closes() -> None:
    kept, _, said, llm = run("కంచి చీర ఎంత?", "te", "కంచి చీర 14,000 అండి. thank you.", persona.END_MARK, phone=True)
    print("\nPRICE", said, kept); assert "14,000" not in " ".join(kept) and persona.ANYTHING_ELSE["te"] in " ".join(kept)
def test_okay_repeats_what_was_heard() -> None:
    q = "మీరు ఏ రోజు వస్తారు?"
    kept, _, said, llm = run("సరే", "te", "సరే అండి, thank you.", persona.END_MARK, phone=True, before=({"role": "user", "content": "x"}, {"role": "assistant", "content": "కంచి చీర 15,000 రూపాయలు. " + q}))
    print("\nOKAY", said, kept); assert said == [("te", q)]
class Script:
    reply = ""
    async def stream(self, system: str, messages: Any, model: str) -> Any:
        yield self.reply
def test_rule_1_one_hours_answer_in_one_language_and_the_reply_still_moves_the_call() -> None:
    kept, seen, said, _ = run("ఆదివారం షాపు తెరిచి ఉంటుందా?", "te", "ಇಲ್ಲ ರೀ, ಭಾನುವಾರ ರಜೆ. ", "ನಿಮಗೆ ಯಾವ ಸೀರೆ ಬೇಕು ರೀ?")
    print("RULE1", seen, said)
    assert "kn" in seen and "te" not in seen
    assert sum("పదిన్నర" in t or "ಹತ್ತೂವರೆ" in t for _, t in said) == 1 and any("ಯಾವ ಸೀರೆ" in t for _, t in said)
def test_rule_2_after_a_switch_no_old_question_but_anything_else_in_the_new_language() -> None:
    async def go() -> list[str]:
        now = {"l": "te"}; model = Script(); llm = PhoneLlm(model, "Shop", lambda: now["l"]); out = []
        history: list[dict[str, str]] = [{"role": "user", "content": "చీర కావాలి"}]
        model.reply = "మీరు ఏ రోజు వస్తారు?"
        out.append("".join([p async for p in llm.stream("S", history, "m")]))
        history += [{"role": "assistant", "content": out[0]}, {"role": "user", "content": "ಸರಿ"}]
        now["l"] = "kn"; model.reply = "Thank you. [END]"
        out.append("".join([p async for p in llm.stream("S", history, "m")]))
        return out
    first, second = asyncio.run(go())
    assert first == "మీరు ఏ రోజు వస్తారు?" and second == persona.ANYTHING_ELSE["kn"], second
def test_rule_2_the_added_line_follows_the_replys_script() -> None:
    kept, _, said, _ = run("ಸೀರೆ ಇದೆಯಾ", "te", "ಹೌದು ರೀ, ಸೀರೆ ಇದೆ. ಧನ್ಯವಾದ. ", persona.END_MARK, phone=True)
    assert persona.ANYTHING_ELSE["kn"] in " ".join(kept) and persona.ANYTHING_ELSE["te"] not in " ".join(kept), kept
