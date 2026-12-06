"""A factory-arm rig and a sliding workpiece to exercise mechanical presets."""

import argparse
from dataclasses import replace
from pathlib import Path

import action_library as actions
from action_demo import action
import glyph_scene_io as io
import glyph_vectors as gv
import motion_presets as presets


def build_arm():
    bones = (
        gv.Bone("shoulder", None, (0, 0, 0)),
        gv.Bone("elbow", "shoulder", (0, 13, 0)),
        gv.Bone("wrist", "elbow", (12, 13, 0)),
        gv.Bone("jaw-left", "wrist", (12, 15, 0)),
        gv.Bone("jaw-right", "wrist", (12, 11, 0)),
    )
    glyphs = []

    def panel(part, xs, ys, char, color, bone=None):
        for x in xs:
            for y in ys:
                for z, nz in ((-1, -1), (1, 1)):
                    glyphs.append(gv.GlyphVector(
                        (x, y, z), (0, 0, nz), char, color,
                        weights=((bone, 1),) if bone else (), part=part,
                    ))

    panel("base", range(-6, 7), range(-3, 1), "▓", "#6c7a91")
    panel("upper-link", range(-1, 2), range(0, 14), "█", "#efa63b", "shoulder")
    panel("lower-link", range(0, 13), range(12, 15), "▓", "#eda73f", "elbow")
    panel("wrist", range(11, 14), range(11, 16), "█", "#a1d2df", "wrist")
    panel("jaw-left", range(12, 19), range(15, 17), "▒", "#e0f1f5", "jaw-left")
    panel("jaw-right", range(12, 19), range(10, 12), "▒", "#e0f1f5", "jaw-right")
    return gv.VectorEntity("factory-arm", "机械臂", "rigid articulated mechanism",
                           "painted alloy", tuple(glyphs), bones=bones)


def demo_source():
    workpiece = replace(gv.build_cube(resolution=6), identifier="workpiece", name="滑台工件")
    motions = {
        "factory-arm": presets.motion(base_pose={"anchor": [26, 23, 0]}),
        "workpiece": presets.motion(base_pose={"anchor": [67, 21, 0],
                                               "scale": [0.6, 0.6, 0.6]}),
    }
    return io.engine_source(gv.capture_motion_scene(
        (build_arm(), workpiece), motions, (0,), 92, 34, include_trace=False,
        title="机械动作：固定底座、关节、夹爪与滑台",
    ))


def demo_recipe():
    return {"format": actions.FORMAT, "actions": [
        action("factory-arm", "hinge_cycle", bone="shoulder", sweep_deg=-28, frequency_hz=0.5),
        action("factory-arm", "hinge_cycle", bone="elbow", sweep_deg=35, frequency_hz=0.5),
        action("factory-arm", "gripper_cycle", jaws=["jaw-left", "jaw-right"],
               opening_deg=44, frequency_hz=0.5),
        action("workpiece", "linear_slide", axis="x", stroke_units=-12, frequency_hz=0.5),
    ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    source, recipe = demo_source(), demo_recipe()
    for name, obj in (("source", source), ("recipe", recipe), ("catalog", actions.catalog(source)),
                      ("compiled", actions.apply_recipe(source, recipe))):
        actions.write_json(args.directory / f"mechanical-demo.{name}.json", obj)


if __name__ == "__main__":
    main()
