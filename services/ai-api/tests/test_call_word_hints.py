"""The recognisers of a call are told the business's words (STT_WORD_HINTS, 26 Dec 2026: `prompt` on saaras:v3-realtime; a call sends none to saaras:v4, the class below still can, for scripts/ear_compare.py), and a call never depends on it: a refused or broken newer request goes on with today's. A fake service only."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any
from urllib.parse import parse_qs, quote, urlsplit

import pytest

from app.browser_voice.audio import FrameBus
from app.browser_voice.runtime import BrowserVoice
from app.config import Settings
from app.conversation import providers
from app.conversation.parts import SttEvent, TurnTimings
from app.conversation.providers import V3, V4, Fell, SarvamRealtimeStt
from app.conversation.sound import Stored
from app.telephony import inbound_routes, word_hints
from app.voice.interface import VoiceError
from tests.test_call_language_ear import arun
from tests.test_call_stt_retry import conversation, talking

HINTS = ("గ్రీన్", "saree")
SHOP: dict[str, Any] = {
    "list_names": [{"list": "Sarees", "total": 2, "names": ["Kanchi silk saree Rs 14,000", "Soft silk saree (green)"]}],
    "items": [{"name": "Banarasi dupatta", "category": "Dupattas"}],
    "catalogue": [{"name": "Bridal Kanchi", "fabric": "kanchi_pattu", "colours": ["red", "multi"]}],
    "prices": [{"name": "Cotton saree", "paise": 45000}],
    "notes": "Ask for Venkatesh.", "faqs": [{"q": "Who is Lakshmi?", "a": "The owner."}], "sold": [{"name": "Oldpiece"}],
    "orders": [{"customer": "Ramesh", "phone": "9876543210"}], "place": {"town": "Dharmavaram", "address_line": "12 Secret Street"},
}


# ---- the service ---------------------------------------------------------------------------------------------------------------------------------


class Service:
    """Sarvam's side. `v4`: what a connection to saaras:v4, or one with words, meets: ok | refused (cannot be opened) | hints (an error in place of session.begin while words are sent) | mute (never begins) | closed | breaks (after the first sound)."""

    def __init__(self, v4: str = "ok") -> None:
        self.v4, self.urls, self.kw, self.sound = v4, [], [], []  # type: ignore[var-annotated]

    def query(self, n: int) -> dict[str, str]:
        return {k: v[0] for k, v in parse_qs(urlsplit(self.urls[n]).query).items()}

    @property
    def models(self) -> list[str]:
        return [self.query(n)["model"] for n in range(len(self.urls))]

    def connect(self, url: str, **kw: Any) -> Any:
        self.urls.append(url)
        self.kw.append(kw)
        self.sound.append(b"")
        n, service = len(self.urls) - 1, self
        told = "keyterms" in self.query(n) or "prompt" in self.query(n)
        how = self.v4 if told or (self.query(n)["model"] == V4 and self.v4 != "hints") else "ok"
        got = asyncio.Event()

        class Ws:
            close_code = None

            async def __aenter__(self) -> Any:
                if how == "refused":
                    raise OSError("no")
                return self

            async def __aexit__(self, *exc: Any) -> None: ...

            async def send(self, raw: str) -> None:
                import base64
                service.sound[n] += base64.b64decode(json.loads(raw).get("audio", ""))
                got.set()

            async def __aiter__(self) -> AsyncIterator[str]:
                if how == "hints":
                    yield json.dumps({"event": "error", "code": "invalid_request", "is_fatal": True, "status_code": 400, "message": f"bad keyterms {HINTS}"})
                    return
                if how == "closed":
                    return
                if how == "mute":
                    await asyncio.sleep(30)
                yield json.dumps({"event": "session.begin", "request_id": "r"})
                await got.wait()
                yield json.dumps({"event": "vad.speech_start"})
                if how == "breaks":
                    yield json.dumps({"event": "error", "code": f"secret {HINTS[0]}", "is_fatal": True, "message": "x"})
                    return
                while len(service.sound[n]) < 640 * 5:
                    await asyncio.sleep(0.005)
                yield json.dumps({"event": "transcript.final", "text": "words"})

        return Ws()


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> Service:
    one = Service()
    monkeypatch.setattr("websockets.connect", one.connect)
    monkeypatch.setattr(providers, "OPEN_S", 0.05)
    return one


async def mic() -> AsyncIterator[bytes]:
    for n in range(50):
        yield bytes([n + 1]) * 640
        await asyncio.sleep(0.002)


def newer(fell: Fell | None = None, **more: Any) -> SarvamRealtimeStt:
    return SarvamRealtimeStt("k", language="te", mode="transcribe", **{"model": V4, "hints": HINTS, "spare": V3, "fell": fell, **more})


# ---- the request ---------------------------------------------------------------------------------------------------------------------------------


@arun
async def test_todays_request_is_the_same_byte_for_byte(service: Service) -> None:
    today = "wss://api.sarvam.ai/speech-to-text-realtime/ws?language_code=te-IN&model=saaras%3Av3-realtime&stream_type=fast&silence_duration_ms=900&min_speech_duration_ms=150&sample_rate=16000&mode=transcribe&encoding=linear16"
    for more in ({}, {"spare": V3}, {"spare": V3, "hints": ()}):
        assert (await heard(SarvamRealtimeStt("k", language="te", silence_ms=900, mode="transcribe", **more)))[-1] == SttEvent("final", "words")
    assert service.urls == [today] * 3
    assert service.kw == [{"additional_headers": {"api-subscription-key": "k"}, "max_size": None}] * 3


async def heard(stt: SarvamRealtimeStt) -> list[SttEvent]:
    return [ev async for ev in stt.events(mic())]


@arun
async def test_the_words_go_as_the_service_documents_them(service: Service) -> None:
    assert (await heard(newer()))[-1].text == "words"
    q = service.query(0)
    assert q["model"] == V4 and json.loads(q["keyterms"]) == list(HINTS) and q["sample_rate"] == "16000"
    assert service.sound[0].startswith(b"\x01" * 640), "nothing of the sound is lost while the connection opens"
    assert (await heard(newer(model=V3)))[-1].text == "words"
    q = service.query(1)
    assert q["model"] == V3 and q["prompt"] == ", ".join(HINTS) and "keyterms" not in q, "saaras:v3-realtime refuses keyterms"


# ---- it never costs the call ---------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("model", [V3, V4])
@pytest.mark.parametrize("how", ["refused", "hints", "mute", "closed"])
@arun
async def test_a_request_that_cannot_be_used_is_replaced_in_the_same_turn(service: Service, caplog: pytest.LogCaptureFixture, how: str, model: str) -> None:
    service.v4, fell = how, Fell()
    assert (await heard(newer(fell, model=model)))[-1] == SttEvent("final", "words")
    assert service.models == [model, V3] and not {"keyterms", "prompt"} & set(service.query(1))
    assert service.sound[0] == b"" and service.sound[1].startswith(b"\x01" * 640), "all of the caller's sound goes to the one that works"
    assert (await heard(newer(fell, model=model)))[-1].text == "words" and service.models == [model, V3, V3] and "prompt" not in service.query(2), "and the rest of the call stays there, also after a language switch"
    lines = [r.getMessage() for r in caplog.records if "stt_fell_back" in r.getMessage()]
    assert lines == [f"stt_fell_back hints=1 in_turn=0 code={'stt_invalid_request' if how == 'hints' else 'unreachable'}"]
    assert not any(word in caplog.text for word in HINTS)


@arun
async def test_a_newer_model_that_breaks_in_a_turn_is_replaced_by_the_loops_new_try(service: Service, caplog: pytest.LogCaptureFixture) -> None:
    service.v4 = "breaks"
    bus = FrameBus()
    speaking = asyncio.ensure_future(talking(bus, 20))
    assert await asyncio.wait_for(conversation(newer()).listen(bus, TurnTimings()), 5) == "words"
    await speaking
    assert service.models == [V4, V3] and service.sound[1].startswith(b"\x00" * 640 + b"\x01" * 640), "from the caller's first sound on"
    assert "stt_fell_back hints=1 in_turn=1 code=other" in caplog.text


@arun
async def test_the_second_ear_goes_on_without_the_words(service: Service) -> None:
    service.v4 = "hints"
    assert (await heard(newer(spare=V4)))[-1].text == "words"
    assert service.models == [V4, V4] and "keyterms" in service.query(0) and "keyterms" not in service.query(1)


@arun
async def test_without_a_spare_a_failure_is_a_failure_as_before(service: Service) -> None:
    service.v4 = "refused"
    with pytest.raises(VoiceError):
        await heard(newer(spare=None))
    assert service.models == [V4]


@arun
async def test_the_words_never_reach_the_librarys_debug_log(service: Service) -> None:
    await heard(newer())
    assert not service.kw[0]["logger"].isEnabledFor(logging.DEBUG)


# ---- the settings and the call --------------------------------------------------------------------------------------------------------------------


def test_the_settings_are_off_by_default() -> None:
    assert Settings.model_fields["stt_word_hints"].default is False and BrowserVoice.__dataclass_fields__["stt_word_hints"].default is False
    assert Settings.model_fields["stt_realtime_model"].default == V3


def parts_of(model: str, on: bool, outbound: Any = None) -> Any:
    from app.conversation.voices import default_config

    bv = SimpleNamespace(sarvam_key="k", anthropic_key="a", client=None, fast_model="m", stt_model=model, stt_word_hints=on, stt_modes={}, config=default_config(), factory=lambda *a, **k: None, fillers=None)
    inputs = inbound_routes.CallInputs(training=None, slots=[], corrections=[], stored=Stored(), pack_raw=SHOP, monitored=False, assistant="Bhavani", employee=None)
    service = SimpleNamespace(llm_choice="haiku", first_token_s=1.0, recording_notice=False, listen_turns=6)
    return inbound_routes.build_call_parts(service, bv, "Sri Lakshmi Silks", "te", inputs, outbound)[0]  # type: ignore[arg-type]


@pytest.mark.parametrize("model", [V3, V4])
def test_no_words_unless_the_setting_is_on(model: str) -> None:
    parts = parts_of(model, False)
    assert parts.stt_for("te")._hints == () and parts.language_ear("te")._detector()._hints == ()
    assert parts.stt_for("te")._model == model and parts.stt_for("te")._spare == (V3 if model == V4 else None)
    assert parts.language_ear("te")._detector()._spare is None, "the second ear asks as it does today"


def test_the_words_do_not_need_the_newer_model_and_leave_the_second_ear_as_it_is_then() -> None:
    parts = parts_of(V3, True)
    te, ear = parts.stt_for("te"), parts.language_ear("te")._detector()
    assert "గ్రీన్" in te._hints and te._model == V3 and te._spare == V3
    assert ear._hints == () and ear._spare is None


def test_the_newer_model_is_never_sent_words() -> None:
    parts, plain = parts_of(V4, True), parts_of(V4, False)
    for one, other in ((parts.stt_for("te"), plain.stt_for("te")), (parts.language_ear("te")._detector(), plain.language_ear("te")._detector())):
        assert one._model == V4 and one._hints == ()
        assert {k: v for k, v in vars(one).items() if k != "fell"} == {k: v for k, v in vars(other).items() if k != "fell"}


def test_the_recogniser_of_a_call_gets_the_words_in_the_calls_language() -> None:
    parts = parts_of(V3, True)
    te, kn, ear = parts.stt_for("te"), parts.stt_for("kn"), parts.language_ear("te")._detector()
    assert {"సారీస్", "గ్రీన్", "Bhavani", "Sri Lakshmi Silks", "Dharmavaram", "మండే", "ఎలెవెన్"} <= set(te._hints)
    assert "ಸಾರೀಸ್" in kn._hints and not set(kn._hints) & {"సారీస్", "గ్రీన్"}
    assert te.fell is kn.fell and te.fell is not ear.fell, "one failure is known to the whole call"


def test_a_call_we_place_for_a_goal_gets_no_words() -> None:
    goal = inbound_routes.OutboundCall(row_id=uuid.uuid4(), language="te", purpose="p", goal="remind them")
    assert parts_of(V3, True, goal).stt_for("te")._hints == ()


# ---- the list ------------------------------------------------------------------------------------------------------------------------------------

BUSINESSES: dict[str, dict[str, Any]] = {
    "clinic": {"items": [{"name": "Root canal", "category": "Dental"}, {"name": "X-ray"}, {"name": "Dr. Rao consultation"}]},
    "homes": {"prices": [{"name": "3BHK flat, east facing"}, {"name": "Open plot 200 sq yards"}], "price_ranges": [{"name": "Villa"}]},
    "coaching": {"list_names": [{"list": "Courses", "total": 3, "names": ["Spoken English", "Maths tuition", "NEET batch"]}]},
    "hotel": {"items": [{"name": "Chicken biryani", "category": "Biryani"}, {"name": "పన్నీర్ బిర్యానీ"}]},
    "shop": SHOP,
}


@pytest.mark.parametrize("language", ["te", "hi", "kn", "en", "ta"])
@pytest.mark.parametrize("kind", BUSINESSES)
def test_the_limits_of_the_service_hold_for_every_business(kind: str, language: str) -> None:
    raw = {**BUSINESSES[kind], "prices": [*BUSINESSES[kind].get("prices", []), *({"name": f"విశేషమైన వస్తువు{chr(0x0C15 + n % 30)}{chr(0x0C15 + n // 30)} Speciality{'abcdefghij'[n % 10]}{'abcdefghij'[n // 10]}"} for n in range(100))]}
    for pack in (BUSINESSES[kind], raw):
        words = word_hints.words(pack, language, business="B" * 90, assistant="Priya")
        assert 10 < len(words) <= 50 and all(2 < len(w) <= 64 for w in words) and len({w.casefold() for w in words}) == len(words)
        assert len(quote(json.dumps(words, ensure_ascii=False, separators=(",", ":")))) < 4200


def test_each_kind_of_business_gets_its_own_words_first() -> None:
    first = {kind: set(word_hints.words(raw, "te")[:16]) for kind, raw in BUSINESSES.items()}
    assert {"రూట్", "కెనాల్", "డెంటల్", "ఎక్స్‌రే"} <= first["clinic"] and {"BHK", "ఫ్లాట్స్", "ప్లాట్స్", "విల్లా"} <= first["homes"]
    assert {"కోర్స్", "ఇంగ్లీష్", "ట్యూషన్", "NEET"} <= first["coaching"] and {"చికెన్", "బిర్యానీ", "పన్నీర్"} <= first["hotel"]
    assert "సారీస్" in first["shop"]
    colour = "గ్రీన్"
    assert {kind for kind, raw in BUSINESSES.items() if colour in word_hints.words(raw, "te")} == {"shop"}, "colours only where things are asked for by colour"


def test_a_shop_that_never_wrote_a_colour_still_hears_the_colours() -> None:
    words = word_hints.words({"list_names": [{"list": "Sarees", "total": 1, "names": ["Kanchi"]}]}, "te")
    assert {"సారీస్", "చీరలు", "Sarees", "గ్రీన్", "కలర్"} <= set(words) and words[0] == "సారీస్"


def test_nothing_private_and_no_price_is_ever_in_the_list() -> None:
    raw = {**SHOP, "items": [{"name": "Mrs. Padma blouse"}, {"name": "Call 98765 43210"}, {"name": "shop@example.com"}, {"name": "డాక్టర్ సురేష్"}, {"name": "Gown Rs 2,500"}]}
    for language in ("te", "en"):
        words = " ".join(word_hints.words(raw, language, business="Silks 9876543210", assistant="Priya")).casefold()
        assert not any(c.isdigit() for c in words)
        for never in ("ramesh", "venkatesh", "lakshmi", "secret", "street", "oldpiece", "padma", "example", "సురేష్", "silks", "14,000"):
            assert never not in words
        assert ("gown" in words) == (language == "en")


def test_broken_facts_give_a_list_and_never_an_error() -> None:
    broken: list[Any] = [None, [], {}, {"items": "x", "list_names": [1, {"names": None}], "catalogue": [{"colours": None}], "place": 3, "prices": [{"name": None}]}]
    for raw in broken:
        assert "Monday" in word_hints.words(raw, "en")


def test_every_word_of_the_table_has_the_letters_of_its_language() -> None:
    ranges = ("\u0c00\u0c7f", "\u0900\u097f", "\u0c80\u0cff")
    for latin, cells in word_hints.WORDS.items():
        assert latin.isascii() and latin == latin.lower() and len(cells) == 3, latin
        for ends, cell in zip(ranges, cells, strict=True):
            assert all(ends[0] <= c <= ends[1] or c in " \u200c-" for form in cell for c in form) and all(cell), (latin, cell)


@pytest.mark.parametrize("value", ["", "  "])
def test_an_empty_setting_is_off_and_does_not_stop_the_start(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("STT_WORD_HINTS", value)
    assert Settings().stt_word_hints is False


def listed(*names: str, language: str = "en", business: str = "Shop") -> list[str]:
    return [w.casefold() for w in word_hints.words({"items": [{"name": n} for n in names]}, language, business=business)]


PEOPLE = ("Ramesh garu blouse", "Ramesh-garu blouse", "Rameshgaru blouse", "Sureshsir batch", "Suresh sir batch", "Padma Madam class", "Lakshmi ji lehenga", "Ravi anna stall", "Lakshmi amma pickles", "Kumar uncle stall", "Dr Rao visit",
          "Dr. A. Rao visit", "Ms Padma facial", "Ms. Padma facial", "Miss Kavitha class", "Doctor Suresh fees", "Kumar 98765.43210", "Kumar 98765 43210", "Kumar +91-9876543210", "రమేష్ గారు బ్లౌజ్", "రమేష్\u200cగారు బ్లౌజ్", "రమేష్ గారి బ్లౌజ్", "డా. సురేష్", "డాక్టర్ సురేష్",
          "रमेश जी साड़ी", "डॉ. राव", "डॉक्टर राव", "ಸುರೇಶ್ ಸರ್ ಬ್ಯಾಚ್", "ಡಾ. ರಾವ್")
PRODUCTS = {"బంగారు గాజులు": "బంగారు", "బంగారు గొలుసు": "గొలుసు", "Bangaru gajulu": "Bangaru", "डॉग फूड": "डॉग", "डॉल हाउस": "डॉल", "5 జీ మొబైల్": "మొబైల్", "5 जी मोबाइल": "मोबाइल", "NEET batch 2026-27": "NEET", "Batch 2026-2027": "Batch", "Workshop 25-12-2026": "Workshop",
            "Anna Nagar 2BHK flat": "Nagar", "Flat in T Anna Nagar": "Nagar", "Amma Pickles": "Pickles", "అమ్మ పచ్చళ్ళు": "పచ్చళ్ళు", "Uncle chips": "chips", "Dr Fixit": "Fixit", "Miss India saree": "India", "MS pipe": "pipe", "Maths sir batch": "batch", "Doctor consultation": "consultation",
            "Bhai Dooj sweets": "Dooj", "బర్త్\u200cడే సర్\u200cప్రైజ్ గిఫ్ట్": "సర్\u200cప్రైజ్", "Sirloin steak": "Sirloin", "Annapurna meals": "Annapurna"}


@pytest.mark.parametrize("name", PEOPLE)
def test_a_name_with_a_title_or_a_word_of_respect_is_left_out(name: str) -> None:
    got = listed(name, "Haircut")
    assert "haircut" in got and not {w.casefold() for w in name.split()} & set(got)


@pytest.mark.parametrize("name", PRODUCTS)
def test_a_product_that_only_looks_like_a_person_stays(name: str) -> None:
    assert PRODUCTS[name].casefold() in listed(name)


@pytest.mark.parametrize("names", [("Root canal", "X-ray"), ("Black forest cake", "White sauce pasta", "Chicken biryani"), ("Silk facial", "Hair cut"), ("Car service",)])
def test_a_business_that_does_not_sell_by_colour_gets_no_shop_words(names: tuple[str, ...]) -> None:
    got = set(listed(*names))
    assert not {"colour", "model", "size", "design", "delivery", "green", "pink"} & got and {"appointment", "price", "monday", "eleven"} <= got


def test_a_shop_gets_them() -> None:
    for names in (("Cotton saree",), ("Shirt",), ("Kanchi silk",)):
        assert {"colour", "size", "green", "pink"} <= set(listed(*names)), names


OCCASIONS = {"marriage", "wedding", "function", "gift", "festival"}


@pytest.mark.parametrize("names", [("Cotton saree",), ("Gold necklace",), ("Birthday cake",)])
def test_a_shop_is_told_what_its_goods_are_bought_for(names: tuple[str, ...]) -> None:
    assert OCCASIONS <= set(listed(*names))
    got = listed(*names, language="te")
    assert {"మ్యారేజ్", "పెళ్లి", "ఫంక్షన్", "గిఫ్ట్", "ఫెస్టివల్", *OCCASIONS} <= set(got) and got.index("మ్యారేజ్") > 0, "the items first"


@pytest.mark.parametrize("names", [("Root canal",), ("Maths tuition",), ("3BHK flat",), ("Paver block", "Marble tile"), ("Bike service", "Helmet black")])
def test_others_are_not(names: tuple[str, ...]) -> None:
    assert not OCCASIONS & set(listed(*names))
    assert "marriage" in listed(*names, "Marriage counselling"), "unless it is their own word"


def test_the_occasions_do_not_push_the_colours_out_of_a_large_shops_list() -> None:
    got = listed("Saree", *(f"Kind{chr(97 + n)} saree" for n in range(26)), language="te")
    assert len(got) == 50 and {"గ్రీన్", "మెరూన్", "కలర్", "చీరలు", "మ్యారేజ్", "పెళ్లి", "marriage", "మండే", "ఎలెవెన్"} <= set(got)


@pytest.mark.parametrize("names", [("Cotton saree",), ("Saree", *(f"Kind{chr(97 + n)} saree" for n in range(26)))])
def test_the_word_colour_stands_before_the_added_colours(names: tuple[str, ...]) -> None:
    got = listed(*names, language="te")
    assert got.index("కలర్") < min(got.index(w) for w in ("గ్రీన్", "బ్లాక్", "మెరూన్"))
