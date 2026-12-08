import math
import os
import random
import sys
import unittest
from collections import Counter
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import aquarium_scene  # noqa: E402
import vector_scene  # noqa: E402
import visual_director  # noqa: E402


REPRESENTATIVE_SCENE_TYPES = (
    vector_scene.SemanticPilotAquarium,
    vector_scene.SemanticDiversityAquarium,
    vector_scene.SemanticSchoolAquarium,
    vector_scene.SemanticConstructsAquarium,
    vector_scene.MagicSealAquarium,
    vector_scene.SemanticMagicCasterAquarium,
    vector_scene.InteractiveGardenAquarium,
    vector_scene.MythicReefAquarium,
)


class VectorSceneTest(unittest.TestCase):
    @staticmethod
    def _entities_in_scene(scene):
        found = {}
        for value in vars(scene).values():
            entity = getattr(value, "entity", value)
            if getattr(entity, "glyphs", None):
                found[entity.identifier] = entity
            actors = getattr(getattr(value, "actors", None), "values", None)
            if actors is not None:
                for actor in actors():
                    entity = getattr(actor, "entity", None)
                    if getattr(entity, "glyphs", None):
                        found[entity.identifier] = entity
            elif isinstance(value, dict):
                for item in value.values():
                    entity = getattr(item, "entity", None)
                    if getattr(entity, "glyphs", None):
                        found[entity.identifier] = entity
            elif isinstance(value, (tuple, list)):
                for item in value:
                    entity = getattr(item, "entity", item)
                    if getattr(entity, "glyphs", None):
                        found[entity.identifier] = entity
        return tuple(found.values())

    def test_representative_scene_entities_have_no_unknown_materials(self):
        for index, scene_type in enumerate(REPRESENTATIVE_SCENE_TYPES):
            with self.subTest(scene=scene_type.__name__):
                scene = scene_type(
                    160,
                    60,
                    random.Random(100 + index),
                    2.1,
                )
                try:
                    entities = self._entities_in_scene(scene)
                    report = visual_director.audit_entities(entities)
                    self.assertGreater(report["total"], 0)
                    self.assertEqual(
                        report["unknown"],
                        0,
                        report["categories"],
                    )
                finally:
                    close = getattr(scene, "close", None)
                    if close is not None:
                        close()

    def test_representative_scene_frames_pass_the_quality_floor(self):
        for index, scene_type in enumerate(REPRESENTATIVE_SCENE_TYPES):
            with self.subTest(scene=scene_type.__name__):
                rows = 80 if scene_type in (
                    vector_scene.SemanticMagicCasterAquarium,
                    vector_scene.InteractiveGardenAquarium,
                ) else 60
                scene = scene_type(
                    160,
                    rows,
                    random.Random(100 + index),
                    2.1,
                )
                grid = aquarium_scene.CompactGrid(160, rows)
                try:
                    scene.frame(grid, 1.0, 1 / 30)
                    metrics = visual_director.frame_metrics(
                        grid._bg_colors,
                        grid._colors,
                        grid._alpha,
                        grid._chars,
                        grid.cols,
                        grid.rows,
                    )
                    self.assertEqual(metrics["warnings"], [])
                finally:
                    close = getattr(scene, "close", None)
                    if close is not None:
                        close()

    def test_abyss_machine_scene_draws_machine_and_flickering_lightning(self):
        if vector_scene.doctor_doom is None:
            self.skipTest("optional local doctor_doom module is unavailable")
        scene = vector_scene.AbyssMachineAquarium(
            240, 72, random.Random(22), 2.1
        )
        self.assertEqual(scene.render_backend, "cpu-detail")
        self.assertTrue(scene.machine_fidelity["passed"])
        self.assertEqual(scene.machine_fidelity["tier"], "fine")
        self.assertGreaterEqual(scene.machine_fidelity["counts"]["glyphs"], 2500)
        self.assertGreaterEqual(scene.machine_fidelity["counts"]["parts"], 12)
        first = aquarium_scene.CompactGrid(240, 72)
        second = aquarium_scene.CompactGrid(240, 72)
        scene.frame(first, 0.0, 0.03)
        scene.frame(second, 0.23, 0.03)
        first_text = "".join(first._chars)
        second_text = "".join(second._chars)
        self.assertTrue(first_text.strip())
        self.assertTrue(scene.lightning_cells)
        self.assertIsNotNone(scene.machine_bounds)
        self.assertGreater(
            scene.machine_bounds[2] - scene.machine_bounds[0],
            first.cols // 7,
        )
        self.assertNotEqual(first_text, second_text)
        self.assertTrue(any(char in first_text for char in ("-", "|", "/", "\\")))

    def test_abyss_machine_uses_gpu_detail_when_available(self):
        if vector_scene.doctor_doom is None:
            self.skipTest("optional local doctor_doom module is unavailable")
        try:
            import gpu_vector_engine
        except ImportError as error:
            self.skipTest(str(error))
        available, reason = gpu_vector_engine.availability()
        if not available:
            self.skipTest(reason)
        scene = vector_scene.AbyssMachineAquarium(
            160, 60, random.Random(23), 2.0
        )
        scene.attach_surface(SimpleNamespace(cw=9, ch=18))
        try:
            self.assertEqual(scene.render_backend, "gpu-detail")
            grid = aquarium_scene.CompactGrid(160, 60)
            scene.frame(grid, 0.0, 0.03)
            self.assertTrue(any(grid._chars))
            self.assertTrue(scene.lightning_cells)
        finally:
            scene.close()

    def test_abyss_machine_uses_perspective_camera_depth(self):
        if vector_scene.doctor_doom is None:
            self.skipTest("optional local doctor_doom module is unavailable")
        scene = vector_scene.AbyssMachineAquarium(
            200, 64, random.Random(24), 2.0
        )
        center = aquarium_scene.CompactGrid(200, 64)
        oblique = aquarium_scene.CompactGrid(200, 64)
        scene.camera.yaw = 0.0
        scene.frame(center, 0.0, 0.03)
        center_cells = set(scene.last_cells)
        scene.camera.distance = 120
        scene.frame(oblique, 0.0, 0.03)
        self.assertNotEqual(center_cells, scene.last_cells)
        self.assertGreater(max(center._depth), min(center._depth))

    def test_performance_uses_last_120_frames_and_reports_at_five_seconds(self):
        monitor = vector_scene.AquariumPerformance()
        for index in range(125):
            self.assertIsNone(monitor.record(index / 25, (1, 2, 3, index), 5000))
        report = monitor.record(5.0, (1, 2, 3, 125), 5000)
        self.assertEqual(len(monitor.frames), 120)
        self.assertIn("fps=25.00", report)
        self.assertIn("scene_ms median=65.50 p95=119.00", report)
        self.assertIn("surface_draw_ms=null", report)
        self.assertIn("visible_cells=5000", report)
        self.assertIsNone(monitor.record(9.99, (1, 2, 3, 4), 5000, 6.0))
        self.assertIn("surface_draw_ms median=7.00 p95=8.00",
                      monitor.record(10.0, (1, 2, 3, 4), 5000, 8.0))

    def test_colossal_squid_scene_renders_and_changes_over_time(self):
        scene = vector_scene.ColossalSquidScene(
            160, 60, random.Random(13), 2.1
        )
        first = aquarium_scene.CompactGrid(160, 60)
        second = aquarium_scene.CompactGrid(160, 60)
        scene.frame(first, 0.0, 0.03)
        scene.frame(second, 1.0, 0.03)
        first_text = "".join(first._chars)
        second_text = "".join(second._chars)
        self.assertTrue(first_text.strip())
        self.assertNotEqual(first_text, second_text)
        self.assertTrue(any(first._colors))
        self.assertTrue(any(first._depth))
        first_center = sum(
            index % first.cols for index, char in enumerate(first._chars)
            if char != " "
        ) / max(1, sum(char != " " for char in first._chars))
        second_center = sum(
            index % second.cols for index, char in enumerate(second._chars)
            if char != " "
        ) / max(1, sum(char != " " for char in second._chars))
        self.assertGreater(abs(first_center - second_center), 0.75)

    def test_colossal_squid_click_hits_rendered_glyphs(self):
        scene = vector_scene.ColossalSquidScene(
            160, 60, random.Random(14), 2.1
        )
        grid = aquarium_scene.CompactGrid(160, 60)
        scene.frame(grid, 0.0, 0.03)
        x, y = next(iter(scene.last_cells))
        self.assertTrue(scene.handle_click(x, y, 1.0))
        self.assertFalse(scene.handle_click(0, 0, 1.0))

    def test_colossal_vector_uses_silhouette_depth_and_normals(self):
        if not vector_scene.MODEL_PATH.exists():
            self.skipTest("optional colossal-squid draft is not checked in")
        entity, width, height = vector_scene.build_colossal_entity()
        self.assertEqual((width, height), (184, 64))
        self.assertGreater(len(entity.glyphs), 500)
        self.assertEqual(entity.bones, ())
        for glyph in entity.glyphs[::97]:
            self.assertAlmostEqual(sum(value * value for value in glyph.normal), 1.0)
        z_values = [glyph.position[2] for glyph in entity.glyphs]
        self.assertLess(min(z_values), -12.0)
        self.assertGreater(max(z_values), 12.0)

    def test_colossal_squid_keeps_a_three_dimensional_side_silhouette(self):
        scene = vector_scene.ColossalSquidScene(
            320, 120, random.Random(15), 2.1
        )
        grid = aquarium_scene.CompactGrid(320, 120)
        scene.frame(grid, math.pi / (2.0 * 0.20), 0.03)
        columns = [column for column, _row in scene.last_cells]
        self.assertGreater(max(columns) - min(columns), 60)

    def test_anatomical_colossal_shell_curves_around_its_axis(self):
        entity, _, _ = vector_scene.build_anatomical_colossal_entity()
        section = [glyph for glyph in entity.glyphs if -12 <= glyph.position[0] <= -10]
        self.assertTrue(any(y > 15 and z > 12 for _, y, z in
                            (glyph.position for glyph in section)))
        self.assertTrue(any(y < -15 and z < -12 for _, y, z in
                            (glyph.position for glyph in section)))
        # Both meridians taper toward the opposite axis, closing the rounded shell.
        self.assertLess(max(abs(z) for _, y, z in (g.position for g in section)
                            if abs(y) > 22), 13)
        self.assertGreater(max(abs(z) for _, y, z in (g.position for g in section)
                               if abs(y) < 10), 20)

    def test_anatomical_glyphs_follow_their_own_fin_and_arm_bones(self):
        entity, _, _ = vector_scene.build_anatomical_colossal_entity()
        self.assertEqual(sum(b.identifier.startswith("tip-") for b in entity.bones), 10)
        poses, joints = vector_scene.glyph_vectors._prepare_bones(
            entity.bones, {"fin-1": (0.4, 0, 0), "tip-8": (0, 0.3, 0)},
        )
        for bone, should_move in (("fin-1", True), ("fin--1", False),
                                  ("tip-8", True), ("tip-9", False)):
            glyph = next(g for g in entity.glyphs
                         if any(name == bone and weight > 0.5 for name, weight in g.weights))
            position, normal = vector_scene.glyph_vectors._skin_glyph(glyph, poses, joints)
            self.assertEqual(math.dist(position, glyph.position) > 0.01, should_move)
            self.assertAlmostEqual(math.hypot(*normal), 1)

    def test_v1_strengthens_the_mantle_and_labels_every_appendage(self):
        baseline, _, _ = vector_scene.build_anatomical_colossal_entity(candidate=False)
        v1, _, _ = vector_scene.build_anatomical_colossal_entity()
        baseline_mantle = [glyph.position for glyph in baseline.glyphs
                           if glyph.part == "mantle"]
        v1_mantle = [glyph.position for glyph in v1.glyphs
                     if glyph.part == "mantle"]

        def span(points, axis):
            return max(point[axis] for point in points) - min(point[axis] for point in points)

        self.assertLess(span(v1_mantle, 0), span(baseline_mantle, 0))
        self.assertGreater(span(v1_mantle, 1), span(baseline_mantle, 1))
        self.assertGreater(span(v1_mantle, 2), span(baseline_mantle, 2))
        self.assertEqual(
            {glyph.part for glyph in v1.glyphs},
            {
                "mantle", "head", "fin--1", "fin-1", "eye--1", "eye-1",
                *(f"arm-{index}" for index in range(8)),
                "tentacle-8", "tentacle-9",
            },
        )
        self.assertNotEqual(v1.description, baseline.description)

    def test_v1_keeps_a_wide_silhouette_through_the_patrol(self):
        scene = vector_scene.ColossalSquidScene(
            320, 120, random.Random(15), 2.1,
        )
        self.assertTrue(scene.MODEL_V1)
        for timestamp in (0, 5, 10, 15, 20, 25, 30):
            grid = aquarium_scene.CompactGrid(320, 120)
            scene.frame(grid, timestamp, 0.03)
            columns = [column for column, _row in scene.last_cells]
            self.assertGreater(max(columns) - min(columns), 150)

    def test_wallpaper_baseline_does_not_select_the_anatomy_candidate(self):
        if not vector_scene.MODEL_PATH.exists():
            self.skipTest("optional colossal-squid draft is not checked in")
        expected, _, _ = vector_scene.build_colossal_entity()
        with patch.object(aquarium_scene, "RELEASE_BASELINE", True):
            for scene_type in (vector_scene.ColossalAquarium, vector_scene.ColossalSquidScene):
                scene = scene_type(160, 60, random.Random(16), 2.1)
                self.assertEqual(scene.entity, expected)

    def test_colossal_aquarium_keeps_the_formal_scene_and_adds_the_squid(self):
        scene = vector_scene.ColossalAquarium(
            160, 60, random.Random(16), 2.1
        )
        grid = aquarium_scene.CompactGrid(160, 60)
        scene.frame(grid, 0.0, 0.03)
        self.assertTrue(scene.fish)
        self.assertTrue(scene.vector_last_cells)
        self.assertTrue(scene.handle_click(0, 0, 1.0))

    def test_formal_aquarium_uses_rebuilt_vector_fish(self):
        scene = vector_scene.VectorFishAquarium(
            160, 60, random.Random(18), 2.1
        )
        self.assertTrue(scene.fish)
        self.assertTrue(all("vector" in fish for fish in scene.fish))
        shark = next(fish for fish in scene.fish if fish["kind"] == "shark")
        for facing in (1, -1):
            mask = scene._get_sprite_mask(
                shark,
                shark["pattern"],
                shark["levels"],
                facing,
                0.0,
                shark["scale"],
                shark["detail"],
                "1",
                shark["colors"],
                scene.aspect,
                "shark",
            )
            self.assertTrue(mask.chars)
            self.assertTrue(any(mask.tails))
            self.assertTrue(any(mask.alphas))

    def test_formal_vector_fish_aquarium_uses_the_v1_squid(self):
        expected, _, _ = vector_scene.build_anatomical_colossal_entity()
        with patch.object(aquarium_scene, "RELEASE_BASELINE", True):
            scene = vector_scene.VectorFishAquarium(
                160, 60, random.Random(19), 2.1
            )
        self.assertEqual(scene.entity, expected)
        self.assertTrue(scene.fish)
        self.assertTrue(all(
            fish["semantic_graph"]["format"] == "semantic-composition/1"
            for fish in scene.fish
        ))
        self.assertTrue(all(
            fish["semantic_graph"]["parts"] for fish in scene.fish
        ))

    def test_semantic_pilot_uses_six_anatomy_first_species(self):
        expected_squid, _, _ = vector_scene.build_anatomical_colossal_entity()
        scene = vector_scene.SemanticPilotAquarium(
            160, 60, random.Random(20), 2.1
        )
        self.assertEqual(scene.entity, expected_squid)
        self.assertEqual(
            scene.squid_semantic_graph["format"], "semantic-composition/1"
        )
        self.assertEqual(
            {fish["kind"] for fish in scene.fish},
            {"shark", "lionfish", "anglerfish", "puffer", "octopus", "oarfish"},
        )
        self.assertTrue(all("vector" in fish for fish in scene.fish))
        self.assertTrue(all(
            fish["vector"].geometry_source.startswith("engine/semantic_volume.py:")
            for fish in scene.fish
        ))
        self.assertTrue(all(
            fish["semantic_graph"]["format"] == "semantic-composition/1"
            for fish in scene.fish
        ))
        self.assertTrue(all(fish["semantic_actions"] for fish in scene.fish))
        self.assertTrue(all(
            len(fish.get("_semantic_masks", {})) >= 5 for fish in scene.fish
        ))
        grid = aquarium_scene.CompactGrid(160, 60)
        scene.frame(grid, 0.0, 0.03)
        self.assertTrue(any(grid._chars))

    def test_semantic_diversity_uses_two_near_whale_species(self):
        scene = vector_scene.SemanticDiversityAquarium(
            160, 60, random.Random(24), 2.1
        )
        whales = {
            fish["kind"]: fish for fish in scene.fish
            if fish["kind"] in {"whale", "blue_whale"}
        }
        self.assertEqual(set(whales), {"whale", "blue_whale"})
        self.assertTrue(all(fish["depth"] == "near" for fish in whales.values()))
        self.assertNotEqual(
            whales["whale"]["vector"].geometry_source,
            whales["blue_whale"]["vector"].geometry_source,
        )
        self.assertTrue(all(
            fish["semantic_graph"]["identity_gate"]["passed"]
            for fish in whales.values()
        ))
        jellyfish = next(
            fish for fish in scene.fish if fish["kind"] == "jellyfish"
        )
        self.assertEqual(
            set(jellyfish["semantic_actions"]),
            {"limb-wave", "breathe"},
        )
        ray = next(fish for fish in scene.fish if fish["kind"] == "ray")
        self.assertEqual(
            set(ray["semantic_actions"]),
            {"limb-wave", "breathe"},
        )
        for species in ("tuna", "grouper", "angel", "mandarin"):
            fish = next(
                item for item in scene.fish if item["kind"] == species
            )
            self.assertEqual(fish["semantic_actions"], ["swim"])
            self.assertTrue(
                fish["semantic_graph"]["identity_gate"]["passed"]
            )
        grid = aquarium_scene.CompactGrid(160, 60)
        scene.frame(grid, 1.0, 0.03)
        self.assertTrue(any(grid._chars))

    def test_semantic_school_uses_distinct_small_fish_models(self):
        scene = vector_scene.SemanticSchoolAquarium(
            160, 60, random.Random(27), 2.1
        )
        counts = Counter(fish["kind"] for fish in scene.fish)
        self.assertEqual(counts["minnow"], 3)
        self.assertEqual(counts["sardine"], 3)
        self.assertEqual(counts["glassfish"], 4)
        small = [
            fish for fish in scene.fish
            if fish["kind"] in {"minnow", "sardine", "glassfish"}
        ]
        self.assertTrue(all(
            fish["semantic_graph"]["identity_gate"]["passed"]
            for fish in small
        ))
        self.assertTrue(all(
            fish["semantic_actions"] == ["swim"] for fish in small
        ))
        grid = aquarium_scene.CompactGrid(160, 60)
        scene.frame(grid, 0.8, 0.03)
        self.assertTrue(any(grid._chars))

    def test_semantic_fish_do_not_add_legacy_per_glyph_wave(self):
        scene = vector_scene.SemanticSchoolAquarium(
            160, 60, random.Random(27), 2.1
        )
        for fish in scene.fish:
            motion = scene._motion_geometry(fish["pattern"], fish, 0.8, 8)
            self.assertTrue(motion["semantic_pose"])

    def test_magic_caster_preview_renders_both_semantic_entities(self):
        scene = vector_scene.SemanticMagicCasterAquarium(
            160, 80, random.Random(31), 2.1
        )
        self.assertEqual(
            set(scene.semantic_visible_glyphs),
            set(),
        )
        first = aquarium_scene.CompactGrid(160, 80)
        second = aquarium_scene.CompactGrid(160, 80)
        scene.frame(first, 0.0, 0.03)
        first_glyphs = dict(scene.semantic_visible_glyphs)
        scene.frame(second, 1.5, 0.03)
        self.assertTrue(scene.last_cells)
        self.assertTrue(all(count > 0 for count in first_glyphs.values()))
        self.assertTrue(all(count > 0 for count in scene.semantic_visible_glyphs.values()))
        self.assertNotEqual("".join(first._chars), "".join(second._chars))

    def test_magic_caster_preview_orbits_and_zooms_the_perspective_camera(self):
        scene = vector_scene.SemanticMagicCasterAquarium(
            160, 80, random.Random(32), 2.1
        )
        before = scene.camera.snapshot()
        self.assertTrue(scene.handle_pointer("down", 80, 40, 1.0))
        self.assertTrue(scene.handle_pointer("move", 96, 44, 1.1))
        self.assertTrue(scene.handle_pointer("up", 96, 44, 1.2))
        after_orbit = scene.camera.snapshot()
        delta = (
            after_orbit["yaw_degrees"] - before["yaw_degrees"] + 180
        ) % 360 - 180
        self.assertLess(delta, 0)
        self.assertNotEqual(before["pitch_degrees"], after_orbit["pitch_degrees"])
        self.assertTrue(scene.handle_pointer("zoom_in", None, None, 1.3))
        self.assertLess(
            scene.camera.snapshot()["distance"],
            after_orbit["distance"],
        )

    def test_interaction_lab_pulls_and_feeds_by_clicking_whole_entities(self):
        scene = vector_scene.InteractiveGardenAquarium(
            160, 80, random.Random(33), 2.1
        )
        first = aquarium_scene.CompactGrid(160, 80)
        scene.frame(first, 0.0, 0.03)
        carrot = scene.interactions.get(scene.CARROT_ID)
        carrot_cell = next(iter(carrot.hit_cells))
        self.assertTrue(scene.handle_click(*carrot_cell, 1.0))
        self.assertEqual(scene.interactions.held_id, scene.CARROT_ID)
        self.assertEqual(
            [trace.rule_id for trace in scene.last_interaction],
            ["pull-carrot"],
        )
        second = aquarium_scene.CompactGrid(160, 80)
        scene.frame(second, 1.2, 0.03)
        rabbit = scene.interactions.get(scene.RABBIT_ID)
        rabbit_cell = next(iter(rabbit.hit_cells))
        self.assertTrue(scene.handle_click(*rabbit_cell, 2.0))
        self.assertFalse(carrot.visible)
        self.assertTrue(rabbit.state["fed"])
        self.assertIsNone(scene.interactions.held_id)
        self.assertEqual(
            [trace.rule_id for trace in scene.last_interaction],
            ["rabbit-eats-carrot"],
        )

    def test_interaction_lab_supports_drag_and_rabbit_idle_motion(self):
        scene = vector_scene.InteractiveGardenAquarium(
            160, 80, random.Random(35), 2.1
        )
        grid = aquarium_scene.CompactGrid(160, 80)
        scene.frame(grid, 0.0, 0.03)
        carrot = scene.interactions.get(scene.CARROT_ID)
        rabbit = scene.interactions.get(scene.RABBIT_ID)
        carrot_cell = next(iter(carrot.hit_cells))
        rabbit_cell = next(iter(rabbit.hit_cells))
        self.assertTrue(scene.handle_pointer("down", *carrot_cell, 1.0))
        self.assertTrue(scene.dragging_carrot)
        self.assertTrue(scene.handle_pointer("move", *rabbit_cell, 1.2))
        moved = scene.interactions.pose_for(scene.CARROT_ID)["anchor"]
        self.assertLess(abs(moved[0] - rabbit_cell[0]), 2)
        scene.frame(grid, 1.3, 0.03)
        self.assertTrue(scene.handle_pointer("up", *rabbit_cell, 1.4))
        self.assertTrue(rabbit.state["fed"])
        self.assertFalse(carrot.visible)
        actions = {
            action["id"] for action in rabbit.semantic["actions"]
        }
        self.assertIn("limb-wave", actions)
        first = scene._poses(0.0)
        second = scene._poses(0.8)
        self.assertNotEqual(
            first[scene.RABBIT_ID]["anchor"],
            second[scene.RABBIT_ID]["anchor"],
        )
        scene.frame(grid, 7.0, 0.03)
        self.assertTrue(carrot.visible)
        self.assertTrue(carrot.state["grounded"])
        self.assertFalse(carrot.state["consumed"])
        self.assertFalse(rabbit.state["fed"])

    def test_over_budget_aquarium_translates_once_and_reprojects_during_turns(self):
        scene = vector_scene.ColossalAquarium(512, 152, random.Random(16), 2.1)
        scene._over_budget = True
        initial = scene._aquarium_trace(0.0)
        translated = scene._aquarium_trace(0.05)
        self.assertTrue(scene._projection_reused)
        self.assertEqual(len(initial), len(translated))
        self.assertEqual(translated[0][0] - initial[0][0], 2)
        scene._aquarium_trace(0.10)
        self.assertFalse(scene._projection_reused)
        turn = math.pi / 0.4
        scene._aquarium_trace(turn)
        scene._aquarium_trace(turn + 0.05)
        self.assertFalse(scene._projection_reused)


if __name__ == "__main__":
    unittest.main()
