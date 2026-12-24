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
}  # fmt: skip


def sell_unit_of(text: str | None) -> SellUnit | None:
    """The unit a cell of the owner's own sheet means ("Bag", "per kg", "Sq. Ft."); an empty cell and a word we cannot place are both None: never a piece by itself."""
    words = " ".join((text or "").replace("_", " ").replace(".", " ").casefold().split()).removeprefix("per ")
    return _LOOSE.get(words) or _WORDS.get(words)


def sale_unit_of(text: str | None) -> SaleUnit | None:
    """The selling unit a product's own words mean; nothing written is a piece (as before), and words we cannot place are None: never guessed."""
    words = " ".join((text or "").replace("_", " ").replace(".", " ").casefold().split())
    return "piece" if not words else _WORDS.get(words)
