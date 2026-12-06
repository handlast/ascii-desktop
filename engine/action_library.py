"""Validated, composable, text-model-selectable glyph actions."""

import argparse
import copy
import json
import math
from pathlib import Path

import glyph_scene_io
import mechanical_presets as mechanical
import motion_presets as presets


FORMAT = "glyph-actions/1"
AXES = "xyz"
AXIS = {"choices": list(AXES), "default": "z"}
BONE = {"type": "bone_id", "required": True}
BONES = {"type": "bone_ids", "required": True}
CHAIN = {"type": "bone_ids", "required": True, "order": "parent to child"}


def number(default, low, high):
    return {"type": "number", "default": default, "min": low, "max": high}


def angle(default):
    return number(default, 0, 180)


def frequency(default):
    return number(default, 0.1, 8)


def oscillation(degrees, hz):
    return {"axis": AXIS, "amplitude_deg": angle(degrees), "frequency_hz": frequency(hz),
            "phase_deg": number(0, -360, 360)}


# Add semantic actions here by composing the stable track generators below.
ACTIONS = {
    "stand": ("stand", "Resting stance with optional gentle sway; feet are not solved.",
              {"sway_deg": angle(2), "frequency_hz": frequency(0.45)}),
    "translate": ("translate", "Linear motion; on the screen, anchor +y is down.",
                  {"axis": AXIS, "units_per_second": number(4, -100, 100)}),
    "spin": ("spin", "Continuous rotation at a signed speed.",
             {"axis": AXIS, "degrees_per_second": number(90, -720, 720)}),
    "flip": ("flip", "Continuous full 360-degree turns, not mirror reflection.",
             {"axis": AXIS, "period_seconds": number(2, 0.5, 20)}),
    "turn": ("turn", "Cycle from the rest angle to the requested angle and back.",
             {"axis": AXIS, "degrees": number(40, -180, 180), "frequency_hz": frequency(0.5)}),
    "stretch": ("scale_up", "Stretch from rest to the requested percentage and back.",
                {"axis": AXIS, "amount_pct": number(20, 0, 100), "frequency_hz": frequency(1)}),
    "squash": ("scale_down", "Compress from rest and recover; positive scale is preserved.",
               {"axis": AXIS, "amount_pct": number(20, 0, 80), "frequency_hz": frequency(1)}),
    "breathe": ("scale_up", "Gentle cyclic expansion on the chosen axis.",
                {"axis": AXIS, "amount_pct": number(6, 0, 30), "frequency_hz": frequency(0.5)}),
    "jump": ("jump", "A smooth looping rise and landing; no gravity or ground solver.",
             {"height_cells": number(4, 0, 30), "frequency_hz": frequency(1)}),
    "bone_swing": ("swing", "Oscillate a single joint.",
                   {"bone": BONE, **oscillation(16, 1.4)}),
    "ear_twitch": ("swing", "Repeated small ear motion on a bound ear joint.",
                   {"bone": BONE, **oscillation(12, 3)}),
    "flap": ("swing", "Wing motion; use phase_deg=180 for the opposite rotation if needed.",
             {"bone": BONE, **oscillation(35, 2)}),
    "bend": ("bend", "Bend one joint from neutral to an angle and back.",
             {"bone": BONE, "axis": AXIS, "degrees": number(30, -180, 180),
              "frequency_hz": frequency(1)}),
    "tail_wag": ("wave", "Wave along the linked bones from the tail root to its tip.",
                 {"bones": CHAIN, **oscillation(25, 1.8), "lag_deg": number(30, 0, 180)}),
    "body_wave": ("wave", "Propagate a wave down any linked joint chain.",
                  {"bones": CHAIN, **oscillation(14, 1.3), "lag_deg": number(30, 0, 180)}),
    "swim": ("wave", "Propagate an oscillation along a spine or tail rig.",
             {"bones": CHAIN, **oscillation(18, 1.5), "lag_deg": number(35, 0, 180)}),
    "walk": ("gait", "Alternate two phase groups; give leg bones in alternating order.",
             {"bones": BONES, **oscillation(20, 1.4), "body_bob_cells": number(0.3, 0, 4)}),
    "trot": ("gait", "Use alternating diagonal-pair groups in the supplied leg order.",
             {"bones": BONES, **oscillation(28, 2), "body_bob_cells": number(0.5, 0, 4)}),
    "crawl": ("gait", "Low alternating limb action; can layer with body_wave.",
              {"bones": BONES, **oscillation(13, 0.8), "body_bob_cells": number(0.1, 0, 4)}),
}

PAIR = {"type": "sibling_bone_pair", "required": True}
PHASE = {"phase_deg": number(0, -360, 360)}
TEETH = {"type": "integer", "default": 24, "min": 4, "max": 200}
ACTIONS.update({
    "hinge_cycle": ("mechanical", "Bounded signed angular travel from the rest angle and back.",
                    {"bone": BONE, "axis": AXIS, "sweep_deg": number(45, -180, 180),
                     "frequency_hz": frequency(0.5), **PHASE}),
    "motor_spin": ("mechanical", "Continuous rotation of a bound rotor joint.",
                   {"bone": BONE, "axis": AXIS, "rpm": number(30, -240, 240)}),
    "linear_slide": ("mechanical", "Reciprocate an independent entity along an anchor axis.",
                     {"axis": AXIS, "stroke_units": number(8, -50, 50),
                      "frequency_hz": frequency(0.5), **PHASE}),
    "gripper_cycle": ("mechanical", "Two sibling jaws turn oppositely; opening_deg is total travel.",
                      {"jaws": PAIR, "axis": AXIS, "opening_deg": number(42, 0, 120),
                       "frequency_hz": frequency(1), **PHASE}),
    "gear_pair": ("mechanical", "Two external gears, first drives second at reversed tooth ratio.",
                  {"gears": PAIR, "axis": AXIS, "driver_teeth": TEETH, "driven_teeth": TEETH,
                   "rpm": number(30, -240, 240)}),
    "rune_spin": ("spin", "Rotate a rune ring; pair opposite signs for counter-rotation.",
                  {"axis": AXIS, "degrees_per_second": number(40, -720, 720)}),
    "orbit": ("orbit", "Move a bound glyph assembly around its bone pivot.",
              {"bone": BONE, "axis": AXIS, "degrees_per_second": number(60, -720, 720)}),
    "energy_pulse": ("scale_up", "Grow an energy ring or core cyclically; combine different axes.",
                     {"axis": AXIS, "amount_pct": number(30, 0, 100),
                      "frequency_hz": frequency(0.8)}),
    "sigil_rise": ("jump", "Make a sigil levitate and descend in a repeating loop.",
                   {"height_cells": number(2, 0, 30), "frequency_hz": frequency(0.5)}),
})
MECHANISMS = {
    "hinge_cycle": mechanical.hinge_cycle,
    "motor_spin": mechanical.motor_spin,
    "linear_slide": mechanical.linear_slide,
    "gripper_cycle": mechanical.gripper_cycle,
    "gear_pair": mechanical.gear_pair,
}


def catalog(source):
    """Describe both the available verbs and the specific target IDs."""
    entities = glyph_scene_io._read_entities(source)
    return copy.deepcopy({
        "format": FORMAT,
        "recipe_shape": {"format": FORMAT, "actions": [
            {"entity_id": "existing ID", "action": "action ID", "params": {}}
        ]},
        "composition": "Actions play together. They replace tracks only for targeted entities; "
                       "base poses and untargeted entities remain. Bind only actual joints. "
                       "Only one scale action per entity/axis and one rest stance. Mechanical actuators "
                       "cannot share a target axis with another action.",
        "actions": {name: {"description": desc, "params": params}
                    for name, (_operation, desc, params) in ACTIONS.items()},
        "entities": [{"id": e.identifier, "name": e.name,
                      "parts": sorted({g.part for g in e.glyphs if g.part}),
                      "bones": [{"id": b.identifier, "parent": b.parent} for b in e.bones]}
                     for e in entities],
    })


def _params(value, rules, parents):
    if not isinstance(value, dict) or value.keys() - rules.keys():
        raise ValueError("动作包含未定义的参数")
    output = {}
    for key, rule in rules.items():
        if key not in value and rule.get("required"):
            raise ValueError(f"缺少动作参数 {key}")
        item = value.get(key, rule.get("default"))
        kind = rule.get("type")
        if "choices" in rule:
            if item not in rule["choices"]:
                raise ValueError(f"{key} 必须为 x、y 或 z")
        elif kind in ("number", "integer"):
            allowed = (int,) if kind == "integer" else (int, float)
            if type(item) not in allowed or not rule["min"] <= item <= rule["max"]:
                raise ValueError(f"{key} 必须在 {rule['min']} 到 {rule['max']} 之间"
                                 + ("且为整数" if kind == "integer" else ""))
        elif kind == "sibling_bone_pair":
            if (not isinstance(item, list) or len(item) != 2
                    or not all(isinstance(b, str) and b in parents for b in item)
                    or item[0] == item[1] or parents[item[0]] != parents[item[1]]):
                raise ValueError(f"{key} 必须绑定同一父节点下的两个不同骨骼")
        elif kind == "bone_id":
            if not isinstance(item, str) or item not in parents:
                raise ValueError(f"目标骨骼不存在: {item!r}")
        elif kind == "bone_ids":
            if (not isinstance(item, list) or not 1 <= len(item) <= 24
                    or not all(isinstance(bone, str) and bone in parents for bone in item)
                    or len(set(item)) != len(item)):
                raise ValueError(f"{key} 必须是 1–24 个有效且不重复的骨骼 ID")
            if "order" in rule and any(parents[child] != parent
                                       for parent, child in zip(item, item[1:])):
                raise ValueError("链式动作必须按直接父骨骼到子骨骼的顺序绑定")
        output[key] = item
    return output


def _tracks(op, p, pose):
    axis = AXES.index(p.get("axis", "z"))
    omega = math.tau * p.get("frequency_hz", 1)
    phase = math.radians(p.get("phase_deg", 0))
    amplitude = math.radians(p.get("amplitude_deg", 0))
    if op == "stand":
        sway = math.radians(p["sway_deg"])
        return [presets.sine(("rotation", 1), sway, omega),
                presets.sine(("rotation", 2), sway * 0.35, omega)]
    if op == "translate":
        return [presets.linear(("anchor", axis), p["units_per_second"])]
    if op == "spin":
        return [presets.linear(("rotation", axis), math.radians(p["degrees_per_second"]))]
    if op == "orbit":
        return [presets.linear(("bones", p["bone"], axis), math.radians(p["degrees_per_second"]))]
    if op == "flip":
        return presets.flip(axis=axis, period=p["period_seconds"])["tracks"]
    if op == "turn":
        return presets.pulse(("rotation", axis), math.radians(p["degrees"]), omega)
    if op in ("scale_up", "scale_down"):
        base = pose.get("scale", (1, 1, 1))[axis]
        if not 0 < base < math.inf:
            raise ValueError("目标轴的基础缩放必须为有限正数")
        sign = 1 if op == "scale_up" else -1
        return presets.pulse(("scale", axis), sign * base * (p["amount_pct"] / 100), omega)
    if op == "jump":
        return presets.pulse(("anchor", 1), -p["height_cells"], omega)
    if op == "swing":
        return [presets.sine(("bones", p["bone"], axis), amplitude, omega, phase)]
    if op == "bend":
        return presets.pulse(("bones", p["bone"], axis), math.radians(p["degrees"]), omega)
    if op == "wave":
        tracks = presets.tail_wave(p["bones"], axis=axis, amplitude=amplitude, omega=omega,
                                   phase_step=math.radians(p["lag_deg"]))["tracks"]
        for track in tracks:
            track["phase"] += phase
        return tracks
    if op == "gait":
        phases = {bone: phase + math.pi * (index % 2) for index, bone in enumerate(p["bones"])}
        return presets.gait(phases, omega=omega, swing=amplitude,
                            body_bob=p["body_bob_cells"], stride_axis=axis)["tracks"]
    raise ValueError(f"不支持的动作类型: {op}")


def apply_recipe(source, recipe):
    """Compile once to glyph-motion/1 without changing the per-frame evaluator."""
    if not isinstance(recipe, dict) or set(recipe) != {"format", "actions"}:
        raise ValueError("动作配方只能包含 format 和 actions")
    if recipe["format"] != FORMAT or not isinstance(recipe["actions"], list):
        raise ValueError("动作配方格式错误")
    if not 1 <= len(recipe["actions"]) <= 64:
        raise ValueError("配方应包含 1–64 个动作")
    entities = {e.identifier: e for e in glyph_scene_io._read_entities(source)}
    result = copy.deepcopy(source)
    replaced = set()
    exclusive = set()
    used_channels = set()
    actuator_channels = set()
    for item in recipe["actions"]:
        if not isinstance(item, dict) or set(item) != {"entity_id", "action", "params"}:
            raise ValueError("每个动作只能包含 entity_id、action 和 params")
        name, target = item["action"], item["entity_id"]
        if not isinstance(name, str) or name not in ACTIONS:
            raise ValueError(f"未知动作: {name!r}")
        if not isinstance(target, str) or target not in entities:
            raise ValueError(f"未知实体: {target!r}")
        op, _desc, rules = ACTIONS[name]
        params = _params(item["params"], rules, {b.identifier: b.parent for b in entities[target].bones})
        if op in ("scale_up", "scale_down", "stand"):
            key = (target, params.get("axis", "stance"))
            if key in exclusive:
                raise ValueError("同一实体不能重复指定站姿或在同一轴叠加缩放动作")
            exclusive.add(key)
        if target not in replaced:
            pose = result["motions"][target].get("base_pose", {})
            pose.setdefault("anchor", [source["canvas"]["columns"] / 2,
                                       source["canvas"]["rows"] / 2, 0])
            result["motions"][target] = presets.motion(base_pose=pose)
            replaced.add(target)
        motion = result["motions"][target]
        if op == "mechanical":
            tracks = MECHANISMS[name](**{**params, "axis": AXES.index(params["axis"])})["tracks"]
        else:
            tracks = _tracks(op, params, motion["base_pose"])
        channels = {(target, *track["target"]) for track in tracks}
        if channels & actuator_channels or (op == "mechanical" and channels & used_channels):
            raise ValueError("同一实体关节或滑台轴不能由多个动作同时驱动")
        if op == "mechanical":
            actuator_channels.update(channels)
        used_channels.update(channels)
        motion["tracks"].extend(tracks)
    return result


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                    encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--recipe", type=Path, help="omit to export the action catalog")
    args = parser.parse_args()
    source = json.loads(args.source.read_text(encoding="utf-8"))
    if args.recipe:
        recipe = json.loads(args.recipe.read_text(encoding="utf-8"))
        output = apply_recipe(source, recipe)
    else:
        output = catalog(source)
    write_json(args.output, output)


if __name__ == "__main__":
    main()
