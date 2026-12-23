"""Audit 22 Dec, item 3: a sample message never reads "You asked about at <shop>" when the shop names no item and the template has no sample item."""

# ruff: noqa: E501

from __future__ import annotations

from app.jobs import packdata, templates
from app.packs.registry import default_directory


def test_the_fallback_is_the_packs_own_noun_in_english_and_plain_words_elsewhere() -> None:
    got = packdata.item_fallback_of({"labels": {"en": {"word.items": "Sarees"}, "te": {"word.items": "చీరలు"}}})
    assert got == {"en": "our sarees", "te": "చీరలు", "hi": packdata.GENERIC_ITEM["hi"], "kn": packdata.GENERIC_ITEM["kn"]}
    assert packdata.item_fallback_of({"labels": {"en": {"word.items": "Offers"}}})["en"] == "our products"
    assert packdata.item_fallback_of(None) == packdata.GENERIC_ITEM
    assert packdata.item_fallback_of({"labels": {"en": {"word.items": "{x}"}}})["en"] == "our products"


def test_item_or_fallback_keeps_a_real_item_and_fills_an_empty_one() -> None:
    fb = {"en": "our sarees", "te": "చీరలు"}
    assert packdata.item_or_fallback("Kanjivaram silk", fb, "te") == "Kanjivaram silk"
    assert packdata.item_or_fallback("", fb, "te") == "చీరలు"
    assert packdata.item_or_fallback(None, fb, "hi") == "our sarees"
    assert packdata.item_or_fallback("  ", {}, "kn") == packdata.GENERIC_ITEM["kn"]


def test_every_pack_loads_with_a_fallback_and_no_filled_line_has_an_empty_item() -> None:
    directory = default_directory()
    assert directory is not None
    packs = sorted(p.name for p in directory.iterdir() if (p / "jobs.json").is_file())
    assert packs
    for pack_id in packs:
        jobs = packdata.for_pack(pack_id, directory)
        assert jobs is not None, pack_id
        for t in jobs.templates:
            assert t.item_fallback.get("en"), (pack_id, t.id)
            for texts in (t.whatsapp, t.call):
                for language, text in texts.items():
                    item = packdata.item_or_fallback(packdata.text_in(t.sample_item, language) if t.sample_item else None, t.item_fallback, language)
                    filled = packdata.fill(text, business="Sri Lakshmi Silks", customer="Lakshmi", item=item, assistant="Priya")
                    assert "about  at" not in filled and " about at " not in filled and "{" not in filled, (pack_id, t.id, language, filled)
    textiles = packdata.for_pack("textiles", directory)
    assert textiles is not None and textiles.templates[0].item_fallback["en"] == "our sarees"


def test_the_templates_read_carries_the_fallback_for_the_web() -> None:
    directory = default_directory()
    out = templates.build(pack_id="textiles", manifest_names={"en": "Textiles"}, directory=directory, get_paid=False, item_name=None, real=[])
    assert out.sample is None and out.item_fallback is not None and out.item_fallback["en"] == "our sarees"
    nothing = templates.build(pack_id="no_such_pack", manifest_names={"en": "X"}, directory=directory, get_paid=False, item_name=None, real=[])
    assert nothing.item_fallback == packdata.GENERIC_ITEM
