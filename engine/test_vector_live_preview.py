import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import aquarium_scene  # noqa: E402
import glyph_vectors  # noqa: E402
import vector_live_preview  # noqa: E402


class VectorLivePreviewTest(unittest.TestCase):
    def test_selected_cells_are_authored_directly_into_ascii_grid(self):
        grid = aquarium_scene.CompactGrid(8, 4)
        count = vector_live_preview.compose_cells(grid, (
            (2, 1, -8.0, "A", "#336699", 128),
        ))
        self.assertEqual(count, 1)
        self.assertEqual(grid.get(2, 1), "A")
        self.assertEqual(grid.get_color(2, 1), 0x996633)
        self.assertEqual(grid._alpha[1 * grid.cols + 2], 128)

    def test_animation_cells_change_without_an_image_intermediary(self):
        source = vector_live_preview.ColossalSquidLive(96, 40, "cpu")
        first = source.cells(0.0)
        second = source.cells(0.8)
        self.assertTrue(first)
        self.assertTrue(second)
        self.assertNotEqual(
            {(cell[0], cell[1], cell[3]) for cell in first},
            {(cell[0], cell[1], cell[3]) for cell in second},
        )

    def test_live_preview_defaults_to_v1_without_a_front_on_collapse(self):
        source = vector_live_preview.ColossalSquidLive(263, 73, "cpu")
        self.assertTrue(source.v1)
        for timestamp in (0, 5, 10, 15, 20, 25, 30):
            yaw = source.pose(timestamp)["rotation"][1]
            self.assertLessEqual(abs(yaw), 0.9)

    def test_engine_hole_repair_keeps_silhouette_open(self):
        ring = [
            (x, y, 1.0, "#ffffff", "#ff0000", 255)
            for y in range(5)
            for x in range(5)
            if x in (0, 4) or y in (0, 4)
        ]
        repaired = glyph_vectors._repair_cell_trace(ring, 5, 5)
        positions = {(cell[0], cell[1]) for cell in repaired}
        self.assertEqual(positions, {(x, y) for y in range(5) for x in range(5)})

    def test_colossal_components_keep_limbs_out_of_body_ink_mapping(self):
        source = vector_live_preview.ColossalSquidLive(263, 73, "cpu")
        components = glyph_vectors.entity_component_ids(source.entity)
        inkable = glyph_vectors.entity_component_inkable(source.entity)
        self.assertGreaterEqual(len(set(components)), 12)
        self.assertIn("body", components)
        self.assertTrue(any(name.startswith("arm-") for name in components))
        body_index = components.index("body")
        arm_index = next(
            index for index, name in enumerate(components)
            if name.startswith("arm-")
        )
        self.assertTrue(inkable[body_index])
        self.assertFalse(inkable[arm_index])


if __name__ == "__main__":
    unittest.main()
