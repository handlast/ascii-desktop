"""A text-editable magic circle built from native glyph vectors."""

import argparse
import math
from pathlib import Path

import action_library as actions
import glyph_scene_io as io
import glyph_vectors as gv
import motion_presets as presets


CANVAS = (72, 32)


def _glyph(x, y, z, char, color, part, *, bone=None):
    weights = ((bone, 1.0),) if bone else ()
    return gv.GlyphVector((x, y, z), (0, 0, 1), char, color,
                          weights=weights, part=part)


def _radial(radius, angle, z, char, color, part, *, bone=None):
    return _glyph(radius * math.cos(angle), radius * math.sin(angle),
                  z, char, color, part, bone=bone)


def _circle(radius, count, z, char, color, part):
    return [
        _radial(radius, math.tau * i / count, z, char, color, part)
        for i in range(count)
    ]


def _polygon(radius, sides, phase, z, char, color, part):
    vertices = [(radius * math.cos(phase + math.tau * i / sides),
                 radius * math.sin(phase + math.tau * i / sides))
                for i in range(sides)]
    glyphs = []
    for (ax, ay), (bx, by) in zip(vertices, vertices[1:] + vertices[:1]):
        count = math.ceil(math.hypot(bx - ax, by - ay) / 1.25)
        for i in range(count):
            t = i / count
            glyphs.append(_glyph(ax + (bx - ax) * t, ay + (by - ay) * t,
                                 z, char, color, part))
    return glyphs


def _entity(identifier, name, glyphs, description, bones=()):
    return gv.VectorEntity(
        identifier, name, "arcane-sigil", "light", tuple(glyphs), bones=bones,
        description=description, geometry_source="magic_demo.build_circle",
    )


def build_circle():
    outer = _circle(28, 168, 0, "·", "#658ff0", "outer-rim")
    outer += _circle(24, 144, 0, "·", "#6590c8", "inner-rim")
    for i, rune in enumerate("✶◇△⊕✦☾✶◇△⊕✦☼"):
        outer.append(_radial(26, math.tau * i / 12, 1, rune, "#bbcbff", "ring-rune"))
    inner = _circle(18, 108, .4, "·", "#a16ddb", "sigil-ring")
    inner += _polygon(16.5, 3, math.pi / 2, .8, "▫", "#cd8de2", "ascending-triangle")
    inner += _polygon(16.5, 3, -math.pi / 2, .8, "▫", "#8d87eb", "descending-triangle")
    core = _circle(5.5, 28, 1.5, "·", "#f4cb76", "core-rim")
    core += _polygon(4.5, 4, 0, 2, "✧", "#ffe8ab", "core-diamond")
    core.append(_glyph(0, 0, 2.1, "✦", "#fff3d0", "center"))
    satellites = [
        _radial(radius, angle, 2.2, char, "#f5acd9", "orbiting-rune", bone="orbit-pivot")
        for radius, angle, char in ((20.5, .3, "✷"), (21.5, .85, "✧"), (20, 3.75, "◆"))
    ]
    return (
        _entity("outer-ring", "外环", outer, "双层圆环，十二枚符文标记。"),
        _entity("inner-ring", "内阵", inner, "圆形内环内交错两枚三角符印。"),
        _entity("core", "阵心", core, "可独立缩放的菱形阵心。"),
        _entity("orbiting-runes", "游动符文", satellites, "沿阵心骨骼转动的三枚符文。",
                bones=(gv.Bone("orbit-pivot", None, (0, 0, 0)),)),
    )


def demo_source():
    columns, rows = CANVAS
    entities = build_circle()
    motions = {
        entity.identifier: presets.motion(base_pose={"anchor": [columns / 2, rows / 2, 0]})
        for entity in entities
    }
    return io.engine_source(gv.capture_motion_scene(
        entities, motions, (0.0,), columns, rows, title="字符魔法阵", include_trace=False,
    ))


def _action(entity_id, action, **params):
    return {"entity_id": entity_id, "action": action, "params": params}


def demo_recipe():
    return {"format": actions.FORMAT, "actions": [
        _action("outer-ring", "rune_spin", axis="z", degrees_per_second=22),
        _action("inner-ring", "rune_spin", axis="z", degrees_per_second=-36),
        _action("core", "energy_pulse", axis="x", amount_pct=35, frequency_hz=0.8),
        _action("core", "energy_pulse", axis="y", amount_pct=35, frequency_hz=0.8),
        _action("orbiting-runes", "orbit", bone="orbit-pivot", axis="z",
                degrees_per_second=50),
    ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    source, recipe = demo_source(), demo_recipe()
    for name, obj in (
        ("magic-demo.source.json", source),
        ("magic-demo.recipe.json", recipe),
        ("magic-demo.catalog.json", actions.catalog(source)),
        ("magic-demo.compiled.json", actions.apply_recipe(source, recipe)),
    ):
        actions.write_json(args.directory / name, obj)


if __name__ == "__main__":
    main()
