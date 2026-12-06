"""Self-describing glyph sources for inspection and data-driven replay."""

import argparse
import copy
import json
import math
from collections import Counter
from itertools import combinations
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


class PreparedSource:
    """Decode immutable geometry and cache bindings for repeated CPU replay."""

    def __init__(self, source, *, detach=True):
        self._entities = tuple(_read_entities(source))
        render = source["render"]
        if (render["projection"] != "orthographic"
                or render["depth"] != "largest_z_wins"
                or render["ties"] != "later_entity_glyph_and_splat_wins"
                or render["splat_depth_bias_per_cell"] != 0.01
                or source["semantics"]["procedural_deformer"] is not None):
            raise ValueError("引擎源请求了当前版本无法重放的渲染行为")
        motions = copy.deepcopy(source["motions"]) if detach else source["motions"]
        self._bindings = tuple(
            (e.identifier, motions[e.identifier], frozenset(b.identifier for b in e.bones))
            for e in self._entities
        )
        canvas = source["canvas"]
        self._columns, self._rows = canvas["columns"], canvas["rows"]
        self._options = {
            "cell_aspect": canvas["cell_aspect"], "light": tuple(render["light"]),
            "ambient": render["ambient"], "diffuse": render["diffuse"],
        }

    def render(self, timestamp, *, on_world_glyph=None, include_cross_occlusions=True,
               base_pose_overrides=None):
        """Change placement without recompiling geometry; rebuild after topology changes."""
        overrides = {} if base_pose_overrides is None else base_pose_overrides
        if not isinstance(overrides, dict) or (overrides and
                overrides.keys() - {identifier for identifier, _motion, _bones in self._bindings}):
            raise ValueError("姿态覆盖项必须使用场景中的实体 ID")
        poses = {}
        for identifier, motion, bone_ids in self._bindings:
            pose = gv.sample_motion(motion, timestamp, base_pose=overrides.get(identifier))
            if pose.get("bones", {}).keys() - bone_ids:
                raise ValueError(f"{identifier} 引用了未知运动骨骼")
            poses[identifier] = pose
        return gv.render_frame(self._entities, poses, self._columns, self._rows,
                               **self._options, on_world_glyph=on_world_glyph,
                               include_cross_occlusions=include_cross_occlusions)


def prepare_source(source):
    """Freeze a JSON source once; prepare again after editing a recipe."""
    return PreparedSource(source)


def render_source(source, timestamp, *, on_world_glyph=None):
    """Render a parsed JSON source once using its declared tracks."""
    return PreparedSource(source, detach=False).render(timestamp, on_world_glyph=on_world_glyph)

class _Bounds:
    def __init__(self):
        self.minimum = [math.inf] * 3
        self.maximum = [-math.inf] * 3
        self.count = 0

    def add(self, position):
        for axis, value in enumerate(position):
            self.minimum[axis] = min(self.minimum[axis], value)
            self.maximum[axis] = max(self.maximum[axis], value)
        self.count += 1

    def as_dict(self, padding=0.0):
        return {
            "min": [value - padding for value in self.minimum],
            "max": [value + padding for value in self.maximum],
        }


def inspect_source(source, timestamp, *, padding=0.0):
    """Describe posed entities and broad-phase collision candidates from one render."""
    if not math.isfinite(timestamp) or not math.isfinite(padding) or padding < 0:
        raise ValueError("时间必须有限，碰撞边距必须有限且非负")
    bounds = {}
    parts = {}

    def observe(entity, index, position):
        if not all(math.isfinite(value) for value in position):
            raise ValueError("字符变形后坐标必须有限")
        identifier = entity.identifier
        if identifier not in bounds:
            bounds[identifier] = _Bounds()
            parts[identifier] = {}
        bounds[identifier].add(position)
        part = entity.glyphs[index].part or None
        if part not in parts[identifier]:
            parts[identifier][part] = _Bounds()
        parts[identifier][part].add(position)

    frame = render_source(source, timestamp, on_world_glyph=observe)
    visible = Counter(cell["entity"] for cell in frame["trace"])
    entities = [
        {
            "id": info["id"],
            "name": info["name"],
            "kind": info["kind"],
            "material": info["material"],
            "description": info["description"],
            "world_bounds": bounds[info["id"]].as_dict(),
            "collider": bounds[info["id"]].as_dict(padding),
            "glyph_count": bounds[info["id"]].count,
            "visible_cells": visible[info["id"]],
            "parts": [
                {"part": name, "glyph_count": box.count, "world_bounds": box.as_dict()}
                for name, box in parts[info["id"]].items()
            ],
        }
        for info in source["entities"]
    ]
    overlaps = []
    for a, b in combinations(entities, 2):
        left, right = a["collider"], b["collider"]
        low = [max(x, y) for x, y in zip(left["min"], right["min"])]
        high = [min(x, y) for x, y in zip(left["max"], right["max"])]
        if all(x <= y for x, y in zip(low, high)):
            overlaps.append({
                "entities": [a["id"], b["id"]],
                "kind": "volume_overlap" if all(x < y for x, y in zip(low, high))
                        else "boundary_contact",
                "intersection": {"min": low, "max": high},
            })
    return {
        "format": "glyph-inspection/1",
        "timestamp_seconds": timestamp,
        "semantics": {
            "axes": ["x_right", "y_up", "z_toward_viewer"],
            "origin": "top_left_canvas_at_depth_zero",
            "units": "glyph_units (one column horizontally)",
            "bounds": "transformed glyph centers, including hidden and off-screen glyphs",
            "parts": "unlabeled vectors are grouped under null; labels come from the source",
            "visible_cells": "cells won after projection and depth testing, not source glyph count",
            "collider": "world-space AABB expanded by padding on every side; excludes render splats",
            "overlaps": "broad-phase candidates only; not proof of solid contact or a physics response",
        },
        "collision_padding": padding,
        "entities": entities,
        "overlaps": overlaps,
    }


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
    mode.add_argument("--inspect-at", type=float, metavar="SECONDS")
    mode.add_argument("--shape-at", type=float, metavar="SECONDS")
    parser.add_argument("--anonymous", action="store_true")
    parser.add_argument("--padding", type=float, metavar="GLYPH_UNITS")
    args = parser.parse_args()
    if args.anonymous and args.shape_at is None:
        parser.error("--anonymous requires --shape-at")
    if args.padding is not None and args.inspect_at is None:
        parser.error("--padding requires --inspect-at")
    source = json.loads(args.source.read_text(encoding="utf-8"))
    if args.time is not None:
        print("\n".join(render_source(source, args.time)["ascii"]))
        return
    if args.shape_at is not None:
        from glyph_shape import describe_source
        result = describe_source(source, args.shape_at, anonymous=args.anonymous)
    elif args.inspect_at is not None:
        result = inspect_source(source, args.inspect_at, padding=args.padding or 0.0)
    elif args.glyph is not None:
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
