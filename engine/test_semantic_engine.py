import unittest

import glyph_vectors
import semantic_engine


class SemanticEngineTest(unittest.TestCase):
    def test_pilot_assets_keep_declared_anatomy_at_every_lod(self):
        models = semantic_engine.build_pilot_models()
        self.assertEqual(set(models), {"near", "mid", "far"})
        for lod, species in models.items():
            for name, asset in species.items():
                declared = {part["id"] for part in asset.document["parts"]}
                used = {glyph.part for glyph in asset.entity.glyphs}
                self.assertTrue(used)
                self.assertLessEqual(used, declared, (lod, name))
                self.assertTrue(all(glyph.weights for glyph in asset.entity.glyphs))
                self.assertEqual(asset.document["canvas"]["width"],
                                 semantic_engine.LODS[lod][0])
                glyph_vectors._validate_entity(asset.entity)

    def test_species_identity_is_encoded_as_parts_not_characters(self):
        required = {
            "shark": {"dorsal-fin", "tail-fin", "eye"},
            "anglerfish": {"lure-stalk", "lure-bulb", "jaw", "teeth"},
            "lionfish": {"venom-spines", "pectoral-fan"},
            "puffer": {"spikes", "mouth"},
            "octopus": {"arm-0", "arm-7", "eye-left", "eye-right"},
            "oarfish": {"dorsal-crest", "tail-fin"},
        }
        for species, parts in required.items():
            asset = semantic_engine.build_species(species, "far")
            present = {glyph.part for glyph in asset.entity.glyphs}
            self.assertTrue(parts <= present, (species, parts - present))

    def test_compiled_semantics_are_serializable_and_queryable(self):
        asset = semantic_engine.build_species("anglerfish", "mid")
        document = asset.document
        self.assertEqual(document["format"], semantic_engine.ASSET_FORMAT)
        self.assertIn("lure-bulb", {part["id"] for part in document["parts"]})
        self.assertEqual(
            document["composition"]["locomotion"],
            ["drift", "lunge"],
        )

    def test_near_mid_far_keep_decreasing_output_size(self):
        sizes = [
            (semantic_engine.LODS[lod][0], semantic_engine.LODS[lod][1])
            for lod in ("near", "mid", "far")
        ]
        self.assertEqual(sizes, [(120, 38), (60, 19), (30, 10)])


if __name__ == "__main__":
    unittest.main()
