import copy
import unittest

import semantic_identity
import semantic_volume


class SemanticIdentityTest(unittest.TestCase):
    def test_identity_report_contains_expert_measurements(self):
        asset = semantic_volume.build_species("anglerfish", "near")
        report = asset.document["identity_gate"]
        measurements = report["measurements"]
        self.assertGreater(measurements["lure-stalk.up_over_body"], 0.20)
        self.assertGreater(measurements["jaw.down_over_body"], 0.04)
        self.assertGreaterEqual(measurements["teeth_count"], 6)
        self.assertTrue(report["passed"])

    def test_gate_rejects_a_semantically_damaged_species(self):
        asset = semantic_volume.build_species("puffer", "mid")
        damaged = copy.deepcopy(asset)
        damaged.document["semantic_graph"]["parts"] = [
            part for part in damaged.document["semantic_graph"]["parts"]
            if part["id"] != "mouth"
        ]
        report = semantic_identity.evaluate(damaged)
        self.assertFalse(report["passed"])
        self.assertIn("mouth", report["missing_parts"])


if __name__ == "__main__":
    unittest.main()
