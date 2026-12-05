import json
import importlib.machinery
import importlib.util
import os
import random
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import ascii_model
import ascii_model_cli
import aquarium_scene
import fish_art_baseline


class ModelCliTest(unittest.TestCase):
    def test_wallpaper_uses_baseline_until_an_authored_model_is_approved(self):
        with mock.patch.object(aquarium_scene, "RELEASE_BASELINE", True), \
             mock.patch.object(aquarium_scene, "load_approved_models", return_value={}):
            scene = aquarium_scene.SharkAquarium(160, 60, random.Random(1), 2.1)
            whale = scene._spawn("blue_whale", "near", 0)
            self.assertEqual(whale["pattern"], fish_art_baseline.MODELS["near"]["blue_whale"])
            mask = scene._get_sprite_mask(whale, whale["pattern"], whale["levels"], 1, 0,
                                          whale["scale"], whale["detail"], "1", whale["colors"],
                                          scene.aspect, "blue_whale")
            self.assertTrue(mask.chars)
            model = ascii_model.new_document("approved")["models"]["near"]
            model["layers"][0]["cells"][(2, 2)] = ("X", "#ff00ff", 255, 0, 0)
            scene.use_authored(whale, model)
            authored = scene._get_sprite_mask(whale, whale["pattern"], whale["levels"], 1, 0,
                                              whale["scale"], whale["detail"], "1", whale["colors"],
                                              scene.aspect, "blue_whale")
            self.assertIn("X", authored.chars)

    def test_species_import_starts_from_the_released_blue_whale(self):
        with mock.patch.object(aquarium_scene, "RELEASE_BASELINE", False), \
             mock.patch.object(aquarium_scene, "load_approved_models", return_value={}):
            scene = aquarium_scene.SharkAquarium(512, 152, random.Random(0), 2.1)
            whale = scene._spawn("blue_whale", "near", 0, baseline=True)
            mask = scene._get_sprite_mask(whale, whale["pattern"], whale["levels"], 1, 0,
                                          whale["scale"], whale["detail"], "1", whale["colors"],
                                          scene.aspect, "blue_whale")
            imported = ascii_model.from_species("blue_whale")["models"]["near"]
            self.assertEqual((imported["width"], imported["height"]), (mask.width, mask.height))

    def test_wallpaper_entry_enables_released_baseline(self):
        path = Path(__file__).with_name("ascii_wallpaper.pyw")
        loader = importlib.machinery.SourceFileLoader("wallpaper_gate_test", str(path))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(module)
        with mock.patch.object(aquarium_scene, "RELEASE_BASELINE", False), \
             mock.patch.object(sys, "argv", [str(path), "--preview"]), \
             mock.patch.object(module.desktop, "set_dpi_aware"), mock.patch.object(module, "App") as app:
            module.main()
            self.assertTrue(aquarium_scene.RELEASE_BASELINE)
            app.return_value.run.assert_called_once()

    def test_cli_batch_edit_is_atomic_and_inspectable(self):
        script = Path(__file__).with_name("ascii_model_cli.py")

        def run(*args):
            return subprocess.run([sys.executable, "-X", "utf8", str(script), *map(str, args)],
                                  capture_output=True, text=True, encoding="utf-8", check=False)

        species = run("species")
        self.assertEqual(species.returncode, 0, species.stderr)
        self.assertEqual(json.loads(species.stdout)["species"]["blue_whale"], "蓝鲸")
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / "model.json"
            patch = Path(directory) / "patch.json"
            result = run("new", project, "--width", 48, "--height", 24)
            self.assertEqual(result.returncode, 0, result.stderr)
            operations = [
                {"op": "layer_add", "lod": "near", "name": "刺", "opacity": 180},
                {"op": "set", "lod": "near", "layer": "刺", "x": 4, "y": 3,
                 "char": "^", "color": "#ffc090", "alpha": 200, "ox": 3, "oy": 7},
            ]
            patch.write_text(json.dumps(operations), encoding="utf-8")
            result = run("apply", project, patch)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = run("inspect", project, "--cells")
            self.assertEqual(result.returncode, 0, result.stderr)
            parsed = json.loads(result.stdout)
            self.assertEqual(parsed["models"]["near"]["layers"][-1]["cells"][0],
                             [4, 3, "^", "#ffc090", 200, 3, 7])
            before = project.read_bytes()
            operations.append({"op": "set", "lod": "near", "layer": "刺", "x": 500, "y": 0,
                               "char": "!", "color": "#ffffff"})
            patch.write_text(json.dumps(operations), encoding="utf-8")
            result = run("apply", project, patch)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(project.read_bytes(), before)
            result = run("export-python", project, project)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(project.read_bytes(), before)
            result = run("preview", project, "--species", "shark", "--output", project)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(project.read_bytes(), before)
            operation = {"op": "set", "lod": "near", "layer": "刺", "x": 4, "y": 3,
                         "char": "鱼", "color": "#ffc090"}
            environment = {**os.environ, "PYTHONIOENCODING": "cp936"}
            result = subprocess.run([sys.executable, str(script), "apply", str(project), "-"],
                                    input=json.dumps([operation], ensure_ascii=False).encode("utf-8"),
                                    capture_output=True, env=environment, check=False)
            self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8"))
            self.assertTrue(json.loads(result.stdout.decode("utf-8"))["ok"])
            self.assertEqual(ascii_model.load(project)["models"]["near"]["layers"][-1]
                             ["cells"][(4, 3)][0], "鱼")

    def test_approval_requires_matching_preview_and_preserves_previous_model(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project, preview = root / "project.json", root / "preview.png"
            approved = root / "approved"
            ascii_model.save(ascii_model.new_document("first"), project)
            preview.write_bytes(b"test-preview")

            def write_receipt():
                data = {"version": 1, "project_sha256": ascii_model_cli.digest(project),
                        "renderer_sha256": ascii_model_cli.renderer_digest(), "species": "shark",
                        "preview_sha256": ascii_model_cli.digest(preview)}
                ascii_model_cli.receipt_path(preview).write_text(json.dumps(data), encoding="utf-8")

            write_receipt()
            target = ascii_model_cli.approve_model(project, "shark", preview, approved)
            old_digest = ascii_model_cli.digest(target)
            self.assertEqual((approved / "shark.sha256").read_text(encoding="ascii").strip(), old_digest)
            ascii_model.save(ascii_model.new_document("second"), project)
            with self.assertRaises(ValueError):
                ascii_model_cli.approve_model(project, "shark", preview, approved)
            self.assertEqual(ascii_model_cli.digest(target), old_digest)
            write_receipt()
            ascii_model_cli.approve_model(project, "shark", preview, approved)
            self.assertTrue((approved / "history" / f"shark.{old_digest}.json").is_file())


if __name__ == "__main__":
    unittest.main()
