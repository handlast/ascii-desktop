import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import aquarium_scene
import glyph_vectors
import representative_models
import semantic_composition
import vector_scene


class RepresentativeModelsTest(unittest.TestCase):
    def test_crab_has_articulated_legs_claws_and_local_semantics(self):
        asset = representative_models.build_crab()
        parts = {part["id"] for part in asset.document["parts"]}
        self.assertIn("carapace", parts)
        self.assertTrue(any(part.startswith("leg-") for part in parts))
        self.assertTrue(any(part.startswith("claw-") for part in parts))
        actions = {action["id"] for action in asset.document["actions"]}
        self.assertIn("limb-wave", actions)
        leg = next(
            glyph for glyph in asset.entity.glyphs
            if glyph.part.startswith("leg-")
        )
        description = semantic_composition.describe_glyph(
            asset.entity,
            asset.document,
            asset.entity.glyphs.index(leg),
        )
        self.assertIn("articulate", description["part_affordances"])
        self.assertIn("limb-wave", {
            action["id"] for action in description["affected_actions"]
        })

    def test_steam_engine_has_volume_parts_and_rotating_wheels(self):
        asset = representative_models.build_steam_engine()
        parts = {part["id"] for part in asset.document["parts"]}
        self.assertTrue({"boiler", "cabin", "chimney", "wheel-front"} <= parts)
        rotate = next(
            action for action in asset.document["actions"]
            if action["id"] == "rotate"
        )
        self.assertEqual(len(rotate["bones"]), 4)
        frame = glyph_vectors.render_frame(
            (asset.entity,),
            {
                asset.entity.identifier: {
                    "anchor": (100, 40, 0),
                    "rotation": (0.12, 0.26, 0),
                },
            },
            200,
            80,
            cells_only=True,
        )
        self.assertTrue(frame["trace"])

    def test_construct_scene_renders_both_assets_without_aquarium_fish(self):
        scene = vector_scene.SemanticConstructsAquarium(
            160, 60, random.Random(29), 2.1,
        )
        self.assertFalse(scene.fish)
        grid = aquarium_scene.CompactGrid(160, 60)
        scene.frame(grid, 0.8, 0.03)
        self.assertTrue(scene.construct_last_cells)
        self.assertTrue(any(grid._chars))

    def test_magic_scene_renders_the_counter_rotating_seal_alone(self):
        scene = vector_scene.MagicSealAquarium(
            160, 60, random.Random(31), 2.1,
        )
        self.assertFalse(scene.fish)
        actions = {
            action["id"] for action in scene.seal_document["actions"]
        }
        self.assertIn("counter-rotate", actions)
        grid = aquarium_scene.CompactGrid(160, 60)
        scene.frame(grid, 0.8, 0.03)
        self.assertTrue(scene.construct_last_cells)


if __name__ == "__main__":
    unittest.main()
