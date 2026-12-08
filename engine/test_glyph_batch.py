import os
import random
import sys
import unittest
from dataclasses import replace
from unittest.mock import patch


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import glyph_numba  # noqa: E402
import glyph_batch  # noqa: E402
import glyph_vectors  # noqa: E402
import vector_scene  # noqa: E402


@unittest.skipUnless(glyph_numba.njit is not None, "Numba backend unavailable")
class GlyphBatchTest(unittest.TestCase):
    def test_prepared_scene_cache_uses_entity_identity(self):
        scene = vector_scene.SemanticMagicCasterAquarium(
            160, 80, random.Random(40), 2.1
        )
        entities = tuple(scene.semantic_entities)
        first = glyph_numba._prepare_scene(entities)
        self.assertIs(glyph_numba._prepare_scene(entities), first)
        equal_copy = tuple(replace(entity) for entity in entities)
        self.assertIsNot(glyph_numba._prepare_scene(equal_copy), first)

    def _assert_compact_matches_scalar(self, backend):
        scene = vector_scene.SemanticMagicCasterAquarium(
            160, 80, random.Random(41), 2.1
        )
        poses = scene._semantic_poses(1.25)
        options = {
            "cell_aspect": scene.aspect,
            "ambient": 0.76,
            "diffuse": 0.34,
            "camera": scene.camera,
            "cells_only": True,
        }
        scalar = glyph_vectors.render_frame(
            scene.semantic_entities,
            poses,
            scene.cols,
            scene.rows,
            backend="cpu",
            **options,
        )
        with patch.object(
            glyph_batch,
            "glyph_numba",
            glyph_numba if backend == "compiled" else None,
        ):
            compact = glyph_vectors.render_frame(
                scene.semantic_entities,
                poses,
                scene.cols,
                scene.rows,
                backend="numpy",
                compact=True,
                **options,
            )
        cells = compact["cells"]
        compiled = set()
        for index in range(len(cells.xs)):
            red, green, blue = cells.colors[index].tolist()
            compiled.add((
                int(cells.xs[index]),
                int(cells.ys[index]),
                round(float(cells.zs[index]), 4),
                cells.glyph_chars[int(cells.char_indexes[index])],
                f"#{red:02x}{green:02x}{blue:02x}",
                int(cells.alphas[index]),
            ))
        scalar_cells = {
            (cell[0], cell[1], cell[2], cell[3], cell[4], cell[5])
            for cell in scalar["trace"]
        }
        difference = scalar_cells ^ compiled
        self.assertFalse(
            difference,
            f"{len(difference)} differing cells; sample={list(difference)[:5]}",
        )
        self.assertEqual(
            scalar["visible_glyphs"],
            compact["visible_glyphs"],
        )

    def test_compiled_compact_cells_match_scalar_magic_scene(self):
        self._assert_compact_matches_scalar("compiled")

    def test_numpy_fallback_matches_scalar_magic_scene(self):
        self._assert_compact_matches_scalar("numpy")


if __name__ == "__main__":
    unittest.main()
