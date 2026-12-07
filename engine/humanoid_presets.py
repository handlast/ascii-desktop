"""Parametric male and female mannequin presets in a shared 3D rig.

The canonical 8-head figure is authored in a large upright coordinate space.
Every supported edit changes existing proportions or volumes; part ids and
bone ids remain stable so accessories, collisions and animation can be shared.
"""

from __future__ import annotations

import argparse
import json
import math

import model_fidelity
import semantic_plan


TRAITS = (
    "height",
    "shoulder",
    "chest",
    "waist",
    "hips",
    "arm_length",
    "leg_length",
    "muscle",
    "head_scale",
    "stance",
)

BASE_VECTORS = {
    "male": (
        0.28, 0.62, 0.34, -0.12, -0.28,
        0.08, 0.16, 0.54, 0.02, 0.16,
    ),
    "female": (
        0.20, -0.16, 0.06, -0.46, 0.66,
        0.04, 0.24, 0.02, -0.08, -0.32,
    ),
}


def _values(sex, vector=None, delta=None):
    if sex not in BASE_VECTORS:
        raise ValueError(f"未知人偶预设: {sex}")
    values = dict(zip(TRAITS, BASE_VECTORS[sex]))
    if vector is not None:
        if isinstance(vector, dict):
            unknown = set(vector) - set(TRAITS)
            if unknown:
                raise ValueError(f"未知特征: {sorted(unknown)}")
            values.update({key: float(value) for key, value in vector.items()})
        else:
            if len(vector) != len(TRAITS):
                raise ValueError(f"特征向量必须包含 {len(TRAITS)} 个数")
            values = dict(zip(TRAITS, (float(value) for value in vector)))
    if delta is not None:
        if isinstance(delta, dict):
            unknown = set(delta) - set(TRAITS)
            if unknown:
                raise ValueError(f"未知特征增量: {sorted(unknown)}")
            for key, value in delta.items():
                values[key] += float(value)
        else:
            if len(delta) != len(TRAITS):
                raise ValueError(f"特征增量必须包含 {len(TRAITS)} 个数")
            for key, value in zip(TRAITS, delta):
                values[key] += float(value)
    for key, value in values.items():
        if not math.isfinite(value) or not -1.0 <= value <= 1.0:
            raise ValueError(f"{key} 必须在 [-1, 1] 内")
    return values


def morph_vector(sex="male", delta=None):
    """Return the stable ordered trait vector after applying a delta."""
    values = _values(sex, delta=delta)
    return tuple(round(values[key], 4) for key in TRAITS)


def _ellipsoid(center, radii, part, role, material, colors, bone, steps):
    latitude, longitude = steps
    return {
        "op": "ellipsoid",
        "center": center,
        "radii": radii,
        "part": part,
        "role": role,
        "material": material,
        "top_color": colors[0],
        "side_color": colors[1],
        "bottom_color": colors[2],
        "weights": [[bone, 1.0]],
        "latitude_steps": latitude,
        "longitude_steps": longitude,
    }


def _tube(points, radii, part, role, material, color, bones, ring_size=12):
    return {
        "op": "tube",
        "points": points,
        "radii": radii,
        "part": part,
        "role": role,
        "material": material,
        "color": color,
        "bones": bones,
        "ring_size": ring_size,
    }


def build_plan(sex="male", *, vector=None, delta=None):
    """Build a stable 3D mannequin plan from the named base and trait vector."""
    t = _values(sex, vector=vector, delta=delta)
    height = 1.0 + t["height"] * 0.12
    shoulder = 1.0 + t["shoulder"] * 0.28
    chest = 1.0 + t["chest"] * 0.24
    waist = 1.0 + t["waist"] * 0.28
    hips = 1.0 + t["hips"] * 0.30
    arm_length = 1.0 + t["arm_length"] * 0.22
    leg_length = 1.0 + t["leg_length"] * 0.24
    muscle = 1.0 + t["muscle"] * 0.24
    head_scale = 1.0 + t["head_scale"] * 0.16
    stance = 1.0 + t["stance"] * 0.22

    def point(x, y, z=0.0):
        return [round(x, 3), round(y * height, 3), round(z, 3)]

    def radii(x, y, z):
        return [round(x, 3), round(y * height, 3), round(z, 3)]

    shoulder_x = 10.8 * shoulder
    hip_x = 4.2 * hips * stance
    chest_y = 29.0
    shoulder_y = 33.0
    hips_y = 1.0
    elbow_y = shoulder_y - 15.0 * arm_length
    wrist_y = elbow_y - 15.0 * arm_length
    knee_y = -4.5 - 25.0 * leg_length
    ankle_y = -26.0 - 25.0 * leg_length
    skin = ("#d4d8d2", "#8e9996", "#3c4845")
    dark_skin = ("#b8bfbb", "#727d79", "#303a37")
    collar = ("#d8ddd7", "#909b98", "#414b48")

    primitives = [
        _ellipsoid(
            point(0, 48.0),
            radii(5.7 * head_scale, 6.5 * head_scale, 5.3 * head_scale),
            "head", "head", "neutral head volume", collar, "head", (18, 44),
        ),
        {
            "op": "cylinder",
            "center": point(0, 39.5),
            "radius": round(2.25 * shoulder, 3),
            "length": round(4.5 * height, 3),
            "axis": "y",
            "part": "neck",
            "role": "structure",
            "material": "neutral neck volume",
            "color": "#9ca6a2",
            "accent": "#d7dcd7",
            "sections": 10,
            "ring_size": 24,
            "weights": [["chest", 1.0]],
        },
        _ellipsoid(
            point(0, chest_y),
            radii(10.8 * shoulder * chest, 11.3, 6.2 * chest),
            "chest", "body", "neutral upper torso", skin, "chest", (22, 54),
        ),
        _ellipsoid(
            point(0, 16.0),
            radii(7.4 * waist, 8.0, 5.0 * waist),
            "waist", "body", "neutral waist volume", dark_skin, "body", (18, 48),
        ),
        _ellipsoid(
            point(0, hips_y),
            radii(8.8 * hips, 7.2, 5.8 * hips),
            "pelvis", "body", "neutral pelvis volume", skin, "body", (16, 46),
        ),
    ]

    for side, sign in (("left", -1), ("right", 1)):
        arm_bone = f"arm-{side}"
        forearm_bone = f"forearm-{side}"
        leg_bone = f"leg-{side}"
        shin_bone = f"shin-{side}"
        primitives.extend((
            _ellipsoid(
                point(sign * shoulder_x, shoulder_y),
                radii(3.7 * muscle, 3.5 * muscle, 4.1 * muscle),
                f"shoulder-{side}", "body", "neutral shoulder volume",
                skin, arm_bone, (9, 26),
            ),
            _tube(
                [
                    point(sign * shoulder_x, shoulder_y, 0.2),
                    point(sign * (shoulder_x + 3.1 * arm_length), elbow_y, 0.8),
                ],
                radii(1.75 * muscle, 1.35 * muscle, 1.35 * muscle),
                f"upper-arm-{side}", "limb", "neutral upper arm",
                "#8f9996", [arm_bone], 14,
            ),
            _tube(
                [
                    point(sign * (shoulder_x + 3.1 * arm_length), elbow_y, 0.8),
                    point(sign * (shoulder_x + 4.0 * arm_length), wrist_y, 1.2),
                ],
                radii(1.3 * muscle, 0.86 * muscle, 0.86 * muscle),
                f"forearm-{side}", "limb", "neutral forearm",
                "#a0aaa6", [forearm_bone], 13,
            ),
            _ellipsoid(
                point(sign * (shoulder_x + 4.25 * arm_length), wrist_y - 1.5, 1.3),
                radii(1.55 * muscle, 2.1 * muscle, 1.1),
                f"hand-{side}", "limb", "neutral hand volume",
                collar, forearm_bone, (5, 16),
            ),
            _tube(
                [
                    point(sign * hip_x, knee_y + 25.0 * leg_length, 0),
                    point(sign * (hip_x + 0.4), knee_y, 0.5),
                ],
                radii(2.15 * muscle, 1.55 * muscle, 1.55 * muscle),
                f"thigh-{side}", "limb", "neutral thigh",
                "#939d99", [leg_bone], 14,
            ),
            _tube(
                [
                    point(sign * (hip_x + 0.4), knee_y, 0.5),
                    point(sign * (hip_x + 0.25), ankle_y, 1.0),
                ],
                radii(1.45 * muscle, 0.92 * muscle, 0.92 * muscle),
                f"shin-{side}", "limb", "neutral lower leg",
                "#a4adaa", [shin_bone], 13,
            ),
            _ellipsoid(
                point(sign * (hip_x + 0.25), ankle_y - 1.4, 3.2),
                radii(1.65, 1.25, 4.1),
                f"foot-{side}", "limb", "neutral foot volume",
                dark_skin, shin_bone, (6, 18),
            ),
        ))

    bones = [
        {"id": "body", "parent": None, "position": point(0, 8.0)},
        {"id": "chest", "parent": "body", "position": point(0, chest_y)},
        {"id": "head", "parent": "chest", "position": point(0, 48.0)},
    ]
    for side, sign in (("left", -1), ("right", 1)):
        bones.extend((
            {
                "id": f"arm-{side}", "parent": "chest",
                "position": point(sign * shoulder_x, shoulder_y),
            },
            {
                "id": f"forearm-{side}", "parent": f"arm-{side}",
                "position": point(sign * (shoulder_x + 3.1 * arm_length), elbow_y),
            },
            {
                "id": f"leg-{side}", "parent": "body",
                "position": point(sign * hip_x, knee_y + 25.0 * leg_length),
            },
            {
                "id": f"shin-{side}", "parent": f"leg-{side}",
                "position": point(sign * (hip_x + 0.4), knee_y),
            },
        ))

    label = "男性" if sex == "male" else "女性"
    return {
        "format": semantic_plan.PLAN_FORMAT,
        "entity": {
            "id": f"canonical-humanoid-{sex}",
            "name": f"标准{label}人偶",
            "kind": "character/humanoid-mannequin",
            "material": "neutral clay, cool silver-grey and deep graphite",
            "description": (
                "大坐标八头身中性人体人偶；所有特征由稳定骨骼、部件和"
                "十维参数向量驱动。"
            ),
        },
        "composition": {
            "category": "animal",
            "behavior": "idle",
            "collision": "capsule",
            "identity": [
                "upright eight-head humanoid proportions",
                "stable head, torso, arm and leg part ids",
                "rounded volumetric limbs with front and back depth",
                "ten editable proportion and muscle traits",
            ],
        },
        "bones": bones,
        "primitives": primitives,
    }


def build(sex="male", *, vector=None, delta=None, audit=True):
    """Compile and optionally fine-model-audit a mannequin preset."""
    plan = build_plan(sex, vector=vector, delta=delta)
    asset = semantic_plan.compile_plan(plan)
    if audit:
        report = model_fidelity.audit_model(
            asset.entity,
            asset.document,
            tier="fine",
            importance=1.0,
        )
        if not report["passed"]:
            failures = [
                check["name"] for check in report["checks"] if not check["pass"]
            ]
            raise ValueError(f"人偶未通过精模门禁: {failures}")
    return asset


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sex", choices=sorted(BASE_VECTORS))
    parser.add_argument("--delta", type=json.loads, default={})
    parser.add_argument("--vector", type=json.loads)
    args = parser.parse_args()
    asset = build(args.sex, vector=args.vector, delta=args.delta)
    print(json.dumps({
        "format": "humanoid-preset/1",
        "sex": args.sex,
        "traits": list(TRAITS),
        "vector": morph_vector(args.sex, args.delta),
        "counts": {
            "glyphs": len(asset.entity.glyphs),
            "parts": len(asset.document["parts"]),
            "bones": len(asset.entity.bones),
        },
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
