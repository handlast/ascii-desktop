import os
import random
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import ascll_scene
import scenes


class AscllSceneTest(unittest.TestCase):
    def test_generated_animation_has_expected_frames(self):
        data = ascll_scene.load_animation()
        self.assertEqual(data["frame_count"], 27)
        self.assertEqual(len(data["frames"]), 27)
        self.assertEqual(len(data["frames"][0]), 245)
        self.assertEqual(max(map(len, data["frames"][0])), 231)

    def test_animation_draws_and_advances(self):
        grid = scenes.Grid(120, 50)
        scene = ascll_scene.AscllAnimation(120, 50, random.Random(1), 2.1)
        rendered = []
        for timestamp in (0.0, 0.15, 0.30):
            grid.clear()
            scene.frame(grid, timestamp, 0.15)
            chars, levels = grid.out()
            rendered.append("".join(chars) + "".join(levels))
            self.assertTrue(any(char != " " for row in chars for char in row))
        self.assertGreater(len(set(rendered)), 1)


if __name__ == "__main__":
    unittest.main()
