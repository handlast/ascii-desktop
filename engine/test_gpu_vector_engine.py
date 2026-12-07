import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import glyph_vectors  # noqa: E402
import gpu_vector_engine  # noqa: E402


AVAILABLE, REASON = gpu_vector_engine.availability()


@unittest.skipUnless(AVAILABLE, f"GPU backend unavailable: {REASON}")
class GpuVectorEngineTest(unittest.TestCase):
    def setUp(self):
        self.engine = gpu_vector_engine.GpuVectorEngine(40, 24)

    def tearDown(self):
        self.engine.close()

    def test_selected_cells_match_cpu_source_glyphs(self):
        far = glyph_vectors.VectorEntity(
            identifier="far",
            name="far",
            kind="test",
            material="test",
            glyphs=(glyph_vectors.GlyphVector(
                (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), "F", "#336699"
            ),),
        )
        near = glyph_vectors.VectorEntity(
            identifier="near",
            name="near",
            kind="test",
            material="test",
            glyphs=(glyph_vectors.GlyphVector(
                (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), "N", "#ffaa44"
            ),),
        )
        poses = {
            "far": {"anchor": [20.0, 12.0, 0.0], "scale": [1, 1, 1]},
            "near": {"anchor": [20.0, 12.0, 2.0], "scale": [1, 1, 1]},
        }
        self.engine.prepare((far, near))
        frame = self.engine.render(poses, cells=True)
        self.assertEqual(len(frame.cells), 1)
        self.assertEqual(frame.cells[0].char, "N")
        self.assertEqual(frame.cells[0].entity_id, "near")

    def test_splat_and_source_index_match_cpu_cell_count(self):
        entity = glyph_vectors.VectorEntity(
            identifier="splat",
            name="splat",
            kind="test",
            material="test",
            glyphs=(glyph_vectors.GlyphVector(
                (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), "#", "#60d8ff"
            ),),
            splat_radius=1,
        )
        pose = {"anchor": [20.0, 12.0, 0.0], "scale": [1, 1, 1]}
        self.engine.prepare((entity,))
        frame = self.engine.render({"splat": pose}, cells=True)
        cpu = glyph_vectors.render_frame(
            (entity,), {"splat": pose}, 40, 24, cells_only=True
        )
        self.assertEqual(len(frame.cells), len(cpu["trace"]))
        self.assertEqual(
            {(cell.x, cell.y) for cell in frame.cells},
            {(cell[0], cell[1]) for cell in cpu["trace"]},
        )
        self.assertTrue(all(cell.glyph_index == 0 for cell in frame.cells))

    def test_semantic_material_shade_darkens_gpu_color(self):
        entity = glyph_vectors.VectorEntity(
            identifier="material",
            name="material",
            kind="test",
            material="test",
            glyphs=(glyph_vectors.GlyphVector(
                (0.0, 0.0, 0.0),
                (0.0, 0.0, 1.0),
                "#",
                "#ffffff",
                part="dragon-armor-left",
            ),),
        )
        pose = {"anchor": [20.0, 12.0, 0.0], "scale": [1, 1, 1]}
        self.engine.prepare((entity,))
        styled = self.engine.render({"material": pose}, cells=True).cells[0]
        plain_engine = gpu_vector_engine.GpuVectorEngine(40, 24)
        try:
            plain_engine.prepare((
                glyph_vectors.VectorEntity(
                    identifier="material",
                    name="material",
                    kind="test",
                    material="test",
                    glyphs=(glyph_vectors.GlyphVector(
                        (0.0, 0.0, 0.0),
                        (0.0, 0.0, 1.0),
                        "#",
                        "#ffffff",
                    ),),
                ),
            ))
            plain = plain_engine.render(
                {"material": pose},
                cells=True,
            ).cells[0]
        finally:
            plain_engine.close()
        self.assertLess(
            int(styled.color[1:3], 16),
            int(plain.color[1:3], 16),
        )

    def test_far_surface_depth_does_not_collapse_at_depth_clamp(self):
        front = glyph_vectors.GlyphVector(
            (0.0, 0.0, 35.0), (0.0, 0.0, 1.0), "F", "#ffffff"
        )
        back = glyph_vectors.GlyphVector(
            (0.0, 0.0, 32.0), (0.0, 0.0, 1.0), "B", "#8899aa"
        )
        entity = glyph_vectors.VectorEntity(
            identifier="far-depth",
            name="far-depth",
            kind="test",
            material="test",
            glyphs=(front, back),
        )
        pose = {"anchor": [20.0, 12.0, 0.0], "scale": [1, 1, 1]}
        self.engine.prepare((entity,))
        gpu = self.engine.render({"far-depth": pose}, cells=True).cells[0]
        cpu = glyph_vectors.render_frame(
            (entity,), {"far-depth": pose}, 40, 24, cells_only=True
        )["trace"][0]
        self.assertEqual(gpu.char, "F")
        self.assertEqual(gpu.char, cpu[3])

    def test_image_uses_the_same_cell_selection(self):
        entity = glyph_vectors.VectorEntity(
            identifier="color",
            name="color",
            kind="test",
            material="test",
            glyphs=(glyph_vectors.GlyphVector(
                (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), "█", "#ff4040"
            ),),
        )
        pose = {"anchor": [20.0, 12.0, 0.0], "scale": [10, 10, 10]}
        self.engine.prepare((entity,))
        frame = self.engine.render({"color": pose}, image=True, cells=True)
        self.assertIsNotNone(frame.image)
        self.assertEqual(frame.image.size, (240, 288))
        self.assertEqual(len(frame.cells), 1)

    def test_compact_cell_batch_matches_selected_cells(self):
        entity = glyph_vectors.VectorEntity(
            identifier="batch",
            name="batch",
            kind="test",
            material="test",
            glyphs=(
                glyph_vectors.GlyphVector(
                    (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), "A", "#ff4040"
                ),
                glyph_vectors.GlyphVector(
                    (4.0, 0.0, 2.0), (0.0, 0.0, 1.0), "B", "#44ff88"
                ),
            ),
        )
        pose = {"anchor": [20.0, 12.0, 0.0], "scale": [2, 2, 2]}
        self.engine.prepare((entity,))
        normal = self.engine.render({"batch": pose}, cells=True)
        compact = self.engine.render({"batch": pose}, cell_batch=True).cell_batch
        self.assertEqual(
            {(cell.x, cell.y, cell.char) for cell in normal.cells},
            {
                (x, y, self.engine.glyph_chars[index])
                for x, y, index in zip(
                    compact.xs.tolist(),
                    compact.ys.tolist(),
                    compact.glyph_indexes.tolist(),
                )
            },
        )

    def test_detail_coverage_closes_multicell_holes_on_gpu(self):
        glyphs = tuple(
            glyph_vectors.GlyphVector(
                (x, -y * 2.1, 0.0),
                (0.0, 0.0, 1.0),
                "░",
                "#ffffff",
            )
            for y in range(5)
            for x in range(5)
            if x in (0, 4) or y in (0, 4)
        )
        entity = glyph_vectors.VectorEntity(
            identifier="detail-hole",
            name="detail-hole",
            kind="test",
            material="test",
            glyphs=glyphs,
            splat_radius=1,
        )
        pose = {"anchor": [5.0, 4.0, 0.0], "scale": [1, 1, 1]}
        engine = gpu_vector_engine.GpuVectorEngine(12, 10, coverage="detail")
        try:
            engine.prepare((entity,))
            glyph_chars = engine.glyph_chars
            batch = engine.render({"detail-hole": pose}, cell_batch=True).cell_batch
        finally:
            engine.close()
        positions = {
            (x, y)
            for x, y in zip(batch.xs.tolist(), batch.ys.tolist())
        }
        gpu_chars = {
            (x, y): glyph_chars[index]
            for x, y, index in zip(
                batch.xs.tolist(),
                batch.ys.tolist(),
                batch.glyph_indexes.tolist(),
            )
        }
        self.assertEqual(
            positions,
            {(x, y) for y in range(4, 9) for x in range(5, 10)},
        )
        cpu_chars = {
            (cell[0], cell[1]): cell[3]
            for cell in glyph_vectors.render_frame(
                (entity,),
                {"detail-hole": pose},
                12,
                10,
                cells_only=True,
                coverage="detail",
            )["trace"]
        }
        self.assertEqual(positions, set(cpu_chars))
        self.assertEqual(gpu_chars, cpu_chars)
        self.assertEqual(gpu_chars[(7, 6)], "▓")

    def test_glyph_hold_suppresses_single_frame_depth_flips(self):
        def entity(identifier, char):
            return glyph_vectors.VectorEntity(
                identifier=identifier,
                name=identifier,
                kind="test",
                material="test",
                glyphs=(glyph_vectors.GlyphVector(
                    (0.0, 0.0, 0.0),
                    (0.0, 0.0, 1.0),
                    char,
                    "#ff8844",
                ),),
            )

        engine = gpu_vector_engine.GpuVectorEngine(
            40,
            24,
            glyph_hold_frames=2,
            component_hold_frames=2,
        )
        try:
            engine.prepare((entity("a", "A"), entity("b", "B")))

            def selected(a_z, b_z):
                batch = engine.render(
                    {
                        "a": {"anchor": [20, 12, a_z], "scale": [1, 1, 1]},
                        "b": {"anchor": [20, 12, b_z], "scale": [1, 1, 1]},
                    },
                    cell_batch=True,
                ).cell_batch
                return (
                    engine.glyph_chars[int(batch.glyph_indexes[0])],
                    int(batch.component_indexes[0]),
                )

            first = selected(0, 2)
            held = selected(2, 0)
            changed = selected(2, 0)
            self.assertEqual(first[0], "B")
            self.assertEqual(held, first)
            self.assertEqual(changed[0], "A")
            self.assertNotEqual(changed[1], first[1])
        finally:
            engine.close()

    def test_temporal_smoothing_limits_abrupt_color_change(self):
        def entity(identifier, color):
            return glyph_vectors.VectorEntity(
                identifier=identifier,
                name=identifier,
                kind="test",
                material="test",
                glyphs=(glyph_vectors.GlyphVector(
                    (0.0, 0.0, 0.0),
                    (0.0, 0.0, 1.0),
                    "X",
                    color,
                ),),
            )

        engine = gpu_vector_engine.GpuVectorEngine(
            40,
            24,
            temporal_smoothing=0.90,
        )
        try:
            engine.prepare((
                entity("red", "#ff0000"),
                entity("blue", "#0000ff"),
            ))

            def render(a_z, b_z):
                batch = engine.render(
                    {
                        "red": {"anchor": [20, 12, a_z], "scale": [1, 1, 1]},
                        "blue": {"anchor": [20, 12, b_z], "scale": [1, 1, 1]},
                    },
                    cell_batch=True,
                ).cell_batch
                return int(batch.colors[0])

            first = render(0, 2)
            second = render(2, 0)
            self.assertNotEqual(first, second)
            self.assertNotEqual(second, 0x00FF0000)
            self.assertNotEqual(second, 0x000000FF)
        finally:
            engine.close()

    def test_preview_saves_metadata_and_opens_the_image(self):
        entity = glyph_vectors.VectorEntity(
            identifier="preview",
            name="preview",
            kind="test",
            material="test",
            glyphs=(glyph_vectors.GlyphVector(
                (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), "P", "#60d8ff"
            ),),
        )
        pose = {"anchor": [20.0, 12.0, 0.0], "scale": [1, 1, 1]}
        self.engine.prepare((entity,))
        with tempfile.TemporaryDirectory() as directory:
            target = os.path.join(directory, "preview.png")
            with patch.object(gpu_vector_engine.os, "startfile") as opener:
                frame = self.engine.preview(
                    {"preview": pose},
                    target,
                    open_file=True,
                )
            opener.assert_called_once_with(str(frame.image_path))
            self.assertTrue(frame.image_path.is_file())
            metadata = json.loads(frame.metadata_path.read_text(
                encoding="utf-8"
            ))
            self.assertEqual(metadata["source_entities"][0]["id"], "preview")
            self.assertEqual(metadata["selected_cells"], len(frame.cells))


if __name__ == "__main__":
    unittest.main()
