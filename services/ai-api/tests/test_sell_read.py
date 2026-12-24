# ruff: noqa: E501
"""The reading call of "What you sell" (28 Nov 2026): a sheet, a printed page or the owner's words become DRAFTS (nothing saved); a price is the digits the file holds, never guessed; the closed notes the web has sentences for."""

from __future__ import annotations

import time
import unicodedata
import uuid
from typing import Any

import pytest

from app.assistant_work.extract import FileReader
from app.jobs import sell_read
from app.jobs.wiring import JobsRuntime
from app.lead_sources.service import LeadSourcesService
from app.tasks.dialer import FakeDialer
from app.tasks.knowledge import FixedKnowledge
from app.tasks.service import TasksService
from tests.aw_fakes import FakeWorkStore
from tests.dr_sources_fakes import FakeLeadSourcesRepository, Receiver
from tests.dr_tasks_fakes import FakeTasksRepository
from tests.fakes import TENANT_A, auth, make_client
from tests.test_aw_files import MATCHER
from tests.test_aw_files_read import FakeLocal, fid

URL = f"/v1/tenants/{TENANT_A.id}/what-you-sell"
PRINTED = "Item               Rate        Stock\nKanjivaram red     12,000      4\nSoft silk green    6500        9\nMysore crepe       Rs. 4,800   12\nNew design 7       call us     2\n"


def test_a_price_is_the_digits_the_file_holds_in_whole_paise_and_anything_else_is_not_a_price() -> None:
    for cell, paise in (("12,000", 1_200_000), ("₹1,250", 125_000), ("Rs. 4,800", 480_000), ("899.50", 89_950), ("1250/-", 125_000)):
        assert sell_read.paise_of(cell) == paise, cell
    for cell in ("call us", "", "1200-1500", "from 500", "0", "12 pieces", "99999999999"):
        assert sell_read.paise_of(cell) is None, cell


def test_a_pricelist_draft_has_the_rate_at_the_smallest_order_and_says_what_it_could_not_read() -> None:
    table = [["Item", "Rate", "MOQ", "Unit"], ["Cotton saree", "900", "10", "piece"], ["Silk saree", "call us", "", "pcs"], ["Dupatta", "250", "", ""]]
    got = sell_read.drafts_from_table("pricelist", table)
    assert got.drafts[0] == {"name": "Cotton saree", "moq": 10, "unit": "piece", "rates": [{"from_qty": 10, "rate_paise": 90_000}], "good_until": None}
    assert got.drafts[1]["rates"] == [{"from_qty": 1, "rate_paise": None}] and "unit" in got.drafts[1]
    assert "unit" not in got.drafts[2] and got.drafts[2]["rates"][0]["rate_paise"] == 25_000
    assert {"code": "price_missing", "row": 2} in got.notes and {"code": "unit_missing", "row": 3} in got.notes and got.unclear is False


def test_a_unit_is_the_word_of_the_sheet_one_we_do_not_know_is_named_and_none_is_ever_a_piece() -> None:
    known = {"Bag": "bag", "per bag": "bag", "Boxes": "box", "Sq. Ft.": "sq_ft", "sq_m": "sq_m", "Tonne": "tonne", "CFT": "cft", "truckload": "truckload", "kgs": "kg", "Metres": "metre", "dozen": "dozen", "nos": "piece", "sets": "set"}
    got = sell_read.drafts_from_table("pricelist", [["Item", "Rate", "Unit"], *[[f"Item {i}", "380", said] for i, said in enumerate(known)]])
    assert [d["unit"] for d in got.drafts] == list(known.values()) and got.notes == []
    got = sell_read.drafts_from_table("pricelist", [["Item", "Rate", "Unit"], ["Wire", "380", "Roll  of 90"], ["Rope", "20", ""], ["Net", "20", "x" * 60]])
    assert all("unit" not in d for d in got.drafts)
    assert got.drafts[0]["unit_said"] == "Roll of 90" and "unit_said" not in got.drafts[1] and len(got.drafts[2]["unit_said"]) == 24
    # (a web that does not read unit_said yet still tells the owner to look at the unit: once for each word)
    assert got.notes == [{"code": "unit_missing", "row": 1, "said": True}, {"code": "unit_missing", "row": 2}, {"code": "unit_missing", "row": 3, "said": True}]
    got = sell_read.drafts_from_table("pricelist", [["Item", "Rate", "Unit"], ["Wire", "380", "Roll"], ["Yarn", "20", "roll"], ["Sand", "2000", "Tons"], ["Rice", "4000", "quintal"], ["Cloth", "118", "mt"]])
    assert [(d.get("unit"), d.get("unit_said")) for d in got.drafts] == [(None, "Roll"), (None, "roll"), ("tonne", None), (None, "quintal"), (None, "mt")]
    assert [n["row"] for n in got.notes] == [1, 4, 5]


@pytest.mark.parametrize(
    ("said", "name", "price", "unit"),
    [
        ("Cement 380 per bag", "Cement", "380", "bag"),
        ("Cement per bag 380", "Cement", "380", "bag"),
        ("Cement Rs. 380/- per bag.", "Cement", "380/-", "bag"),
        ("Cement per bag Rs 1,380.50 only", "Cement", "1,380.50", "bag"),
        ("Cement 380/bag", "Cement", "380", "bag"),
        ("380 per bag cement", "cement", "380", "bag"),
        ("Tiles per sq ft 55 rupees", "Tiles", "55", "sq_ft"),
        ("Rope per metre nylon 40", "Rope nylon", "40", "metre"),
        ("Cement - 380 per bag", "Cement", "380", "bag"),
        ("Cement 380.50 per bag", "Cement", "380.50", "bag"),
        ("Cement 1,250 per tonne", "Cement", "1,250", "tonne"),
        ("Tiles 12x12 450 per box", "Tiles 12x12", "450", "box"),
        ("Tiles 12x12 per box 450", "Tiles 12x12", "450", "box"),
        ("Cotton 40s 118 per metre", "Cotton 40s", "118", "metre"),
        ("Rice 1,250 per 25 kg", "Rice", "1,250", "25 kg"),
        ("Wire 90 per roll", "Wire", "90", "roll"),
        ("Cement 380 per 50 kg bag", "Cement", "380", "50 kg bag"),
        ("1/2 inch pipe 380", "1/2 inch pipe", "380", ""),
        ("సిమెంట్ బస్తాకి 380", "సిమెంట్", "380", "bag"),
        ("సిమెంట్ 380 రూపాయలు ప్రతి బస్తా", "సిమెంట్", "380", "bag"),
        ("వైర్ మీటర్\u200cకి 40", "వైర్", "40", "metre"),
        ("सीमेंट 380 रुपये प्रति बोरी", "सीमेंट", "380", "bag"),
        ("ಸಿಮೆಂಟ್ ಚೀಲಕ್ಕೆ 380", "ಸಿಮೆಂಟ್", "380", "bag"),
        ("ಬಟ್ಟೆ ಮೀಟರ್\u200cಗೆ 118", "ಬಟ್ಟೆ", "118", "metre"),
    ],
)
def test_a_unit_that_was_said_is_used(said: str, name: str, price: str, unit: str) -> None:
    table, left = sell_read.read_said(said, units=True)
    assert table[1:] == [[name, price, unit] if unit else [name, price]] and left == []


NOT_ONE_PRICE = (
    "Cement 380 to 400 per bag", "Cement 380 - 400 per bag", "Cement 380-400 per bag", "Cement 380 – 400 per bag", "Cement 380 or 400 per bag", "Cement 380 or maybe 400 per bag", "Cement per bag 380 to 400", "Cement per bag 380 or 400",
    "Cement 380 per bag or 400", "Cement 380 per bag to 400", "Cement 380 to 400", "Cement 380-400", "Cement 380/400", "Cement grade 43 per bag 380", "Cement grade 43 380 per bag", "Cement Rs 400 380 per bag", "Cement 380, 400 per bag",
    "Cement 1, 250 per bag", "Cement 380 per bag sand 2000 per tonne", "Cement 380 per bag 50 kg", "Nails per 100 380",
    "సిమెంట్ బస్తాకి 380 నుంచి 400", "సిమెంట్ 380 లేదా 400 ప్రతి బస్తా", "सीमेंट 380 से 400 प्रति बोरी", "सीमेंट प्रति बोरी 380 या 400", "ಸಿಮೆಂಟ್ 380ರಿಂದ 400 ಪ್ರತಿ ಚೀಲ", "ಸಿಮೆಂಟ್ ಚೀಲಕ್ಕೆ 380 ಅಥವಾ 400",
    "Call 9876543210", "Call 98765 43210", "Cement 9876543210 per bag", "Since 1998", "Tiles 12x12", "Tiles 12 x 12 per box", "Tiles 12 x 12 450 per box", "Socks 2 for 500", "Socks 2 for 500 per pack",
    "Steel ₹1.5 lakh per tonne", "Steel per tonne 1.5 lakh", "House 1 lakh 50000", "minimum 10", "Min. 10", "MOQ 10", "At least 5 bags", "Cement minimum 10", "Rice half 30", "Rice two per kg 100", "Rice 120 half kg", "బియ్యం కేజీలకి 100", "GST 18", "stock 50", "discount 5", "above 100 bags 370", "order 10",
    "సిమెంట్ 380 టు 400", "Cement 380 se 400", "Cement 380 plus 50", "Saree 2 hazar 500", "చీర వెయ్యి 500", "साड़ी 5 सौ 50", "Haircut 200 facial 500", "Glasses set of 6 300", "1 kg or 2 kg rice 500", "Cement 400 now 380 per bag",
    "Rice per 50 to 60 kg 380", "Rice 30 to 40 kg 500", "Saree 5000 less 500", "Pack of 10 pens 50", "Cement 380, to 400 per bag", "Shirt size 40 650", "కనీసం 10", "कम से कम 10", "ಕನಿಷ್ಠ 10",
)  # fmt: skip


@pytest.mark.parametrize("said", NOT_ONE_PRICE)
def test_a_price_is_never_guessed_and_what_was_not_read_is_named_word_for_word(said: str) -> None:
    assert sell_read.read_said(said, units=True) == ([], [said])
    # beside items that are clear, on its own line: only that part is left out
    table, left = sell_read.read_said(f"Sand 2000 per tonne\n{said}\nSteel 60 per kg", units=True)
    assert table[1:] == [["Sand", "2000", "tonne"], ["Steel", "60", "kg"]] and left == [said]


@pytest.mark.parametrize(
    ("said", "name", "price", "amount"),
    [
        ("బియ్యం అర కేజీకి 30", "బియ్యం", "30", "అర కేజీకి"),
        ("బియ్యం రెండు కేజీకి 100", "బియ్యం", "100", "రెండు కేజీకి"),
        ("బియ్యం 25 కేజీలకి 1250", "బియ్యం", "1250", "25 కేజీలకి"),
        ("ಅಕ್ಕಿ ಅರ್ಧ ಕೆಜಿಗೆ 30", "ಅಕ್ಕಿ", "30", "ಅರ್ಧ ಕೆಜಿಗೆ"),
        ("चावल प्रति आधा किलो 60", "चावल", "60", "आधा किलो"),
        ("Rice 120 per half kg", "Rice", "120", "half kg"),
        ("Rice per ¼ kg 30", "Rice", "30", "¼ kg"),
        ("Rice ½ kg 30", "Rice", "30", "½ kg"),
        ("Nails per hundred pieces 380", "Nails", "380", "hundred pieces"),
        ("Eggs per dozen pieces 60", "Eggs", "60", "dozen pieces"),
        ("Eggs two dozen 120", "Eggs", "120", "two dozen"),
        ("Rice 25 kg 1250", "Rice", "1250", "25 kg"),
        ("Rice 25kg 1250", "Rice", "1250", "25kg"),
        ("Rice 25 kg basmati 1250", "Rice basmati", "1250", "25 kg"),
        ("బియ్యం అరకేజీకి 30", "బియ్యం", "30", "అర కేజీకి"),
        ("ಅಕ್ಕಿ ಅರ್ಧಕೆಜಿ 30", "ಅಕ್ಕಿ", "30", "ಅರ್ಧ ಕೆಜಿ"),
        ("Rice halfkg 30", "Rice", "30", "half kg"),
        ("Rice 30 per halfkg", "Rice", "30", "half kg"),
        ("Tiles 100 square feet 5500", "Tiles", "5500", "100 square feet"),
        ("Rice 25 kg. 1250", "Rice", "1250", "25 kg"),
        ("Paint 4 litre 900", "Paint", "900", "4 litre"),
    ],
)
def test_the_price_of_an_amount_is_never_the_price_of_one(said: str, name: str, price: str, amount: str) -> None:
    table, left = sell_read.read_said(said, units=True)
    assert table[1:] == [[name, price, amount]] and left == []
    draft = sell_read.drafts_from_table("pricelist", table).drafts[0]
    assert "unit" not in draft and draft["unit_said"] == amount and draft["whole_amount"] is True


def test_ordinary_sentences_keep_working_and_a_sheets_own_words_say_whether_they_are_an_amount() -> None:
    for said, row in (
        ("Kanchi pattu 12500", ["Kanchi pattu", "12500"]),
        ("Half saree 5000", ["Half saree", "5000"]),
        ("Stock pot 500", ["Stock pot", "500"]),
        ("Rice per 1 kg 60", ["Rice", "60", "kg"]),
        ("బియ్యం ఒక్క కేజీకి 60", ["బియ్యం", "60", "kg"]),
        ("Pipe 2 inch 90 per metre", ["Pipe 2 inch", "90", "metre"]),
        ("Cement 50 kg 380 per bag", ["Cement 50 kg", "380", "bag"]),
        ("Cement 50 kg bag 380", ["Cement 50 kg", "380", "bag"]),
        ("Cement 50kg bag 380", ["Cement 50kg", "380", "bag"]),
        ("సిమెంట్ 50 కేజీల బస్తా 380", ["సిమెంట్ 50 కేజీల", "380", "bag"]),
        ("चावल 60 रुपये किलो", ["चावल", "60", "kg"]),
        ("Cement 380 a bag", ["Cement", "380", "bag"]),
        ("Cement ₹380 bag", ["Cement", "₹380", "bag"]),
        ("43 grade cement 380 per bag", ["43 grade cement", "380", "bag"]),
        ("Cement OPC 43 grade 380 per bag", ["Cement OPC 43 grade", "380", "bag"]),
        ("Fe 500 steel 60 per kg", ["Fe 500 steel", "60", "kg"]),
        ("2 inch pipe and elbow 200", ["2 inch pipe and elbow", "200"]),
        ("Salt and pepper 40", ["Salt and pepper", "40"]),
        ("Bananas 60 per dozen", ["Bananas", "60", "dozen"]),
        ("Cement, OPC 380 per bag, good quality", ["Cement, OPC good quality", "380", "bag"]),
    ):
        assert sell_read.read_said(said, units=True) == ([["Item", "Price", "Unit"][: len(row)], row], []), said
    got = sell_read.drafts_from_table("pricelist", [["Item", "Rate", "Unit"], ["A", "10", "25 kg"], ["B", "10", "Half Kg"], ["C", "10", "1 kg"], ["D", "10", "roll"], ["E", "10", "100"], ["F", "10", "bag of 50"]])
    assert [(d.get("unit"), d.get("whole_amount", False)) for d in got.drafts] == [(None, True), (None, True), ("kg", False), (None, False), (None, True), (None, False)]


@pytest.mark.parametrize(
    ("said", "rows"),
    [
        ("Haircut 200. Facial 500. Shave 80.", [["Haircut", "200"], ["Facial", "500"], ["Shave", "80"]]),
        ("Haircut 200.Facial 500", [["Haircut", "200"], ["Facial", "500"]]),
        ("Haircut Rs. 200. Facial Rs. 500", [["Haircut", "200"], ["Facial", "500"]]),
        ("Haircut and beard 200 and facial 500", [["Haircut and beard", "200"], ["facial", "500"]]),
        ("Haircut 200, facial 500, and shave 80", [["Haircut", "200"], ["facial", "500"], ["shave", "80"]]),
        ("Haircut 200. Facial 500 and shave 80", [["Haircut", "200"], ["Facial", "500"], ["shave", "80"]]),
        ("కటింగ్ 200 మరియు ఫేషియల్ 500", [["కటింగ్", "200"], ["ఫేషియల్", "500"]]),
        ("कटिंग 200 और फेशियल 500", [["कटिंग", "200"], ["फेशियल", "500"]]),
        ("ಕಟಿಂಗ್ 200 ಮತ್ತು ಫೇಶಿಯಲ್ 500", [["ಕಟಿಂಗ್", "200"], ["ಫೇಶಿಯಲ್", "500"]]),
        ("Haircut 200 facial 500 shave 80", [["Haircut", "200"], ["facial", "500"], ["shave", "80"]]),
        ("Haircut ₹200 facial ₹500", [["Haircut", "₹200"], ["facial", "₹500"]]),
        ("Class 10 maths 5000 and class 12 physics 6000", [["Class 10 maths", "5000"], ["class 12 physics", "6000"]]),
        ("Yoga 10 sessions 3000", [["Yoga 10 sessions", "3000"]]),
        ("Facial 3 sittings 2500", [["Facial 3 sittings", "2500"]]),
        ("Dance class 500", [["Dance class", "500"]]),
    ],
)
def test_several_items_in_one_breath(said: str, rows: list[list[str]]) -> None:
    assert sell_read.read_said(said, units=False, plain=True) == ([["Item", "Price"], *rows], [])


def test_a_price_list_in_one_breath_keeps_each_unit() -> None:
    for said in ("Cement 380 per bag and sand 2000 per tonne", "Cement 380 a bag. sand 2000 a tonne."):
        assert sell_read.read_said(said, units=True) == ([["Item", "Price", "Unit"], ["Cement", "380", "bag"], ["sand", "2000", "tonne"]], []), said


# In one breath, but not every piece is one item with one clear price: the whole part is left out.
NOT_SEVERAL = (
    "Haircut 200 and 300", "Haircut between 200 and 300", "Haircut 200 and above 400", "Haircut 200 and for kids 150", "Haircut 200. Now 150", "Haircut 200. Price 150", "Haircut 200. Call 9876543210", "Haircut 200. Minimum 10", "Haircut 200 and gst 18",
    "Haircut 200 facial 500", "Haircut 200 kids 150 beard 100", "Haircut 200 facial 500 shave 45", "Phone 15 case 500 charger 800", "Dance class 500 music class 800", "Shirt ₹500 mrp ₹400", "Shirt ₹500 now ₹400 ",
    "Idli 2 and vada 60", "Milk 2 and half litre packet 120", "Rice 2 and half kg 120", "Socks 2 and shirt 3 for 500", "Maths class 10", "Maths class 10 5000", "Cement grade 380", "Cement OPC 43", "Steel Fe 500", "Class 10 and 12 maths 500",
)  # fmt: skip


@pytest.mark.parametrize("said", NOT_SEVERAL)
def test_a_sentence_that_does_not_fall_apart_cleanly_is_left_out_whole(said: str) -> None:
    for units, plain in ((False, True), (True, False)):
        assert sell_read.read_said(said, units=units, plain=plain) == ([], [said.strip()])


@pytest.mark.parametrize("said", [
    "Rice 25 kg and dal 90", "Rice 25 kg. Dal 90", "Cement 380 per bag and sand 2000", "Cement 380 per bag. Minimum 10 bags.", "Haircut 200 facial 500 shave 80", "Pipe 110 elbow 90 tee 120", "Rice 500 rupees bags", "Blouse 500 rupees saree",
    "Rice 60 rupees 1 kg", "Rice 60 rupees half kg", "50 kg bag 380", "Cement 10 50 kg bag 380", "Cement 380 a 50 kg bag", "Steel Fe 500 per kg", "Cement OPC 43 per bag", "Cement 43 grade 53 per bag", "Cement 380 grade 43 sand 2000", "Plot 45 lakh",
])  # fmt: skip
def test_a_price_list_leaves_out_what_has_two_meanings(said: str) -> None:
    assert sell_read.read_said(said, units=True) == ([], [said])


def test_lakhs_are_a_price_only_for_a_property_and_only_alone() -> None:
    for said, row in (("2 BHK flat 45 lakh", ["2 BHK flat", "4500000"]), ("Plot 200 square yards Rs 45.5 lakhs", ["Plot 200 square yards", "4550000"]), ("స్థలం 45 లక్షలు", ["స్థలం", "4500000"]), ("प्लॉट 45 लाख", ["प्लॉट", "4500000"]), ("ಸೈಟ್ 45 ಲಕ್ಷ", ["ಸೈಟ್", "4500000"])):
        assert sell_read.read_said(said, units=False, lakh=True) == ([["Item", "Price"], row], []), said
        assert sell_read.read_said(said, units=False) == ([], [said]), said
    assert sell_read.read_said("Flat 45 lakh and shop 20 lakh", units=False, lakh=True)[0][1:] == [["Flat", "4500000"], ["shop", "2000000"]]
    for said in ("Plot 40 to 45 lakh", "Plot 40-45 lakh", "Plot between 40 and 45 lakh", "House 1 lakh 50000", "House 1 crore 20 lakh", "Land 45 lakh per acre", "Land per acre 45 lakh", "Flat about 45 lakh", "Flat 45 lakh or 50 lakh", "Flat 45 lakh 50 thousand",
                 "Plot 40 lakh 45 lakh", "House rent 20000 advance 2 lakh", "Flat 2 45 lakh", "Flat upto 45 lakh"):
        assert sell_read.read_said(said, units=False, lakh=True) == ([], [said]), said


def test_the_earlier_refusals_hold_in_every_style_and_a_long_part_comes_back_whole() -> None:
    for said in NOT_ONE_PRICE:
        for how in ({"plain": True}, {"lakh": True}):
            assert sell_read.read_said(said, units=False, lakh="lakh" in how, plain="plain" in how) == ([], [said]), (said, how)
    long = "Cement 380 to 400 per bag " + "good " * 60 + "500"
    assert sell_read.read_words("pricelist", long).left == [long]
    assert sell_read.read_words("pricelist", "Cement 380 per bag " + "x" * 700 + " 1250").drafts == []


@pytest.mark.parametrize("remark", ["GST 18", "stock 50", "discount 5", "above 100 bags 370", "order 10", "freight 20"])
def test_a_remark_after_a_comma_is_no_item_and_is_named(remark: str) -> None:
    table, left = sell_read.read_said(f"Cement 380 per bag, {remark}, sand 2000 per tonne", units=True)
    assert table[1:] == [["Cement", "380", "bag"], ["sand", "2000", "tonne"]] and left == [remark]


def test_several_items_on_a_line_are_taken_apart_and_a_smallest_order_is_no_item() -> None:
    table, left = sell_read.read_said("Cement 380 per bag, minimum 10, sand 2000 per tonne", units=True)
    assert table[1:] == [["Cement", "380", "bag"], ["sand", "2000", "tonne"]] and left == ["minimum 10"]
    table, left = sell_read.read_said("Cement, OPC 1,380 per bag, minimum 10\nChair 500\nMinty sweets 20", units=True)
    assert table[1:] == [["Cement, OPC", "1,380", "bag"], ["Chair", "500", ""], ["Minty sweets", "20", ""]] and left == ["minimum 10"]
    # the other styles follow the same rule, without units
    assert sell_read.read_said("Haircut, 200 rupees, facial 500\nShave 80 to 100", units=False) == ([["Item", "Price"], ["Haircut", "200"], ["facial", "500"]], ["Shave 80 to 100"])
    assert sell_read.read_said("Room 300 per hour", units=False) == ([], ["Room 300 per hour"])
    # a printed page read line by line does not take the end of a range either
    for line in ("Shirt 300 to 400", "Shirt 300-400", "Shirt 300 or 400", "Tiles 12x12"):
        assert sell_read.table_from_text(line) == [], line
    started = time.perf_counter()
    sell_read.read_said("\n".join(["per " * 60, "9/" * 100, "1,1," * 50, "1-" * 100, "₹" * 200] * 60), units=True)
    assert time.perf_counter() - started < 1.0


@pytest.mark.parametrize("said", [
    "Flat one koti 20 lakh", "Flat 1 koti 20 lakh", "Flat one karod 20 lakh", "Flat 1cr 20 lakh", "Flat one-crore 20 lakh", "Flat one koti and 20 lakh", "Flat one koti, 20 lakh", "ఇల్లు రెండు కోట్ల 20 లక్షలు", "ఇల్లు ఒక కోటీ 20 లక్షలు", "ఇల్లు కోటి 20 లక్షలు",
    "मकान एक करोड 20 लाख", "मकान एक \u0915\u0930\u094b\u095c 20 लाख", "मकान एक \u0915\u0930\u094b\u0921\u093c 20 लाख", "ಮನೆ ಒಂದು ಕೋಟಿ 20 ಲಕ್ಷ", "Flat two hundred 20 lakh", "Flat one 20 lakh",
    "Flat 45 and shop 50 lakh", "Flat 45, shop 50 lakh", "Flat 45. Shop 50 lakh", "Shop 50 lakh, flat 45", "Flat 45, shop 40 to 50 lakh", "Flat 1.2, shop 1 crore", "Flat 45, minimum 10, shop 50 lakh",
])  # fmt: skip
def test_a_property_with_crores_or_with_half_a_lakh_price_is_left_out(said: str) -> None:
    assert sell_read.read_said(said, units=False, lakh=True) == ([], [unicodedata.normalize("NFC", said)])


def test_a_property_line_with_two_full_prices_is_still_read() -> None:
    assert sell_read.read_said("Flat 45 lakh, shop 2000000", units=False, lakh=True) == ([["Item", "Price"], ["Flat", "4500000"], ["shop", "2000000"]], [])


def test_a_small_price_beside_lakhs_in_the_text_is_left_out_alone_and_read_when_it_comes_back_alone() -> None:
    first = sell_read.read_words("properties", "Flat 45 lakh\nParking 500\nShop 2000000")
    assert [(d["name"], d["price_paise"]) for d in first.drafts] == [("Flat", 450_000_000), ("Shop", 200_000_000)] and first.left == ["Parking 500"]
    again = sell_read.read_words("properties", "\n".join(first.left))
    assert [(d["name"], d["price_paise"]) for d in again.drafts] == [("Parking", 50_000)] and again.left == []
    assert sell_read.read_said("Flat 45\nShop 50 lakh", units=False, lakh=True) == ([["Item", "Price"], ["Shop", "5000000"]], ["Flat 45"])
    assert sell_read.read_said("Flat 45\nVilla 2 crore", units=False, lakh=True) == ([], ["Flat 45", "Villa 2 crore"])
    assert sell_read.read_said("Haircut 200\nLakh bangles 500", units=False)[1] == []


@pytest.mark.parametrize("shop", ["Shop 50lakh", "Shop 50L", "Shop 50 L", "Shop 50 lacks", "Shop 50lacs", "Shop 50 laakh", "Shop 50 laksha", "Shop 50laksha", "Shop 50 lakshalu", "Shop 50 laksham", "Shop 50 lakshala", "Shop 50 laksh", "Shop 50 lkh", "Shop 50lkhs", "Shop 50 lk", "Shop 50lks", "दुकान 50 लख", "दुकान 50लख", "షాపు 50 లక్ష", "షాపు 50లక్షలు", "दुकान 50लाख", "ಅಂಗಡಿ 50ಲಕ್ಷ", "Shop 1 kodi", "दुकान 1 करोङ", "ಅಂಗಡಿ 2 ಕೋಟ್ಯ"])
def test_however_the_lakhs_are_written_a_flat_is_never_forty_five_rupees(shop: str) -> None:
    line, lines = f"Flat 45, {shop}", f"Flat 45\n{shop}"
    assert sell_read.read_said(line, units=False, lakh=True) == ([], [line])
    assert sell_read.read_said(lines, units=False, lakh=True) == ([], ["Flat 45", shop])


def test_a_crore_word_beside_a_price_is_left_out_and_a_name_is_no_lakh() -> None:
    for said in ("Villa one kodi 500000", "Villa one kodi 20 lakh", "मकान एक करोङ 20 लाख", "ಮನೆ ಒಂದು ಕೋಟ್ಯ 20 ಲಕ್ಷ", "Flat 50L 45 lakh", "Flat in Koti 45 lakh"):   # "in koti 45 lakh" may be a crore and 45 lakhs too
        assert sell_read.read_said(said, units=False, lakh=True) == ([], [said]), said
    assert sell_read.read_said("Lakshmi parking 500\nLaxmi parking 500\nలక్ష్మి పార్కింగ్ 500\nಲಕ್ಷ್ಮಿ ಪಾರ್ಕಿಂಗ್ 500\nलखनऊ पार्किंग 500", units=False, lakh=True)[1] == []


@pytest.mark.parametrize(
    ("said", "name"),
    [
        ("two bedroom flat 45 lakh", "two bedroom flat"),
        ("Flat two bedroom 45 lakh", "Flat two bedroom"),
        ("1. 2 BHK flat 45 lakh", "2 BHK flat"),
        ("1) 2BHK flat 45 lakh", "2BHK flat"),
        ("2. two bedroom flat 45 lakh", "two bedroom flat"),
        ("3 bedroom house 45 lakh", "3 bedroom house"),
        ("3 room house 45 lakh", "3 room house"),
        ("రెండు బెడ్\u200cరూమ్ ఫ్లాట్ 45 లక్షలు", "రెండు బెడ్\u200cరూమ్ ఫ్లాట్"),
        ("दो बेडरूम फ्लैट 45 लाख", "दो बेडरूम फ्लैट"),
        ("ಎರಡು ಬೆಡ್\u200cರೂಮ್ ಫ್ಲಾಟ್ 45 ಲಕ್ಷ", "ಎರಡು ಬೆಡ್\u200cರೂಮ್ ಫ್ಲಾಟ್"),
    ],
)
def test_how_many_rooms_belongs_to_the_name(said: str, name: str) -> None:
    assert sell_read.read_said(said, units=False, lakh=True) == ([["Item", "Price"], [name, "4500000"]], [])


def test_rooms_never_hide_a_price() -> None:
    assert sell_read.read_said("Flat 45 lakh and 2 BHK house 50 lakh", units=False, lakh=True)[0][1:] == [["Flat", "4500000"], ["2 BHK house", "5000000"]]
    for said in ("two bedroom flat one koti 20 lakh", "Flat one koti two bedroom 20 lakh", "Flat two 20 lakh", "Flat 45 2 BHK 50 lakh", "Haircut 200 room 500", "Room 2 45 lakh", "Flat 40 to 2 room 45 lakh", "1. 5 kg 45 lakh", "two bedroom 45 lakh or 50 lakh"):
        assert sell_read.read_said(said, units=False, lakh=True) == ([], [said]), said


def test_the_word_lists_hold_one_spelling_of_every_letter() -> None:
    for words in (sell_read._COUNTS, sell_read._NOT_A_PRICE, sell_read._REMARK, sell_read._AMOUNT, sell_read._NO_START, sell_read._LAKH):
        assert [w for w in words if unicodedata.normalize("NFC", w) != w] == []
    assert sell_read.read_said("साड़ी 5 सौ 50", units=False)[0] == []


def test_the_number_of_a_line_in_a_list_is_dropped_and_an_amount_is_not() -> None:
    said = "1. Haircut 200\n2) Facial 500\n(3) Shave 80\n4.Beard 60"
    assert sell_read.read_said(said, units=False) == ([["Item", "Price"], ["Haircut", "200"], ["Facial", "500"], ["Shave", "80"], ["Beard", "60"]], [])
    assert sell_read.read_said("1. Cement 380 per bag", units=True)[0][1:] == [["Cement", "380", "bag"]]
    assert sell_read.read_said("1. Haircut 200 to 300", units=False) == ([], ["Haircut 200 to 300"])
    assert sell_read.read_said("1.5 kg rice 90", units=True)[0][1:] == [["rice", "90", "1.5 kg"]]
    assert sell_read.read_said("2. BHK flat 45 lakh", units=False, lakh=True)[0] in ([], [["Item", "Price"], ["2. BHK flat", "4500000"]])
    assert sell_read.read_said("1.kg rice 60", units=True)[0][1:] in ([], [["rice", "60", "1.kg"]])


@pytest.mark.parametrize("said", ["Haircut max 500", "Max 500", "Maximum 500", "Starting 500", "Haircut starting 500", "Haircut starting at 500", "Haircut starting from 500", "Haircut max price 500", "Haircut 200 and max 400", "Haircut 200. Starting 150", "గరిష్టం 500"])
def test_a_limit_is_a_remark_and_no_item(said: str) -> None:
    for units in (True, False):
        assert sell_read.read_said(said, units=units) == ([], [said])
    assert sell_read.read_said("Haircut 200, max 400", units=False) == ([["Item", "Price"], ["Haircut", "200"]], ["max 400"])


def test_a_raised_two_is_no_smallest_order_and_very_long_words_stay_quick() -> None:
    got = sell_read.drafts_from_table("pricelist", [["Item", "Rate", "MOQ"], ["Tiles", "50", "²"], ["Sand", "50", "12"]])
    assert [d["moq"] for d in got.drafts] == [1, 12]
    assert sell_read.read_said("Class ² 500", units=False, plain=True)[0] in ([], [["Item", "Price"], ["Class ²", "500"]])
    started = time.perf_counter()
    for bit in ("1", "1.", "1,", "half", "half ", "la", "laksh", "1l", "1 l", "lk", "लख", "cr", "1 cr", "kot", " ", "a", "अ", "1a", "and ", "x and 1 ", "rs. ", "₹", ". ", "a1. ", "50 kg bag ", "grade 43 ", "per "):
        long = (bit * 8000)[:8000]
        for units in (True, False):
            for text in (long, long[:599], f"A{long}1", f"A {long[:500]} 1"):
                sell_read.read_said(text, units=units, lakh=not units, plain=not units)
        sell_read.drafts_from_table("pricelist", [["Item", "Rate", "Unit"], ["A", "10", long]])
        for spaces in (long, f"1{long}", f"1{' ' * 8000}x"):   # the guard sees the whole text, uncut
            sell_read._speaks_of_lakhs(spaces)
    assert time.perf_counter() - started < 6.0


def test_each_style_has_its_own_amount_field_and_more_than_twenty_rows_are_cut_with_a_note() -> None:
    table = [["Name", "Fee"], *[[f"Row {i}", "100"] for i in range(25)]]
    got = sell_read.drafts_from_table("courses", table)
    assert len(got.drafts) == 20 and got.drafts[0] == {"name": "Row 0", "fee_paise": 10_000} and {"code": "too_many"} in got.notes
    assert sell_read.drafts_from_table("services", [["Service", "Price"], ["Haircut", "300"]]).drafts == [{"name": "Haircut", "price_paise": 30_000}]
    assert sell_read.drafts_from_table("properties", [["Property", "Price"], ["Plot 4", "2500000"]]).drafts == [{"name": "Plot 4", "price_paise": 250_000_000}]


def test_a_table_with_no_price_column_or_no_rows_is_unclear_not_invented() -> None:
    for table in ([["Colour", "Size"], ["red", "M"]], [["Item", "Price"]], []):
        got = sell_read.drafts_from_table("services", table)
        assert got.drafts == [] and got.unclear is True and got.notes == [{"code": "unreadable"}]


def test_the_owners_words_one_item_a_line() -> None:
    table = sell_read.table_from_text("Fall and pico 150\nBlouse stitching: Rs 600/-\nsome other sentence that has no price")
    assert table == [["Item", "Price"], ["Fall and pico", "150"], ["Blouse stitching", "600"]]
    assert sell_read.table_from_text("hello there\nhow are you") == []


class World:
    def __init__(self, text: str = PRINTED) -> None:
        tasks = TasksService(FakeTasksRepository(school=False), FakeDialer(), FixedKnowledge([]))
        self.client, _ = make_client(jobs=JobsRuntime(), tasks=tasks, lead_sources=LeadSourcesService(FakeLeadSourcesRepository(), receiver=Receiver(), matcher=MATCHER), assistant_work=FakeWorkStore(),  # type: ignore[arg-type]
                                     assistant_file_reader=FileReader(FakeLocal(text_layer=text)))

    def read(self, style: str, body: dict[str, Any], user: str = "a_owner") -> Any:
        return self.client.post(f"{URL}/{style}/read", json=body, headers=auth(user))


@pytest.fixture
def w() -> World:
    return World()


def test_a_csv_sheet_becomes_pricelist_drafts_and_nothing_is_saved(w: World) -> None:
    csv = b"Item,Rate,MOQ\nCotton saree,900,10\nSilk saree,4200,1\n"
    f = fid(w.client, "rates.csv", csv, "text/csv")
    r = w.read("pricelist", {"kind": "sheet", "file_id": f, "language": "en"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["style"] == "pricelist" and body["unclear"] is False and body["notes"] == [{"code": "unit_missing", "row": 1}]
    assert [d["name"] for d in body["drafts"]] == ["Cotton saree", "Silk saree"] and body["drafts"][1]["rates"] == [{"from_qty": 1, "rate_paise": 420_000}]


def test_the_owners_words_carry_the_unit_and_no_untrue_note(w: World) -> None:
    r = w.read("pricelist", {"kind": "talk", "text": "Cement 380 per bag\nWire per roll 90", "language": "en"})
    assert r.status_code == 200, r.text
    assert [(d["name"], d.get("unit"), d.get("unit_said")) for d in r.json()["drafts"]] == [("Cement", "bag", None), ("Wire", None, "roll")]
    assert r.json()["notes"] == [{"code": "unit_missing", "row": 2, "said": True}] and r.json()["left"] == []
    r = w.read("pricelist", {"kind": "talk", "text": "Cement 380 per bag\nSand 2000 to 2200 per tonne", "language": "en"})
    assert [d["name"] for d in r.json()["drafts"]] == ["Cement"] and r.json()["left"] == ["Sand 2000 to 2200 per tonne"]


def test_a_printed_page_is_read_by_the_assistants_reader_and_an_unreadable_price_is_a_note(w: World) -> None:
    f = fid(w.client, "rates.pdf", b"%PDF-1.7 " + uuid.uuid4().bytes, "application/pdf")
    r = w.read("services", {"kind": "photo", "file_id": f, "language": "te"})
    body = r.json()
    assert r.status_code == 200 and [d["name"] for d in body["drafts"]][:3] == ["Kanjivaram red", "Soft silk green", "Mysore crepe"]
    assert body["drafts"][0]["price_paise"] == 1_200_000 and {"code": "price_missing", "row": 4} in body["notes"]


def test_the_owners_words_and_the_refusals(w: World) -> None:
    r = w.read("services", {"kind": "talk", "text": "Fall and pico 150\nBlouse stitching 600", "language": "en"})
    assert r.status_code == 200 and [d["price_paise"] for d in r.json()["drafts"]] == [15_000, 60_000]
    assert w.read("services", {"kind": "talk", "text": "  "}).status_code == 422
    assert w.read("services", {"kind": "sheet"}).status_code == 422
    assert w.read("products", {"kind": "talk", "text": "x 1"}).status_code == 422, "products have their own reading (a photo or a PDF by file_id: tests/test_products_read.py); the sheet, photo and talk body is not theirs"
    assert w.read("services", {"kind": "sheet", "file_id": str(uuid.uuid4())}).status_code == 404
    assert w.read("services", {"kind": "talk", "text": "Haircut 300"}, "a_sales").status_code == 403
    assert w.read("services", {"kind": "talk", "text": "Haircut 300", "extra": 1}).status_code == 422


def test_a_long_hostile_line_is_read_in_linear_time_and_is_not_a_price_line() -> None:
    import time

    hostile = "a " * 90 + "1" * 5000
    started = time.perf_counter()
    assert sell_read.table_from_text(hostile + "\n" + hostile) == []
    assert time.perf_counter() - started < 0.5
    assert sell_read.table_from_text("Haircut Rs 300\nFacial 800/-") == [["Item", "Price"], ["Haircut", "300"], ["Facial", "800"]]
