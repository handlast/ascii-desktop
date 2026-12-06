import json
import math

import pytest

from action_demo import action
import action_library as actions
import glyph_scene_io as io
import glyph_vectors as gv
import mechanical_demo as demo


@pytest.fixture(scope="module")
def source():
    return demo.demo_source()


def compile_steps(source, *steps):
    return actions.apply_recipe(source, {"format": actions.FORMAT, "actions": list(steps)})


def test_hinge_gripper_and_slide_actually_move_characters(source):
    result = actions.apply_recipe(source, demo.demo_recipe())
    result = json.loads(json.dumps(result))
    motion = result["motions"]["factory-arm"]
    start, open_, finish = [gv.sample_motion(motion, timestamp) for timestamp in (0, 1, 2)]
    assert open_["bones"]["shoulder"][2] == pytest.approx(math.radians(-28))
    assert open_["bones"]["jaw-left"][2] == -open_["bones"]["jaw-right"][2]
    assert open_["bones"]["jaw-left"][2] == pytest.approx(math.radians(22))
    assert start == finish
    assert gv.sample_motion(result["motions"]["workpiece"], 1)["anchor"] == [55, 21, 0]
    a, b = [io.render_source(result, t) for t in (0, 1)]
    assert a["ascii"] != b["ascii"]
    arm = result["entities"][0]
    fixed_points = {i for i, glyph in enumerate(arm["glyphs"]) if glyph["part"] == "base"}
    def base(frame):
        return {p["glyph_index"] for p in frame["trace"]
                if p["entity"] == "factory-arm" and p["glyph_index"] in fixed_points}
    assert base(a) and base(b)
    seen = [{i: xyz for e, i, xyz in collect(result, t) if e == "factory-arm"
             and i in fixed_points} for t in (0, 1)]
    assert seen[0] == seen[1] and len(seen[0]) == len(fixed_points)


def collect(result, t):
    captured = []
    io.render_source(result, t, on_world_glyph=lambda e, i, pos:
                     captured.append((e.identifier, i, pos)))
    return captured


def test_external_gears_enforce_signed_teeth_ratio(source):
    result = compile_steps(source, action("factory-arm", "gear_pair",
                           gears=["jaw-left", "jaw-right"], axis="z",
                           driver_teeth=20, driven_teeth=40, rpm=60))
    pose = gv.sample_motion(result["motions"]["factory-arm"], 0.5)["bones"]
    assert pose["jaw-left"][2] == pytest.approx(math.pi)
    assert pose["jaw-right"][2] == pytest.approx(-math.pi / 2)


def test_motor_turns_bound_rotor(source):
    result = compile_steps(source, action("factory-arm", "motor_spin",
                                         bone="wrist", axis="x", rpm=-30))
    pose = gv.sample_motion(result["motions"]["factory-arm"], 1)["bones"]
    assert pose["wrist"][0] == pytest.approx(-math.pi)


@pytest.mark.parametrize("bad", [
    action("factory-arm", "gripper_cycle", jaws=["shoulder", "elbow"]),
    action("factory-arm", "gripper_cycle", jaws=["jaw-left", "jaw-left"]),
    action("factory-arm", "gear_pair", gears=["jaw-left", "jaw-right"], driven_teeth=0),
    action("factory-arm", "hinge_cycle", bone="elbow", sweep_deg=181),
])
def test_rejects_invalid_actuator_setup(source, bad):
    with pytest.raises(ValueError):
        compile_steps(source, bad)


@pytest.mark.parametrize("reverse", [False, True])
def test_rejects_two_drivers_on_same_joint_axis(source, reverse):
    steps = [action("factory-arm", "hinge_cycle", bone="elbow"),
             action("factory-arm", "bone_swing", bone="elbow")]
    with pytest.raises(ValueError, match="同时驱动"):
        compile_steps(source, *(reversed(steps) if reverse else steps))
