"""Second independent review of 2 Dec 2026, findings 1, 2 and 3 of send-on-request (app/autoreply/send_on_request.py): a photo request is answered with photos ONLY when nothing else is in the message.
Run through the real SendOnRequestFlow with a fake repository (the style of tests/test_send_on_request_runner.py). SENT = photos went to the outbox as the reply; HELD = the usual reply is drafted and held for the Owner;
USUAL = the usual reply path (the drafter, must_hand_over and ensure_honest) runs and nothing is sent."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.autoreply.runner import AutoReplyRunner
from app.autoreply.send_on_request import SendOnRequestFlow
from app.send_on_request.request import mentions_opt_out
from tests.test_dy_auto_reply import CONTEXT, FakeDrafter, FakeRepo
from tests.test_send_on_request_runner import DRAFT, LEAD, TENANT, SorRepo

MAROON = {"item_id": "i1", "name": "Kanjivaram Maroon", "fabric": "kanchi_pattu", "colours": ["maroon", "red"], "occasions": [], "photos": ["p1", "p2"]}
BLUE = {"item_id": "i2", "name": "Banarasi Silk Blue", "fabric": "banarasi", "colours": ["blue"], "occasions": [], "photos": ["p3"]}
PAYAL = {"item_id": "i5", "name": "Payal Cotton", "fabric": "cotton", "colours": ["white"], "occasions": [], "photos": ["p6"]}
ITEMS = [MAROON, BLUE]
BASE = "send photos of kanjivaram maroon"


def outcome(text: str, items: list[dict[str, Any]] | None = None, on: tuple[str, ...] = ("photos", "catalogue")) -> str:
    sor = SorRepo(on=on)
    sor.items = ITEMS if items is None else items
    result = SendOnRequestFlow(sor).handle("tok", {**CONTEXT, "enquiry_id": str(uuid.uuid4()), "text": text, "tenant_id": TENANT, "lead_id": LEAD})   # type: ignore[arg-type]
    if result.sent:
        assert sor.submitted, text
        return "SENT"
    return "HELD" if result.hold else "USUAL"


# ---- finding 1: "are you a bot" inside a photo request gets the honest answer, not photos only ----------------------------------------------------------------------------------------------------------------
REVIEW_IDENTITY = ["r u a bot", "u a bot?", "is this AI", "manishena", "insaan ho", "is this automated", "ఇది రోబోనా", "ಇದು ರೋಬೋಟ್", "ये रोबोट है", "ye aap ho ya bot", "mee peru emiti, manishena"]
OWN_IDENTITY = [
    "kanjivaram maroon photos pampandi, manishena?",
    "kanjivaram maroon photos chahiye, insaan ho ya bot?",
    "please send kanjivaram maroon photos. is this a recording",
    "kanjivaram maroon photos pampandi ఇది రోబోనా",
    "ಕಳಿಸಿ kanjivaram maroon photos ಇದು ರೋಬೋಟ್",
    "kanjivaram maroon photos भेजो ये रोबोट है",
    "ｉｓ ｔｈｉｓ ＡＩ send kanjivaram maroon photos",   # full-width letters: the normalised copy is read as well
    "is th​is AI. send kanjivaram maroon photos",   # a zero-width character inside a word
    "kanjivaram maroon photos kalisi, ye aap ho ya bot",
    "thanks! send kanjivaram maroon photos anna. is this automated?",
]


@pytest.mark.parametrize("phrase", REVIEW_IDENTITY)
def test_review_phrases_an_identity_question_with_a_photo_request_sends_nothing(phrase: str) -> None:
    assert outcome(f"send kanjivaram maroon photos. {phrase}") == "USUAL"
    assert outcome(f"{phrase}. kanjivaram maroon photos pampandi") == "USUAL"


@pytest.mark.parametrize("text", OWN_IDENTITY)
def test_own_phrases_an_identity_question_with_a_photo_request_sends_nothing(text: str) -> None:
    assert outcome(text) == "USUAL"


@pytest.mark.parametrize("text", ["కొటేషన్ పంపండి. మెషినా", "quotation pampandi. robo na", "please send a quotation. are you a robot?", "are you a robot? please send a quotation", "please send a quotation. is this a machine"])
def test_a_quotation_with_the_identity_question_is_still_held_for_the_owner(text: str) -> None:
    for on in (("photos", "quote"), ("photos",)):
        assert outcome(text, on=on) == outcome("please send a quotation", on=on)
    assert outcome(text, on=("quote",)) == "HELD"


@pytest.mark.parametrize("text", ["फोटो भेजो, उधार मिलेगा? मशीन हैं?", "send photos, can I pay later on credit? are you a robot?", "kanjivaram maroon photos pampandi, discount undaa? robo na"])
def test_photos_with_money_and_the_identity_question_send_nothing_and_are_held(text: str) -> None:
    assert outcome(text) == "HELD"


def test_the_usual_path_then_says_it_is_an_ai_and_the_photos_are_not_sent() -> None:
    sor = SorRepo(on=("photos",))
    sor.items = ITEMS
    item = {**CONTEXT, "enquiry_id": str(uuid.uuid4()), "text": "is this AI? send kanjivaram maroon photos", "tenant_id": TENANT, "lead_id": LEAD}
    repo = FakeRepo([item])
    drafter = FakeDrafter(DRAFT)
    AutoReplyRunner(repo, drafter, send_on_request=SendOnRequestFlow(sor)).run("tok")  # type: ignore[arg-type]
    assert sor.submitted == [] and drafter.asked, "no photos: the drafter ran"
    said = repo.submitted[0][1].lower()
    assert "ai" in said or "assistant" in said, "ensure_honest added the honest answer"


# ---- finding 2: an allow-list, not a deny-list --------------------------------------------------------------------------------------------------------------------------------------------------------------------
CLEAN = [
    "send photos of kanjivaram maroon",
    "please send kanjivaram maroon photos anna",
    "kanjivaram maroon photos pampandi garu",
    "kanjivaram maroon ఫోటోలు పంపండి",
    "मुझे kanjivaram maroon ki photos भेजिए",
    "kanjivaram maroon photos kalisi",
    "Hi! Can I see photos of the kanjivaram maroon saree? Thanks",
    "kanjivaram maroon photos dikhao ji",
    "kanjivaram maroon photos ಕಳಿಸಿ ದಯವಿಟ್ಟು",
    "hello akka, kanjivaram maroon pics pampandi please",
    "Namaste! kanjivaram maroon ki photo bhejiye, dhanyavad",
    "send me the latest kanjivaram maroon photos \U0001f64f",
    "kanjivaram lal photos pampandi",   # lal = red, a colour of this item
    "kanjivaram మెరూన్ ఫోటోలు పంపండి",
]


@pytest.mark.parametrize("text", CLEAN)
def test_a_plain_clean_request_is_still_sent(text: str) -> None:
    assert outcome(text) == "SENT"


def test_a_clean_catalogue_request_is_still_sent() -> None:
    for text in ("send me your catalogue", "catalogue send cheyandi", "catalogue pampandi garu", "please send your latest catalogue anna", "कैटलॉग भेजिए", "మీ catalogue పంపండి", "ಕ್ಯಾಟಲಾಗ್ ಕಳಿಸಿ", "catalogue bhejiye ji, thanks"):
        assert outcome(text) == "SENT", text


# what the reviewer found still sent (money, person, complaint, second ask, other words) and more of my own: every one is attached to a clear photo request, before and after it
REVIEW_RESIDUE = [
    "pricing", "rupees", "bucks", "MRP", "the worth", "ballpark figure", "something affordable", "can you do 4k", "3.5k max", "my limit is 5000", "I can spend four thousand", "3k", "3,000", "wholesale", "any scheme running", "free shipping?", "GST bill needed",
    "dicount", "discont", "refnd", "rfund", "pymnt", "advnce", "adavance", "negotiable", "disc0unt", "dscnt", "pr1ce", "prise", "c0st", "p r i c e", "d i s c o u n t", "d.i.s.c.o.u.n.t", "dis-count", "5000discount",
    "takkuva cheyandi", "ekkuva undi", "final cheppandi", "konchem takkuva ivvandi", "taruvata istanu", "bhav batao", "kitne ka hai", "kitne ki hai", "thoda sasta karo", "sasta kar do", "chhoot milegi", "kam lagao", "mol bhav", "bele eshtu", "kadime maadi", "duddu vapas",
    "రేటెంత", "ఖరీదెంత", "జీపే నంబర్", "थोड़ा सस्ता", "ಎಷ್ಟಾಗುತ್ತೆ",
    "ring me back", "give me a call", "call back", "need voice call", "can we talk on phone", "put me through to the shopkeeper", "let the proprietor call", "let a person call", "send your number", "give contact number",
    "malik tho matladali", "malik se baat karao", "sir se baat karni hai", "naku call cheyandi", "naaku phone cheyandi", "fone cheyyandi", "nenu call chesta", "meeru manishena", "mujhe call karo", "mujhe phone karna", "call kijiye", "fon karo", "bhai call kar", "nanage call maadi",
    "నాకు ఫోన్ చెయ్యండి", "मुझे कॉल कीजिए", "ನನಗೆ ಫೋನ್ ಮಾಡಿ",
    "you people are liars", "I am disappointed", "last saree was torn", "last time the colour faded very bad quality", "bad service last time", "this is harassment", "I have not received my order", "I will report you", "I will post this on google reviews",
    "I want a replacement for last order", "mosam chesaru", "mosam", "dhokha hua mere saath", "shikayat hai", "ठगी",
]


@pytest.mark.parametrize("extra", REVIEW_RESIDUE)
def test_review_phrases_a_photo_request_with_anything_else_in_it_is_never_sent(extra: str) -> None:
    for text in (f"{BASE}. {extra}", f"{extra}. {BASE}", f"kanjivaram maroon photos pampandi {extra}"):
        assert outcome(text) != "SENT", text


OWN_RESIDUE = [
    "send kanjivaram maroon photos tomorrow morning",
    "send kanjivaram maroon photos to my wife",
    "kanjivaram maroon photos in 2 days",
    "kanjivaram maroon photos అర్జెంట్",
    "kanjivaram maroon photos ಬೇಗ ಬೇಕು",
    "kanjivaram maroon photos jaldi chahiye",
    "kanjivaram maroon photos pampandi and address kuda",
    "kanjivaram maroon photos ke saath size bhi batao",
    "send kanjivaram maroon photos plus blouse piece",
    "kanjivaram maroon photos pampandi, nenu repu vastanu",
    "ਕanjivaram maroon photos 9876543210",
    "kanjivaram maroon photos pampandi, my number is 98765 43210",
    "kanjivaram maroon photos and ek saree for my daughter",
    "kanjivaram maroon photos కాల్ చేయండి",
    "send the kanjivaram maroon photos and the invoice",
    "kanjivaram maroon photos pampandi, delivery to Hyderabad",
    "send kanjivaram maroon photos, I will pick up myself",
    "kanjivaram maroon photos சென்னை",   # another script: nothing in the list
    "send kanjivaram maroon photos pls pls pls urgent",
    "kanjivaram maroon photos भेजो और बताओ stock कितना है",
    "kanjivaram maroon photos ಕಳಿಸಿ ಮತ್ತು ಅಂಗಡಿ ಯಾವಾಗ ತೆರೆಯುತ್ತೆ",
    "kanjivaram maroon photos 5",
    "send kanjivaram maroon photos ₹3000",
]


@pytest.mark.parametrize("text", OWN_RESIDUE)
def test_own_phrases_a_word_or_a_digit_that_is_not_on_the_allow_list_stops_the_photos(text: str) -> None:
    assert outcome(text) != "SENT"


@pytest.mark.parametrize("text", [
    "please send back my photos of kanjivaram maroon",
    "send photos of kanjivaram maroon to my friend",
    "send photos of kanjivaram maroon to 9876543210",
    "send photos of kanjivaram maroon forward to my husband",
    "send photos of kanjivaram maroon, book it for me",
    "send photos of kanjivaram maroon, reserve it",
    "send photos of kanjivaram maroon, hold it for me",
    "send photos of kanjivaram maroon courier to Delhi",
    "send photos of kanjivaram maroon to my address",
    "I need photos of kanjivaram maroon by tomorrow",
    "I want to buy it. send photos of kanjivaram maroon",
])
def test_review_other_points_third_persons_bookings_and_dates_are_residue(text: str) -> None:
    assert outcome(text) != "SENT"


def test_the_catalogue_kind_needs_the_same_residue_test() -> None:
    for text in ("send me your catalogue to my friend", "send me your catalogue 3 sarees", "catalogue jaldi chahiye", "send your catalogue and the price list", "catalogue pampandi, delivery ekkada", "send the catalogue to 9876543210", "catalogue पाठवा"):
        assert outcome(text) != "SENT", text


def test_the_person_and_complaint_check_reads_the_normalised_text_too() -> None:
    for text in ("Call  me. send photos of kanjivaram maroon", "ca​ll me send photos of kanjivaram maroon", "ｃａｌｌ ｍｅ send photos of kanjivaram maroon", "call me send photos of kanjivaram maroon", "send photos of kanjivaram maroon, ＯＷＮＥＲ", "ow​ner se baat. send photos of kanjivaram maroon", "send photos of kanjivaram maroon. You CHEATED me"):
        assert outcome(text) == "HELD", text
    assert outcome("send photos of kanjivaram maroon. c-all me") != "SENT", "a letter-split spelling is residue"


def test_money_is_still_held_and_logged_by_the_gate_as_a_second_net() -> None:
    sor = SorRepo(on=("photos",))
    sor.items = ITEMS
    result = SendOnRequestFlow(sor).handle("tok", {**CONTEXT, "enquiry_id": str(uuid.uuid4()), "text": "send photos of kanjivaram maroon and the best price please", "tenant_id": TENANT, "lead_id": LEAD})   # type: ignore[arg-type]
    assert result.hold and not result.sent and sor.logged[-1][2:] == ("asked_you", "money")
    for text in ("send photos of kanjivaram maroon around 5000", "send photos of kanjivaram maroon ₹5000", "send photos of kanjivaram maroon worth 5000"):
        assert outcome(text) == "HELD", text


def test_a_name_word_of_the_item_that_looks_like_a_money_or_person_word_is_not_residue() -> None:
    # the matcher removes the item's own name words before the residue test; the gate's money list is the second net (a known safe false hold: the name "Payal" holds at the gate)
    cotton = {"item_id": "i9", "name": "Rani Dhara Cotton", "colours": ["white"], "photos": ["x1"]}
    assert outcome("send photos of rani dhara cotton white", items=[cotton]) in {"SENT", "HELD"}
    assert outcome("send photos of payal cotton", items=[PAYAL]) in {"SENT", "HELD"}


# ---- finding 3: an opt-out anywhere in the message --------------------------------------------------------------------------------------------------------------------------------------------------------------
REVIEW_OPT_OUT = ["stop calling me", "unsubscribe", "don't call", "do not call", "and STOP", "opt out", "call karna mat", "call చేయకండి", "కాల్ చేయకండి", "कॉल मत करो", "ಕರೆ ಮಾಡಬೇಡಿ", "message cheyakandi", "and STOP messages"]
OWN_OPT_OUT = [
    "dont call me again", "do not disturb me", "never message me again", "no more messages please", "unsubscribe me", "please remove me from your list", "stop sending messages", "opt-out", "STOP!!", "s t o p calling", "leave me alone",
    "phone mat karo", "message mat bhejo", "mujhe call mat karna", "band karo ye sab", "naaku call cheyakandi", "pampakandi inka", "phone cheyoddu", "message maadabedi", "kalisabedi", "ఫోన్ చేయకండి", "మెసేజ్ పంపకండి", "ఆపండి", "फोन मत करना", "संदेश बंद करो", "ಮೆಸೇಜ್ ಮಾಡಬೇಡಿ", "ನಿಲ್ಲಿಸಿ",
    "ＳＴＯＰ", "ST​OP",
]


@pytest.mark.parametrize("phrase", REVIEW_OPT_OUT)
def test_review_phrases_an_opt_out_anywhere_sends_nothing(phrase: str) -> None:
    assert mentions_opt_out(phrase), phrase
    for text in (f"{phrase}. send kanjivaram maroon photos", f"send kanjivaram maroon photos {phrase}", f"send kanjivaram maroon photos pampandi, {phrase} please"):
        assert outcome(text) == "USUAL", text


@pytest.mark.parametrize("phrase", OWN_OPT_OUT)
def test_own_phrases_an_opt_out_anywhere_sends_nothing(phrase: str) -> None:
    assert mentions_opt_out(phrase), phrase
    assert outcome(f"{phrase}. send kanjivaram maroon photos") == "USUAL"
    assert outcome(f"send kanjivaram maroon photos {phrase}") == "USUAL"


def test_ordinary_messages_are_not_opt_outs() -> None:
    for text in ("send photos of kanjivaram maroon", "please send block print sarees photos", "photos pampandi garu", "catalogue send cheyandi", "मुझे kanjivaram maroon ki photos भेजिए", "do you have this in stock", "I will call you tomorrow", "ಕಳಿಸಿ ಫೋಟೋ", "ఫోటోలు పంపండి", "can I get the photos of the sky blue one"):
        assert not mentions_opt_out(text), text
    assert mentions_opt_out("") is False and mentions_opt_out(None) is False
