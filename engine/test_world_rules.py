import os
import random
import sys
import unittest
from dataclasses import replace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import aquarium_scene  # noqa: E402
import vector_scene  # noqa: E402
import world_rules  # noqa: E402


class WorldRulesTest(unittest.TestCase):
    def test_each_object_uses_shared_semantic_and_motion_rules(self):
        objects = world_rules.build_world_objects()
        self.assertEqual(
            {item.category for item in objects},
            {"animal", "plant", "building", "machine", "magic", "artifact"},
        )
        for item in objects:
            world_rules.validate_world_object(item)
            self.assertTrue(item.entity.geometry_source)
            self.assertTrue(item.entity.glyphs)

    def test_invalid_object_is_rejected_instead_of_guessed(self):
        ruin = world_rules.build_sunken_ruin()
        with self.assertRaises(ValueError):
            replace(ruin, category="machine")

    def test_mythic_reef_composes_world_objects_with_living_fish(self):
        scene = vector_scene.MythicReefAquarium(
            128, 64, random.Random(23), 2.1
        )
        first = aquarium_scene.CompactGrid(128, 64)
        second = aquarium_scene.CompactGrid(128, 64)
        scene.frame(first, 0.0, 0.03)
        first_text = "".join(first._chars)
        scene.frame(second, 2.5, 2.5)
        second_text = "".join(second._chars)
        self.assertTrue(first_text.strip())
        self.assertNotEqual(first_text, second_text)
        self.assertTrue(scene.world_last_cells)
        self.assertTrue(all(item.entity.identifier in scene.WORLD_DEPTH
                            for item in scene.world_objects))
        self.assertEqual(
            set(scene.world_semantic),
            {item.entity.identifier for item in scene.world_objects},
        )


if __name__ == "__main__":
    unittest.main()
