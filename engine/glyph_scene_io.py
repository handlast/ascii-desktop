"""Self-describing glyph sources for inspection and data-driven replay."""

import argparse
import json
from collections import Counter
from pathlib import Path

import glyph_vectors as gv


SCENE_FORMAT = "glyph-engine/1"


def engine_source(document):
    """Keep rest vectors and tracks, omitting the already-rendered frame cache."""
    return {
        "format": SCENE_FORMAT,
        "title": document["title"],
        "geometry_format": document["geometry"]["format"],
        "canvas": document["canvas"],
        "render": {
            "projection": "orthographic",
            "light": gv.DEFAULT_LIGHT,
            "ambient": gv.DEFAULT_AMBIENT,
            "diffuse": gv.DEFAULT_DIFFUSE,
            "depth": "largest_z_wins",
            "ties": "later_entity_glyph_and_splat_wins",
            "splat_depth_bias_per_cell": 0.01,
        },
        "semantics": {
            "vector_key": ["entity_id", "glyph_index"],
            "glyph_index": "zero_based_index_in_entity_glyphs",
            "shape_group_field": "part",
            "rest_space": "entity_local_xyz",
            "anchor_axes": ["columns_right", "rows_down", "depth_toward_viewer"],
            "rotation": {"unit": "radian", "matrix_order": ["Rz", "Ry", "Rx"]},
            "clock": "seconds",
            "motion_modes": {
                "linear": {"parameters": ["rate"], "expression": "rate * t"},
                "sine": {"parameters": ["amplitude", "omega", "phase"],
                         "defaults": {"phase": 0},
                         "expression": "amplitude * sin(omega * t + phase)"},
            },
            "pipeline": [
                {"stage": "sample_motion", "implementation": "glyph_vectors.sample_motion"},
                {"stage": "skin", "implementation": "glyph_vectors._skin_glyph"},
                {"stage": "entity_scale_rotate_project", "implementation": "glyph_vectors.render_frame"},
                {"stage": "resolve_depth", "implementation": "glyph_vectors.render_frame"},
                {"stage": "shade", "implementation": "glyph_vectors._shade"},
            ],
            "procedural_deformer": None,
        },
        "entities": document["geometry"]["entities"],
        "motions": document["motion"],
    }


def _read_entities(source):
    if source["format"] != SCENE_FORMAT or source["geometry_format"] != gv.GEOMETRY_FORMAT:
        raise ValueError("未知引擎或字符几何版本")
    entities = []
    for item in source["entities"]:
        bones = []
        seen = set()
        for bone in item["bones"]:
            parent = bone["parent"]
            if parent is not None and parent not in seen:
                raise ValueError(f"父骨骼须先于子骨骼: {bone['id']}")
            bones.append(gv.Bone(bone["id"], parent, tuple(bone["rest_joint"])))
            seen.add(bone["id"])
        entity = gv.VectorEntity(
            item["id"], item["name"], item["kind"], item["material"],
            tuple(gv.GlyphVector(
                tuple(g["position"]), tuple(g["normal"]), g["glyph"], g["color"], g["alpha"],
                tuple((bone, weight) for bone, weight in g["weights"]), g.get("part", ""),
            ) for g in item["glyphs"]),
            tuple(bones), item["description"], item["splat_radius"],
            item.get("geometry_source", ""),
        )
        gv._validate_entity(entity)
        entities.append(entity)
    ids = {entity.identifier for entity in entities}
    if len(ids) != len(entities) or ids != source["motions"].keys():
        raise ValueError("实体和运动定义的 ID 必须一一对应")
    return entities


def render_source(source, timestamp):
    """Render a parsed JSON source at any time using its declared tracks."""
    entities = _read_entities(source)
    render = source["render"]
    if (render["projection"] != "orthographic"
            or render["depth"] != "largest_z_wins"
            or render["ties"] != "later_entity_glyph_and_splat_wins"
            or render["splat_depth_bias_per_cell"] != 0.01
            or source["semantics"]["procedural_deformer"] is not None):
        raise ValueError("引擎源请求了当前版本无法重放的渲染行为")
    poses = {}
    for entity in entities:
        pose = gv.sample_motion(source["motions"][entity.identifier], timestamp)
        if pose.get("bones", {}).keys() - {bone.identifier for bone in entity.bones}:
            raise ValueError(f"{entity.identifier} 引用了未知运动骨骼")
        poses[entity.identifier] = pose
    canvas = source["canvas"]
    return gv.render_frame(
        entities, poses, canvas["columns"], canvas["rows"], cell_aspect=canvas["cell_aspect"],
        light=render["light"], ambient=render["ambient"], diffuse=render["diffuse"],
    )


def describe_glyph(source, entity_id, glyph_index):
    """Resolve one source vector to its shape group and contributing motion tracks."""
    entities = {entity.identifier: entity for entity in _read_entities(source)}
    entity = entities[entity_id]
    if not 0 <= glyph_index < len(entity.glyphs):
        raise IndexError(glyph_index)
    glyph = entity.glyphs[glyph_index]
    parents = {bone.identifier: bone.parent for bone in entity.bones}
    direct = {bone for bone, weight in glyph.weights if weight > 0}
    upstream = set()
    for bone in direct:
        parent = parents[bone]
        while parent is not None:
            upstream.add(parent)
            parent = parents[parent]
    tracks = []
    for index, track in enumerate(source["motions"][entity_id]["tracks"]):
        target = track["target"]
        if target[0] != "bones":
            scope = "entity"
        elif target[1] in direct:
            scope = "direct_bone"
        elif target[1] in upstream:
            scope = "ancestor_bone"
        else:
            continue
        tracks.append({"index": index, "scope": scope, **track})
    return {
        "entity_id": entity_id,
        "glyph_index": glyph_index,
        "part": glyph.part or None,
        "glyph": glyph.char,
        "color": glyph.color,
        "alpha": glyph.alpha,
        "position": glyph.position,
        "normal": glyph.normal,
        "weights": glyph.weights,
        "tracks": tracks,
        "geometry_source": entity.geometry_source or None,
        "code": list(dict.fromkeys(
            stage["implementation"] for stage in source["semantics"]["pipeline"]
            if stage["stage"] != "skin" or glyph.weights
        )),
    }


def shape_groups(source):
    """Summarize local shape groups without duplicating the source vectors."""
    return {
        entity["id"]: dict(Counter(g.get("part") or "(unlabeled)" for g in entity["glyphs"]))
        for entity in source["entities"]
    }


def describe_part(source, entity_id, part):
    entity = {entity.identifier: entity for entity in _read_entities(source)}[entity_id]
    indices = [index for index, glyph in enumerate(entity.glyphs) if glyph.part == part]
    if not indices:
        raise ValueError(f"{entity_id} 没有标记为 {part} 的形状部件")
    axes = tuple(zip(*(entity.glyphs[index].position for index in indices)))
    return {
        "entity_id": entity_id,
        "part": part,
        "glyph_indices": indices,
        "local_bounds": {"min": [min(axis) for axis in axes], "max": [max(axis) for axis in axes]},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--entity")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--glyph", type=int)
    mode.add_argument("--part")
    mode.add_argument("--time", type=float)
    args = parser.parse_args()
    source = json.loads(args.source.read_text(encoding="utf-8"))
    if args.time is not None:
        print("\n".join(render_source(source, args.time)["ascii"]))
        return
    if args.glyph is not None:
        if args.entity is None:
            parser.error("--glyph requires --entity")
        result = describe_glyph(source, args.entity, args.glyph)
    elif args.part is not None:
        if args.entity is None:
            parser.error("--part requires --entity")
        result = describe_part(source, args.entity, args.part)
    else:
        result = shape_groups(source)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
