"""Apply authored spawn/merge recipes on discrete glyph contact-enter events."""

import argparse
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path

import glyph_scene_io as io
import glyph_vectors as gv


FORMAT = "glyph-interaction-rules/1"
STATE = "interaction_rule_state"
PLACEMENTS = {"anchor_midpoint", "authored", "contact_midpoint"}


def _finite(number):
    return type(number) in (int, float) and -1e12 <= number <= 1e12


def _identifier(value):
    return isinstance(value, str) and 1 <= len(value) <= 128 and value.strip() == value


def _participants(value, minimum=2, maximum=8):
    if (not isinstance(value, (tuple, list)) or not minimum <= len(value) <= maximum
            or not all(_identifier(item) for item in value) or len(set(value)) != len(value)):
        raise ValueError(f"需要 {minimum}–{maximum} 个不同的有效实体 ID")
    return tuple(sorted(value))


def _pair(value):
    return _participants(value, 2, 2)


def _vector(value):
    if (not isinstance(value, (tuple, list)) or len(value) != 3
            or not all(_finite(x) for x in value)):
        raise ValueError("位置、角度和缩放必须使用三个有限数值")
    return list(value)


def _keys(value, required, optional=()):
    return (isinstance(value, dict) and set(required) <= value.keys()
            and value.keys() <= set(required) | set(optional))


def _pose(value, bones):
    if not _keys(value, (), ("anchor", "rotation", "scale", "bones")):
        raise ValueError("模板只能指定 anchor、rotation、scale 或 bones")
    result = {key: _vector(value[key]) for key in ("anchor", "rotation", "scale") if key in value}
    if any(x <= 0 for x in result.get("scale", ())):
        raise ValueError("模板的缩放必须为有限正数")
    if "bones" in value:
        joints = value["bones"]
        if not isinstance(joints, dict) or joints.keys() - bones:
            raise ValueError("模板姿态绑定了未知骨骼")
        result["bones"] = {bone: _vector(angles) for bone, angles in joints.items()}
    return result


def _read_recipe(source, recipe):
    if (not _keys(recipe, ("format", "templates", "rules"))
            or recipe["format"] != FORMAT):
        raise ValueError("交互配方必须为 glyph-interaction-rules/1")
    if (not isinstance(recipe["templates"], dict) or not 1 <= len(recipe["templates"]) <= 256
            or not isinstance(recipe["rules"], list) or not 1 <= len(recipe["rules"]) <= 256):
        raise ValueError("每份配方需定义 1–256 个模板和规则")
    templates = {}
    rules = {}
    rule_ids = set()
    for identifier, item in recipe["templates"].items():
        if not _identifier(identifier) or not _keys(item, ("entity",), ("pose",)):
            raise ValueError("模板必须有合法 ID 和显式 entity 几何")
        record = item["entity"]
        if not isinstance(record, dict) or not _identifier(record.get("id")):
            raise ValueError("模板 entity 必须为有效的字符几何实体")
        # Validate with the normal geometry loader; never infer a missing model.
        try:
            json.dumps(record, allow_nan=False)
            entity = io._read_entities({
                "format": source["format"], "geometry_format": source["geometry_format"],
                "entities": [record], "motions": {record["id"]: {}},
            })[0]
        except (KeyError, TypeError, ValueError, IndexError, OverflowError) as exc:
            raise ValueError(f"无效交互模板 {identifier}: {exc}") from exc
        templates[identifier] = (
            record, _pose(item.get("pose", {}), {bone.identifier for bone in entity.bones}),
        )
    for rule in recipe["rules"]:
        if not _keys(rule, ("id", "entities", "action", "template"), ("placement", "contacts", "consume")):
            raise ValueError("规则必须指定 id、entities、action 和 template")
        identifier, template = rule["id"], rule["template"]
        if not _identifier(identifier) or identifier in rule_ids:
            raise ValueError("规则 ID 必须有效且唯一")
        rule_ids.add(identifier)
        if not _identifier(template) or template not in templates:
            raise ValueError("规则引用了不存在的对象模板")
        if rule["action"] not in ("spawn", "merge"):
            raise ValueError("规则动作必须为 spawn 或 merge")
        placement = rule.get("placement", "anchor_midpoint")
        if not isinstance(placement, str) or placement not in PLACEMENTS:
            raise ValueError("未知的生成对象定位方式")
        if placement == "authored" and "anchor" not in templates[template][1]:
            raise ValueError("authored 生成位置必须显式提供模板 anchor")
        group = _participants(rule["entities"])
        if group in rules:
            raise ValueError("同一对象组只能有一条规则，与对象顺序无关")
        if "contacts" in rule:
            if not isinstance(rule["contacts"], list) or not 1 <= len(rule["contacts"]) <= 28:
                raise ValueError("contacts 必须是 1–28 条接触关系")
            edges = tuple(sorted(_pair(link) for link in rule["contacts"]))
            if len(set(edges)) != len(edges) or any(set(edge) - set(group) for edge in edges):
                raise ValueError("接触关系不能重复或引用组外对象")
            reachable = {group[0]}
            for _ in group:
                for edge in edges:
                    if reachable.intersection(edge):
                        reachable.update(edge)
            if reachable != set(group):
                raise ValueError("接触关系必须连接所有对象")
        elif len(group) == 2:
            edges = (group,)
        else:
            raise ValueError("三个或以上对象必须显式指定 contacts")
        if "consume" in rule:
            if rule["action"] != "merge":
                raise ValueError("只有 merge 可以指定消耗对象")
            consume = _participants(rule["consume"], 1, len(group))
            if set(consume) - set(group):
                raise ValueError("只能消耗规则中的对象")
        else:
            consume = group if rule["action"] == "merge" else ()
        rules[group] = (identifier, rule["action"], template, placement, edges, consume)
    return templates, rules


def _mean(points):
    points = list(points)
    return [sum(axis) / len(points) for axis in zip(*points)]


def _anchors(source, group, timestamp):
    canvas = source["canvas"]
    default = [canvas["columns"] / 2, canvas["rows"] / 2, 0]
    return _mean(_vector(gv.sample_motion(source["motions"][entity], timestamp)
                               .get("anchor", default))
                 for entity in group)


def _contact_locations(source, timestamp, report, active, needed):
    # Prefer world contact witnesses issued by the same ContactTracker sample.
    result = {}
    for pair in needed:
        point = active[pair].get("world_contact_xyz")
        if point is not None:
            result[pair] = _vector(point)
    missing = needed - result.keys()
    if missing and report is not None:
        if not isinstance(report, dict) or report.get("timestamp_seconds") != timestamp:
            raise ValueError("contact_midpoint 必须使用同一时刻的接触报告")
        # Backward-compatible witness replay for reports without world points.
        witnesses = {}
        for contact in report["contacts"]:
            pair = _pair(contact["entities"])
            if pair not in missing or not contact.get("witnesses_by_part_pair"):
                continue
            a, b = contact["entities"]
            first, second = contact["witnesses_by_part_pair"][0]["glyph_indices"]
            witnesses[pair] = ((a, first), (b, second))
        requested = {key for pair in witnesses.values() for key in pair}
        points = {}

        def collect(entity, index, point):
            key = (entity.identifier, index)
            if key in requested:
                points[key] = point

        if requested:
            io.render_source(source, timestamp, on_world_glyph=collect)
        for pair, (left, right) in witnesses.items():
            if left in points and right in points:
                result[pair] = _mean((points[left], points[right]))
    aspect = source["canvas"]["cell_aspect"]
    return {pair: [x, -y / aspect, z] for pair, (x, y, z) in result.items()}


def _generated_id(template, rule, pair, timestamp):
    key = json.dumps([template, rule, *pair, timestamp], ensure_ascii=False).encode("utf-8")
    slug = hashlib.sha256(key).hexdigest()[:20]
    return "result-" + slug


class PreparedRules:
    """Freeze authored templates and rule bindings once; apply to changing scenes."""

    def __init__(self, source, recipe):
        self._formats = source["format"], source["geometry_format"]
        self._templates, self._rules = _read_recipe(source, deepcopy(recipe))

    def apply(self, source, events, timestamp, *, contact_report=None):
        """Return (source after the sample, effects); inputs are never mutated."""
        if (source["format"], source["geometry_format"]) != self._formats:
            raise ValueError("交互场景的格式不兼容")
        return _apply_rules(source, self._templates, self._rules, events, timestamp,
                            contact_report=contact_report)


def apply_rules(source, recipe, events, timestamp, *, contact_report=None):
    """Compile and apply once; reuse PreparedRules for a live sampling loop."""
    return PreparedRules(source, recipe).apply(source, events, timestamp,
                                               contact_report=contact_report)


def _apply_rules(source, templates, rules, events, timestamp, *, contact_report=None):
    """Dispatch one batch, with a watermark after a successful scene mutation."""

    if not _finite(timestamp):
        raise ValueError("事件时间必须为有限数值")
    timestamp = float(timestamp) or 0.0
    if not isinstance(events, (tuple, list)):
        raise ValueError("事件必须为列表")
    last = source.get(STATE, {}).get("last_changed_at")
    if last is not None and not _finite(last):
        raise ValueError("已有交互状态的时间无效")
    if last is not None and timestamp <= last:
        return source, []
    seen = {}
    contradictory = set()
    for event in events:
        if not isinstance(event, dict) or event.get("type") not in ("enter", "stay", "exit"):
            raise ValueError("未知的接触事件类型")
        if not _finite(event.get("timestamp_seconds", timestamp)):
            raise ValueError("事件时间必须为有限数值")
        if event.get("timestamp_seconds", timestamp) != timestamp:
            continue
        pair = _pair(event.get("entities"))
        signature = (event["type"], event.get("world_contact_xyz"))
        if pair in seen and (seen[pair]["type"], seen[pair].get("world_contact_xyz")) != signature:
            contradictory.add(pair)
        else:
            seen[pair] = event
    active = {pair: event for pair, event in seen.items()
              if pair not in contradictory and event["type"] != "exit"}
    if not any(event["type"] == "enter" for event in active.values()):
        return source, []
    live = {entity["id"] for entity in source["entities"]}
    pending = {
        group for group, (_rule, _action, _template, _place, edges, _consume) in rules.items()
        if set(group) <= live and all(edge in active for edge in edges)
        and any(active[edge]["type"] == "enter" for edge in edges)
    }
    if not pending:
        return source, []
    needed = {edge for group in pending if rules[group][3] == "contact_midpoint"
              for edge in rules[group][4]}
    locations = _contact_locations(source, timestamp, contact_report, active, needed)
    effects, removals, additions, motions = [], set(), [], {}
    initial = live.copy()
    for group in sorted(pending):
        identifier, action, template_id, place, edges, consume = rules[group]
        if not set(group) <= live:
            continue
        record, pose = templates[template_id]
        new_id = _generated_id(template_id, identifier, group, timestamp)
        if new_id in initial or new_id in live:
            continue
        if place == "contact_midpoint":
            if any(edge not in locations for edge in edges):
                continue  # stale or missing witnesses cannot create anything
            anchor = _mean(locations[edge] for edge in edges)
        elif place == "anchor_midpoint":
            anchor = _anchors(source, group, timestamp)
        else:
            anchor = pose["anchor"]

        new_entity = deepcopy(record)
        new_entity["id"] = new_id
        additions.append(new_entity)
        placed_pose = deepcopy(pose)
        placed_pose["anchor"] = _vector(anchor)
        motions[new_id] = {"format": gv.MOTION_FORMAT, "base_pose": placed_pose, "tracks": []}
        live.add(new_id)
        live.difference_update(consume)
        removals.update(consume)
        effects.append({
            "rule_id": identifier, "action": action, "trigger_entities": list(group),
            "created_id": new_id, "removed_ids": list(consume), "anchor": list(placed_pose["anchor"]),
        })
    if not effects:
        return source, []
    result = deepcopy(source)
    result["entities"] = [e for e in result["entities"] if e["id"] not in removals] + additions
    result["motions"] = {key: motion for key, motion in result["motions"].items()
                         if key not in removals} | motions
    result[STATE] = {"last_changed_at": timestamp}
    return result, effects


def demo_recipe(action="spawn"):
    """The author supplies the result glyph; no inferred or generated model."""
    from interaction_demo import build_source

    source = build_source()
    glyphs = tuple(
        gv.GlyphVector((x, y, 0), (0, 0, 1), char, "#f5d165", part="outcome")
        for x, y, char in ((0, 0, "*"), (-1, 2.1, "+"), (1, -2.1, "+"))
    )
    entity = gv.VectorEntity("spark", "接触标记", "glyph-object", "light", glyphs)
    return source, {
        "format": FORMAT,
        "templates": {"spark": {"entity": gv._serialize_entity(entity)}},
        "rules": [{"id": "sensor-shuttle", "entities": ["sensor", "shuttle"],
                   "action": action, "template": "spark", "placement": "contact_midpoint"}],
    }


def run_demo(action="spawn"):
    from glyph_interaction import ContactTracker, PreparedContacts

    source, recipe = demo_recipe(action)
    tracker = ContactTracker()
    sampler = PreparedContacts(source)
    dispatcher = PreparedRules(source, recipe)
    records = []
    for timestamp in (0, .75, 1.0, 1.125, 2.0):
        report, _ = sampler.sample(timestamp)
        events = tracker.update(report)
        updated, effects = dispatcher.apply(source, events, timestamp, contact_report=report)
        if updated is not source:
            source, sampler = updated, PreparedContacts(updated)
        records.append({
            "timestamp_seconds": timestamp, "events": events, "effects": effects,
            "entities_after": sorted(entity["id"] for entity in source["entities"]),
        })
    return source, records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    for mode in ("spawn", "merge"):
        start, recipe = demo_recipe(mode)
        after, events = run_demo(mode)
        for key, data in (("source", start), ("recipe", recipe), ("result", after),
                          ("events", events)):
            (args.directory / f"{mode}-demo.{key}.json").write_text(
                json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                encoding="utf-8",
            )


if __name__ == "__main__":
    main()
