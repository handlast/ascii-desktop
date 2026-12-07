import json
import os
import sys
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent
sys.path.insert(0, os.fspath(HERE))

import glyph_vectors as gv  # noqa: E402
import model_fidelity  # noqa: E402
import semantic_composition  # noqa: E402
import semantic_plan  # noqa: E402


class ModelFidelityTest(unittest.TestCase):
    def setUp(self):
        plan_path = (
            HERE / "examples" / "semantic-plan" / "interactive-rabbit.json"
        )
        self.rabbit = semantic_plan.compile_plan(json.loads(
            plan_path.read_text(encoding="utf-8")
        ))
        self.edit = json.loads((
            HERE / "examples" / "component-edits" / "rabbit-ears-volume.json"
        ).read_text(encoding="utf-8"))

    def test_coarse_and_fine_have_distinct_deterministic_floors(self):
        coarse = model_fidelity.quality_budget("coarse", 0.5)
        fine = model_fidelity.quality_budget("fine", 0.5)
        self.assertLess(coarse["min_glyphs"], fine["min_glyphs"])
        self.assertLess(coarse["min_parts"], fine["min_parts"])
        self.assertLess(coarse["min_bones"], fine["min_bones"])
        self.assertFalse(coarse["reject_critical_billboards"])
        self.assertTrue(fine["reject_critical_billboards"])

    def test_scene_budget_allocator_weights_important_fine_models(self):
        result = model_fidelity.allocate_scene_budgets(
            (
                model_fidelity.FidelityRequest("background", "coarse", 0.2),
                model_fidelity.FidelityRequest("hero", "fine", 1.0),
            ),
            12000,
        )
        budgets = {
            item["object_id"]: item["glyph_budget"]
            for item in result
        }
        self.assertEqual(sum(budgets.values()), 12000)
        self.assertGreater(budgets["hero"], budgets["background"] * 3)

    def test_current_rabbit_passes_coarse_but_is_honestly_rejected_as_fine(self):
        coarse = model_fidelity.audit_model(
            self.rabbit.entity,
            self.rabbit.document,
            tier="coarse",
            importance=0.5,
        )
        fine = model_fidelity.audit_model(
            self.rabbit.entity,
            self.rabbit.document,
            tier="fine",
            importance=0.5,
        )
        self.assertTrue(coarse["passed"])
        self.assertFalse(fine["passed"])
        glyph_floor = next(
            check for check in fine["checks"]
            if check["name"] == "glyph floor"
        )
        self.assertFalse(glyph_floor["pass"])
        self.assertEqual(fine["counts"]["glyphs"], 1566)

    def test_static_coarse_plant_does_not_need_a_motion_action(self):
        plan_path = (
            HERE / "examples" / "semantic-plan" / "interactive-carrot.json"
        )
        carrot = semantic_plan.compile_plan(json.loads(
            plan_path.read_text(encoding="utf-8")
        ))
        report = model_fidelity.audit_model(
            carrot.entity,
            carrot.document,
            tier="coarse",
            importance=0.3,
        )
        self.assertTrue(report["passed"])

    def test_planar_ear_is_detected_as_a_depth_consistency_failure(self):
        glyphs = tuple(
            gv.GlyphVector(
                (x, y, z),
                normal,
                "▒",
                "#cccccc",
                part=part,
            )
            for part, points in (
                (
                    "head",
                    (
                        (0, 0, -1),
                        (1, 0, 1),
                        (0, 1, -1),
                        (0, -1, 1),
                    ),
                ),
                ("ear-left", ((-1, 4, 0), (0, 4, 0), (1, 4, 0))),
            )
            for x, y, z in points
            for normal in [((0, 0, 1) if part == "ear-left" else (0, 0, 1))]
        )
        entity = gv.VectorEntity(
            "planar-rabbit",
            "planar rabbit",
            "animal/rabbit",
            "test",
            glyphs,
            geometry_source="test",
        )
        document = {
            "entity": {"id": entity.identifier},
            "parts": [
                {"id": "head", "role": "head"},
                {"id": "ear-left", "role": "head"},
            ],
            "actions": [{"id": "float"}],
        }
        report = model_fidelity.audit_model(
            entity,
            document,
            tier="fine",
            importance=0.5,
        )
        self.assertIn("ear-left", report["critical_volume_failures"])
        ear = next(
            part for part in report["parts"]
            if part["id"] == "ear-left"
        )
        self.assertEqual(ear["representation"], "billboard")

    def test_component_edit_rotates_complete_ear_groups_and_their_bones(self):
        before_ranges = {
            part["id"]: part["bounds"]
            for part in self.rabbit.document["parts"]
            if part["id"].startswith("ear")
        }
        edited = model_fidelity.apply_component_edit(
            self.rabbit.entity,
            self.rabbit.document,
            self.edit,
        )
        after_parts = {
            part["id"]: part
            for part in edited.semantic["parts"]
        }
        for part_id in (
            "ear-left",
            "ear-inner-left",
            "ear-right",
            "ear-inner-right",
        ):
            self.assertEqual(
                after_parts[part_id]["representation"],
                "volume",
            )
        self.assertNotEqual(
            before_ranges["ear-left"],
            after_parts["ear-left"]["bounds"],
        )
        self.assertEqual(
            set(edited.report["edited_bones"]),
            {"ear-left", "ear-right"},
        )
        gv._validate_entity(edited.entity)

    def test_volume_override_extrudes_a_camera_facing_part(self):
        glyphs = tuple(
            gv.GlyphVector(
                (x, y, z),
                normal,
                "▒",
                color,
                part=part,
            )
            for part, points, color, normal in (
                (
                    "body",
                    ((-1, 0, -1), (1, 0, 1), (0, 1, -1), (0, -1, 1)),
                    "#807060",
                    (0, 0, 1),
                ),
                (
                    "head",
                    ((-1, 3, -1), (1, 3, 1), (0, 4, -1), (0, 2, 1)),
                    "#907f70",
                    (0, 0, 1),
                ),
                (
                    "ear-left",
                    ((-1, 5, 0), (0, 5, 0), (1, 5, 0), (0, 6, 0)),
                    "#b09080",
                    (0, 0, 1),
                ),
            )
            for x, y, z in points
        )
        entity = gv.VectorEntity(
            "volume-edit-rabbit",
            "volume edit rabbit",
            "animal/rabbit",
            "test",
            glyphs,
            geometry_source="test",
        )
        semantic = semantic_composition.describe(
            entity,
            category="animal",
            behavior="idle",
            collision="ellipse",
            parts=(
                {"id": "body", "role": "body", "material": "fur"},
                {"id": "head", "role": "head", "material": "fur"},
                {"id": "ear-left", "role": "head", "material": "fur"},
            ),
        )
        before = next(
            part for part in semantic["parts"]
            if part["id"] == "ear-left"
        )["glyph_count"]
        edited = model_fidelity.apply_component_edit(
            entity,
            semantic,
            {
                "format": model_fidelity.EDIT_FORMAT,
                "target": entity.identifier,
                "parts": {
                    "ear-left": {
                        "representation": "volume",
                        "depth": 1.0,
                    },
                },
            },
        )
        after = next(
            part for part in edited.semantic["parts"]
            if part["id"] == "ear-left"
        )
        self.assertGreater(after["glyph_count"], before)
        self.assertEqual(
            edited.report["extrusions"]["ear-left"]["depth"],
            1.0,
        )
        z_values = [
            glyph.position[2] for glyph in edited.entity.glyphs
            if glyph.part == "ear-left"
        ]
        self.assertGreaterEqual(max(z_values) - min(z_values), 1.0)

    def test_partial_transform_of_shared_ear_bone_is_rejected(self):
        partial = {
            "format": model_fidelity.EDIT_FORMAT,
            "target": self.rabbit.entity.identifier,
            "parts": {
                "ear-left": {
                    "rotation": [0, 0, 0.12],
                },
            },
        }
        with self.assertRaisesRegex(
            model_fidelity.FidelityError,
            "同一骨骼的完整部件组",
        ):
            model_fidelity.apply_component_edit(
                self.rabbit.entity,
                self.rabbit.document,
                partial,
            )


if __name__ == "__main__":
    unittest.main()
