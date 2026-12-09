"""Doctor Doom derived from the canonical male humanoid mannequin."""

from __future__ import annotations

from dataclasses import dataclass

import glyph_vectors as gv
import humanoid_presets
import model_fidelity
import semantic_plan


@dataclass(frozen=True)
class DoomPreset:
    asset: object
    emitter: tuple[float, float, float]
    emitter_glyph: object
    base_character: str
    trait_delta: dict


def _part_center(asset, part):
    points = [
        glyph.position
        for glyph in asset.entity.glyphs
        if glyph.part == part
    ]
    if not points:
        raise ValueError(f"标准人偶缺少部件: {part}")
    return tuple(
        sum(point[axis] for point in points) / len(points)
        for axis in range(3)
    )


def _add(v1, v2):
    return tuple(a + b for a, b in zip(v1, v2))


def _ellipsoid(center, radii, part, role, material, colors, bone, steps):
    return {
        "op": "ellipsoid",
        "center": list(center),
        "radii": list(radii),
        "part": part,
        "role": role,
        "material": material,
        "top_color": colors[0],
        "side_color": colors[1],
        "bottom_color": colors[2],
        "weights": [[bone, 1.0]],
        "latitude_steps": steps[0],
        "longitude_steps": steps[1],
    }


def _tube(points, radii, part, role, material, color, bones, ring_size=12):
    return {
        "op": "tube",
        "points": [list(point) for point in points],
        "radii": list(radii),
        "part": part,
        "role": role,
        "material": material,
        "color": color,
        "bones": bones,
        "ring_size": ring_size,
    }


def _recolor_mannequin(primitive):
    part = primitive["part"]
    if part == "head":
        colors = ("#3e775a", "#194630", "#071a11")
    elif part in {"neck"}:
        colors = ("#d0d5cf", "#87928e", "#303a36")
    elif part == "chest":
        colors = ("#4a735d", "#243e32", "#0b1711")
    elif part in {"waist", "pelvis"}:
        colors = ("#315b44", "#173c2a", "#06130d")
    else:
        colors = ("#c7cdc8", "#7c8783", "#27312e")
    if "top_color" in primitive:
        primitive["top_color"], primitive["side_color"], primitive["bottom_color"] = colors
    if "color" in primitive:
        primitive["color"] = colors[1]
    primitive["material"] = primitive.get("material", "armour").replace(
        "neutral", "Doctor Doom armoured"
    )
    return primitive


def build_doctor_doom():
    """Generate a fine 3D Doom character from the standard male mannequin."""
    delta = {
        "height": 0.45,
        "shoulder": 0.24,
        "chest": 0.24,
        "waist": -0.08,
        "hips": 0.08,
        "arm_length": 0.28,
        "leg_length": 0.34,
        "muscle": 0.34,
        "head_scale": 0.04,
        "stance": 0.52,
    }
    base_plan = humanoid_presets.build_plan("male", delta=delta)
    base_asset = semantic_plan.compile_plan(base_plan)
    head = _part_center(base_asset, "head")
    chest = _part_center(base_asset, "chest")
    pelvis = _part_center(base_asset, "pelvis")
    shoulder_left = _part_center(base_asset, "shoulder-left")
    shoulder_right = _part_center(base_asset, "shoulder-right")
    hand_right = _part_center(base_asset, "hand-right")
    foot_left = _part_center(base_asset, "foot-left")
    foot_right = _part_center(base_asset, "foot-right")
    fore_left = {
        bone["id"]: bone["position"] for bone in base_plan["bones"]
    }["forearm-left"]
    fore_right = {
        bone["id"]: bone["position"] for bone in base_plan["bones"]
    }["forearm-right"]

    base_plan["entity"] = {
        "id": "doctor-doom-from-mannequin",
        "name": "毁灭博士（标准人偶派生）",
        "kind": "character/doom-sorcerer-automaton",
        "material": (
            "canonical male mannequin, riveted silver armour, emerald cloak, "
            "gold trim and white-green arcane charge"
        ),
        "description": (
            "由标准男性八头身人偶派生，共享稳定人体骨骼和部件；"
            "装甲、兜帽、斗篷与魔法发射器作为可跟随骨骼的 3D 叠加部件。"
        ),
    }
    base_plan["composition"] = {
        **base_plan["composition"],
        "behavior": "strike",
        "identity": [
            "canonical male mannequin body and eight-head proportions",
            "emerald pointed hood and long cloak",
            "riveted silver faceplate with glowing eyes",
            "layered silver and green armour over the mannequin",
            "raised gauntlet projecting a green-gold magic sigil",
        ],
    }
    base_plan["primitives"] = [
        _recolor_mannequin(primitive)
        for primitive in base_plan["primitives"]
    ]
    base_plan["primitives"].extend((
        _ellipsoid(
            _add(head, (0, 0.4, -1.4)),
            (6.5, 7.8, 5.6),
            "doom-hood", "surface", "pointed emerald hood",
            ("#4b8062", "#183f2e", "#06130d"), "head", (18, 44),
        ),
        {
            "op": "disc",
            "center": _add(head, (0, 0.1, 4.6)),
            "radius": 4.35,
            "thickness": 0.72,
            "part": "doom-faceplate",
            "role": "head",
            "material": "riveted silver faceplate",
            "color": "#b8c0bc",
            "rim_color": "#d6b45d",
            "weights": [["head", 1.0]],
            "rings": 5,
            "ring_size": 32,
        },
        {
            "op": "cylinder",
            "center": _add(head, (-1.75, 1.15, 5.06)),
            "radius": 0.48,
            "length": 0.35,
            "axis": "z",
            "part": "doom-eye-left",
            "role": "sensor",
            "material": "green electric eye",
            "color": "#efffe8",
            "accent": "#5aff9b",
            "sections": 3,
            "ring_size": 14,
            "weights": [["head", 1.0]],
        },
        {
            "op": "cylinder",
            "center": _add(head, (1.75, 1.15, 5.06)),
            "radius": 0.48,
            "length": 0.35,
            "axis": "z",
            "part": "doom-eye-right",
            "role": "sensor",
            "material": "green electric eye",
            "color": "#efffe8",
            "accent": "#5aff9b",
            "sections": 3,
            "ring_size": 14,
            "weights": [["head", 1.0]],
        },
        {
            "op": "box",
            "center": _add(head, (0, -2.7, 4.72)),
            "size": [6.2, 1.8, 1.2],
            "part": "doom-jaw",
            "role": "head",
            "material": "iron jaw grille",
            "color": "#8d9692",
            "edge_color": "#d4b25e",
            "step": 0.28,
            "weights": [["head", 1.0]],
        },
        _ellipsoid(
            _add(chest, (0, 0.6, 4.2)),
            (5.0, 5.5, 1.6),
            "doom-chestplate", "body", "layered emerald and silver chest plate",
            ("#5b725e", "#263b30", "#0b1710"), "chest", (20, 46),
        ),
        _ellipsoid(
            _add(chest, (0, -0.2, 5.35)),
            (2.2, 2.8, 1.0),
            "doom-reactor", "light", "green-gold arcane reactor",
            ("#f2ffe8", "#62ff9a", "#187a54"), "chest", (12, 30),
        ),
        _ellipsoid(
            _add(shoulder_left, (0, 0.2, -0.2)),
            (4.7, 4.1, 4.8),
            "doom-pauldron-left", "body", "silver left pauldron",
            ("#d9ddd8", "#7a8581", "#27312d"), "arm-left", (10, 28),
        ),
        _ellipsoid(
            _add(shoulder_right, (0, 0.2, -0.2)),
            (4.7, 4.1, 4.8),
            "doom-pauldron-right", "body", "silver right pauldron",
            ("#d9ddd8", "#7a8581", "#27312d"), "arm-right", (10, 28),
        ),
        _ellipsoid(
            _add(fore_left, (0, -5.2, 0.9)),
            (2.0, 4.2, 2.0),
            "doom-gauntlet-left", "limb", "silver left gauntlet",
            ("#d0d5d0", "#78827f", "#252f2c"), "forearm-left", (7, 20),
        ),
        _ellipsoid(
            _add(fore_right, (0, -5.2, 0.9)),
            (2.0, 4.2, 2.0),
            "doom-gauntlet-right", "limb", "silver right gauntlet",
            ("#d0d5d0", "#78827f", "#252f2c"), "forearm-right", (7, 20),
        ),
        _ellipsoid(
            _add(pelvis, (0, -0.2, 3.6)),
            (7.6, 3.4, 1.5),
            "doom-belt", "body", "gold-trimmed emerald belt",
            ("#486a54", "#203a2b", "#08150e"), "body", (10, 34),
        ),
        _ellipsoid(
            _add(foot_left, (0, 0, -0.2)),
            (2.35, 1.9, 4.7),
            "doom-boot-left", "limb", "silver left boot",
            ("#c4cac5", "#6e7874", "#202a27"), "shin-left", (7, 20),
        ),
        _ellipsoid(
            _add(foot_right, (0, 0, -0.2)),
            (2.35, 1.9, 4.7),
            "doom-boot-right", "limb", "silver right boot",
            ("#c4cac5", "#6e7874", "#202a27"), "shin-right", (7, 20),
        ),
        _ellipsoid(
            (0, chest[1] - 11.0, -5.2),
            (15.5, 29.0, 1.35),
            "doom-cloak", "surface", "sweeping emerald cloak",
            ("#356b50", "#153d2f", "#05110d"), "body", (20, 68),
        ),
        {
            "op": "ring",
            "radius": 18.0,
            "count": 144,
            "part": "doom-seal",
            "role": "magic",
            "material": "floating green command seal",
            "color": "#68da87",
            "char": "✦",
            "weights": [["chest", 1.0]],
        },
        {
            "op": "bar",
            "start": _add(hand_right, (0, 0, 0)),
            "end": _add(hand_right, (2.2, 2.4, 0.7)),
            "width": 0.12,
            "z": hand_right[2] + 0.7,
            "part": "shock-emitter",
            "role": "light",
            "material": "white-green arcane discharge",
            "color": "#efffe8",
            "weights": [["forearm-right", 1.0]],
            "samples": 18,
        },
    ))
    asset = semantic_plan.compile_plan(base_plan)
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
        raise ValueError(f"毁灭博士人偶未通过精模门禁: {failures}")
    return DoomPreset(
        asset=asset,
        emitter=_add(hand_right, (2.2, 2.4, 0.7)),
        emitter_glyph=gv.GlyphVector(
            position=_add(hand_right, (2.2, 2.4, 0.7)),
            normal=(0, 0, 1),
            char="✦",
            color="#efffe8",
            weights=(("forearm-right", 1.0),),
            part="shock-emitter",
        ),
        base_character="canonical-humanoid-male",
        trait_delta=delta,
    )


if __name__ == "__main__":
    preset = build_doctor_doom()
    print({
        "entity": preset.asset.entity.identifier,
        "base": preset.base_character,
        "glyphs": len(preset.asset.entity.glyphs),
        "parts": len(preset.asset.document["parts"]),
        "bones": len(preset.asset.entity.bones),
        "emitter": preset.emitter,
    })
