"""The closed list of selling units (job CK, blueprint section 5.2). One place for the API; the database's copy is packs.units (a pgTAP test and an integration test keep the two equal).

`set` is older than the rest (a saree-and-blouse set); the others arrived with the construction pack. A unit is a LABEL on a quantity: the quote engine multiplies a whole number of units by a price
in paise and never converts between units."""

from __future__ import annotations

from typing import Literal

SaleUnit = Literal["piece", "set", "sq_ft", "sq_m", "box", "bag", "tonne", "cft", "truckload"]
SALE_UNITS: tuple[str, ...] = ("piece", "set", "sq_ft", "sq_m", "box", "bag", "tonne", "cft", "truckload")

# How people write a unit in the catalogue (a product's unit is free text, at most 32 characters). Only words that mean exactly one of the units above: a metre, a kilo, a pair or a dozen is NOT here,
# because a price list cannot hold it, and calling it a piece would tell a customer a wrong price.
_WORDS: dict[str, SaleUnit] = {
    "piece": "piece", "pieces": "piece", "pc": "piece", "pcs": "piece", "no": "piece", "nos": "piece", "number": "piece", "numbers": "piece", "each": "piece", "unit": "piece", "units": "piece",
    "saree": "piece", "sarees": "piece",
    "set": "set", "sets": "set",
    "sq ft": "sq_ft", "sqft": "sq_ft", "sft": "sq_ft", "square foot": "sq_ft", "square feet": "sq_ft",
    "sq m": "sq_m", "sqm": "sq_m", "square metre": "sq_m", "square metres": "sq_m", "square meter": "sq_m", "square meters": "sq_m",
    "box": "box", "boxes": "box", "bag": "bag", "bags": "bag",
    "tonne": "tonne", "tonnes": "tonne",
    "cft": "cft", "cubic foot": "cft", "cubic feet": "cft",
    "truckload": "truckload", "truckloads": "truckload",
}  # fmt: skip


# What a line of "What you sell" (the price-list style) may be counted in: the units above, and the three a shop sells loose goods in. A quote cannot hold those three, so they are not in SALE_UNITS.
SellUnit = Literal["piece", "metre", "kg", "set", "dozen", "sq_ft", "sq_m", "box", "bag", "tonne", "cft", "truckload"]
SELL_UNITS: tuple[str, ...] = ("piece", "metre", "kg", "set", "dozen", "sq_ft", "sq_m", "box", "bag", "tonne", "cft", "truckload")
_LOOSE: dict[str, SellUnit] = {
    "metre": "metre", "metres": "metre", "meter": "metre", "meters": "metre", "mtr": "metre", "mtrs": "metre", "m": "metre",
    "kg": "kg", "kgs": "kg", "kilo": "kg", "kilos": "kg", "kilogram": "kg", "kilograms": "kg",
    "dozen": "dozen", "dozens": "dozen", "doz": "dozen",
    "ton": "tonne", "tons": "tonne",
    "బస్తా": "bag", "బ్యాగు": "bag", "కేజీ": "kg", "కిలో": "kg", "మీటర్": "metre", "మీటరు": "metre", "పీస్": "piece", "సెట్": "set", "డజన్": "dozen", "బాక్స్": "box", "టన్ను": "tonne",
    "बोरी": "bag", "बैग": "bag", "किलो": "kg", "केजी": "kg", "मीटर": "metre", "पीस": "piece", "सेट": "set", "दर्जन": "dozen", "बॉक्स": "box", "टन": "tonne",
    "ಚೀಲ": "bag", "ಬ್ಯಾಗ್": "bag", "ಕೆಜಿ": "kg", "ಕಿಲೋ": "kg", "ಮೀಟರ್": "metre", "ಪೀಸ್": "piece", "ಸೆಟ್": "set", "ಡಜನ್": "dozen", "ಬಾಕ್ಸ್": "box", "ಟನ್": "tonne",
}  # fmt: skip
# NOT here on purpose, so the owner is asked: "mt" (a cloth shop's metres, a cement shop's tonnes) and "quintal" (its price and its smallest order would both have to be converted to kilos).

# One word that says "for one of them": బస్తాకి 380 = 380 per bag.
_FOR_ONE: dict[str, SellUnit] = {
    "బస్తాకి": "bag", "బస్తాకు": "bag", "బ్యాగుకి": "bag", "కేజీకి": "kg", "కిలోకి": "kg", "మీటర్కి": "metre", "మీటరుకి": "metre", "పీస్కి": "piece", "సెట్కి": "set", "డజన్కి": "dozen", "బాక్స్కి": "box", "టన్నుకి": "tonne",
    "ಚೀಲಕ್ಕೆ": "bag", "ಬ್ಯಾಗ್ಗೆ": "bag", "ಕೆಜಿಗೆ": "kg", "ಕಿಲೋಗೆ": "kg", "ಮೀಟರ್ಗೆ": "metre", "ಪೀಸ್ಗೆ": "piece", "ಸೆಟ್ಗೆ": "set", "ಡಜನ್ಗೆ": "dozen", "ಬಾಕ್ಸ್ಗೆ": "box", "ಟನ್ಗೆ": "tonne",
}  # fmt: skip


def _plain(text: str) -> str:
    """The words without the invisible joiners Telugu and Kannada are typed with, so మీటర్‌కి is found however it was typed."""
    return text.replace("\u200c", "").replace("\u200d", "")


def for_one_unit(word: str) -> SellUnit | None:
    return _FOR_ONE.get(_plain(word).strip(".,;:"))


# The same for several of them ("25 కేజీలకి 1250"): it always stands with how many.
_FOR_MANY = frozenset({
    "బస్తాలకి", "బస్తాలకు", "బ్యాగులకి", "కేజీలకి", "కేజీలకు", "కిలోలకి", "కిలోలకు", "మీటర్లకి", "మీటర్లకు", "పీసులకి", "పీస్లకి", "సెట్లకి", "డజన్లకి", "బాక్సులకి", "టన్నులకి",
    "ಚೀಲಗಳಿಗೆ", "ಬ್ಯಾಗ್ಗಳಿಗೆ", "ಕೆಜಿಗಳಿಗೆ", "ಕಿಲೋಗಳಿಗೆ", "ಮೀಟರ್ಗಳಿಗೆ", "ಪೀಸ್ಗಳಿಗೆ", "ಸೆಟ್ಗಳಿಗೆ", "ಡಜನ್ಗಳಿಗೆ", "ಬಾಕ್ಸ್ಗಳಿಗೆ", "ಟನ್ಗಳಿಗೆ",
})  # fmt: skip


def for_many(word: str) -> bool:
    return _plain(word).strip(".,;:") in _FOR_MANY


def sell_unit_of(text: str | None) -> SellUnit | None:
    """The unit a cell of the owner's own sheet means ("Bag", "per kg", "Sq. Ft."); an empty cell and a word we cannot place are both None: never a piece by itself."""
    words = " ".join(_plain(text or "").replace("_", " ").replace(".", " ").casefold().split()).removeprefix("per ")
    return _LOOSE.get(words) or _WORDS.get(words)


def sale_unit_of(text: str | None) -> SaleUnit | None:
    """The selling unit a product's own words mean; nothing written is a piece (as before), and words we cannot place are None: never guessed."""
    words = " ".join((text or "").replace("_", " ").replace(".", " ").casefold().split())
    return "piece" if not words else _WORDS.get(words)
