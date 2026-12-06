"""Render a moving glyph object that activates a 3D contact indicator."""

import argparse
import json
from pathlib import Path

from glyph_interaction import ContactTracker, PreparedContacts, indicator_frame
import glyph_scene_io as io
import glyph_vectors as gv
import motion_presets as presets


def build_source():
    make = gv.GlyphVector
    normal, amber, blue = (0, 0, 1), "#ffbe60", "#5ccfea"
    sensor = gv.VectorEntity(
        "sensor", "接触传感器", "solid-glyph", "amber",
        (make((0, 0, 0), normal, "o", amber, part="trigger"),),
    )
    shuttle = gv.VectorEntity(
        "shuttle", "滑块", "solid-glyph", "blue",
        tuple(make((0, y, 0), normal, "#", blue, part="body") for y in (-2.2, 0, 2.2)),
    )
    motions = {
        "sensor": presets.motion(base_pose={"anchor": [12, 4, 0]}),
        "shuttle": presets.motion(base_pose={"anchor": [5, 4, -0.25]},
                                  tracks=[presets.linear(("anchor", 0), 7)]),
    }
    doc = gv.capture_motion_scene(
        (sensor, shuttle), motions, (0,), 24, 9, title="由三维字符体积触发的指示器",
        include_trace=False,
    )
    return io.engine_source(doc)


def run_demo(source=None):
    source = build_source() if source is None else source
    tracker, sampler = ContactTracker(), PreparedContacts(source)
    output = []
    for time in (0, 0.75, 1, 1.125, 2):
        report, frame = sampler.sample(time)
        output.append({
            "contact": report, "events": tracker.update(report),
            "display": indicator_frame(frame, report, "sensor", "shuttle"),
        })
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    source = build_source()
    for name, item in (("interaction-demo.source.json", source),
                       ("interaction-demo.frames.json", run_demo(source))):
        (args.directory / name).write_text(
            json.dumps(item, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
