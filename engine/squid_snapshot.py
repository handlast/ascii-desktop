"""Portable replay of one displayed squid projection (not the full aquarium)."""

from dataclasses import replace
import math

import glyph_scene_io as io
import glyph_vectors as gv


FORMAT = "colossal-display/1"


def capture(entity, pose, deformer, *, columns, rows, cell_aspect,
            projected_at, displayed_at, dx, dy):
    """Bake local skinning and procedural deformation without quantizing vectors."""
    bones, rest = gv._prepare_bones(entity.bones, pose.get("bones", {}))
    glyphs = []
    for glyph in entity.glyphs:
        position, normal = (gv._skin_glyph(glyph, bones, rest)
                            if glyph.weights else (glyph.position, glyph.normal))
        position, normal = deformer(glyph, position, normal)
        glyphs.append(replace(glyph, position=position, normal=normal, weights=()))
    baked = replace(entity, glyphs=tuple(glyphs), bones=())
    source = io.engine_source({
        "title": "大王酸浆鱿：实际投影帧",
        "geometry": {"format": gv.GEOMETRY_FORMAT, "entities": [gv._serialize_entity(baked)]},
        "canvas": {"columns": columns, "rows": rows, "cell_aspect": cell_aspect,
                   "background": "#071820"},
        "motion": {entity.identifier: {
            "format": gv.MOTION_FORMAT, "tracks": [],
            "base_pose": {key: list(pose[key]) for key in ("anchor", "rotation", "scale")},
        }},
    })
    source["render"].update(ambient=0.76, diffuse=0.24)
    source["semantics"]["vector_stage"] = "baked_after_skinning_and_procedural_deformation"
    return {
        "format": FORMAT, "source": source, "projected_at": projected_at,
        "displayed_at": displayed_at, "cell_shift": [dx, dy],
    }


def _validate(snapshot):
    if snapshot["format"] != FORMAT:
        raise ValueError("未知鱿鱼快照版本")
    dx, dy = snapshot["cell_shift"]
    if type(dx) is not int or type(dy) is not int:
        raise ValueError("重用投影的偏移必须是整数格")
    projected, displayed = snapshot["projected_at"], snapshot["displayed_at"]
    if not math.isfinite(projected) or not math.isfinite(displayed) or displayed < projected:
        raise ValueError("投影和显示时间必须有限且顺序正确")
    source = snapshot["source"]
    if len(source["entities"]) != 1:
        raise ValueError("快照必须只包含一只鱿鱼")
    return source, dx, dy


def replay(snapshot):
    """Return the exact renderer trace translated after, not before, clipping."""
    source, dx, dy = _validate(snapshot)
    frame = io.render_source(source, snapshot["projected_at"])
    return [
        (c["x"] + dx, c["y"] + dy, c["z"], c["char"], c["color"], c["alpha"])
        for c in frame["trace"]
        if (0 <= c["x"] + dx < source["canvas"]["columns"]
            and 0 <= c["y"] + dy < source["canvas"]["rows"])
    ]


def inspect(snapshot, *, padding=0.0):
    """Describe the baked source after the integer display translation."""
    source, dx, dy = _validate(snapshot)
    report = io.inspect_source(source, snapshot["projected_at"], padding=padding)
    report["timestamp_seconds"] = snapshot["displayed_at"]
    report["projection_sample_seconds"] = snapshot["projected_at"]
    report["cell_shift"] = [dx, dy]
    report["semantics"]["snapshot"] = (
        "Single displayed squid. Shape is baked at projection_sample_seconds; "
        "post-projection grid translation is applied to its world-space bounds. "
        "Motion tracks and other aquarium objects are not included."
    )
    shift = (dx, -dy * source["canvas"]["cell_aspect"], 0)
    entity = report["entities"][0]
    boxes = [entity["world_bounds"], entity["collider"]]
    boxes.extend(part["world_bounds"] for part in entity["parts"])
    if dx or dy:
        for box in boxes:
            for edge in ("min", "max"):
                box[edge] = [value + delta for value, delta in zip(box[edge], shift)]
        entity["visible_cells"] = len(replay(snapshot))
    return report


def shape(snapshot, *, anonymous=False):
    """Read shape at the actual projection sample and apply the displayed shift."""
    from glyph_shape import describe_source

    source, dx, dy = _validate(snapshot)
    return describe_source(source, snapshot["projected_at"], anonymous=anonymous,
                           cell_shift=(dx, dy), displayed_at=snapshot["displayed_at"])


def main():
    import argparse
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--trace", action="store_true", help="emit painted cells")
    mode.add_argument("--shape", action="store_true", help="emit numeric shape for text models")
    parser.add_argument("--anonymous", action="store_true")
    args = parser.parse_args()
    if args.anonymous and not args.shape:
        parser.error("--anonymous requires --shape")
    snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
    if args.trace:
        result = replay(snapshot)
    elif args.shape:
        result = shape(snapshot, anonymous=args.anonymous)
    else:
        result = inspect(snapshot)
    print(json.dumps(result, ensure_ascii=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
