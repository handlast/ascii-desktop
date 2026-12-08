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


class CompactGridBatchTest(unittest.TestCase):
    def test_authored_batch_matches_ordered_single_writes(self):
        import aquarium_scene

        sequential = aquarium_scene.CompactGrid(4, 3)
        batched = aquarium_scene.CompactGrid(4, 3)
        cells = (
            (1, 1, "#", 0x112233, 20, 200, 0),
            (1, 1, "=", 0x445566, 30, 120, 1),
            (4, 1, "!", 0x778899, 40, 255, 0),
            (2, 2, "+", 0xABCDEF, 10, 0, 0),
        )
        for cell in cells:
            sequential.put_authored(*cell)
        batched.put_authored_batch(*zip(*cells))

        for name in (
            "_chars",
            "_colors",
            "_depth",
            "_base_chars",
            "_base_colors",
            "_base_alpha",
            "_base_offset",
            "_under_chars",
            "_under_colors",
            "_alpha",
            "_under_alpha",
            "_offset",
            "_under_offset",
        ):
            with self.subTest(name=name):
                self.assertEqual(
                    list(getattr(sequential, name)),
                    list(getattr(batched, name)),
                )
        self.assertEqual(sequential._multi, batched._multi)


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

    def _assert_compact_matches_scalar(
        self,
        backend,
        *,
        strip_bones=False,
        rotation=None,
        scale=None,
    ):
        scene = vector_scene.SemanticMagicCasterAquarium(
            160, 80, random.Random(41), 2.1
        )
        poses = scene._semantic_poses(1.25)
        if strip_bones:
            poses = {
                identifier: {
                    key: value
                    for key, value in pose.items()
                    if key != "bones"
                }
                for identifier, pose in poses.items()
            }
        if rotation is not None or scale is not None:
            poses = {
                identifier: {
                    **pose,
                    **({"rotation": rotation} if rotation is not None else {}),
                    **({"scale": scale} if scale is not None else {}),
                }
                for identifier, pose in poses.items()
            }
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

    def test_compiled_rest_pose_matches_scalar_without_pose_bones(self):
        self._assert_compact_matches_scalar("compiled", strip_bones=True)

    def test_compiled_identity_uniform_transform_matches_scalar(self):
        self._assert_compact_matches_scalar(
            "compiled",
            strip_bones=True,
            rotation=(0.0, 0.0, 0.0),
            scale=(0.8, 0.8, 0.8),
        )

    def test_compiled_nonuniform_rotated_transform_matches_scalar(self):
        self._assert_compact_matches_scalar(
            "compiled",
            rotation=(0.2, -0.1, 0.3),
            scale=(0.6, 1.1, 0.8),
        )


if __name__ == "__main__":
    unittest.main()
