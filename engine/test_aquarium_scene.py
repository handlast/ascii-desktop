import math
import os
import random
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import aquarium_scene  # noqa: E402
import ascii_model  # noqa: E402


class AquariumSceneTest(unittest.TestCase):
    def setUp(self):
        approved = mock.patch.object(
            aquarium_scene, "load_approved_models", return_value={}
        )
        approved.start()
        self.addCleanup(approved.stop)
        aquarium_scene.configure({
            "fish_species": list(aquarium_scene.ALL_SPECIES),
            "fish_density": 1.0,
            "fish_near": 1.0,
            "fish_mid": 1.0,
            "fish_far": 1.0,
            "fish_activity": 1.0,
        })

    def test_shark_scene_draws_and_moves_on_hazy_blue_theme(self):
        grid = aquarium_scene.CompactGrid(140, 60)
        scene = aquarium_scene.SharkAquarium(140, 60, random.Random(7), 2.1)
        rendered = []
        colors_seen = set()
        for timestamp in (0.0, 0.8):
            grid.clear()
            scene.frame(grid, timestamp, 0.8)
            chars, colors = grid.out()
            rendered.append("".join(chars))
            colors_seen.update(
                color for row in colors for color in row if color
            )
            self.assertTrue(any(char != " " for row in chars for char in row))
        self.assertGreater(len(set(rendered)), 1)
        self.assertGreaterEqual(len(colors_seen), 8)
        swimmers = scene.large + scene.fish
        self.assertTrue(any(item["vx"] > 0 for item in swimmers))
        self.assertTrue(any(item["vx"] < 0 for item in swimmers))
        jelly = [item for item in swimmers if item["kind"] in {"jellyfish", "smalljelly"}]
        self.assertTrue(jelly)
        self.assertTrue(all(abs(item["vy"]) > abs(item["vx"]) for item in jelly))
        self.assertTrue(any(item["depth"] == "near" for item in scene.fish))
        self.assertNotEqual(
            aquarium_scene.SPECIES_LEVELS["shark"]["█"],
            aquarium_scene.SPECIES_LEVELS["whale"]["█"],
        )
        self.assertFalse(
            any(
                ((color >> 16) & 255) > (color & 255)
                for color in aquarium_scene.SPECIES_COLORS["octopus"].values()
            )
        )
        self.assertEqual(
            set(aquarium_scene.SPECIES_LABELS),
            set(aquarium_scene.SPECIES_PATTERNS),
        )
        self.assertEqual(
            set(aquarium_scene.SPECIES_LABELS),
            set(aquarium_scene.SPECIES_SCALE),
        )
        self.assertGreaterEqual(
            sum(item["depth"] == "near" for item in scene.fish), 3,
        )
        shark = scene._spawn("shark", "near", 0)
        shark["scale"] = 2.2
        mask = aquarium_scene.SharkAquarium._get_sprite_mask(
            shark, shark["pattern"], shark["levels"], 1, 0.0,
            shark["scale"], 1, "1", shark["colors"], 2.1, "shark",
        )
        self.assertTrue(any(mask.tails))
        interior = [
            color for char, color in zip(mask.chars, mask.colors)
            if char in {"░", "▒", "·", ":", "."}
        ]
        edges = [
            color for char, color in zip(mask.chars, mask.colors)
            if char in {"-", "/", "\\", "|", "─"}
        ]
        self.assertTrue(interior)
        self.assertTrue(edges)

        def luminance(color):
            return (
                (color & 255) * 0.2126
                + ((color >> 8) & 255) * 0.7152
                + ((color >> 16) & 255) * 0.0722
            )

        self.assertGreater(max(map(luminance, edges)), max(map(luminance, interior)))

    def test_near_hero_rotates_instead_of_staying_anglerfish(self):
        scene = aquarium_scene.SharkAquarium(140, 60, random.Random(9), 2.1)
        before = next(item for item in scene.fish if item.get("hero"))["kind"]
        grid = aquarium_scene.CompactGrid(140, 60)
        scene.frame(grid, scene._next_hero_at + 0.1, 0.03)
        heroes = [item for item in scene.fish if item.get("hero")]
        self.assertEqual(len(heroes), 1)
        self.assertNotEqual(heroes[0]["kind"], before)
        self.assertGreaterEqual(sum(item["depth"] == "near" for item in scene.fish), 3)

    def test_upright_authored_jelly_is_scaled_to_fit_the_canvas(self):
        scene = aquarium_scene.SharkAquarium(512, 152, random.Random(4), 2.1)
        model = ascii_model.blank_model(25, 28)
        model["layers"][0]["cells"][(12, 14)] = ("·", "#ffffff", 255, 0, 0)
        scene.approved_models["smalljelly"] = {"models": {"near": model}}
        jelly = scene._spawn("smalljelly", "near", 0)
        mask = scene._get_sprite_mask(
            jelly, jelly["pattern"], jelly["levels"], 1, 0, jelly["scale"],
            1, "1", jelly["colors"], scene.aspect, "smalljelly",
        )
        self.assertLessEqual(mask.height, scene.rows * 0.82)

    def test_upright_octopus_keeps_a_horizontal_course(self):
        scene = aquarium_scene.SharkAquarium(140, 60, random.Random(5), 2.1)
        for _ in range(20):
            octopus = scene._spawn("octopus", "mid", 0)
            self.assertGreater(abs(octopus["vx"]), abs(octopus["vy"]) * 10)
            self.assertGreaterEqual(octopus["y"], 0.26)
            self.assertLessEqual(octopus["y"], 0.74)

    def test_tail_motion_follows_the_rear_for_both_headings(self):
        scene = aquarium_scene.SharkAquarium(140, 60, random.Random(12), 2.1)
        shark = scene._spawn("shark", "near", 0)
        shark["scale"] = 2.2
        for facing, rear_side in ((1, "<"), (-1, ">")):
            mask = aquarium_scene.SharkAquarium._get_sprite_mask(
                shark, shark["pattern"], shark["levels"], facing, 0.0,
                shark["scale"], 1, "1", shark["colors"], 2.1, "shark",
            )
            tail_positions = [
                x / max(1, mask.width - 1)
                for x, tail in zip(mask.xs, mask.tails) if tail
            ]
            self.assertTrue(tail_positions)
            center = sum(tail_positions) / len(tail_positions)
            if rear_side == "<":
                self.assertLess(center, 0.25)
            else:
                self.assertGreater(center, 0.75)
            self.assertGreaterEqual(len(set(mask.layers)), 2)

    def test_depth_buffer_prevents_far_objects_from_cutting_through(self):
        grid = aquarium_scene.CompactGrid(8, 4)
        grid.put_layered(2, 1, "A", 0x00FFFFFF, 5)
        grid.put_layered(2, 1, "B", 0x0000FF00, 3)
        self.assertEqual(grid.get(2, 1), "A")
        grid.put_layered(2, 1, "C", 0x000000FF, 8)
        self.assertEqual(grid.get(2, 1), "C")

    def test_directional_fish_eyes_are_near_the_head(self):
        directional = [
            aquarium_scene.SHARK,
            aquarium_scene.WHALE,
            aquarium_scene.SPECIES_PATTERNS["blue_whale"],
            aquarium_scene.OARFISH,
            aquarium_scene.LIONFISH,
            aquarium_scene.MANDARIN,
            aquarium_scene.SQUID,
            aquarium_scene.ANGLERFISH,
            aquarium_scene.NEAR_FISH["grouper"],
            aquarium_scene.NEAR_FISH["ray"],
            aquarium_scene.MID_FISH["tuna"],
            aquarium_scene.MID_FISH["angel"],
            aquarium_scene.MID_FISH["puffer"],
        ]
        for pattern in directional:
            width = max(map(len, pattern))
            eyes = [
                column
                for row in pattern
                for column, char in enumerate(row)
                if char in aquarium_scene.EYE_CHARS
            ]
            self.assertTrue(eyes, pattern)
            self.assertGreaterEqual(max(eyes) / width, 0.5, pattern)
        used_eyes = {
            char for pattern in directional for row in pattern for char in row
            if char in aquarium_scene.EYE_CHARS
        }
        self.assertGreaterEqual(len(used_eyes), 5)

    def test_whales_are_distinct_and_swim_horizontally(self):
        scene = aquarium_scene.SharkAquarium(512, 152, random.Random(13), 2.1)
        humpback = aquarium_scene.SPECIES_PATTERNS["whale"]
        blue = aquarium_scene.SPECIES_PATTERNS["blue_whale"]
        self.assertNotEqual(humpback, blue)
        self.assertGreater(max(map(len, blue)), max(map(len, humpback)))
        for kind in ("whale", "blue_whale"):
            for depth in ("near", "mid", "far"):
                for _ in range(20):
                    whale = scene._spawn(kind, depth, 0)
                    angle = math.atan2(
                        whale["vy"] * scene.rows * scene.aspect,
                        abs(whale["vx"] * scene.cols),
                    )
                    self.assertLess(abs(angle), math.radians(5))

    def test_near_whale_masks_use_the_authored_character_models(self):
        scene = aquarium_scene.SharkAquarium(512, 152, random.Random(22), 2.1)
        for name in ("whale", "blue_whale"):
            fish = scene._spawn(name, "near", 0)
            original = fish["pattern"]
            for facing in (1, -1):
                rendered = scene._get_sprite_mask(
                    fish, original, fish["levels"], facing, 0, fish["scale"],
                    fish["detail"], "1", fish["colors"], scene.aspect, name)
                self.assertTrue(rendered.chars)
                fish.pop("_sprite_mask", None)
                empty_model = tuple(" " * len(line) for line in original)
                empty = scene._get_sprite_mask(
                    fish, empty_model, fish["levels"], facing, 0, fish["scale"],
                    fish["detail"], "1", fish["colors"], scene.aspect, name)
                self.assertFalse(empty.chars, (name, facing))
                fish.pop("_sprite_mask", None)

    def test_both_whales_start_large_and_visible_in_the_near_scene(self):
        for seed in range(5):
            scene = aquarium_scene.SharkAquarium(512, 152, random.Random(seed), 2.1)
            for name in ("whale", "blue_whale"):
                fish = next(item for item in scene.fish
                            if item["kind"] == name and item["depth"] == "near")
                mask = scene._get_sprite_mask(fish, fish["pattern"], fish["levels"],
                                              fish["dir"], 0, fish["scale"], fish["detail"],
                                              "1", fish["colors"], scene.aspect, name)
                self.assertGreater(mask.width, scene.cols * 0.30)
                x = fish["x"] * (scene.cols + mask.width + 16) - mask.width - 8
                y = fish["y"] * (scene.rows + mask.height + 16) - mask.height - 8
                self.assertTrue(0 <= x < x + mask.width <= scene.cols, (name, x))
                self.assertTrue(0 <= y < y + mask.height <= scene.rows, (name, y))

    def test_transparent_characters_keep_the_underlying_layer(self):
        grid = aquarium_scene.CompactGrid(3, 3)
        grid.put_color(1, 1, ":", 0x336699)
        grid.put_layered(1, 1, "·", 0xCCDDEE, 3, alpha=128, offset=0x81)
        index = 4
        self.assertEqual((grid._under_chars[index], grid._chars[index]), (":", "·"))
        self.assertEqual((grid._under_alpha[index], grid._alpha[index]), (255, 128))
        self.assertEqual(grid._offset[index], 0x81)

    def test_each_species_keeps_its_features_at_both_depths(self):
        scene = aquarium_scene.SharkAquarium(300, 100, random.Random(15), 2.1)
        for kind in aquarium_scene.SPECIES_PATTERNS:
            self.assertEqual(len({aquarium_scene.MODELS[d][kind]
                                  for d in ("near", "mid", "far")}), 3)
            for depth in ("near", "mid", "far"):
                pattern = aquarium_scene.MODELS[depth][kind]
                animal = scene._spawn(kind, depth, 0)
                self.assertEqual(animal["pattern"], pattern)
                self.assertFalse({char for row in pattern for char in row
                                  if char != " " and char not in animal["levels"]}, kind)
                for facing in (1, -1):
                    mask = scene._get_sprite_mask(animal, pattern, animal["levels"], facing,
                                                  0, animal["scale"], animal["detail"],
                                                  "1", animal["colors"], scene.aspect, kind)
                    self.assertTrue(mask.chars, (kind, depth, facing))
                    self.assertNotIn("█", mask.chars, (kind, depth, facing))
                    if any(char in aquarium_scene.EYE_CHARS for row in pattern for char in row):
                        self.assertTrue(any(char in aquarium_scene.EYE_CHARS for char in mask.chars),
                                        (kind, depth, facing))

    def test_subcell_positions_change_before_a_cell_step(self):
        scene = aquarium_scene.SharkAquarium(140, 60, random.Random(17), 2.1)
        fish = scene._spawn("shark", "near", 0)
        fish.update(x=0.65, y=0.65, vx=0.001, vy=0, dir=1, phase=0.2)
        grids = []
        for timestamp in (0, 0.05):
            grid = aquarium_scene.CompactGrid(140, 60)
            scene._draw_moving(grid, fish["pattern"], fish, timestamp, 8, 1)
            grids.append(grid)
        self.assertTrue(any(a == b != " " and oa != ob for a, b, oa, ob in zip(
            grids[0]._chars, grids[1]._chars, grids[0]._offset, grids[1]._offset)))

    def test_fish_turns_instead_of_wrapping_to_the_other_side(self):
        scene = aquarium_scene.SharkAquarium(140, 60, random.Random(31), 2.1)
        fish = scene._spawn("minnow", "far", 0)
        fish.update(
            x=0.98,
            y=0.50,
            vx=abs(fish["vx"]),
            vy=0.0,
            dir=1,
            phase=0.2,
            move_started=0.0,
        )

        for timestamp in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0):
            grid = aquarium_scene.CompactGrid(140, 60)
            scene._draw_moving(grid, fish["pattern"], fish, timestamp, 8, 1)

        self.assertLess(fish["vx"], 0)
        motion = scene._motion_geometry(fish["pattern"], fish, 1.0, 8)
        self.assertGreaterEqual(motion["x"], 0)
        self.assertLess(motion["x"] + motion["width"], scene.cols)

    def test_three_distances_composite_in_depth_order(self):
        grid = aquarium_scene.CompactGrid(2, 2)
        grid.put_layered(0, 0, "F", 0xFF0000, 1)
        grid.put_layered(0, 0, "M", 0x00FF00, 2, alpha=128)
        grid.put_layered(0, 0, "N", 0x0000FF, 3, alpha=128)
        grid.put_layered(0, 0, "X", 0xFFFFFF, 1)
        self.assertEqual((grid._base_chars[0], grid._under_chars[0], grid._chars[0]),
                         ("F", "M", "N"))

    def test_near_whale_contains_overlapping_inner_and_outer_characters(self):
        scene = aquarium_scene.SharkAquarium(300, 100, random.Random(19), 2.1)
        whale = scene._spawn("whale", "near", 0)
        whale.update(x=0.65, y=0.65, vx=0.001, vy=0, dir=1, phase=0.2, wave=0)
        grid = aquarium_scene.CompactGrid(300, 100)
        scene._draw_moving(grid, whale["pattern"], whale, 0, 8, 1)
        self.assertTrue(any(back in "/\\─" and front != " " and opacity > 0
                            for back, front, opacity in
                            zip(grid._under_chars, grid._chars, grid._under_alpha)))
        overlap = next(index for index, (base, back, front) in enumerate(
            zip(grid._base_chars, grid._under_chars, grid._chars))
            if base != " " and back != " " and front != " ")
        behind = aquarium_scene.CompactGrid(300, 100)
        behind.put_layered(overlap % 300, overlap // 300, "F", 0xFFFFFF, 1)
        scene._draw_moving(behind, whale["pattern"], whale, 0, 8, 2)
        self.assertEqual(behind._under_chars[overlap], "F")

    def test_lionfish_spines_have_offset_layers_and_extended_tips(self):
        scene = aquarium_scene.SharkAquarium(300, 100, random.Random(20), 2.1)
        for depth in ("near", "mid", "far"):
            fish = scene._spawn("lionfish", depth, 0)
            for facing in (1, -1):
                mask = scene._get_sprite_mask(
                    fish, fish["pattern"], fish["levels"], facing, 0, fish["scale"],
                    fish["detail"], "1", fish["colors"], scene.aspect, "lionfish")
                self.assertTrue(any(feature & 16 for feature in mask.features), (depth, facing))
                if depth != "far":
                    self.assertTrue(any(feature >> 5 for feature in mask.features), (depth, facing))

        fish = scene._spawn("lionfish", "near", 0)
        fish.update(x=0.65, y=0.65, vx=0, vy=0, dir=1, phase=0.2, wave=0)
        grid = aquarium_scene.CompactGrid(300, 100)
        scene._draw_moving(grid, fish["pattern"], fish, 0, 8, 2)
        candidates = [index for index, (base, under, front, a, b) in enumerate(zip(
            grid._base_chars, grid._under_chars, grid._chars,
            grid._under_offset, grid._offset))
            if base == " " and front in "/\\|^v<>-─" and under == front and a != b]
        self.assertTrue(candidates)
        behind = aquarium_scene.CompactGrid(300, 100)
        overlap = candidates[0]
        behind.put_layered(overlap % 300, overlap // 300, "F", 0xFFFFFF, 1)
        scene._draw_moving(behind, fish["pattern"], fish, 0, 8, 2)
        self.assertEqual(behind._base_chars[overlap], "F")
        self.assertEqual(behind._under_chars[overlap], behind._chars[overlap])

    def test_character_models_keep_recognizable_features(self):
        near = aquarium_scene.MODELS["near"]
        self.assertGreaterEqual(sum(row.count("^") for row in near["lionfish"]), 8)
        self.assertGreater(max(map(len, near["oarfish"])) / len(near["oarfish"]), 9)
        for depth in ("near", "mid", "far"):
            models = aquarium_scene.MODELS[depth]
            self.assertGreaterEqual(sum(row.count("◎") for row in models["octopus"]), 2)
            self.assertGreaterEqual(sum(row.count("o") for row in models["pig"]), 2)
            squid = models["squid"]
            eye = max(x for row in squid for x, char in enumerate(row)
                      if char in aquarium_scene.EYE_CHARS)
            self.assertGreater(max(map(len, squid)) - eye, 4, depth)

    def test_near_coral_is_branched_and_respects_fish_depth(self):
        scene = aquarium_scene.SharkAquarium(160, 60, random.Random(21), 2.1)
        scene.foreground_coral = [(0.5, 0, 0, 0)]
        grid = aquarium_scene.CompactGrid(160, 60)
        scene._draw_foreground_coral(grid, 0, 10)
        positions = [i for i, char in enumerate(grid._chars) if char != " "]
        self.assertGreater(len(positions), 40)
        self.assertLessEqual(min(positions) // 160, 60 - 16)
        self.assertTrue({"/", "\\", "|", "."}.issubset(set(grid._chars)))
        position = positions[0]
        overlap = aquarium_scene.CompactGrid(160, 60)
        overlap.put_layered(position % 160, position // 160, "M", 0xFFFFFF, 5)
        scene._draw_foreground_coral(overlap, 0, 10)
        self.assertEqual(overlap._under_chars[position], "M")
        overlap.put_layered(position % 160, position // 160, "N", 0xFFFFFF, 11)
        self.assertEqual(overlap._chars[position], "N")

    def test_clearing_the_fish_selection_really_clears_the_fish(self):
        aquarium_scene.configure({"fish_species": []})
        scene = aquarium_scene.SharkAquarium(140, 60, random.Random(18), 2.1)
        scene.frame(aquarium_scene.CompactGrid(140, 60), 100, 0.03)
        self.assertEqual(scene.fish, [])


if __name__ == "__main__":
    unittest.main()
