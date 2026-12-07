import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import control_panel  # noqa: E402


class ControlPanelTest(unittest.TestCase):
    def test_build_settings_keeps_black_mode_and_updates_fish_controls(self):
        original = {"clock": False, "theme": "old"}
        updated = control_panel.build_settings(
            original, "shark", "aquarium", ["shark", "octopus"],
            1.4, 1.8, 1.0, 0.6, 1.3,
        )
        self.assertEqual(updated["scene"], "shark")
        self.assertEqual(updated["mode"], "dark")
        self.assertEqual(updated["theme"], "aquarium")
        self.assertEqual(updated["fish_species"], ["shark", "octopus"])
        self.assertEqual(updated["fish_near"], 1.8)
        self.assertEqual(original["theme"], "old")


    def test_only_local_scenes_are_available(self):
        import runpy

        app = runpy.run_path(os.path.join(HERE, "ascii_wallpaper.pyw"), run_name="wallpaper_test")
        self.assertEqual(
            set(app["ALL_SCENES"]),
            {
                "shark", "semantic", "diversity", "school", "constructs",
                "magic", "abyss-machine", "magic-caster", "interaction-lab",
                "mythic", "ascll",
            },
        )
        self.assertEqual(app["THEMES"]["aquarium"]["bg"], "#071820")
        self.assertEqual(
            set(app["scenes"].SCENES),
            {
                "shark", "semantic", "diversity", "school", "constructs",
                "magic", "abyss-machine", "magic-caster", "interaction-lab",
                "mythic", "ascll",
            },
        )
        self.assertEqual(set(app["light_scenes"].SCENES), {"ascll"})
        self.assertEqual(set(control_panel.SCENE_LABELS), {"shark", "ascll"})
        instance = app["App"].__new__(app["App"])
        instance.scene_override = None
        instance.cfg = {**app["DEFAULTS"], "scene": "rain"}
        self.assertEqual(instance.scene_name_for(0), "shark")


if __name__ == "__main__":
    unittest.main()
