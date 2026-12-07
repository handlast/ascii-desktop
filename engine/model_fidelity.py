"""Fidelity budgets, model audits and safe part-level refinement for glyph assets."""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass, replace
from pathlib import Path

import glyph_vectors as gv
import semantic_composition
import semantic_plan


FIDELITY_FORMAT = "model-fidelity/1"
EDIT_FORMAT = "component-edit/1"
TIERS = ("coarse", "fine")
REPRESENTATIONS = frozenset({"auto", "volume", "surface", "billboard"})
CRITICAL_VOLUME_ROLES = frozenset({"body", "head", "limb"})
RIG_FLOOR = {
    "animal": 5,
    "plant": 1,
    "building": 0,
    "machine": 2,
    "magic": 2,
    "artifact": 1,
}
DEFAULT_LIMITS = {
    "coarse": {
        "min_glyphs": 400,
        "max_glyphs": 1800,
        "min_parts": 4,
        "min_bones": 0,
        "min_material_colors": 2,
        "min_volume_ratio": 0.0,
        "reject_critical_billboards": False,
    },
    "fine": {
        "min_glyphs": 2500,
        "max_glyphs": 6000,
        "min_parts": 12,
        "min_bones": 1,
        "min_material_colors": 6,
        "min_volume_ratio": 0.035,
        "reject_critical_billboards": True,
    },
}


class FidelityError(ValueError):
    """Raised when a fidelity profile or component edit is not safe."""


@dataclass(frozen=True)
class FidelityRequest:
    object_id: str
    tier: str
    importance: float


@dataclass(frozen=True)
class EditedModel:
    entity: gv.VectorEntity
    semantic: dict
    report: dict


def validate_profile(tier, importance):
    if tier not in TIERS:
        raise FidelityError(f"未知精度等级: {tier!r}")
    if (
        not isinstance(importance, (int, float))
        or not math.isfinite(importance)
        or not 0 <= importance <= 1
    ):
        raise FidelityError("importance 必须是 0–1 的有限数值")


def quality_budget(tier, importance):
    """Return deterministic quality limits for one object."""
    validate_profile(tier, importance)
    limits = dict(DEFAULT_LIMITS[tier])
    target = round(
        limits["min_glyphs"]
        + (limits["max_glyphs"] - limits["min_glyphs"]) * importance
    )
    return {
        "tier": tier,
        "importance": float(importance),
        "glyph_target": target,
        **limits,
    }


def allocate_scene_budgets(requests, total_glyphs):
    """Allocate a shared glyph budget while reserving each tier's minimum."""
    requests = tuple(requests)
    if not requests:
        return ()
    if (
        not isinstance(total_glyphs, int)
        or total_glyphs <= 0
    ):
        raise FidelityError("total_glyphs 必须是正整数")
    identifiers = [request.object_id for request in requests]
    if len(set(identifiers)) != len(identifiers):
        raise FidelityError("场景中的对象 ID 必须唯一")
    minimums = []
    weights = []
    for request in requests:
        validate_profile(request.tier, request.importance)
        limits = DEFAULT_LIMITS[request.tier]
        minimums.append(limits["min_glyphs"])
        tier_weight = 2.0 if request.tier == "fine" else 1.0
        weights.append(max(1e-6, request.importance) * tier_weight)
    reserved = sum(minimums)
    if total_glyphs < reserved:
        raise FidelityError(
            f"字符预算 {total_glyphs} 小于最低需求 {reserved}"
        )
    remaining = total_glyphs - reserved
    weight_sum = sum(weights)
    result = []
    assigned = 0
    for index, request in enumerate(requests):
        if index == len(requests) - 1:
            extra = remaining - assigned
        else:
            extra = round(remaining * weights[index] / weight_sum)
            assigned += extra
        result.append({
            "object_id": request.object_id,
            "tier": request.tier,
            "importance": request.importance,
            "glyph_budget": minimums[index] + extra,
        })
    return tuple(result)


def _part_metrics(entity, part):
    glyphs = [
        glyph for glyph in entity.glyphs
        if glyph.part == part["id"]
    ]
    if not glyphs:
        return None
    low = [
        min(glyph.position[axis] for glyph in glyphs)
        for axis in range(3)
    ]
    high = [
        max(glyph.position[axis] for glyph in glyphs)
        for axis in range(3)
    ]
    spans = [high[axis] - low[axis] for axis in range(3)]
    largest_plane_span = max(spans[0], spans[1], 0.000001)
    viewer_facing = sum(
        abs(glyph.normal[2]) >= 0.90
        and abs(glyph.normal[0]) <= 0.20
        and abs(glyph.normal[1]) <= 0.20
        for glyph in glyphs
    ) / len(glyphs)
    volume_ratio = spans[2] / largest_plane_span
    inferred_representation = (
        "billboard"
        if volume_ratio <= 0.035 and viewer_facing >= 0.65
        else "volume"
    )
    declared = part.get("representation", "auto")
    representation = (
        inferred_representation
        if declared in {None, "auto"}
        else declared
    )
    return {
        "id": part["id"],
        "role": part.get("role", "surface"),
        "glyph_count": len(glyphs),
        "spans": [round(value, 4) for value in spans],
        "volume_ratio": round(volume_ratio, 4),
        "viewer_facing_ratio": round(viewer_facing, 4),
        "inferred_representation": inferred_representation,
        "representation": representation,
        "planar": inferred_representation == "billboard",
    }


def audit_model(entity, semantic_document, *, tier, importance=0.5):
    """Measure structural and visual-depth quality against a coarse/fine gate."""
    budget = quality_budget(tier, importance)
    if semantic_document.get("entity", {}).get("id") != entity.identifier:
        raise FidelityError("实体与语义文档 ID 不一致")
    parts = semantic_document.get("parts", ())
    category = semantic_document.get("category")
    effective_min_bones = max(
        budget["min_bones"],
        RIG_FLOOR.get(category, budget["min_bones"]),
    )
    part_metrics = [
        metrics
        for part in parts
        if (metrics := _part_metrics(entity, part)) is not None
    ]
    critical_volume_failures = []
    if tier == "fine" and budget["reject_critical_billboards"]:
        for metrics in part_metrics:
            if metrics["role"] not in CRITICAL_VOLUME_ROLES:
                continue
            if (
                metrics["representation"] == "billboard"
                or metrics["volume_ratio"] < budget["min_volume_ratio"]
            ):
                critical_volume_failures.append(metrics["id"])
    colors = {glyph.color for glyph in entity.glyphs}
    actions = semantic_document.get("actions", ())
    actions_required = category in {"animal", "machine", "magic"}
    checks = [
        {
            "name": "glyph floor",
            "expected": f">={budget['min_glyphs']}",
            "actual": len(entity.glyphs),
            "pass": len(entity.glyphs) >= budget["min_glyphs"],
        },
        {
            "name": "part floor",
            "expected": f">={budget['min_parts']}",
            "actual": len(parts),
            "pass": len(parts) >= budget["min_parts"],
        },
        {
            "name": "bone floor",
            "expected": f">={effective_min_bones}",
            "actual": len(entity.bones),
            "pass": len(entity.bones) >= effective_min_bones,
        },
        {
            "name": "material color floor",
            "expected": f">={budget['min_material_colors']}",
            "actual": len(colors),
            "pass": len(colors) >= budget["min_material_colors"],
        },
        {
            "name": "critical components are volumetric",
            "expected": "no failures",
            "actual": critical_volume_failures,
            "pass": not critical_volume_failures,
        },
        {
            "name": "declared actions",
            "expected": ">=1" if actions_required else "optional",
            "actual": len(actions),
            "pass": bool(actions) if actions_required else True,
        },
    ]
    warnings = []
    if len(entity.glyphs) > budget["max_glyphs"]:
        warnings.append({
            "kind": "over-budget",
            "message": (
                f"{len(entity.glyphs)} glyphs exceed the "
                f"{budget['max_glyphs']} target ceiling"
            ),
        })
    for metrics in part_metrics:
        if (
            metrics["planar"]
            and metrics["role"] not in {"sensor", "surface", "structure"}
        ):
            warnings.append({
                "kind": "planar-component",
                "part": metrics["id"],
                "message": "critical-looking part faces the viewer as a billboard",
            })
    return {
        "format": FIDELITY_FORMAT,
        "entity": entity.identifier,
        "tier": tier,
        "importance": float(importance),
        "budget": budget,
        "counts": {
            "glyphs": len(entity.glyphs),
            "parts": len(parts),
            "bones": len(entity.bones),
            "material_colors": len(colors),
            "actions": len(actions),
        },
        "effective_min_bones": effective_min_bones,
        "parts": part_metrics,
        "critical_volume_failures": critical_volume_failures,
        "checks": checks,
        "warnings": warnings,
        "passed": all(check["pass"] for check in checks),
    }


def _vector(value, label, *, positive=False):
    if (
        not isinstance(value, list)
        or len(value) != 3
        or not all(
            isinstance(item, (int, float)) and math.isfinite(item)
            for item in value
        )
    ):
        raise FidelityError(f"{label} 必须是三个有限数值")
    result = tuple(float(item) for item in value)
    if positive and any(item <= 0 for item in result):
        raise FidelityError(f"{label} 的分量必须大于 0")
    return result


def validate_component_edit(document):
    if not isinstance(document, dict):
        raise FidelityError("部件编辑文档必须是对象")
    if document.get("format") != EDIT_FORMAT:
        raise FidelityError(f"未知部件编辑格式: {document.get('format')!r}")
    if not isinstance(document.get("target"), str) or not document["target"]:
        raise FidelityError("target 必须是非空实体 ID")
    parts = document.get("parts")
    if not isinstance(parts, dict) or not parts:
        raise FidelityError("parts 必须是非空对象")
    allowed = {
        "pivot",
        "translate",
        "rotation",
        "scale",
        "depth",
        "color",
        "alpha",
        "representation",
    }
    for part_id, patch in parts.items():
        if not isinstance(part_id, str) or not part_id:
            raise FidelityError("部件 ID 必须是非空字符串")
        if not isinstance(patch, dict) or not patch:
            raise FidelityError(f"{part_id} 的编辑必须是非空对象")
        unknown = set(patch) - allowed
        if unknown:
            raise FidelityError(f"{part_id} 含未知编辑字段: {sorted(unknown)}")
        if "pivot" in patch:
            _vector(patch["pivot"], f"{part_id}.pivot")
        if "translate" in patch:
            _vector(patch["translate"], f"{part_id}.translate")
        if "rotation" in patch:
            _vector(patch["rotation"], f"{part_id}.rotation")
        if "scale" in patch:
            _vector(patch["scale"], f"{part_id}.scale", positive=True)
        if "depth" in patch and (
            not isinstance(patch["depth"], (int, float))
            or not math.isfinite(patch["depth"])
            or patch["depth"] <= 0
        ):
            raise FidelityError(f"{part_id}.depth 必须是正有限数值")
        if "color" in patch:
            if not isinstance(patch["color"], str):
                raise FidelityError(f"{part_id}.color 必须是十六进制颜色")
            gv._hex_rgb(patch["color"])
        if "alpha" in patch and (
            type(patch["alpha"]) is not int or not 1 <= patch["alpha"] <= 255
        ):
            raise FidelityError(f"{part_id}.alpha 必须是 1–255 的整数")
        if (
            "representation" in patch
            and patch["representation"] not in REPRESENTATIONS
        ):
            raise FidelityError(f"{part_id}.representation 非法")
    return document


def _bounds_center(glyphs):
    low = [
        min(glyph.position[axis] for glyph in glyphs)
        for axis in range(3)
    ]
    high = [
        max(glyph.position[axis] for glyph in glyphs)
        for axis in range(3)
    ]
    return tuple((a + b) * 0.5 for a, b in zip(low, high))


def _transform_spec(patch, glyphs):
    pivot = (
        _vector(patch["pivot"], "pivot")
        if "pivot" in patch
        else _bounds_center(glyphs)
    )
    translate = (
        _vector(patch["translate"], "translate")
        if "translate" in patch
        else (0.0, 0.0, 0.0)
    )
    rotation = (
        _vector(patch["rotation"], "rotation")
        if "rotation" in patch
        else (0.0, 0.0, 0.0)
    )
    scale = (
        _vector(patch["scale"], "scale", positive=True)
        if "scale" in patch
        else (1.0, 1.0, 1.0)
    )
    return pivot, translate, rotation, scale


def _transform_geometry(point, normal, spec):
    pivot, translate, angles, scale = spec
    matrix = gv.rotation_matrix(angles)
    relative = tuple(
        (point[axis] - pivot[axis]) * scale[axis]
        for axis in range(3)
    )
    rotated = gv._matrix_vector(matrix, relative)
    position = tuple(
        pivot[axis] + rotated[axis] + translate[axis]
        for axis in range(3)
    )
    inverse_scale = tuple(1.0 / value for value in scale)
    scaled_normal = tuple(
        normal[axis] * inverse_scale[axis]
        for axis in range(3)
    )
    return position, gv._normalize(gv._matrix_vector(matrix, scaled_normal))


def apply_component_edit(entity, semantic_document, edit_document):
    """Apply safe per-part geometry/material edits and rebuild semantic graphs."""
    edit_document = validate_component_edit(edit_document)
    if edit_document["target"] != entity.identifier:
        raise FidelityError(
            f"编辑目标 {edit_document['target']!r} 与实体 {entity.identifier!r} 不匹配"
        )
    parts_by_id = {
        part["id"]: part for part in semantic_document.get("parts", ())
    }
    selected = set(edit_document["parts"])
    unknown_parts = selected - parts_by_id.keys()
    if unknown_parts:
        raise FidelityError(f"编辑引用了不存在的部件: {sorted(unknown_parts)}")
    glyphs_by_part = {
        part_id: [
            glyph for glyph in entity.glyphs
            if glyph.part == part_id
        ]
        for part_id in selected
    }
    specs = {
        part_id: _transform_spec(patch, glyphs_by_part[part_id])
        for part_id, patch in edit_document["parts"].items()
    }

    geometry_fields = {"pivot", "translate", "rotation", "scale"}
    geometry_parts = {
        part_id
        for part_id, patch in edit_document["parts"].items()
        if geometry_fields.intersection(patch)
    }
    bone_specs = {}
    for part_id in geometry_parts:
        for bone_id, _weight in {
            weight for glyph in glyphs_by_part[part_id]
            for weight in glyph.weights
        }:
            users = {
                glyph.part for glyph in entity.glyphs
                if any(name == bone_id for name, _ in glyph.weights)
            }
            if not users.issubset(selected):
                raise FidelityError(
                    f"骨骼 {bone_id} 同时驱动未选部件 {sorted(users - selected)}；"
                    "请把同一骨骼的完整部件组一起编辑"
                )
            spec = specs[part_id]
            previous = bone_specs.setdefault(bone_id, spec)
            if previous != spec:
                raise FidelityError(
                    f"骨骼 {bone_id} 的关联部件收到不同变换；请使用共同枢轴与参数"
                )

    new_bones = tuple(
        replace(
            bone,
            rest_joint=_transform_geometry(
                bone.rest_joint,
                (0.0, 0.0, 1.0),
                bone_specs[bone.identifier],
            )[0],
        )
        if bone.identifier in bone_specs
        else bone
        for bone in entity.bones
    )
    new_glyphs = []
    extrusion_reports = {}
    for glyph in entity.glyphs:
        patch = edit_document["parts"].get(glyph.part)
        if patch is None:
            new_glyphs.append(glyph)
            continue
        position, normal = _transform_geometry(
            glyph.position,
            glyph.normal,
            specs[glyph.part],
        )
        new_glyphs.append(replace(
            glyph,
            position=position,
            normal=normal,
            color=patch.get("color", glyph.color),
            alpha=patch.get("alpha", glyph.alpha),
        ))
    for part_id, patch in edit_document["parts"].items():
        if patch.get("representation") != "volume":
            continue
        metrics = _part_metrics(entity, parts_by_id[part_id])
        if metrics is None or not metrics["planar"]:
            continue
        depth = float(patch.get("depth", 0.8))
        front_oriented = [
            glyph for glyph in new_glyphs
            if glyph.part == part_id
        ]
        occupied = {
            (round(glyph.position[0]), round(glyph.position[1]))
            for glyph in front_oriented
        }
        for glyph in front_oriented:
            new_glyphs.append(replace(
                glyph,
                position=(
                    glyph.position[0],
                    glyph.position[1],
                    glyph.position[2] - depth,
                ),
                normal=tuple(-value for value in glyph.normal),
                color=gv._shade(glyph.color, 0.72),
            ))
            x, y = round(glyph.position[0]), round(glyph.position[1])
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                if (x + dx, y + dy) in occupied:
                    continue
                new_glyphs.append(replace(
                    glyph,
                    position=(
                        glyph.position[0],
                        glyph.position[1],
                        glyph.position[2] - depth * 0.5,
                    ),
                    normal=gv._normalize((dx, dy, 0.15)),
                    char="▒",
                ))
        extrusion_reports[part_id] = {
            "front_glyphs": len(front_oriented),
            "added_glyphs": sum(
                glyph.part == part_id for glyph in new_glyphs
            ) - len(front_oriented),
            "depth": depth,
        }
    edited = replace(
        entity,
        glyphs=tuple(new_glyphs),
        bones=new_bones,
        geometry_source=f"{entity.geometry_source}+component-edit",
    )
    gv._validate_entity(edited)

    collision = next(
        constraint["collider"]
        for constraint in semantic_document["constraints"]
        if constraint["kind"] == "collision"
    )
    declarations = []
    for part in semantic_document["parts"]:
        patch = edit_document["parts"].get(part["id"], {})
        declaration = {
            "id": part["id"],
            "role": part["role"],
            "material": part["material"],
            "representation": patch.get(
                "representation",
                part.get("representation", "auto"),
            ),
        }
        if part.get("parent"):
            declaration["parent"] = part["parent"]
        declarations.append(declaration)
    semantic = semantic_composition.describe(
        edited,
        category=semantic_document["category"],
        behavior=semantic_document["behavior"],
        collision=collision,
        parts=declarations,
        identity=semantic_document.get("identity", ()),
    )
    report = {
        "format": EDIT_FORMAT,
        "entity": entity.identifier,
        "edited_parts": sorted(selected),
        "edited_bones": sorted(bone_specs),
        "representation_overrides": {
            part_id: patch["representation"]
            for part_id, patch in edit_document["parts"].items()
            if "representation" in patch
        },
        "extrusions": extrusion_reports,
        "part_glyph_counts": {
            part_id: len(glyphs_by_part[part_id])
            for part_id in sorted(selected)
        },
    }
    return EditedModel(edited, semantic, report)


def _load_asset(plan_path):
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    return semantic_plan.compile_plan(plan)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--tier", choices=TIERS, default="coarse")
    parser.add_argument("--importance", type=float, default=0.5)
    parser.add_argument("--edit", type=Path)
    args = parser.parse_args()
    asset = _load_asset(args.plan)
    entity = asset.entity
    semantic = asset.document
    edit_report = None
    if args.edit:
        edit_document = json.loads(args.edit.read_text(encoding="utf-8"))
        edited = apply_component_edit(entity, semantic, edit_document)
        entity = edited.entity
        semantic = edited.semantic
        edit_report = edited.report
    report = audit_model(
        entity,
        semantic,
        tier=args.tier,
        importance=args.importance,
    )
    print(json.dumps({
        "audit": report,
        "edit": edit_report,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
