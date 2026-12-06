"""Prove that magic-circle layers, recipe and renderer stay in sync."""

import json
import math
import subprocess
import sys
from pathlib import Path

import action_library as actions
import glyph_scene_io as io
import glyph_vectors as gv
import magic_demo as demo


def test_circle_is_layered_and_semantically_labeled():
    outer, inner, core, runes = demo.build_circle()
    assert max(math.hypot(*v.position[:2]) for v in outer.glyphs) > 27
    assert max(math.hypot(*v.position[:2]) for v in inner.glyphs) < 19
    assert {"ascending-triangle", "descending-triangle"} < {v.part for v in inner.glyphs}
    assert max(math.hypot(*v.position[:2]) for v in core.glyphs) < 6
    assert {v.weights for v in runes.glyphs} == {(("orbit-pivot", 1.0),)}


def test_magic_recipe_animates_on_existing_renderer():
    source = actions.apply_recipe(demo.demo_source(), demo.demo_recipe())
    t = .625  # core pulse is at its peak
    poses = {key: gv.sample_motion(motion, t) for key, motion in source["motions"].items()}
    assert poses["outer-ring"]["rotation"][2] > 0 > poses["inner-ring"]["rotation"][2]
    assert poses["orbiting-runes"]["bones"]["orbit-pivot"][2] > 0
    assert math.isclose(poses["core"]["scale"][0], 1.35)
    assert math.isclose(poses["core"]["scale"][1], 1.35)

    still, moving = [io.render_source(source, time) for time in (0, t)]
    assert still["ascii"] != moving["ascii"]
    assert {cell["entity"] for cell in moving["trace"]} == set(poses)
    for entity_id in poses:
        assert [(c["x"], c["y"]) for c in still["trace"] if c["entity"] == entity_id] != [
            (c["x"], c["y"]) for c in moving["trace"] if c["entity"] == entity_id
        ]


def test_cli_emits_editable_recipe_and_replay(tmp_path):
    subprocess.run([sys.executable, str(Path(demo.__file__)), str(tmp_path)], check=True)
    for kind in ("source", "recipe", "catalog", "compiled"):
        assert (tmp_path / f"magic-demo.{kind}.json").is_file()
    source = json.loads((tmp_path / "magic-demo.source.json").read_text(encoding="utf-8"))
    recipe = json.loads((tmp_path / "magic-demo.recipe.json").read_text(encoding="utf-8"))
    recipe["actions"][0]["params"]["degrees_per_second"] = 70
    edited = actions.apply_recipe(source, recipe)
    angle = gv.sample_motion(edited["motions"]["outer-ring"], 1)["rotation"][2]
    assert math.isclose(angle, math.radians(70))
