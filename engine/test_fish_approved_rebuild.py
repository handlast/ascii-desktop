import math
import unittest
from pathlib import Path

import aquarium_scene
import ascii_model
import fish_vector_rebuild
import glyph_scene_io
import glyph_shape
from glyph_vectors import MOTION_FORMAT, capture_motion_scene


class FishApprovedRebuildTest(unittest.TestCase):
    def test_all_species_have_three_labeled_volumetric_models(self):
        models = fish_vector_rebuild.build_approved_batch()
        self.assertEqual(set(models), set(fish_vector_rebuild.DEPTHS))
        self.assertEqual(
            sum(len(group) for group in models.values()), 60,
        )
        for group in models.values():
            self.assertEqual(set(group), set(aquarium_scene.SPECIES_LABELS))
            for entity in group.values():
                self.assertTrue(entity.bones)
                self.assertTrue(all(glyph.part for glyph in entity.glyphs))
                self.assertTrue(all(glyph.weights for glyph in entity.glyphs))
                self.assertAlmostEqual(
                    math.hypot(*entity.glyphs[0].normal), 1.0,
                )

    def test_approved_shark_renders_from_three_directions_and_exports_shape(self):
        entity = fish_vector_rebuild.rebuild_approved_model(
            ascii_model.load(Path(__file__).with_name("approved_models") / "shark.json"),
            "shark",
            "near",
        )
        for yaw in (-0.52, 0.0, 0.52):
            render = fish_vector_rebuild._render_entity(
                entity, 112, 30, yaw=yaw,
            )
            self.assertGreater(
                sum(char != " " for line in render["ascii"] for char in line),
                60,
            )
        motion = {
            "format": MOTION_FORMAT,
            "tracks": [],
            "base_pose": {
                "anchor": [56.0, 15.0, 0.0],
                "rotation": [0.0, 0.0, 0.0],
                "scale": [
                    fish_vector_rebuild._fit_scale(entity, 112, 30),
                ] * 3,
            },
        }
        document = capture_motion_scene(
            (entity,),
            {entity.identifier: motion},
            (0.0,),
            112,
            30,
            title="approved shark",
            include_trace=False,
        )
        shape = glyph_shape.describe_source(
            glyph_scene_io.engine_source(document),
            0.0,
            resolution=16,
        )["entities"][0]
        self.assertGreater(shape["extent_xyz"][0], shape["extent_xyz"][2])
        self.assertIn("body", {part["part"] for part in shape["parts"]})
        self.assertIn("eye", {part["part"] for part in shape["parts"]})


if __name__ == "__main__":
    unittest.main()
