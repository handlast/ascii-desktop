import copy
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

import action_demo as demo
import action_library as actions
import glyph_scene_io as io
import glyph_vectors as gv


@pytest.fixture(scope="module")
def source():
    return demo.demo_source()


def apply(source, *items):
    return actions.apply_recipe(source, {"format": actions.FORMAT, "actions": list(items)})


def test_demo_compiles_and_renders_distinct_frames(source):
    before = copy.deepcopy(source)
    result = actions.apply_recipe(source, demo.demo_recipe())
    assert before == source
    assert io.render_source(result, 0)["ascii"] != io.render_source(result, 0.125)["ascii"]
    root = gv.sample_motion(result["motions"]["rabbit"], 0.125)["bones"]
    assert root["ear-left"][2] == pytest.approx(math.radians(18))
    assert "ear-right" not in root
    assert root["tail"][2] > 0


def test_stretch_and_squash_return_to_rest_without_inverting(source):
    source = copy.deepcopy(source)
    source["motions"]["block"]["base_pose"]["scale"] = [2, 2, 2]
    result = apply(source,
                   demo.action("block", "stretch", axis="x", amount_pct=50),
                   demo.action("block", "squash", axis="y", amount_pct=80))
    motion = result["motions"]["block"]
    assert gv.sample_motion(motion, 0)["scale"] == [2, 2, 2]
    assert gv.sample_motion(motion, .5)["scale"] == pytest.approx([3, .4, 2])
    assert gv.sample_motion(motion, 1)["scale"] == pytest.approx([2, 2, 2])
    assert result["motions"]["rabbit"] == source["motions"]["rabbit"]


@pytest.mark.parametrize("step, error", [
    (demo.action("rabbit", "teleport"), "未知动作"),
    (demo.action("rabbit", "ear_twitch", bone="invisible-ear"), "骨骼不存在"),
    (demo.action("rabbit", "tail_wag", bones=["tail", "ear-left"]), "父骨骼"),
    (demo.action("block", "squash", amount_pct=100), "amount_pct"),
    (demo.action("block", "stretch", frequency_hz=float("nan")), "frequency_hz"),
    (demo.action("block", "flip", mirrored=True), "未定义"),
])
def test_bad_llm_arguments_are_rejected(source, step, error):
    with pytest.raises(ValueError, match=error):
        apply(source, step)


def test_conflicting_scale_rejected(source):
    with pytest.raises(ValueError, match="叠加"):
        apply(source, demo.action("block", "stretch"), demo.action("block", "squash"))


def test_walk_uses_two_phase_groups_and_keeps_stance_base(source):
    result = apply(source, demo.action("rabbit", "stand", sway_deg=0),
                   demo.action("rabbit", "walk", frequency_hz=1,
                               bones=["foreleg", "hindleg"], body_bob_cells=0))
    motion = result["motions"]["rabbit"]
    pose = gv.sample_motion(motion, .25)
    assert pose["bones"]["foreleg"][2] == pytest.approx(math.radians(20))
    assert pose["bones"]["hindleg"][2] == pytest.approx(-math.radians(20))
    assert pose["anchor"] == source["motions"]["rabbit"]["base_pose"]["anchor"]


def test_catalog_and_compile_from_command_line(tmp_path):
    def run(script, *args):
        subprocess.run([sys.executable, str(Path(actions.__file__).with_name(script)),
                        *map(str, args)], check=True)
    run("action_demo.py", tmp_path)
    source, recipe, compiled = [tmp_path / f"action-demo.{kind}.json"
                                for kind in ("source", "recipe", "compiled")]
    edited = json.loads(recipe.read_text(encoding="utf-8"))
    edited["actions"][1]["params"]["amplitude_deg"] = 25
    actions.write_json(recipe, edited)
    run("action_library.py", source, compiled, "--recipe", recipe)
    result = json.loads(compiled.read_text(encoding="utf-8"))
    assert gv.sample_motion(result["motions"]["rabbit"], .125)["bones"]["ear-left"][2] == pytest.approx(math.radians(25))
    info = json.loads((tmp_path / "action-demo.catalog.json").read_text(encoding="utf-8"))
    assert any(bone["id"] == "ear-left" for bone in info["entities"][0]["bones"])
    assert {"swim", "flap", "crawl", "breathe", "jump"} <= info["actions"].keys()
