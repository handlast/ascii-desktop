"""A headless three-object evolution example, using only reusable presets."""

import argparse
from dataclasses import replace
import math
from pathlib import Path

from action_demo import build_rabbit
from action_library import write_json
from assembly_presets import attach_rigid
from glyph_interaction import ContactTracker, PreparedContacts
from interaction_rules import PreparedRules
import glyph_scene_io as io
import glyph_vectors as gv
import motion_presets as presets


def armor():
    glyphs = tuple(
        gv.GlyphVector((x, y, z), (0, 0, 1), "▓" if abs(x) > 2 else "█",
                       "#74888c" if abs(x) > 2 else "#b4c7ca", part="chest")
        for y in range(-4, 5) for x in range(-5, 6)
        if y <= 2 or abs(x) >= 2 for z in (0, 0.8)
    )
    return gv.VectorEntity("armor", "战甲", "rigid-attachment", "alloy", glyphs, splat_radius=1)


def circle():
    glyphs = []
    for radius, count in ((0, 1), (2, 12), (4, 20), (6, 32), (8, 48), (10, 56)):
        for i in range(count):
            angle = math.tau * i / count
            glyphs.append(gv.GlyphVector(
                (radius * math.cos(angle), radius * math.sin(angle), 0),
                (0, 0, 1), "✦" if radius == 10 and i % 7 == 0 else "·",
                "#88d6b0", part="activation-field",
            ))
    return gv.VectorEntity("circle", "进化阵", "catalyst", "arcane glyph", tuple(glyphs))


def build():
    rabbit = build_rabbit()
    suit = armor()
    catalyst = circle()
    result = attach_rigid(rabbit, suit, offset_xyz=(0, -1, 5.5), part_prefix="armor")
    result = replace(result, identifier="armored-rabbit", name="穿甲兔子",
                     description="原兔子骨骼和外形保留；胸甲作为刚性部件挂接。")
    motion = {
        "rabbit": presets.motion({"anchor": [18, 21, 0], "scale": [.53] * 3}),
        "armor": presets.motion({"anchor": [74, 23, 0], "scale": [.67] * 3}),
        "circle": presets.motion({"anchor": [46, 23, 0]}),
    }
    source = io.engine_source(gv.capture_motion_scene(
        (rabbit, suit, catalyst), motion, (0,), 94, 36, include_trace=False,
        title="三件物品触发挂接与演化",
    ))
    recipe = {
        "format": "glyph-interaction-rules/1",
        "templates": {
            "armored": {"entity": gv._serialize_entity(result),
                        "pose": {"anchor": [46, 23, 1], "scale": [.63] * 3}},
        },
        "rules": [
            {"id": "evolve", "entities": ["rabbit", "armor", "circle"],
             "contacts": [["rabbit", "circle"], ["armor", "circle"]],
             "action": "merge", "template": "armored", "consume": ["rabbit", "armor"],
             "placement": "authored"},
        ],
    }
    return source, recipe


def move_anchor(source, entity_id, x, y):
    """This is the same scene-state change a pointer drag would issue."""
    motions = dict(source["motions"])
    entry = dict(motions[entity_id])
    pose = dict(entry["base_pose"])
    pose["anchor"] = [x, y, pose["anchor"][2]]
    entry["base_pose"] = pose
    motions[entity_id] = entry
    return {**source, "motions": motions}


def run_demo(source, recipe):
    tracker = ContactTracker()
    steps = [(0, None), (1, ("rabbit", 43, 23)), (2, ("armor", 50, 23)), (3, None)]
    receiver = []
    engine = PreparedContacts(source, radius=.8, include_cross_occlusions=False)
    rules = PreparedRules(source, recipe)
    overrides = {}
    for timestamp, movement in steps:
        if movement:
            source = move_anchor(source, *movement)
            identifier = movement[0]
            overrides[identifier] = {"anchor": source["motions"][identifier]["base_pose"]["anchor"]}
        report, frame = engine.sample(timestamp, base_pose_overrides=overrides)
        events = tracker.update(report)
        source, effects = rules.apply(source, events, timestamp, contact_report=report)
        if effects:
            # Only a changed entity set requires a fresh geometry cache.
            engine = PreparedContacts(source, radius=.8, include_cross_occlusions=False)
            overrides.clear()
            _, frame = engine.sample(timestamp)
        receiver.append({
            "time": timestamp, "move": movement, "contacts": report["contacts"],
            "events": events, "effects": effects,
            "ids": [item["id"] for item in source["entities"]],
            "ascii": frame["ascii"],
        })
    return receiver


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    source, rules = build()
    for name, data in (("source", source), ("rules", rules), ("frames", run_demo(source, rules))):
        write_json(args.directory / f"evolution-demo.{name}.json", data)


if __name__ == "__main__":
    main()
