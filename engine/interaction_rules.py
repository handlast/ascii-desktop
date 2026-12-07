"""Declarative object interaction state, events and rules for glyph scenes."""

from __future__ import annotations

import copy
import json
import math
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

import glyph_vectors as gv


RULE_FORMAT = "interaction-rules/1"
DOMAINS = frozenset({"physical", "biological", "magical"})
EVENTS = frozenset({"click", "contact.enter"})
OPERATIONS = frozenset({
    "set_state",
    "translate",
    "reset_pose",
    "hold",
    "release",
    "hide",
    "show",
    "schedule",
    "emit",
})


class InteractionRuleError(ValueError):
    """Raised when an authored interaction rule violates the public schema."""


def load_rule_set(path):
    """Load and validate a JSON rule set authored by an upstream model."""
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_rule_set(document)


def _require_keys(item, keys, label):
    if not isinstance(item, dict):
        raise InteractionRuleError(f"{label} 必须是对象")
    missing = set(keys) - item.keys()
    if missing:
        raise InteractionRuleError(f"{label} 缺少字段: {sorted(missing)}")


def _selector(selector, label):
    if not isinstance(selector, dict) or not selector:
        raise InteractionRuleError(f"{label} 必须是非空选择器")
    allowed = {"id", "category", "has_tag", "has_all_tags"}
    unknown = set(selector) - allowed
    if unknown:
        raise InteractionRuleError(f"{label} 含未知字段: {sorted(unknown)}")
    if not {"id", "category", "has_tag", "has_all_tags"} & selector.keys():
        raise InteractionRuleError(f"{label} 至少需要一个匹配条件")
    if "has_all_tags" in selector and (
        not isinstance(selector["has_all_tags"], list)
        or not selector["has_all_tags"]
        or not all(isinstance(tag, str) for tag in selector["has_all_tags"])
    ):
        raise InteractionRuleError(f"{label}.has_all_tags 必须是非空字符串数组")


def _requirement(requirement, label):
    _require_keys(requirement, ("subject",), label)
    subject = requirement["subject"]
    if not isinstance(subject, str):
        raise InteractionRuleError(f"{label}.subject 必须是字符串")
    predicates = [
        key for key in ("has_tag", "state", "trait", "visible", "exists")
        if key in requirement
    ]
    if len(predicates) != 1:
        raise InteractionRuleError(f"{label} 必须恰好有一个条件")
    predicate = predicates[0]
    if predicate == "state" and "equals" not in requirement:
        raise InteractionRuleError(f"{label}.state 需要 equals")
    if predicate == "trait" and "includes" not in requirement:
        raise InteractionRuleError(f"{label}.trait 需要 includes")
    if predicate in {"has_tag", "state", "trait"}:
        if not isinstance(requirement[predicate], str):
            raise InteractionRuleError(f"{label}.{predicate} 必须是字符串")
    if predicate in {"visible", "exists"} and not isinstance(
        requirement[predicate], bool
    ):
        raise InteractionRuleError(f"{label}.{predicate} 必须是布尔值")


def _operation(operation, label):
    _require_keys(operation, ("op",), label)
    name = operation["op"]
    if name not in OPERATIONS:
        raise InteractionRuleError(f"{label} 含未知操作: {name!r}")
    if name == "release":
        return
    if name == "emit":
        if not isinstance(operation.get("event"), str) or not operation["event"]:
            raise InteractionRuleError(f"{label}.event 必须是非空字符串")
        return
    _require_keys(operation, ("subject",), label)
    if not isinstance(operation["subject"], str):
        raise InteractionRuleError(f"{label}.subject 必须是字符串")
    if name == "set_state":
        _require_keys(operation, ("key", "value"), label)
        if not isinstance(operation["key"], str) or not operation["key"]:
            raise InteractionRuleError(f"{label}.key 必须是非空字符串")
    elif name == "translate":
        delta = operation.get("delta")
        if (
            not isinstance(delta, list)
            or len(delta) != 3
            or not all(
                isinstance(value, (int, float)) and math.isfinite(value)
                for value in delta
            )
        ):
            raise InteractionRuleError(f"{label}.delta 必须是三个有限数值")
    elif name == "schedule":
        _require_keys(operation, ("event", "delay"), label)
        if not isinstance(operation["event"], str) or not operation["event"]:
            raise InteractionRuleError(f"{label}.event 必须是非空字符串")
        if (
            not isinstance(operation["delay"], (int, float))
            or not math.isfinite(operation["delay"])
            or operation["delay"] < 0
        ):
            raise InteractionRuleError(f"{label}.delay 必须是非负有限数值")


def validate_rule_set(document):
    """Validate the complete public rule contract and return it unchanged."""
    _require_keys(document, ("format", "rules"), "规则文档")
    if document["format"] != RULE_FORMAT:
        raise InteractionRuleError(f"未知规则格式: {document['format']!r}")
    rules = document["rules"]
    if not isinstance(rules, list) or not rules:
        raise InteractionRuleError("rules 必须是非空数组")
    identifiers = set()
    for index, rule in enumerate(rules):
        label = f"rules[{index}]"
        _require_keys(
            rule,
            ("id", "domain", "when", "require", "do"),
            label,
        )
        identifier = rule["id"]
        if not isinstance(identifier, str) or not identifier:
            raise InteractionRuleError(f"{label}.id 必须是非空字符串")
        if identifier in identifiers:
            raise InteractionRuleError(f"重复规则 ID: {identifier}")
        identifiers.add(identifier)
        if rule["domain"] not in DOMAINS:
            raise InteractionRuleError(f"{label}.domain 非法: {rule['domain']!r}")
        when = rule["when"]
        _require_keys(when, ("event", "target"), f"{label}.when")
        if not isinstance(when["event"], str) or not when["event"]:
            raise InteractionRuleError(f"{label}.when.event 必须是非空字符串")
        _selector(when["target"], f"{label}.when.target")
        if "source" in when:
            _selector(when["source"], f"{label}.when.source")
        if when["event"] == "contact.enter" and "source" not in when:
            raise InteractionRuleError(
                f"{label} 的 contact.enter 规则需要 when.source"
            )
        if not isinstance(rule["require"], list):
            raise InteractionRuleError(f"{label}.require 必须是数组")
        for condition_index, condition in enumerate(rule["require"]):
            _requirement(condition, f"{label}.require[{condition_index}]")
        if not isinstance(rule["do"], list) or not rule["do"]:
            raise InteractionRuleError(f"{label}.do 必须是非空数组")
        for action_index, action in enumerate(rule["do"]):
            _operation(action, f"{label}.do[{action_index}]")
    try:
        json.dumps(document, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as error:
        raise InteractionRuleError("规则文档必须可序列化为 JSON") from error
    return document


@dataclass
class InteractionActor:
    id: str
    entity: gv.VectorEntity
    semantic: dict
    tags: frozenset[str]
    traits: dict
    state: dict
    pose: dict
    home_pose: dict = field(default_factory=dict)
    visible: bool = True
    offset: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    hit_cells: dict[tuple[int, int], dict] = field(default_factory=dict)
    screen_bounds: tuple[float, float, float, float] | None = None

    @property
    def category(self):
        return self.semantic.get("category")


@dataclass(frozen=True)
class InteractionHit:
    entity_id: str
    part: str
    glyph_index: int
    x: int
    y: int
    z: float


@dataclass(frozen=True)
class RuleTrace:
    event: str
    rule_id: str
    domain: str
    target_id: str
    source_id: str | None
    timestamp: float
    actions: tuple[dict, ...]


class InteractionWorld:
    """Own stable actor state and evaluate declarative rules without Python eval."""

    def __init__(self, rule_document):
        self.rule_document = validate_rule_set(rule_document)
        self.rules = tuple(self.rule_document["rules"])
        self.actors: dict[str, InteractionActor] = {}
        self.held_id: str | None = None
        self.trace = deque(maxlen=256)
        self.emitted = deque(maxlen=256)
        self.scheduled = []

    def register(
        self,
        entity,
        semantic,
        *,
        tags=(),
        traits=None,
        state=None,
        pose=None,
    ):
        if entity.identifier in self.actors:
            raise InteractionRuleError(f"重复实体 ID: {entity.identifier}")
        gv._validate_entity(entity)
        semantic_id = semantic.get("entity", {}).get("id")
        if semantic_id != entity.identifier:
            raise InteractionRuleError(
                f"语义文档 ID {semantic_id!r} 与实体 {entity.identifier!r} 不一致"
            )
        actor = InteractionActor(
            id=entity.identifier,
            entity=entity,
            semantic=copy.deepcopy(semantic),
            tags=frozenset(tags),
            traits=copy.deepcopy(traits or {}),
            state=copy.deepcopy(state or {}),
            pose=copy.deepcopy(pose or {}),
        )
        actor.pose.setdefault("anchor", [0.0, 0.0, 0.0])
        actor.pose.setdefault("rotation", [0.0, 0.0, 0.0])
        actor.pose.setdefault("scale", [1.0, 1.0, 1.0])
        actor.home_pose = copy.deepcopy(actor.pose)
        self.actors[actor.id] = actor
        return actor

    def get(self, identifier):
        return self.actors.get(identifier)

    @property
    def held(self):
        return self.actors.get(self.held_id) if self.held_id else None

    def pose_for(self, identifier):
        actor = self.actors[identifier]
        pose = copy.deepcopy(actor.pose)
        pose["anchor"] = [
            value + delta
            for value, delta in zip(pose["anchor"], actor.offset)
        ]
        return pose

    def set_display_anchor(self, identifier, column, row):
        """Move one whole actor's current visual anchor to a screen cell."""
        actor = self.actors[identifier]
        depth = actor.pose["anchor"][2] + actor.offset[2]
        actor.pose["anchor"] = [float(column), float(row), depth]
        actor.offset[:] = [0.0, 0.0, 0.0]

    def observe(self, render):
        """Bind projected glyph cells back to their owning whole entity."""
        for actor in self.actors.values():
            actor.hit_cells = {}
            actor.screen_bounds = None
        for cell in render.get("trace", ()):
            actor = self.actors.get(cell.get("entity"))
            if actor is None:
                continue
            glyph_index = cell.get("glyph_index")
            part = ""
            if (
                isinstance(glyph_index, int)
                and 0 <= glyph_index < len(actor.entity.glyphs)
            ):
                part = actor.entity.glyphs[glyph_index].part
            actor.hit_cells[(cell["x"], cell["y"])] = {
                "part": part,
                "glyph_index": glyph_index,
                "z": cell.get("z", 0.0),
            }
        for actor in self.actors.values():
            if not actor.hit_cells:
                continue
            xs = [point[0] for point in actor.hit_cells]
            ys = [point[1] for point in actor.hit_cells]
            actor.screen_bounds = (
                min(xs),
                min(ys),
                max(xs),
                max(ys),
            )

    def hit_test(self, column, row):
        for actor in self.actors.values():
            hit = actor.hit_cells.get((int(column), int(row)))
            if hit is not None:
                return InteractionHit(
                    actor.id,
                    hit.get("part", ""),
                    hit.get("glyph_index"),
                    int(column),
                    int(row),
                    float(hit.get("z", 0.0)),
                )
        return None

    def click(self, column, row, timestamp):
        hit = self.hit_test(column, row)
        if hit is None:
            return ()
        return self.dispatch_click(hit.entity_id, timestamp)

    def dispatch_click(self, target_id, timestamp):
        actor = self.actors.get(target_id)
        if actor is None or not actor.visible:
            return ()
        return self._dispatch(
            "click",
            target_id=target_id,
            source_id=None,
            timestamp=timestamp,
        )

    def dispatch_contact(self, first_id, second_id, timestamp):
        return self._dispatch(
            "contact.enter",
            target_id=second_id,
            source_id=first_id,
            timestamp=timestamp,
        )

    def update(self, timestamp):
        """Dispatch all scheduled rule events that are due at this time."""
        due = []
        pending = []
        for event in self.scheduled:
            if event["at"] <= timestamp:
                due.append(event)
            else:
                pending.append(event)
        self.scheduled = pending
        traces = []
        for event in due:
            traces.extend(self._dispatch(
                event["event"],
                target_id=event["target"],
                source_id=None,
                timestamp=timestamp,
            ))
        return tuple(traces)

    def contact_pairs(self):
        pairs = []
        actors = [
            actor for actor in self.actors.values()
            if actor.visible and actor.screen_bounds is not None
        ]
        for index, left in enumerate(actors):
            for right in actors[index + 1:]:
                if _overlap(left.screen_bounds, right.screen_bounds):
                    pairs.append(tuple(sorted((left.id, right.id))))
        return tuple(sorted(set(pairs)))

    @staticmethod
    def _matches(actor, selector):
        if actor is None:
            return False
        if "id" in selector and actor.id != selector["id"]:
            return False
        if "category" in selector and actor.category != selector["category"]:
            return False
        if "has_tag" in selector and selector["has_tag"] not in actor.tags:
            return False
        if "has_all_tags" in selector and not set(
            selector["has_all_tags"]
        ).issubset(actor.tags):
            return False
        return True

    def _resolve(self, subject, context):
        if subject in context:
            return context[subject]
        return self.actors.get(subject)

    def _requirements(self, conditions, context):
        for condition in conditions:
            actor = self._resolve(condition["subject"], context)
            if "exists" in condition:
                if (actor is not None) != condition["exists"]:
                    return False
                continue
            if actor is None:
                return False
            if "has_tag" in condition:
                if condition["has_tag"] not in actor.tags:
                    return False
            elif "state" in condition:
                if actor.state.get(condition["state"]) != condition["equals"]:
                    return False
            elif "trait" in condition:
                value = actor.traits.get(condition["trait"])
                if isinstance(value, (list, tuple, set)):
                    if condition["includes"] not in value:
                        return False
                elif condition["includes"] not in (
                    value if isinstance(value, str) else ""
                ):
                    return False
            elif "visible" in condition:
                if actor.visible != condition["visible"]:
                    return False
        return True

    def _apply(self, operation, context, timestamp):
        name = operation["op"]
        if name == "release":
            self.held_id = None
            return
        if name == "emit":
            self.emitted.append({
                "event": operation["event"],
                "subject": operation.get("subject"),
            })
            return
        actor = self._resolve(operation["subject"], context)
        if actor is None:
            raise InteractionRuleError(
                f"{name} 引用了不存在的对象: {operation['subject']}"
            )
        if name == "set_state":
            actor.state[operation["key"]] = copy.deepcopy(operation["value"])
        elif name == "translate":
            actor.offset[:] = [
                current + delta
                for current, delta in zip(actor.offset, operation["delta"])
            ]
        elif name == "reset_pose":
            actor.pose = copy.deepcopy(actor.home_pose)
            actor.offset[:] = [0.0, 0.0, 0.0]
        elif name == "hold":
            if not actor.visible:
                raise InteractionRuleError(f"不可拿取隐藏对象: {actor.id}")
            self.held_id = actor.id
        elif name == "hide":
            actor.visible = False
        elif name == "show":
            actor.visible = True
        elif name == "schedule":
            self.scheduled.append({
                "event": operation["event"],
                "target": actor.id,
                "at": float(timestamp) + float(operation["delay"]),
            })
        else:
            raise InteractionRuleError(f"未实现操作: {name}")

    def _dispatch(self, event, *, target_id, source_id, timestamp):
        target = self.actors.get(target_id)
        if target is None:
            return ()
        source = self.actors.get(source_id) if source_id else None
        context = {
            "target": target,
            "source": source,
            "held": self.held,
        }
        traces = []
        for rule in self.rules:
            when = rule["when"]
            if when["event"] != event:
                continue
            if not self._matches(target, when["target"]):
                continue
            if "source" in when and not self._matches(source, when["source"]):
                continue
            if not self._requirements(rule["require"], context):
                continue
            for operation in rule["do"]:
                self._apply(operation, context, timestamp)
            trace = RuleTrace(
                event=event,
                rule_id=rule["id"],
                domain=rule["domain"],
                target_id=target_id,
                source_id=source_id,
                timestamp=float(timestamp),
                actions=tuple(copy.deepcopy(rule["do"])),
            )
            self.trace.append(trace)
            traces.append(trace)
        return tuple(traces)


def _overlap(left, right):
    return not (
        left[2] < right[0]
        or right[2] < left[0]
        or left[3] < right[1]
        or right[3] < left[1]
    )
