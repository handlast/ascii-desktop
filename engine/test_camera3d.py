import math
import os
import sys
import unittest


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import camera3d  # noqa: E402
import glyph_vectors  # noqa: E402


class Camera3DTest(unittest.TestCase):
    def test_look_at_target_projects_to_canvas_center(self):
        camera = camera3d.OrbitCamera(distance=80, fov_y=math.radians(45))
        point = camera.project((0, 0, 0), 160, 70, 2.0)
        self.assertAlmostEqual(point[0], 80)
        self.assertAlmostEqual(point[1], 35)
        self.assertAlmostEqual(point[2], -80)

    def test_orbit_changes_eye_and_projection_without_changing_target(self):
        camera = camera3d.OrbitCamera(distance=80)
        before = camera.project((10, 0, 0), 160, 70, 2.0)
        eye_before = camera.eye
        camera.orbit(math.radians(35), math.radians(20))
        after = camera.project((10, 0, 0), 160, 70, 2.0)
        self.assertNotEqual(eye_before, camera.eye)
        self.assertNotEqual(before, after)
        self.assertEqual(camera.target, (0, 0, 0))

    def test_camera_render_uses_perspective_view_rotation(self):
        cube = glyph_vectors.build_cube(resolution=5)
        pose = {
            "anchor": [0, 0, 0],
            "rotation": [0.25, 0.4, 0],
            "scale": [12, 12, 12],
        }
        front = camera3d.OrbitCamera(
            target=(0, 0, 0),
            yaw=0.0,
            pitch=0.18,
            distance=48,
        )
        orbit = camera3d.OrbitCamera(
            target=(0, 0, 0),
            yaw=math.radians(42),
            pitch=math.radians(22),
            distance=48,
        )
        first = glyph_vectors.render_frame(
            (cube,),
            {cube.identifier: pose},
            96,
            48,
            cell_aspect=2.0,
            camera=front,
        )
        second = glyph_vectors.render_frame(
            (cube,),
            {cube.identifier: pose},
            96,
            48,
            cell_aspect=2.0,
            camera=orbit,
        )
        self.assertTrue(first["trace"])
        self.assertTrue(second["trace"])
        self.assertNotEqual(first["ascii"], second["ascii"])
        self.assertNotEqual(
            first["visible_glyphs"][cube.identifier],
            second["visible_glyphs"][cube.identifier],
        )

    def test_projector_reuses_one_view_for_many_points(self):
        camera = camera3d.OrbitCamera(yaw=0.3, pitch=0.2, distance=80)
        project = camera.projector(160, 70, 2.0)
        for point in ((0, 0, 0), (5, -3, 7), (-9, 4, -2)):
            self.assertEqual(project(point), camera.project(point, 160, 70, 2.0))

    def test_zoom_is_bounded_and_changes_distance(self):
        camera = camera3d.OrbitCamera(
            distance=50,
            min_distance=10,
            max_distance=100,
        )
        camera.zoom(100)
        self.assertEqual(camera.distance, 10)
        camera.zoom(-100)
        self.assertEqual(camera.distance, 100)


if __name__ == "__main__":
    unittest.main()
