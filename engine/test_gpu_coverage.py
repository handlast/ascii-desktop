import math
import os
import sys
import unittest

import numpy as np


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gpu_coverage  # noqa: E402
import world_game  # noqa: E402


AVAILABLE, REASON = gpu_coverage.availability()


@unittest.skipUnless(AVAILABLE, f"GPU coverage unavailable: {REASON}")
class GpuCoverageTest(unittest.TestCase):
    def test_dynamic_offsets_are_visible_in_gpu_output(self):
        columns, rows = 64, 36
        camera = world_game.FlyCamera(
            position=(0.0, 0.0, 0.0),
            yaw=0.0,
            pitch=0.0,
            far=100.0,
        )
        eye, forward, right, up = camera.basis()
        positions = np.asarray(((0.0, 0.0, -30.0),), dtype=np.float32)
        offsets = np.asarray(((3.0, 0.0, 0.0),), dtype=np.float32)
        colors = np.asarray((0x0033CCFF,), dtype=np.uint32)
        alphas = np.asarray((255,), dtype=np.uint8)
        chars = np.asarray((ord("@"),), dtype=np.uint32)
        coverage = np.asarray((1.0,), dtype=np.float32)
        parts = np.asarray((world_game.PART_IDS["boss-core"],), dtype=np.uint8)
        focal = rows * 2.0 / (2.0 * math.tan(camera.fov_y * 0.5))

        cpu = world_game._raster_cloud(
            positions,
            np.ones(1, dtype=np.bool_),
            offsets,
            colors,
            alphas,
            chars,
            coverage,
            parts,
            np.asarray(eye, dtype=np.float32),
            np.asarray(forward, dtype=np.float32),
            np.asarray(right, dtype=np.float32),
            np.asarray(up, dtype=np.float32),
            focal,
            columns,
            rows,
            2.0,
            camera.near,
            camera.far,
        )
        gpu = gpu_coverage.GpuCoverageRasterizer(columns, rows)
        try:
            accelerated = gpu.render(
                positions,
                np.ones(1, dtype=np.bool_),
                offsets,
                colors,
                alphas,
                chars,
                coverage,
                parts,
                eye,
                forward,
                right,
                up,
                focal,
                2.0,
                camera.near,
                camera.far,
            )
        finally:
            gpu.close()

        cpu_visible = cpu[0] > -1.0e29
        gpu_visible = accelerated[0] > -1.0e29
        self.assertTrue(cpu_visible.any())
        self.assertLessEqual(
            int(np.count_nonzero(cpu_visible ^ gpu_visible)),
            2,
        )
        common = cpu_visible & gpu_visible
        self.assertTrue(common.any())
        self.assertTrue(np.all(accelerated[2][common] == 255))
        self.assertTrue(np.all(accelerated[3][common] == ord("@")))
        self.assertTrue(
            np.all(
                accelerated[4][common]
                == world_game.PART_IDS["boss-core"]
            )
        )

    def test_transparency_and_static_material_revision(self):
        columns, rows = 64, 36
        camera = world_game.FlyCamera(
            position=(0.0, 0.0, 0.0),
            yaw=0.0,
            pitch=0.0,
            far=100.0,
        )
        eye, forward, right, up = camera.basis()
        focal = rows * 2.0 / (2.0 * math.tan(camera.fov_y * 0.5))
        positions = np.asarray(
            ((0.0, 0.0, -20.0), (0.0, 0.0, -30.0)),
            dtype=np.float32,
        )
        offsets = np.zeros_like(positions)
        colors = np.asarray((0x000000FF, 0x0000FF00), dtype=np.uint32)
        alphas = np.asarray((0, 255), dtype=np.uint8)
        chars = np.asarray((ord("@"), ord("#")), dtype=np.uint32)
        coverage = np.ones(2, dtype=np.float32)
        parts = np.asarray(
            (world_game.PART_IDS["boss-core"],) * 2,
            dtype=np.uint8,
        )
        cpu = world_game._raster_cloud(
            positions,
            np.ones(2, dtype=np.bool_),
            offsets,
            colors,
            alphas,
            chars,
            coverage,
            parts,
            np.asarray(eye, dtype=np.float32),
            np.asarray(forward, dtype=np.float32),
            np.asarray(right, dtype=np.float32),
            np.asarray(up, dtype=np.float32),
            focal,
            columns,
            rows,
            2.0,
            camera.near,
            camera.far,
        )
        center = (rows // 2) * columns + columns // 2
        self.assertEqual(int(cpu[3][center]), ord("#"))
        gpu = gpu_coverage.GpuCoverageRasterizer(columns, rows)
        try:
            accelerated = gpu.render(
                positions,
                np.ones(2, dtype=np.bool_),
                offsets,
                colors,
                alphas,
                chars,
                coverage,
                parts,
                eye,
                forward,
                right,
                up,
                focal,
                2.0,
                camera.near,
                camera.far,
                static_revision=0,
            )
            self.assertEqual(int(accelerated[3][center]), ord("#"))

            alphas[0] = 128
            accelerated = gpu.render(
                positions,
                np.ones(2, dtype=np.bool_),
                offsets,
                colors,
                alphas,
                chars,
                coverage,
                parts,
                eye,
                forward,
                right,
                up,
                focal,
                2.0,
                camera.near,
                camera.far,
                static_revision=1,
            )
            self.assertEqual(int(accelerated[2][center]), 128)
            self.assertEqual(int(accelerated[3][center]), ord("@"))

            colors[0] = 0x00FF0000
            chars[0] = ord("$")
            accelerated = gpu.render(
                positions,
                np.ones(2, dtype=np.bool_),
                offsets,
                colors,
                alphas,
                chars,
                coverage,
                parts,
                eye,
                forward,
                right,
                up,
                focal,
                2.0,
                camera.near,
                camera.far,
                static_revision=2,
            )
            self.assertEqual(int(accelerated[3][center]), ord("$"))
            self.assertEqual(int(accelerated[1][center]), 0x00FF0000)
        finally:
            gpu.close()

    def test_subcell_effect_material_survives_both_backends(self):
        columns, rows = 64, 36
        camera = world_game.FlyCamera(
            position=(0.0, 0.0, 0.0),
            pitch=0.0,
            far=100.0,
        )
        eye, forward, right, up = camera.basis()
        focal = rows * 2.0 / (2.0 * math.tan(camera.fov_y * 0.5))
        positions = np.asarray(((6.0, 0.0, -24.0),), dtype=np.float32)
        offsets = np.zeros_like(positions)
        colors = np.asarray((0x00a0f0ff,), dtype=np.uint32)
        alphas = np.asarray((255,), dtype=np.uint8)
        chars = np.asarray((ord("*"),), dtype=np.uint32)
        coverage = np.asarray((0.22,), dtype=np.float32)
        parts = np.asarray(
            (world_game.MATERIAL_PART_IDS["effect"],),
            dtype=np.uint8,
        )
        cpu = world_game._raster_cloud(
            positions,
            np.ones(1, dtype=np.bool_),
            offsets,
            colors,
            alphas,
            chars,
            coverage,
            parts,
            np.asarray(eye, dtype=np.float32),
            np.asarray(forward, dtype=np.float32),
            np.asarray(right, dtype=np.float32),
            np.asarray(up, dtype=np.float32),
            focal,
            columns,
            rows,
            2.0,
            camera.near,
            camera.far,
        )
        gpu = gpu_coverage.GpuCoverageRasterizer(columns, rows)
        try:
            accelerated = gpu.render(
                positions,
                np.ones(1, dtype=np.bool_),
                offsets,
                colors,
                alphas,
                chars,
                coverage,
                parts,
                eye,
                forward,
                right,
                up,
                focal,
                2.0,
                camera.near,
                camera.far,
            )
        finally:
            gpu.close()

        self.assertTrue(np.any(cpu[0] > -1.0e29))
        self.assertTrue(np.any(accelerated[0] > -1.0e29))


if __name__ == "__main__":
    unittest.main()
