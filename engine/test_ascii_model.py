import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from PIL import Image, ImageDraw

import ascii_model


class EditableModelTest(unittest.TestCase):
    def test_hundreds_of_layers_survive_save_load_with_opacity_and_offsets(self):
        document = ascii_model.new_document("测试")
        near = document["models"]["near"]
        near["layers"] = []
        for index in range(300):
            item = ascii_model.layer(f"色层 {index}")
            item["opacity"] = 200
            item["cells"][(2, 3)] = ("·", f"#{index % 256:02x}80c0", 160, index % 16, 3)
            near["layers"].append(item)
        near["layers"][100]["visible"] = False
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "model.json"
            ascii_model.save(document, path)
            loaded = ascii_model.load(path)
        self.assertEqual(ascii_model.serialize(loaded), ascii_model.serialize(document))
        glyphs = list(ascii_model.iter_glyphs(loaded["models"]["near"]))
        self.assertEqual(len(glyphs), 299)
        self.assertEqual(glyphs[0], (2, 3, "·", ascii_model.colorref("#0080c0"), 125, 3))
        self.assertEqual(glyphs[-1][-1], (299 % 16 << 4) | 3)

    def test_image_import_builds_three_editable_models_without_background(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fish.png"
            picture = Image.new("RGB", (80, 40), "white")
            ImageDraw.Draw(picture).ellipse((16, 8, 64, 32), fill="#2463a0")
            picture.save(path)
            document = ascii_model.from_image(path, 80, True, 20,
                                              glyph_mode="natural")
        self.assertEqual([document["models"][key]["width"] for key in ascii_model.DISTANCES],
                         [80, 40, 20])
        for distance in ascii_model.DISTANCES:
            canvas = document["models"][distance]
            cells = canvas["layers"][0]["cells"]
            self.assertTrue(cells)
            self.assertNotIn((0, 0), cells)
            self.assertEqual(len(canvas["layers"]), 3)
        imported = set(document["models"]["near"]["layers"][0]["cells"].values())
        self.assertTrue(any(cell[0] in "≋≈~·:/\\+*=" for cell in imported))
        self.assertEqual(ascii_model.deserialize(ascii_model.serialize(document)), document)

    def test_rejects_invalid_cell_without_replacing_existing_file(self):
        document = ascii_model.new_document()
        document["models"]["near"]["layers"][0]["cells"][(0, 0)] = ("XX", "#ffffff", 255, 0, 0)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "model.json"
            path.write_text("existing", encoding="utf-8")
            with self.assertRaises(ValueError):
                ascii_model.save(document, path)
            self.assertEqual(path.read_text(encoding="utf-8"), "existing")

    def test_existing_fish_models_can_be_loaded_for_editing(self):
        import aquarium_scene

        for name in aquarium_scene.ALL_SPECIES:
            with self.subTest(species=name):
                document = ascii_model.from_species(name)
                for distance in ascii_model.DISTANCES:
                    self.assertTrue(list(ascii_model.iter_glyphs(document["models"][distance])))

    def test_authored_layers_reach_the_wallpaper_sprite(self):
        import random
        import aquarium_scene

        model = ascii_model.blank_model(20, 10)
        model["layers"] = []
        for index in range(300):
            item = ascii_model.layer(str(index))
            item["cells"][(10, 5)] = ("*", "#4080c0", 128, 3, 7)
            model["layers"].append(item)
        scene = aquarium_scene.SharkAquarium(200, 80, random.Random(4), 2.1)
        fish = scene._spawn("shark", "near", 0)
        scene.use_authored(fish, model)
        mask = scene._get_sprite_mask(fish, fish["pattern"], fish["levels"], 1, 0,
                                      fish["scale"], fish["detail"], "1", fish["colors"],
                                      scene.aspect, "shark")
        self.assertEqual(len(mask.chars), 300)
        self.assertEqual(set(mask.alphas), {128})
        fish.update(x=0.5, y=0.5, vx=0.0, vy=0.0, phase=0.0, wave=0.0, dir=1)
        grid = aquarium_scene.CompactGrid(200, 80)
        scene._draw_moving(grid, fish["pattern"], fish, 0, wrap_pad=8, depth=3)
        self.assertEqual(max(map(len, grid._multi.values())), 300)

    def test_wallpaper_rejects_unapproved_or_changed_models(self):
        import hashlib
        import aquarium_scene

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            approved = root / "approved_models"
            approved.mkdir()
            model_path = approved / "shark.json"
            original = ascii_model.new_document()
            extra = ascii_model.layer("附加色层")
            extra["cells"][(1, 1)] = ("/", "#aabbcc", 70, 5, 3)
            original["models"]["near"]["layers"].append(extra)
            ascii_model.save(original, model_path)
            signature = approved / "shark.sha256"
            with patch.object(aquarium_scene, "__file__", str(root / "aquarium_scene.py")):
                with self.assertLogs(level="WARNING"):
                    self.assertEqual(aquarium_scene.load_approved_models(), {})
                signature.write_text(hashlib.sha256(model_path.read_bytes()).hexdigest(), encoding="ascii")
                self.assertIn("shark", aquarium_scene.load_approved_models())
                self.assertEqual(ascii_model.from_species("shark"), original)
                model_path.write_text("{}", encoding="utf-8")
                with self.assertLogs(level="WARNING"):
                    self.assertEqual(aquarium_scene.load_approved_models(), {})


if __name__ == "__main__":
    unittest.main()
