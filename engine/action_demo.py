"""Build a rigged rabbit and cube plus one editable action recipe."""

import argparse
from dataclasses import replace
import math
from pathlib import Path

import action_library as actions
import glyph_scene_io as io
import glyph_vectors as gv
import motion_presets as presets


def build_rabbit():
    glyphs = []

    def shell(part, center, radius, color, char, bone=None):
        weights = ((bone, 1.0),) if bone else ()
        for ring in range(1, 8):
            polar = math.pi * ring / 8
            for step in range(14):
                around = math.tau * (step + (ring % 2) * 0.5) / 14
                normal = (math.sin(polar) * math.cos(around), math.cos(polar),
                          math.sin(polar) * math.sin(around))
                position = tuple(c + r * n for c, r, n in zip(center, radius, normal))
                glyphs.append(gv.GlyphVector(
                    position, gv._normalize(tuple(n / r for n, r in zip(normal, radius))),
                    char, color, weights=weights, part=part,
                ))

    specs = [
        ("body", (0, 0, 0), (9, 7, 5), "#b6d8e9", "▓", None),
        ("head", (7, 6, 0), (5, 5, 4), "#e4eff5", "▒", None),
        ("ear-left", (6, 15, 1.8), (1.9, 6, 1.2), "#f1afce", "▒", "ear-left"),
        ("ear-right", (9, 14, -1.8), (1.7, 5, 1.2), "#a5c5d8", "░", "ear-right"),
        ("tail", (-10, 1, 0), (3, 2.4, 2.8), "#e4eff5", "▒", "tail"),
        ("forefoot", (5, -6, 1.7), (3, 2, 2), "#d0e4f1", "▒", "foreleg"),
        ("hindfoot", (-5, -6, 1.8), (3.9, 2, 2.2), "#d0e4f1", "▒", "hindleg"),
    ]
    for spec in specs:
        shell(*spec)
    glyphs.append(gv.GlyphVector((9, 7.5, 3.9), (0, 0, 1), "●", "#182638", part="eye"))
    bones = (
        gv.Bone("ear-left", None, (6, 10, 1.8)),
        gv.Bone("ear-right", None, (9, 10, -1.8)),
        gv.Bone("tail", None, (-7, 1, 0)),
        gv.Bone("foreleg", None, (5, -3, 1.7)),
        gv.Bone("hindleg", None, (-5, -3, 1.8)),
    )
    return gv.VectorEntity(
        "rabbit", "兔子", "rigged-animal", "fur", tuple(glyphs), bones=bones,
        description="有两只可独立摆动的耳朵、一条尾巴和两条可摆动的侧视腿。",
        splat_radius=1,
    )


def demo_source():
    block = replace(gv.build_cube(resolution=8), identifier="block", name="方块")
    entities = (build_rabbit(), block)
    motions = {
        "rabbit": presets.motion(base_pose={"anchor": [23, 23, 0]}),
        "block": presets.motion(base_pose={"anchor": [66, 19, 0], "rotation": [0.5, 0.6, 0]}),
    }
    document = gv.capture_motion_scene(entities, motions, (0.0,), 90, 34, include_trace=False)
    return io.engine_source(document)


def action(entity, action_id, **params):
    return {"entity_id": entity, "action": action_id, "params": params}


def demo_recipe():
    return {"format": actions.FORMAT, "actions": [
        action("rabbit", "stand", sway_deg=0),
        action("rabbit", "ear_twitch", bone="ear-left", amplitude_deg=18, frequency_hz=2),
        action("rabbit", "tail_wag", bones=["tail"], axis="z", amplitude_deg=32, frequency_hz=2),
        action("block", "flip", axis="y", period_seconds=2.4),
        action("block", "stretch", axis="x", amount_pct=35, frequency_hz=1.25),
        action("block", "squash", axis="y", amount_pct=25, frequency_hz=1.25),
    ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    source, recipe = demo_source(), demo_recipe()
    for name, obj in (
        ("action-demo.source.json", source),
        ("action-demo.recipe.json", recipe),
        ("action-demo.catalog.json", actions.catalog(source)),
        ("action-demo.compiled.json", actions.apply_recipe(source, recipe)),
    ):
        actions.write_json(args.directory / name, obj)


if __name__ == "__main__":
    main()
