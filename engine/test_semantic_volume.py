import math
import unittest
from collections import Counter

import glyph_vectors
import semantic_volume


class SemanticVolumeTest(unittest.TestCase):
    def test_all_pilot_volumes_have_closed_surface_and_semantic_parts(self):
        models = semantic_volume.build_pilot_models()
        for lod, species in models.items():
            for name, asset in species.items():
                entity = asset.entity
                self.assertTrue(entity.glyphs)
                self.assertEqual(entity.bones[0].identifier, "body")
                self.assertTrue({glyph.part for glyph in entity.glyphs})
                self.assertTrue(all(glyph.weights for glyph in entity.glyphs))
                self.assertTrue(any(glyph.position[2] > 0 for glyph in entity.glyphs))
                self.assertTrue(any(glyph.position[2] < 0 for glyph in entity.glyphs))
                for glyph in entity.glyphs[::37]:
                    self.assertAlmostEqual(math.hypot(*glyph.normal), 1.0, places=5)
                glyph_vectors._validate_entity(entity)
                self.assertEqual(asset.document["format"], semantic_volume.FORMAT)

    def test_body_surfaces_use_squid_grade_dense_glyph_bands(self):
        for species in semantic_volume.BUILDERS:
            entity = semantic_volume.build_species(species, "near").entity
            primary = (
                "bell" if species == "jellyfish"
                else "body"
            )
            surface = [glyph for glyph in entity.glyphs
                       if glyph.part in {primary, "head"}]
            counts = Counter(glyph.char for glyph in surface)
            dense = sum(counts[char] for char in "█▓▒░")
            self.assertGreater(dense / len(surface), 0.70, species)

    def test_species_specific_appendages_are_not_posthoc_character_edits(self):
        required = {
            "shark": {"dorsal-fin", "tail-fin", "eye"},
            "anglerfish": {
                "jaw", "tooth-0", "lure-stalk", "lure-bulb", "eye",
            },
            "lionfish": {"spine-0", "spine-15", "pectoral-fan", "eye"},
            "puffer": {"spike-0", "spike-19", "eye"},
            "octopus": {"arm-0", "arm-7", "eye-left", "eye-right"},
            "oarfish": {"dorsal-crest", "tail-fin", "eye"},
            "jellyfish": {
                "bell", "inner-bell", "tentacle-0", "tentacle-7",
                "oral-arm-0",
            },
            "ray": {
                "wing-left", "wing-right", "tail",
                "cephalic-fin-left", "cephalic-fin-right",
                "eye-left", "eye-right",
            },
            "tuna": {
                "tail-fin", "dorsal-fin", "anal-fin",
                "finlet-top", "finlet-bottom", "lateral-line", "eye",
            },
            "grouper": {
                "jaw", "mouth", "dorsal-fin", "spots", "gill", "eye",
            },
            "angel": {
                "dorsal-fin", "anal-fin", "pelvic-fin",
                "body-bands", "eye",
            },
            "mandarin": {
                "pectoral-fan", "dorsal-ray-0", "dorsal-ray-5",
                "warning-bands", "turquoise-spots", "eye",
            },
        }
        for species, expected in required.items():
            entity = semantic_volume.build_species(species, "far").entity
            present = {glyph.part for glyph in entity.glyphs}
            self.assertTrue(expected <= present, (species, expected - present))

    def test_every_lod_passes_its_species_identity_gate(self):
        for lod, species in semantic_volume.build_pilot_models().items():
            for name, asset in species.items():
                report = asset.document["identity_gate"]
                self.assertTrue(report["passed"], (lod, name, report))
                self.assertEqual(report["format"], "semantic-identity/1")
                self.assertTrue(report["checks"])

    def test_dense_surface_does_not_use_solid_full_block(self):
        for species in semantic_volume.BUILDERS:
            entity = semantic_volume.build_species(species, "near").entity
            self.assertNotIn("█", {glyph.char for glyph in entity.glyphs}, species)


if __name__ == "__main__":
    unittest.main()
