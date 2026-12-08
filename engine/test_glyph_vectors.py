import json
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import glyph_scene_io  # noqa: E402
import glyph_vectors  # noqa: E402
import motion_examples  # noqa: E402


class GlyphVectorTest(unittest.TestCase):
    def test_rocket_track_moves_the_rendered_hull_up_as_a_rigid_body(self):
        document = motion_examples.capture((0, 2))
        before, after = (
            {(cell["x"], cell["y"], cell["glyph_index"], cell["z"])
             for cell in frame["trace"] if cell["entity"] == "rocket"}
            for frame in document["frames"]
        )
        self.assertTrue(before)
        self.assertEqual(after, {(x, y - 14, index, z) for x, y, index, z in before})

    def test_engine_source_round_trip_explains_and_replays_a_wing_tip(self):
        exported = glyph_scene_io.engine_source(motion_examples.capture((0, 1)))
        source = json.loads(json.dumps(exported))
        entities = (motion_examples.build_rocket(), motion_examples.build_bird())
        motions = motion_examples.motions()
        poses = {name: glyph_vectors.sample_motion(motion, 0.25)
                 for name, motion in motions.items()}
        self.assertEqual(
            glyph_scene_io.render_source(source, 0.25),
            glyph_vectors.render_frame(entities, poses, 108, 48),
        )
        index = next(i for i, g in enumerate(entities[1].glyphs)
                     if g.weights == (("wing-+1", 0), ("tip-+1", 1)))
        explanation = glyph_scene_io.describe_glyph(source, "bird", index)
        self.assertEqual(explanation["part"], "wing-+1")
        wing = glyph_scene_io.describe_part(source, "bird", "wing-+1")
        self.assertIn(index, wing["glyph_indices"])
        self.assertEqual(wing["glyph_indices"], [
            i for i, glyph in enumerate(entities[1].glyphs) if glyph.part == "wing-+1"
        ])
        self.assertEqual(explanation["geometry_source"], "motion_examples.build_bird")
        scopes = {tuple(track["target"]): track["scope"] for track in explanation["tracks"]}
        self.assertEqual(scopes[("bones", "tip-+1", 0)], "direct_bone")
        self.assertEqual(scopes[("bones", "wing-+1", 0)], "ancestor_bone")
        self.assertNotIn(("bones", "wing--1", 0), scopes)
        self.assertEqual(scopes[("anchor", 0)], "entity")

    def test_exported_wing_track_can_drive_only_one_wing_between_frames(self):
        document = motion_examples.capture((0, 1), include_trace=False)
        markdown = glyph_vectors.render_markdown(document)
        block = markdown.split("## Motion", 1)[1].split("```json\n", 1)[1]
        exported = json.loads(block.split("\n```", 1)[0])["bird"]
        self.assertEqual(
            glyph_vectors.sample_motion(exported, 0.25),
            glyph_vectors.sample_motion(motion_examples.motions()["bird"], 0.25),
        )
        geometry = markdown.split("### Entity `bird`", 1)[1]
        header = json.loads(geometry.split("```json\n", 1)[1].split("\n```", 1)[0])
        glyph_lines = geometry.split("```jsonl\n", 1)[1].split("\n```", 1)[0].splitlines()
        imported = glyph_vectors.VectorEntity(
            header["id"], header["name"], header["kind"], header["material"],
            tuple(
                glyph_vectors.GlyphVector(
                    tuple(g["p"]), tuple(g["n"]), g["g"], g["c"], g["a"],
                    tuple(tuple(weight) for weight in g.get("w", ())), g.get("part", ""),
                )
                for g in map(json.loads, glyph_lines)
            ),
            bones=tuple(glyph_vectors.Bone(b["id"], b["parent"], tuple(b["rest_joint"]))
                        for b in header["bones"]),
            description=header["description"], splat_radius=header["splat_radius"],
        )
        bird = motion_examples.build_bird()
        pose = {"bird": glyph_vectors.sample_motion(exported, 0.25)}
        self.assertEqual(
            glyph_vectors.render_frame((bird,), pose, 108, 48),
            glyph_vectors.render_frame((imported,), pose, 108, 48),
        )
        exported["tracks"] = [track for track in exported["tracks"]
                              if track["target"][:2] == ["bones", "wing-+1"]]
        pose = glyph_vectors.sample_motion(exported, 0.25)
        bone_poses, rest_joints = glyph_vectors._prepare_bones(bird.bones, pose["bones"])
        for wing, moves in (("wing-+1", True), ("wing--1", False)):
            glyph = next(g for g in bird.glyphs if g.weights
                         and g.weights[0][0] == wing and abs(g.position[2]) > 9)
            position, normal = glyph_vectors._skin_glyph(glyph, bone_poses, rest_joints)
            self.assertEqual(math.dist(position, glyph.position) > 0.1, moves)
            self.assertAlmostEqual(math.hypot(*normal), 1.0)
        self.assertNotEqual(
            glyph_vectors.render_frame((bird,), {"bird": pose}, 108, 48)["ascii"],
            glyph_vectors.render_frame((bird,), {"bird": exported["base_pose"]}, 108, 48)["ascii"],
        )

    def test_motion_round_trip_drives_translation_and_independent_joint(self):
        motion = json.loads(json.dumps({
            "format": glyph_vectors.MOTION_FORMAT,
            "base_pose": {"anchor": [20, 30, 0]},
            "tracks": [
                {"target": ["anchor", 1], "mode": "linear", "rate": -3},
                {"target": ["bones", "wing-l", 2], "mode": "sine",
                 "amplitude": 0.5, "omega": math.pi / 4},
            ],
        }))
        sampled = glyph_vectors.sample_motion(motion, 2)
        self.assertEqual(sampled["anchor"], [20, 24, 0])
        self.assertEqual(sampled["bones"], {"wing-l": [0, 0, 0.5]})
        self.assertEqual(motion["base_pose"]["anchor"], [20, 30, 0])

    def test_cube_keeps_six_faceted_surface_normals(self):
        cube = glyph_vectors.build_cube()
        normals = {
            tuple(round(value, 6) for value in glyph.normal)
            for glyph in cube.glyphs
        }
        self.assertEqual(normals, {
            (-1.0, 0.0, 0.0), (1.0, 0.0, 0.0),
            (0.0, -1.0, 0.0), (0.0, 1.0, 0.0),
            (0.0, 0.0, -1.0), (0.0, 0.0, 1.0),
        })
        self.assertEqual(cube.kind, "hard-surface-object")

    def test_zero_bone_rotation_preserves_bind_geometry(self):
        tentacle = glyph_vectors.build_tentacle()
        poses, rest_joints = glyph_vectors._prepare_bones(tentacle.bones, {})
        for glyph in tentacle.glyphs[::37]:
            position, normal = glyph_vectors._skin_glyph(
                glyph, poses, rest_joints
            )
            for actual, expected in zip(position, glyph.position):
                self.assertAlmostEqual(actual, expected)
            for actual, expected in zip(normal, glyph.normal):
                self.assertAlmostEqual(actual, expected)

        bent, _ = glyph_vectors._prepare_bones(
            tentacle.bones,
            {"bone-4": (0.0, 0.0, math.radians(25))},
        )
        moved, _ = glyph_vectors._skin_glyph(
            tentacle.glyphs[-1], bent, rest_joints
        )
        self.assertGreater(
            math.dist(moved, tentacle.glyphs[-1].position),
            0.2,
        )

    def test_rotation_matrix_reuses_immutable_results_for_equal_angles(self):
        first = glyph_vectors.rotation_matrix([0.1, 0.2, 0.3])
        second = glyph_vectors.rotation_matrix((0.1, 0.2, 0.3))
        other = glyph_vectors.rotation_matrix((0.1, 0.2, 0.31))
        self.assertIs(first, second)
        self.assertIsNot(first, other)

    def test_depth_buffer_keeps_the_nearer_character(self):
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
            "far": {"anchor": [4.0, 3.0, 0.0], "scale": [1.0, 1.0, 1.0]},
            "near": {"anchor": [4.0, 3.0, 2.0], "scale": [1.0, 1.0, 1.0]},
        }
        rendered = glyph_vectors.render_frame((far, near), poses, 9, 7)
        self.assertEqual(rendered["ascii"][3][4], "N")

    def test_vector_demo_is_deterministic_and_lossless(self):
        first = glyph_vectors.capture_demo()
        second = glyph_vectors.capture_demo()
        self.assertEqual(first, second)
        self.assertEqual(first["geometry"]["format"], "glyph-field/1")
        self.assertEqual(len(first["frames"]), 4)
        self.assertEqual(
            {item["kind"] for item in first["geometry"]["entities"]},
            {"hard-surface-object", "soft-body-creature-part"},
        )
        tentacle = next(
            item for item in first["geometry"]["entities"]
            if item["id"] == "v02-tentacle"
        )
        self.assertEqual(len(tentacle["bones"]), 5)
        self.assertTrue(any(len(glyph["weights"]) == 2
                            for glyph in tentacle["glyphs"]))
        self.assertEqual(
            first["geometry"]["pose_semantics"]["rotation_unit"],
            "radian",
        )
        self.assertIn(
            "row=floor(anchor_y-world_y/cell_aspect+0.5)",
            first["geometry"]["pose_semantics"]["projection"],
        )
        self.assertIn(
            "sum(w_b*R_b*n)",
            first["geometry"]["pose_semantics"]["skinning"],
        )
        self.assertNotEqual(
            first["frames"][0]["ascii"],
            first["frames"][1]["ascii"],
        )
        for frame in first["frames"]:
            self.assertEqual(len(frame["ascii"]), first["canvas"]["rows"])
            self.assertTrue(all(
                len(row) == first["canvas"]["columns"] for row in frame["ascii"]
            ))
            self.assertTrue(frame["palette"])
            self.assertGreater(frame["visible_cells"], 0)
            self.assertTrue(frame["trace"])
            self.assertEqual(len(frame["trace"]), frame["visible_cells"])
            self.assertEqual(
                len({(cell["x"], cell["y"]) for cell in frame["trace"]}),
                frame["visible_cells"],
            )
            for cell in frame["trace"][::97]:
                self.assertEqual(frame["ascii"][cell["y"]][cell["x"]], cell["char"])
        self.assertTrue(any(
            entity["cross_occluded_glyphs"] > 0
            for frame in first["frames"]
            for entity in frame["entities"]
        ))
        self.assertTrue(any(frame["cross_occlusions"] for frame in first["frames"]))
        event = next(
            event for frame in first["frames"]
            for event in frame["cross_occlusions"]
        )
        self.assertNotEqual(event["loser_entity"], event["winner_entity"])
        self.assertGreater(event["lost_cells"], 0)
        self.assertTrue(all(check["pass"] for check in first["checks"]))
        markdown = glyph_vectors.render_markdown(first)
        self.assertIn("## Motion", markdown)
        self.assertIn("glyph-motion/1", markdown)
        self.assertIn("## Glyph field", markdown)
        self.assertIn("## Checks", markdown)
        self.assertIn("### Render trace", markdown)
        self.assertIn("glyph-field/1", markdown)
        self.assertIn("linear blend skinning", markdown)
        self.assertNotIn("data:image", markdown)

    def test_trace_may_be_omitted_without_failing_other_checks(self):
        document = glyph_vectors.capture_demo(
            timestamps=(0.0, 1.0), columns=96, rows=48, include_trace=False
        )
        self.assertTrue(all(check["pass"] for check in document["checks"]))
        self.assertTrue(all("trace" not in frame for frame in document["frames"]))
        markdown = glyph_vectors.render_markdown(document)
        self.assertIn("| optional | not requested | PASS |", markdown)

    def test_cells_only_preserves_splat_at_the_grid_boundary(self):
        entity = glyph_vectors.VectorEntity(
            "edge", "edge", "test", "test",
            (glyph_vectors.GlyphVector((0, 0, 0), (0, 0, 1), "F", "#336699"),),
            splat_radius=1,
        )
        poses = {"edge": {"anchor": (0, 0, 0)}}
        full = glyph_vectors.render_frame((entity,), poses, 9, 7)
        fast = glyph_vectors.render_frame((entity,), poses, 9, 7, cells_only=True)
        keys = ("x", "y", "z", "char", "color", "alpha")
        self.assertEqual([tuple(cell[key] for key in keys) for cell in full["trace"]],
                         fast["trace"])
        self.assertEqual([cell[:2] for cell in fast["trace"]],
                         [(0, 0), (1, 0), (0, 1), (1, 1)])

    def test_projection_rounding_is_explicit_half_up(self):
        self.assertEqual(glyph_vectors._round_cell(2.49), 2)
        self.assertEqual(glyph_vectors._round_cell(2.5), 3)
        self.assertEqual(glyph_vectors._round_cell(-2.5), -2)


if __name__ == "__main__":
    unittest.main()
