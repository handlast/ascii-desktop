import os
import sys
import unittest


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import model_fidelity  # noqa: E402
import humanoid_presets  # noqa: E402

try:
    import doctor_doom  # noqa: E402
except ImportError:
    doctor_doom = None


class HumanoidPresetTest(unittest.TestCase):
    def test_male_and_female_share_stable_fine_rig(self):
        male = humanoid_presets.build("male")
        female = humanoid_presets.build("female")
        self.assertEqual(
            {bone.identifier for bone in male.entity.bones},
            {bone.identifier for bone in female.entity.bones},
        )
        self.assertEqual(
            {part["id"] for part in male.document["parts"]},
            {part["id"] for part in female.document["parts"]},
        )
        for asset in (male, female):
            report = model_fidelity.audit_model(
                asset.entity,
                asset.document,
                tier="fine",
                importance=1.0,
            )
            self.assertTrue(report["passed"])
            self.assertGreaterEqual(report["counts"]["glyphs"], 2500)
            self.assertGreaterEqual(report["counts"]["parts"], 12)

    def test_changing_vector_changes_proportions_without_rebuilding_topology(self):
        baseline = humanoid_presets.build("male")
        broad = humanoid_presets.build(
            "male",
            delta={"shoulder": 0.18, "hips": 0.14, "leg_length": 0.12},
        )
        baseline_width = max(
            glyph.position[0] for glyph in baseline.entity.glyphs
        ) - min(glyph.position[0] for glyph in baseline.entity.glyphs)
        broad_width = max(
            glyph.position[0] for glyph in broad.entity.glyphs
        ) - min(glyph.position[0] for glyph in broad.entity.glyphs)
        self.assertGreater(broad_width, baseline_width)
        self.assertEqual(len(baseline.entity.bones), len(broad.entity.bones))
        self.assertEqual(len(baseline.entity.glyphs), len(broad.entity.glyphs))

    def test_invalid_vector_is_rejected(self):
        with self.assertRaises(ValueError):
            humanoid_presets.build("male", delta={"height": 2.0})
        with self.assertRaises(ValueError):
            humanoid_presets.morph_vector("female", [0.1])

    @unittest.skipUnless(doctor_doom, "optional local doctor_doom module is unavailable")
    def test_doctor_doom_is_derived_from_the_standard_mannequin(self):
        preset = doctor_doom.build_doctor_doom()
        parts = {part["id"] for part in preset.asset.document["parts"]}
        self.assertEqual(preset.base_character, "canonical-humanoid-male")
        self.assertEqual(
            {bone.identifier for bone in preset.asset.entity.bones},
            {
                "body", "chest", "head", "arm-left", "forearm-left",
                "arm-right", "forearm-right", "leg-left", "shin-left",
                "leg-right", "shin-right",
            },
        )
        self.assertTrue({
            "head", "chest", "upper-arm-left", "shin-right",
            "doom-hood", "doom-faceplate", "doom-cloak",
            "doom-reactor", "shock-emitter",
        }.issubset(parts))
        report = model_fidelity.audit_model(
            preset.asset.entity,
            preset.asset.document,
            tier="fine",
            importance=1.0,
        )
        self.assertTrue(report["passed"])


if __name__ == "__main__":
    unittest.main()
