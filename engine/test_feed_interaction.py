import math
import os
import random
import sys
import unittest
from unittest import mock


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import aquarium_scene  # noqa: E402
import desktop  # noqa: E402
import scenes  # noqa: E402


class FeedInteractionTest(unittest.TestCase):
    def setUp(self):
        approved = mock.patch.object(
            aquarium_scene, "load_approved_models", return_value={}
        )
        approved.start()
        self.addCleanup(approved.stop)
        aquarium_scene.configure({
            "fish_species": ["shark"],
            "fish_density": 1.0,
            "fish_near": 1.0,
            "fish_mid": 1.0,
            "fish_far": 1.0,
            "fish_activity": 1.0,
        })

    def test_desktop_click_accepts_bare_desktop_once_per_press(self):
        def cursor_position(reference):
            reference._obj.x = 120
            reference._obj.y = 240
            return 1

        desktop._last_left_down = False
        desktop._left_down_since = None
        with mock.patch.object(desktop, "GetAsyncKeyState", return_value=0x8000), \
                mock.patch.object(desktop, "GetCursorPos", side_effect=cursor_position), \
                mock.patch.object(desktop, "WindowFromPoint", return_value=123), \
                mock.patch.object(desktop, "class_name", return_value="SysListView32"):
            self.assertEqual(desktop.poll_desktop_click(), (120, 240))
            self.assertIsNone(desktop.poll_desktop_click())

        with mock.patch.object(desktop, "GetAsyncKeyState", return_value=0), \
                mock.patch.object(desktop, "GetCursorPos", side_effect=cursor_position), \
                mock.patch.object(desktop, "WindowFromPoint", return_value=123), \
                mock.patch.object(desktop, "class_name", return_value="SysListView32"):
            self.assertIsNone(desktop.poll_desktop_click())

        with mock.patch.object(desktop, "GetAsyncKeyState", return_value=0x0001), \
                mock.patch.object(desktop, "GetCursorPos", side_effect=cursor_position), \
                mock.patch.object(desktop, "WindowFromPoint", return_value=123), \
                mock.patch.object(desktop, "class_name", return_value="SysListView32"):
            self.assertEqual(desktop.poll_desktop_click(), (120, 240))

        with mock.patch.object(desktop, "GetAsyncKeyState", return_value=0), \
                mock.patch.object(desktop, "GetCursorPos", side_effect=cursor_position), \
                mock.patch.object(desktop, "WindowFromPoint", return_value=123), \
                mock.patch.object(desktop, "class_name", return_value="SysListView32"):
            self.assertIsNone(desktop.poll_desktop_click())

        with mock.patch.object(desktop, "GetAsyncKeyState", return_value=0x8000), \
                mock.patch.object(desktop, "GetCursorPos", side_effect=cursor_position), \
                mock.patch.object(desktop, "WindowFromPoint", return_value=456), \
                mock.patch.object(desktop, "class_name", return_value="Chrome_WidgetWin_1"):
            self.assertIsNone(desktop.poll_desktop_click())
        desktop._last_left_down = False
        desktop._left_down_since = None

    def test_nearby_fish_reaches_and_eats_food(self):
        scene = aquarium_scene.SharkAquarium(220, 90, random.Random(11), 2.1)
        fish = scene._spawn("shark", "near", 0)
        fish.update(x=0.50, y=0.50, vx=0.01, vy=0.0, dir=1, phase=0.2)
        scene.fish = [fish]

        fish_x, fish_y = scene._fish_center(fish, 0.0)
        scene.feed(
            round(fish_x + 20),
            round(fish_y + 20),
            now=0.0,
        )
        self.assertEqual(len(scene.food), 6)
        self.assertIn("food_reach", fish)

        eaten_at = None
        max_screen_speed = 0.0
        for step in range(1, 160):
            timestamp = step * 0.05
            scene._update_food(timestamp)
            max_screen_speed = max(
                max_screen_speed,
                math.hypot(fish["vx"] * scene.cols, fish["vy"] * scene.rows),
            )
            if any(item["eaten"] for item in scene.food):
                eaten_at = timestamp
                break

        self.assertIsNotNone(eaten_at)
        self.assertLess(eaten_at, 7.0)
        self.assertLessEqual(max_screen_speed, scene.cols * 0.08)
        self.assertNotIn("food_reach", fish)

    def test_scene_click_hook_dispatches_to_the_active_scene(self):
        scene = aquarium_scene.SharkAquarium(220, 90, random.Random(12), 2.1)
        self.assertTrue(scene.handle_click(110, 40, now=1.0))
        self.assertEqual(len(scene.food), 6)

        class QuietScene(scenes.Scene):
            def frame(self, grid, timestamp, delta):
                pass

        self.assertFalse(
            QuietScene(40, 20, random.Random(13), 2.1).handle_click(10, 10, 1.0)
        )


if __name__ == "__main__":
    unittest.main()
