import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import aquarium_scene
import ascai


class AscaiTest(unittest.TestCase):
    def setUp(self):
        aquarium_scene.configure({
            "fish_species": list(aquarium_scene.ALL_SPECIES),
            "fish_density": 1.0,
            "fish_near": 1.0,
            "fish_mid": 1.0,
            "fish_far": 1.0,
            "fish_activity": 1.0,
        })

    def test_export_is_direct_lossless_and_self_describing(self):
        document = ascai.capture_scene(
            seed=41, timestamps=(0.0, 6.0), cols=96, rows=36,
            background="#071820", title="测试鱼群", full_style=True,
        )
        self.assertEqual(document["format"], "ASCAI")
        self.assertEqual(document["version"], 1)
        self.assertEqual(document["canvas"]["columns"], 96)
        self.assertEqual(len(document["frames"]), 2)
        self.assertEqual(
            {item["species_code"] for item in document["cast"]},
            set(aquarium_scene.ALL_SPECIES),
        )
        self.assertTrue(any(
            item["species_code"] == "octopus"
            and item["heading"] == "upright-drift"
            for item in document["cast"]
        ))
        self.assertTrue(all(item["palette"] for item in document["cast"]))
        self.assertTrue(all("spawned_at_seconds" in item for item in document["cast"]))
        cast_ids = {item["id"] for item in document["cast"]}
        self.assertTrue(all(
            {entity["id"] for entity in frame["entities"]} <= cast_ids
            for frame in document["frames"]
        ))
        for frame in document["frames"]:
            self.assertEqual(len(frame["ascii"]), 36)
            self.assertTrue(all(len(row) == 96 for row in frame["ascii"]))
            self.assertGreater(frame["visible_cells"], 0)
            self.assertTrue(frame["style_runs"])
            self.assertTrue(frame["palette"])
            self.assertEqual(frame["quality"]["warnings"], [])
            self.assertEqual(
                {item["id"] for item in frame["entities"]} | set(frame["inactive_ids"]),
                cast_ids,
            )
        markdown = ascai.render_markdown(document)
        self.assertIn("# ASCAI 1 — 测试鱼群", markdown)
        self.assertIn("do not substitute screenshot OCR", markdown)
        self.assertIn("after turns and food-chasing", markdown)
        self.assertIn("inclusive x ranges", markdown)
        self.assertIn("Quality signals:", markdown)
        self.assertIn("not an aesthetic pass/fail score", markdown)
        self.assertIn("Inactive cast:", markdown)
        self.assertIn(document["frames"][0]["ascii"][0], markdown)
        self.assertNotIn("data:image", markdown)

    def test_entity_bounds_match_the_renderer_motion_geometry(self):
        scene = aquarium_scene.SharkAquarium(
            96, 36, random.Random(41), 2.1
        )
        grid = aquarium_scene.CompactGrid(96, 36)
        scene.frame(grid, 6.0, 6.0)
        item = scene.fish[0]
        motion = scene._motion_geometry(item["pattern"], item, 6.0, 8)
        position = ascai._screen_position(scene, item, 6.0)
        self.assertEqual(position["width_chars"], motion["width"])
        self.assertEqual(position["height_chars"], motion["height"])
        self.assertEqual(
            position["center_x_percent"],
            round(max(0.0, min(1.0, (motion["x"] + motion["width"] / 2) / 96)) * 100, 1),
        )
        self.assertEqual(
            position["center_y_percent"],
            round(max(0.0, min(1.0, (motion["y"] + motion["height"] / 2) / 36)) * 100, 1),
        )

    def test_same_seed_produces_the_same_ai_document(self):
        arguments = dict(
            seed=73, timestamps=(0.0, 4.0), cols=80, rows=30,
            background="#071820", title="deterministic",
        )
        first = ascai.render_markdown(ascai.capture_scene(**arguments))
        second = ascai.render_markdown(ascai.capture_scene(**arguments))
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
