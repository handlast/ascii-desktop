import math
import unittest

import glyph_vectors
import semantic_composition
import semantic_volume
import world_rules


class SemanticCompositionTest(unittest.TestCase):
    def test_every_volume_exposes_queryable_parts_sockets_and_actions(self):
        for species in semantic_volume.BUILDERS:
            asset = semantic_volume.build_species(species, "near")
            graph = asset.document["semantic_graph"]
            self.assertEqual(graph["format"], semantic_composition.PROTOCOL)
            self.assertIn("normal", graph["glyph_fields"])
            self.assertTrue(graph["parts"])
            self.assertEqual(graph["sockets"][0]["id"], "root")
            self.assertTrue(graph["actions"])
            semantic_composition.validate_document(asset.entity, graph)

    def test_one_glyph_resolves_to_part_material_char_class_and_bones(self):
        asset = semantic_volume.build_species("anglerfish", "near")
        graph = asset.document["semantic_graph"]
        index = next(
            index for index, glyph in enumerate(asset.entity.glyphs)
            if glyph.part == "eye"
        )
        description = semantic_composition.describe_glyph(
            asset.entity, graph, index
        )
        self.assertEqual(description["part"]["role"], "sensor")
        self.assertEqual(description["character_class"], "sensor")
        self.assertEqual(sum(value for _, value in description["weights"]), 1.0)
        self.assertIn("focal-point", description["character_affordances"])
        self.assertIn("perception", description["part_affordances"])
        self.assertTrue(
            {"forward", "front"}.intersection(description["surface_direction"])
        )
        self.assertIn("swim", {
            action["id"] for action in description["affected_actions"]
        })
        self.assertIn("nearest_socket", description["attachment"])
        self.assertEqual(set(description["fields"]), {
            "position", "normal", "char", "color", "alpha", "weights", "part"
        })

    def test_declared_actions_compile_to_deterministic_pose_tracks(self):
        asset = semantic_volume.build_species("shark", "near")
        graph = asset.document["semantic_graph"]
        pose = semantic_composition.sample_actions(
            asset.entity, graph, ["swim", "float"], 0.75
        )
        self.assertTrue(pose["bones"])
        self.assertNotEqual(pose["anchor"][1], 0.0)
        self.assertTrue(all(math.isfinite(value)
                            for angles in pose["bones"].values()
                            for value in angles))
        with self.assertRaises(ValueError):
            semantic_composition.sample_actions(
                asset.entity, graph, ["not-an-action"], 1.0
            )

    def test_swim_uses_a_tail_weighted_body_wave(self):
        asset = semantic_volume.build_species("shark", "near")
        graph = asset.document["semantic_graph"]
        swim = next(
            action for action in graph["actions"] if action["id"] == "swim"
        )
        tracks = semantic_composition._action_tracks(
            swim,
            {"amplitude": 0.20, "phase_step": 0.0},
        )
        amplitudes = [track["amplitude"] for track in tracks]
        self.assertLess(amplitudes[0], amplitudes[-1] * 0.30)
        self.assertAlmostEqual(amplitudes[-1], 0.20)

    def test_spine_chain_runs_from_a_stable_head_toward_the_tail(self):
        asset = semantic_volume.build_species("shark", "near")
        body = [
            glyph for glyph in asset.entity.glyphs
            if glyph.part in {"body", "head"}
        ]
        head = max(body, key=lambda glyph: glyph.position[0])
        tail = min(body, key=lambda glyph: glyph.position[0])
        self.assertEqual(semantic_composition._nearest_bone(head), "spine-0")
        self.assertEqual(semantic_composition._nearest_bone(tail), "spine-5")

    def test_attachment_preserves_semantics_and_renders(self):
        base = semantic_volume.build_species("shark", "near")
        attachment = semantic_volume.build_species("puffer", "far")
        result = semantic_composition.compose(
            base.entity,
            base.document["semantic_graph"],
            attachment.entity,
            attachment.document["semantic_graph"],
            "dorsal",
            scale=0.12,
            identifier="beacon",
        )
        self.assertEqual(
            len(result.entity.glyphs),
            len(base.entity.glyphs) + len(attachment.entity.glyphs),
        )
        self.assertIn(
            "beacon/body",
            {part["id"] for part in result.document["parts"]},
        )
        glyph_vectors._validate_entity(result.entity)
        frame = glyph_vectors.render_frame(
            (result.entity,),
            {result.entity.identifier: {"anchor": (80, 35, 0)}},
            160,
            70,
        )
        self.assertTrue(frame["trace"])

    def test_all_world_categories_share_the_same_query_contract(self):
        objects = world_rules.build_world_objects()
        actions = {
            item.entity.identifier: {
                action["id"] for action in item.semantic_document()["actions"]
            }
            for item in objects
        }
        self.assertIn("rotate", actions["abyssal-submersible"])
        self.assertIn("counter-rotate", actions["ancient-demon-seal"])
        self.assertIn("limb-wave", actions["escaping-gear-imp"])

    def test_composed_machine_keeps_attached_magic_actions_and_bones(self):
        machine = world_rules.build_submersible()
        seal = world_rules.build_seal_array()
        result = semantic_composition.compose(
            machine.entity,
            machine.semantic_document(),
            seal.entity,
            seal.semantic_document(),
            "dorsal",
            scale=0.24,
            identifier="seal-drive",
        )
        counter = next(
            action for action in result.document["actions"]
            if action["id"] == "counter-rotate"
        )
        self.assertEqual(
            set(counter["bones"]),
            {"seal-drive/outer", "seal-drive/inner"},
        )

    def test_catalog_covers_all_engine_assets_and_six_categories(self):
        result = semantic_composition.catalog()
        self.assertEqual(result["format"], "semantic-catalog/1")
        self.assertEqual(result["count"], 119)
        self.assertEqual(
            {item["category"] for item in result["assets"]},
            {"animal", "plant", "building", "machine", "magic", "artifact"},
        )
        self.assertTrue(all(item["parts"] for item in result["assets"]))
        self.assertTrue(all(item["sockets"] for item in result["assets"]))


if __name__ == "__main__":
    unittest.main()
