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

    def test_desktop_pointer_tracks_down_move_and_up_after_origin_on_desktop(self):
        position = [120, 240]

        def cursor_position(reference):
            reference._obj.x, reference._obj.y = position
            return 1

        desktop._last_pointer_down = False
        desktop._pointer_origin_ok = False
        desktop._last_pointer_point = None
        with mock.patch.object(desktop, "GetAsyncKeyState", return_value=0x8000), \
                mock.patch.object(desktop, "GetCursorPos", side_effect=cursor_position), \
                mock.patch.object(desktop, "WindowFromPoint", return_value=123), \
                mock.patch.object(desktop, "class_name", return_value="SysListView32"):
            self.assertEqual(
                desktop.poll_desktop_pointer(),
                {"action": "down", "x": 120, "y": 240},
            )
            self.assertIsNone(desktop.poll_desktop_pointer())
            position[:] = [150, 270]
            self.assertEqual(
                desktop.poll_desktop_pointer(),
                {"action": "move", "x": 150, "y": 270},
            )
        with mock.patch.object(desktop, "GetAsyncKeyState", return_value=0), \
                mock.patch.object(desktop, "GetCursorPos", side_effect=cursor_position):
            self.assertEqual(
                desktop.poll_desktop_pointer(),
                {"action": "up", "x": 150, "y": 270},
            )
            self.assertIsNone(desktop.poll_desktop_pointer())

    def test_preview_surface_is_hit_testable_and_queues_pointer_events(self):
        surface = object.__new__(desktop.Surface)
        surface.preview = True
        surface.pointer_events = []
        surface.cell_at = lambda x, y: (x // 10, y // 20)
        lp = (40 << 16) | 120
        with mock.patch.object(desktop, "SetCapture") as capture, \
                mock.patch.object(desktop, "ReleaseCapture") as release, \
                mock.patch.object(
                    desktop, "DefWindowProcW", return_value=1
                ) as default, \
                mock.patch.object(
                    desktop, "ScreenToClient", return_value=1
                ):
            self.assertEqual(surface.on_message(
                1, desktop.WM_NCHITTEST, 0, 0
            ), 1)
            default.assert_called_once_with(
                1, desktop.WM_NCHITTEST, 0, 0
            )
            self.assertEqual(surface.on_message(
                1, desktop.WM_LBUTTONDOWN, 0, lp
            ), 0)
            surface.on_message(1, desktop.WM_MOUSEMOVE, desktop.MK_LBUTTON, lp)
            surface.on_message(1, desktop.WM_LBUTTONUP, 0, lp)
            surface.on_message(
                1,
                desktop.WM_MOUSEWHEEL,
                120 << 16,
                lp,
            )
            capture.assert_called_once_with(1)
            release.assert_called_once_with()
        self.assertEqual(
            surface.take_pointer_events(),
            [
                ("down", 120, 40, (12, 2)),
                ("move", 120, 40, (12, 2)),
                ("up", 120, 40, (12, 2)),
                ("zoom_in", 120, 40, (12, 2)),
            ],
        )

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
