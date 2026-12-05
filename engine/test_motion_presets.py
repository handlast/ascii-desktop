import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import glyph_vectors as gv  # noqa: E402
import motion_presets  # noqa: E402


class MotionPresetTest(unittest.TestCase):
    def test_diagonal_legs_keep_their_distinct_phase(self):
        preset = motion_presets.gait({
            "front-left": 0.0,
            "back-right": 0.0,
            "front-right": math.pi,
            "back-left": math.pi,
        }, omega=3.0, swing=0.4, body_bob=0.3)
        pose = gv.sample_motion(preset, 0.25)
        self.assertAlmostEqual(pose["bones"]["front-left"][2],
                               pose["bones"]["back-right"][2])
        self.assertAlmostEqual(pose["bones"]["front-right"][2],
                               pose["bones"]["back-left"][2])
        self.assertAlmostEqual(
            pose["bones"]["front-left"][2],
            -pose["bones"]["front-right"][2],
        )

    def test_tail_wave_delays_each_bone_along_the_chain(self):
        preset = motion_presets.tail_wave(
            ("tail-0", "tail-1", "tail-2"),
            omega=2.0,
            phase_step=0.5,
        )
        pose = gv.sample_motion(preset, 0.3)
        values = [pose["bones"][name][2] for name in ("tail-0", "tail-1", "tail-2")]
        self.assertEqual(len(set(round(value, 6) for value in values)), 3)

    def test_flip_is_one_continuous_rotation(self):
        preset = motion_presets.flip(period=2.0)
        self.assertAlmostEqual(
            gv.sample_motion(preset, 0.5)["rotation"][0],
            math.pi / 2,
        )
        self.assertAlmostEqual(
            gv.sample_motion(preset, 1.0)["rotation"][0],
            math.pi,
        )

    def test_presets_combine_without_overwriting_base_pose(self):
        walk = motion_presets.gait({"leg": 0}, omega=2)
        tail = motion_presets.tail_wave(("tail",), omega=2)
        combined = motion_presets.combine(
            motion_presets.motion({"anchor": [10, 20, 0]}),
            walk,
            tail,
        )
        self.assertEqual(combined["base_pose"]["anchor"], [10, 20, 0])
        self.assertEqual(len(combined["tracks"]), len(walk["tracks"]) + 1)


if __name__ == "__main__":
    unittest.main()
