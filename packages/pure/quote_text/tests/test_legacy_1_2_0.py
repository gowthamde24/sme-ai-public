"""Renderer 1.2.0 stays re-verifiable: its source and its whole original test suite are unchanged.

v1_2_0.py is the 1.2.0 __init__.py byte for byte (its sha256 is pinned below, from before 1.3.0 existed).
The suites that were the 1.2.0 package's own (test_quote_text, test_text_bounds) are re-run against it, GOLDEN_HASH["1.2.0"]
included; test_hide_zero_shipping (the 1.2.0 rule) runs against it directly.
"""
import hashlib
from pathlib import Path
import unittest

import quote_text.v1_2_0 as frozen
import test_quote_text as base
import test_text_bounds as bounds

SOURCE_SHA256 = "e60c13385b058ff3d2d35609935de044a30a749ddd79a2681a018bf16440defb"


class FrozenSourceTests(unittest.TestCase):
    def test_the_1_2_0_source_is_byte_identical_to_what_was_pinned(self):
        source = Path(frozen.__file__).read_bytes()
        self.assertEqual(hashlib.sha256(source).hexdigest(), SOURCE_SHA256)
        self.assertEqual(frozen.RENDERER_VERSION, "1.2.0")


class _AgainstFrozen:
    """Runs an original suite with its `engine` module replaced by the frozen 1.2.0 renderer (no unittest.mock: it imports asyncio, which the offline runner breaks)."""

    def setUp(self):
        for module in (base, bounds):
            saved = module.engine
            module.engine = frozen
            self.addCleanup(setattr, module, "engine", saved)
        super().setUp()


class FrozenFormatTests(_AgainstFrozen, base.FormatTests):
    pass


class FrozenRenderTests(_AgainstFrozen, base.RenderTests):
    def test_version_under_test(self):
        self.assertEqual(base.engine.RENDERER_VERSION, "1.2.0")


class FrozenTextBoundsTests(_AgainstFrozen, bounds.TextBoundsTests):
    pass


if __name__ == "__main__":
    unittest.main()
