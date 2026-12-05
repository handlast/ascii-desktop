"""Rocket and bird examples using the same glyph-motion renderer."""

import argparse
import json
import math
from pathlib import Path

import glyph_scene_io
import glyph_vectors as gv


COLUMNS, ROWS = 108, 48
TITLE = "字符向量运动：火箭与飞鸟"


def build_rocket():
    glyphs = []
    for y in range(-18, 24):
        radius = 5.8 if y <= 11 else 0.45 + 5.35 * ((23 - y) / 12) ** 0.75
        for step in range(20):
            angle = math.tau * (step + (y % 2) * 0.5) / 20
            c, s = math.cos(angle), math.sin(angle)
            x, z = radius * c, radius * s
            part = "nose" if y >= 12 else "hull"
            color = "#ea655d" if y >= 12 or -13 <= y <= -10 else "#d8e9ef"
            if y < -15:
                part, color = "nozzle", "#627588"
            char = "░" if step % 3 == 0 else "▒"
            if s > 0 and (x / 2.9) ** 2 + ((y - 4) / 4.8) ** 2 < 1:
                part, color, char = "porthole", "#74d6f1", "▓"
            glyphs.append(gv.GlyphVector((x, y, z), (c, 0, s), char, color, part=part))

    for blade in range(4):
        angle = math.tau * blade / 4 + 0.26
        c, s = math.cos(angle), math.sin(angle)
        for y in range(-21, -9):
            reach = 5.8 + (-(y + 9)) * 0.49
            for radius_step in range(int(reach - 5.8) + 1):
                radius = 5.8 + radius_step
                glyphs.append(gv.GlyphVector(
                    (radius * c, y, radius * s), (-s, 0, c), "/", "#d34f53", part=f"fin-{blade}",
                ))
    return gv.VectorEntity(
        "rocket", "火箭", "rigid-body", "painted hull", tuple(glyphs), splat_radius=1,
        description="银色单体箭身、红色头锥和尾翼，沿画布向上平移。",
        geometry_source="motion_examples.build_rocket",
    )


def build_bird():
    glyphs = []
    bones = []
    for x in range(-12, 14):
        if x <= 5:
            radius = 4.8 * math.sqrt(max(0.06, 1 - ((x + 2.0) / 12) ** 2))
            neck_y = max(0, x - 1) * 0.38
        else:
            radius = 3.7 * math.sqrt(max(0.07, 1 - ((x - 8.8) / 5.0) ** 2))
            neck_y = 3.0
        for step in range(16):
            angle = math.tau * step / 16
            c, s = math.cos(angle), math.sin(angle)
            color = "#f5eedc" if x > 5 else "#edf1e9" if c > -0.35 else "#93abb5"
            char = "░" if step % 3 == 0 else "▒"
            glyphs.append(gv.GlyphVector(
                (x, neck_y + radius * c, radius * s), (0, c, s), char, color,
                part="head" if x > 5 else "body",
            ))

    for side in (-1, 1):
        glyphs.append(gv.GlyphVector(
            (9.8, 4.6, 4.4 * side), (0, 0, side), "◉", "#213c47", part="eye",
        ))
        wing = f"wing-{side:+d}"
        tip = f"tip-{side:+d}"
        bones.append(gv.Bone(wing, None, (0, 1, side * 3)))
        bones.append(gv.Bone(tip, wing, (-3, 0.7, side * 16)))
        for step in range(24):
            span = step / 23
            z = side * (3 + 25 * span)
            front = 5.0 - 8.0 * span ** 1.55
            chord = 8.5 * (1 - span ** 1.6) + 0.75
            blend = min(1, max(0, (span - 0.42) / 0.22))
            weights = ((wing, 1 - blend), (tip, blend))
            for along in range(math.ceil(chord)):
                fraction = along / chord
                x = front - along * 1.35 - 4 * span
                y = 1.1 - span + math.sin(math.pi * fraction) * 1.0
                edge = fraction > 0.60
                color = "#526b7f" if edge or span > 0.86 else "#c9dce1"
                glyphs.append(gv.GlyphVector(
                    (x, y, z), (0, 1, 0), "╱" if edge else "░",
                    color, 255, weights, wing,
                ))
    for x in range(12, 18):
        taper = (18 - x) / 6
        for side in (-1, 1):
            glyphs.append(gv.GlyphVector(
                (x, 2.5 + taper * 1.5, side * taper * 1.35),
                (0.3, 0.2, side * math.sqrt(0.87)), "─", "#f5b44c", part="beak",
            ))
    for x in range(-20, -10):
        width = 2 + (-x - 11) // 3
        for z in range(-width, width + 1):
            glyphs.append(gv.GlyphVector((x, 0.4, z), (0, 1, 0), "░", "#acc3cd", part="tail"))
    return gv.VectorEntity(
        "bird", "飞鸟", "articulated-animal", "feathers", tuple(glyphs),
        bones=tuple(bones), splat_radius=1,
        description="躯干为刚体，两翼各有肩关节与翼尖关节，翼尖延后收折。",
        geometry_source="motion_examples.build_bird",
    )


def motions():
    return {
        "rocket": {
            "format": gv.MOTION_FORMAT,
            "base_pose": {"anchor": [22, 34, 0]},
            "tracks": [{"target": ["anchor", 1], "mode": "linear", "rate": -7}],
        },
        "bird": {
            "format": gv.MOTION_FORMAT,
            "base_pose": {"anchor": [65, 25, 0], "rotation": [0.68, 0.34, -0.13]},
            "tracks": [
                {"target": ["anchor", 0], "mode": "linear", "rate": 4},
                {"target": ["anchor", 1], "mode": "sine", "amplitude": 1.2, "omega": 5.5},
                *[
                    {"target": ["bones", f"{part}-{side:+d}", 0], "mode": "sine",
                     "amplitude": -side * amplitude, "omega": 5.5, "phase": lag}
                    for side in (-1, 1)
                    for part, amplitude, lag in (("wing", 0.55, 0), ("tip", 0.32, -0.95))
                ],
            ],
        },
    }


def capture(timestamps=(0.0, 0.35, 0.85, 3.0), *, include_trace=True):
    return gv.capture_motion_scene(
        (build_rocket(), build_bird()), motions(), timestamps, COLUMNS, ROWS,
        title=TITLE, include_trace=include_trace,
    )


def main():
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--source", type=Path, help="also write the replayable engine JSON")
    args = parser.parse_args()
    document = capture(include_trace=False)
    gv.save_markdown(document, args.output)
    if args.source:
        payload = glyph_scene_io.engine_source(document)
        args.source.write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2)
                               + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
