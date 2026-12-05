import unittest

import glyph_coverage
import fish_vector_rebuild
import glyph_vectors


class GlyphCoverageTest(unittest.TestCase):
    def test_exact_diagonal_target_selects_diagonal_glyph(self):
        target = glyph_coverage.glyph_mask("/")
        self.assertEqual(glyph_coverage.best_glyph(target, "natural"), "/")
        self.assertEqual(
            glyph_coverage.best_glyph(glyph_coverage.glyph_mask("\\"), "natural"),
            "\\",
        )

    def test_dense_target_uses_dense_natural_glyph(self):
        target = glyph_coverage.glyph_mask("█")
        self.assertIn(glyph_coverage.best_glyph(target, "natural"), {"#", "@"})

    def test_invalid_mode_and_target_are_rejected(self):
        with self.assertRaises(ValueError):
            glyph_coverage.best_glyph(0, "missing")
        with self.assertRaises(ValueError):
            glyph_coverage.best_glyph(1 << 16, "natural")

    def test_fish_coverage_style_changes_body_but_preserves_eye(self):
        entity = glyph_vectors.VectorEntity(
            "fish", "fish", "test", "test",
            (
                glyph_vectors.GlyphVector((0, 0, 0), (0, 0, 1), "█", "#ffffff"),
                glyph_vectors.GlyphVector((1, 0, 0), (0, 0, 1), "◉", "#ffee55"),
            ),
        )
        styled = fish_vector_rebuild._restyle(entity, "coverage")
        self.assertIn(styled.glyphs[0].char, fish_vector_rebuild.FISH_SKIN_CHARS)
        self.assertEqual(styled.glyphs[1].char, "◉")


if __name__ == "__main__":
    unittest.main()
