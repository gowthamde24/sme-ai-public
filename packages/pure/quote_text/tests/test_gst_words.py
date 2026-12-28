"""1.3.0: the GST of a tax-inclusive quote is worded as included, and a quote with no GST at all prints no GST line.

  * inclusive: "Prices include GST", each line's "GST included (r%)", "GST included in merchandise", "GST included in shipping (r%)" and
    "GST included in total" (the GST is part of the price, never added on top: a line total is its subtotal);
  * no GST (every line's rate is 0, and the courier fee's when there is a fee): no "Prices ... GST" line and no GST amount at all;
  * exclusive with any rate that is not 0: the 1.2.0 text exactly (only the hash, which carries the version, differs).
Nothing else changes: validation, refusals, the order of every other line, amounts, wrapping. All data is synthetic.
"""
import copy
import random
import unittest

import quote_text as engine
import quote_text.v1_2_0 as v1_2_0
from test_hide_zero_shipping import independent_hash
from test_quote_text import expected_amounts, fixture, paise_tokens, request

INCLUDED = (("Prices include GST", "Prices include GST"), ("GST (", "GST included ("), ("GST on merchandise: ", "GST included in merchandise: "),
            ("GST on shipping (", "GST included in shipping ("), ("GST total: ", "GST included in total: "))


def quote_request(rates, fee=101, fee_bps=500, mode="exclusive"):
    source = fixture()["engine_request"]
    source["price_list"], source["order_lines"] = [], []
    for i, bps in enumerate(rates):
        sku = "SYN-GST-" + str(i)
        source["price_list"].append({"sku": sku, "name": "Synthetic cloth " + str(i), "unit_price": 10500 + 1000 * i,
                                     "minimum_order_quantity": 1, "price_breaks": [], "tax_bps": bps})
        source["order_lines"].append({"sku": sku, "qty": 2 + i})
    source["policy"]["shipping"] = {"flat_fee": fee, "tax_bps": fee_bps}
    source["policy"]["tax_mode"] = mode
    return request(source)


def worded_as_included(old_text):
    """The 1.2.0 text of an inclusive quote with the GST labels worded as included."""
    out = []
    for line in old_text.split("\n"):
        for before, after in INCLUDED:
            if line.startswith(before):
                line = after + line[len(before):]
                break
        out.append(line)
    return "\n".join(out)


def without_gst(old_text):
    """The 1.2.0 text with every GST line taken out."""
    return "\n".join(line for line in old_text.split("\n") if "GST" not in line)


class GstWordsTests(unittest.TestCase):
    def accepted(self, r, module=engine):
        q = module.render(r)
        self.assertEqual(set(q), {"text", "line_count", "canonical_hash"}, q)
        self.assertEqual(q["line_count"], len(q["text"].split("\n")))
        return q

    def test_the_version(self):
        self.assertEqual(engine.RENDERER_VERSION, "1.3.0")
        self.assertIs(engine.renderer_for("1.2.0"), v1_2_0)

    def test_an_inclusive_quote_says_the_gst_is_included_by_value(self):
        r = quote_request([500], fee=0, mode="inclusive")
        q = r["quote"]
        # 2 x 105.00 = 210.00 includes 5% GST: net round(21000 x 10000 / 10500) = 20000, GST 1000; the line total is the price
        self.assertEqual((q["lines"][0]["line_subtotal"], q["lines"][0]["net"], q["lines"][0]["tax"], q["lines"][0]["gross"]), (21000, 20000, 1000, 21000))
        lines = self.accepted(r)["text"].split("\n")
        self.assertIn("Prices include GST", lines)
        i = lines.index("Synthetic label 0")
        self.assertEqual(lines[i:i + 5], ["Synthetic label 0", "2 x ₹105.00 = ₹210.00", "Net: ₹200.00", "GST included (5%): ₹10.00", "Line total: ₹210.00"])
        j = lines.index("Merchandise subtotal: ₹210.00")
        self.assertEqual(lines[j:j + 5], ["Merchandise subtotal: ₹210.00", "Merchandise net: ₹200.00", "GST included in merchandise: ₹10.00",
                                          "GST included in total: ₹10.00", "Grand total: ₹210.00"])
        self.assertFalse([x for x in lines if x.startswith(("GST (", "GST on ", "GST total", "Prices exclude"))])

    def test_an_inclusive_courier_fee_says_its_gst_is_included(self):
        lines = self.accepted(quote_request([500, 1200], fee=11800, fee_bps=1800, mode="inclusive"))["text"].split("\n")
        self.assertIn("GST included in shipping (18%): ₹18.00", lines)
        self.assertIn("Shipping net: ₹100.00", lines)
        self.assertIn("Shipping total: ₹118.00", lines)

    def test_every_rate_zero_prints_no_gst_line(self):
        for mode in ("exclusive", "inclusive"):
            for fee, fee_bps in ((0, 0), (0, 1800), (5000, 0)):
                with self.subTest(mode=mode, fee=fee, fee_bps=fee_bps):
                    r = quote_request([0, 0], fee=fee, fee_bps=fee_bps, mode=mode)
                    new, old = self.accepted(r), self.accepted(r, v1_2_0)
                    self.assertNotIn("GST", new["text"])
                    self.assertEqual(new["text"], without_gst(old["text"]))
                    self.assertEqual(paise_tokens(new["text"]), expected_amounts(r))

    def test_no_gst_by_value(self):
        lines = self.accepted(quote_request([0], fee=0, mode="exclusive"))["text"].split("\n")
        i = lines.index("Synthetic label 0")
        self.assertEqual(lines[i:i + 4], ["Synthetic label 0", "2 x ₹105.00 = ₹210.00", "Net: ₹210.00", "Line total: ₹210.00"])
        j = lines.index("Merchandise subtotal: ₹210.00")
        self.assertEqual(lines[j:j + 3], ["Merchandise subtotal: ₹210.00", "Merchandise net: ₹210.00", "Grand total: ₹210.00"])
        self.assertTrue(lines[5].startswith("Valid until: ") and lines[6] == "")  # the header goes straight from the dates to the first line

    def test_a_taxed_courier_fee_keeps_the_gst_lines_even_at_zero_goods_rate(self):
        r = quote_request([0], fee=10000, fee_bps=1800)
        new, old = self.accepted(r), self.accepted(r, v1_2_0)
        self.assertEqual(new["text"], old["text"])
        self.assertIn("GST on shipping (18%): ₹18.00", new["text"])

    def test_an_exclusive_quote_prints_exactly_as_1_2_0(self):
        for r in (request(), quote_request([500, 1800]), quote_request([0, 1200], fee=0)):
            new, old = self.accepted(r), self.accepted(r, v1_2_0)
            self.assertEqual((new["text"], new["line_count"]), (old["text"], old["line_count"]))
            self.assertEqual(new["canonical_hash"], independent_hash(r, "1.3.0"))
            self.assertEqual(old["canonical_hash"], independent_hash(r, "1.2.0"))

    def test_only_the_gst_words_differ_from_1_2_0_over_seeded_quotes(self):
        rng = random.Random(1300)
        seen = {"exclusive": 0, "inclusive": 0, "no_gst": 0}
        for case in range(300):
            rates = [rng.choice((0, 0, 500, 1200, 1800, 2800, rng.randint(0, 10000))) for _ in range(rng.randint(1, 4))]
            fee = rng.choice((0, 0, rng.randint(1, 100000)))
            fee_bps = rng.choice((0, 500, 1800))
            mode = rng.choice(("exclusive", "inclusive"))
            r = quote_request(rates, fee=fee, fee_bps=fee_bps, mode=mode)
            original = copy.deepcopy(r)
            with self.subTest(case=case, rates=rates, fee=fee, fee_bps=fee_bps, mode=mode):
                new, old = self.accepted(r), self.accepted(r, v1_2_0)
                silent = not any(rates) and not (fee and fee_bps)
                if silent:
                    expected, kind = without_gst(old["text"]), "no_gst"
                elif mode == "inclusive":
                    expected, kind = worded_as_included(old["text"]), "inclusive"
                else:
                    expected, kind = old["text"], "exclusive"
                self.assertEqual(new["text"], expected)
                self.assertEqual(paise_tokens(new["text"]), expected_amounts(r))
                self.assertEqual(r, original)
                seen[kind] += 1
        self.assertTrue(all(seen.values()), seen)

    def test_refusals_are_unchanged(self):
        for base in (quote_request([0]), quote_request([500], mode="inclusive")):
            for mutate in (lambda r: r["quote"]["totals"].__setitem__("tax", r["quote"]["totals"]["tax"] + 1),
                           lambda r: r.__setitem__("expected_engine_hash", "0" * 64),
                           lambda r: r["display"].__setitem__("customer_name", "Syn\u200bthetic")):
                r = copy.deepcopy(base)
                mutate(r)
                new, old = engine.render(r), v1_2_0.render(r)
                self.assertEqual(new.get("status"), "rejected")
                self.assertEqual(new, old)


if __name__ == "__main__":
    unittest.main()
