"""Shared modeling rules and reusable glyph builders for every scene object."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

import glyph_vectors as gv


ASPECT = 2.1

CATEGORY_RULES = {
    "animal": {
        "required_parts": {"body", "head"},
        "behaviors": {"idle", "swim", "walk", "fly", "crawl", "struggle"},
        "collisions": {"ellipse", "capsule", "aabb"},
    },
    "plant": {
        "required_parts": {"root", "stem"},
        "behaviors": {"sway", "grow"},
        "collisions": {"aabb", "ellipse"},
    },
    "building": {
        "required_parts": {"foundation", "structure"},
        "behaviors": {"static", "collapse"},
        "collisions": {"aabb", "mesh"},
    },
    "machine": {
        "required_parts": {"body", "mechanism"},
        "behaviors": {"static", "cruise", "operate"},
        "collisions": {"aabb", "capsule", "mesh"},
    },
    "magic": {
        "required_parts": {"ring", "core"},
        "behaviors": {"pulse", "rotate", "seal"},
        "collisions": {"disc", "mesh"},
    },
    "artifact": {
        "required_parts": {"body"},
        "behaviors": {"static", "float", "carry"},
        "collisions": {"aabb", "ellipse", "mesh"},
    },
}


@dataclass(frozen=True)
class WorldObject:
    category: str
    entity: gv.VectorEntity
    behavior: str
    collision: str

    def __post_init__(self):
        validate_world_object(self)

    def semantic_document(self):
        import semantic_composition
        return semantic_composition.describe(
            self.entity,
            category=self.category,
            behavior=self.behavior,
            collision=self.collision,
        )


def validate_world_object(item: WorldObject):
    rule = CATEGORY_RULES.get(item.category)
    if rule is None:
        raise ValueError(f"未知对象类别: {item.category}")
    if item.behavior not in rule["behaviors"]:
        raise ValueError(f"{item.category} 不允许行为 {item.behavior}")
    if item.collision not in rule["collisions"]:
        raise ValueError(f"{item.category} 不允许碰撞体 {item.collision}")
    if not item.entity.geometry_source:
        raise ValueError("对象必须记录可追溯的几何来源")
    parts = {glyph.part for glyph in item.entity.glyphs if glyph.part}
    missing = rule["required_parts"] - parts
    if missing:
        raise ValueError(f"{item.entity.identifier} 缺少语义部件: {sorted(missing)}")
    gv._validate_entity(item.entity)
    return item


def _shade(color, factor):
    rgb = gv._hex_rgb(color)
    return gv._rgb_hex(tuple(value * factor for value in rgb))


def _add_line(cells, start, end, char, color, part):
    x0, y0 = start
    x1, y1 = end
    count = max(1, math.ceil(math.hypot(x1 - x0, y1 - y0)))
    for index in range(count + 1):
        ratio = index / count
        x = round(x0 + (x1 - x0) * ratio)
        y = round(y0 + (y1 - y0) * ratio)
        cells[(x, y)] = (char, color, part)


def _add_rect(cells, left, right, bottom, top, char, color, part):
    for y in range(bottom, top + 1):
        for x in range(left, right + 1):
            cells[(x, y)] = (char, color, part)


def _add_ellipse(cells, cx, cy, rx, ry, color, part):
    for y in range(math.floor(cy - ry), math.ceil(cy + ry) + 1):
        for x in range(math.floor(cx - rx), math.ceil(cx + rx) + 1):
            distance = ((x - cx) / max(1, rx)) ** 2 + ((y - cy) / max(1, ry)) ** 2
            if distance <= 1:
                char = "▀" if y > cy + ry * 0.35 else "▄" if y < cy - ry * 0.35 else "▒"
                cells[(x, y)] = (char, color, part)


def _add_ring(cells, radius, count, char, color, part):
    for index in range(count):
        angle = math.tau * index / count
        cells[(round(radius * math.cos(angle)), round(radius * math.sin(angle)))] = (
            char, color, part,
        )


def _solid(cells, *, thickness, bone_for_part=None):
    bone_for_part = bone_for_part or {}
    occupied = set(cells)
    glyphs = []

    def add(x, y, z, char, color, normal, part):
        bone = bone_for_part.get(part)
        glyphs.append(gv.GlyphVector(
            (x, y, z),
            gv._normalize(normal),
            char,
            color,
            weights=((bone, 1.0),) if bone else (),
            part=part,
        ))

    for (x, y), (char, color, part) in cells.items():
        depth = thickness * (0.82 + 0.18 * math.sin(x * 0.17 + y * 0.11))
        add(x, y, depth, char, color, (0, 0, 1), part)
        add(x, y, -depth * 0.72, char, _shade(color, 0.68), (0, 0, -1), part)
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            if (x + dx, y + dy) not in occupied:
                add(
                    x + dx * 0.18,
                    y + dy * 0.18,
                    0.0,
                    char,
                    _shade(color, 0.84),
                    (dx, dy, 0.18),
                    part,
                )
    return tuple(glyphs)


def build_sunken_ruin(seed=17):
    """A broken stone gate surrounded by reef ledges."""
    cells = {}
    local = random.Random(seed)
    stone = "#315d65"
    edge = "#5b9498"
    moss = "#5c9c78"
    for cx, cy, rx, ry in (
        (-43, 2, 18, 5), (-20, 1, 13, 4), (10, 1, 16, 5), (38, 2, 18, 6),
    ):
        _add_ellipse(cells, cx, cy, rx, ry, stone, "foundation")
    _add_rect(cells, -39, -29, 4, 22, "▓", stone, "structure")
    _add_rect(cells, 29, 39, 4, 25, "▓", stone, "structure")
    _add_rect(cells, -40, 40, 25, 31, "▒", edge, "structure")
    for x in range(-40, 41):
        if (x * 7 + seed) % 13 == 0 or 5 < x < 12:
            for y in range(2, 5):
                cells.pop((x, 30 - y), None)
    for x in (-39, -29, 29, 39):
        _add_line(cells, (x, 4), (x, 24 if abs(x) == 39 else 21), "|", moss, "ornament")
    for x, char in ((-24, "◇"), (-10, "✦"), (5, "△"), (20, "☾")):
        cells[(x, 27)] = (char, "#e0bb70", "ornament")
        if local.random() > 0.45:
            cells[(x, 26)] = ("·", "#d6e7bd", "ornament")
    entity = gv.VectorEntity(
        identifier="sunken-reef-ruin",
        name="礁石遗迹",
        kind="building/ruin",
        material="weathered basalt, coral and relic bronze",
        glyphs=_solid(cells, thickness=1.25),
        description="断裂的石门、礁石地基与仍发光的古代纹饰。",
        splat_radius=1,
        geometry_source="engine/world_rules.py:build_sunken_ruin",
    )
    return WorldObject("building", entity, "static", "aabb")


def build_submersible():
    """A small brass-and-steel submarine with a rotating screw."""
    cells = {}
    _add_ellipse(cells, 0, 0, 39, 8, "#537b86", "body")
    _add_rect(cells, -8, 8, 7, 15, "▰", "#6a8f98", "body")
    _add_line(cells, (-8, 8), (-12, 14), "/", "#d1a74f", "mechanism")
    _add_line(cells, (8, 8), (12, 14), "\\", "#d1a74f", "mechanism")
    for x in (-22, -7, 9, 24):
        cells[(x, 0)] = ("◉", "#ffd26f", "mechanism")
    _add_line(cells, (-38, 0), (-44, 0), "|", "#d7b45f", "mechanism")
    for y in (-7, -3, 3, 7):
        _add_line(cells, (-42, 0), (-44, y), "\\" if y > 0 else "/", "#d7b45f", "mechanism")
    bones = (
        gv.Bone("root", None, (0, 0, 0)),
        gv.Bone("screw", "root", (-42, 0, 0)),
    )
    entity = gv.VectorEntity(
        identifier="abyssal-submersible",
        name="海沟潜水艇",
        kind="machine/submarine",
        material="brass, enamelled steel and glass",
        glyphs=_solid(
            cells,
            thickness=1.2,
            bone_for_part={"body": "root", "mechanism": "screw"},
        ),
        bones=bones,
        description="带旋转尾桨、观察窗和机械鳍的深潜器。",
        splat_radius=1,
        geometry_source="engine/world_rules.py:build_submersible",
    )
    return WorldObject("machine", entity, "cruise", "capsule")


def build_seal_array():
    """An ancient concentric seal made from magic, not a raster asset."""
    glyphs = []
    runes = "✶◇△⊕✦☾✧◆☼"

    def add(radius, count, char, color, part, bone):
        for index in range(count):
            angle = math.tau * index / count
            if radius == 29 and 4.85 < angle < 5.35:
                continue
            glyphs.append(gv.GlyphVector(
                (radius * math.cos(angle), radius * math.sin(angle), 0.4),
                (0, 0, 1),
                char,
                color,
                weights=((bone, 1.0),),
                part=part,
            ))

    add(31, 220, "·", "#5faeff", "ring", "outer")
    add(29, 200, "─", "#7cd9ff", "ring", "outer")
    add(25.5, 168, "·", "#70cbe8", "ring", "outer")
    add(23, 190, "·", "#59e0c5", "ring", "inner")
    add(20.5, 160, "─", "#9be8d2", "ring", "inner")
    for index, rune in enumerate(runes * 4):
        if index == 13:
            continue
        angle = math.tau * index / 36
        glyphs.append(gv.GlyphVector(
            (27.2 * math.cos(angle), 27.2 * math.sin(angle), 1.2),
            (0, 0, 1),
            rune,
            "#f5ecb7",
            weights=(("outer", 1.0),),
            part="ring",
        ))
    for index in range(6):
        angle = math.tau * index / 6 + math.pi / 2
        for amount in range(20):
            radius = amount * 0.78
            glyphs.append(gv.GlyphVector(
                (radius * math.cos(angle), radius * math.sin(angle), 1.5),
                (0, 0, 1),
                "✦" if amount == 19 else "─",
                "#c39cff" if index % 2 == 0 else "#83d8d0",
                weights=(("inner", 1.0),),
                part="core",
            ))
    for side in range(3):
        start_angle = side * math.tau / 3 + math.pi / 2
        end_angle = start_angle + math.tau / 3
        start_x = 16.5 * math.cos(start_angle)
        start_y = 16.5 * math.sin(start_angle)
        end_x = 16.5 * math.cos(end_angle)
        end_y = 16.5 * math.sin(end_angle)
        for segment in range(28):
            amount = segment / 27
            glyphs.append(gv.GlyphVector(
                (
                    start_x + (end_x - start_x) * amount,
                    start_y + (end_y - start_y) * amount,
                    1.7,
                ),
                (0, 0, 1),
                "═",
                "#d4b3ff",
                weights=(("inner", 1.0),),
                part="core",
            ))
    add(10.5, 72, "✦", "#ffd98e", "core", "core")
    add(5.2, 48, "✦", "#fff0b8", "core", "core")
    glyphs.append(gv.GlyphVector(
        (0, 0, 2), (0, 0, 1), "☼", "#fff2b0",
        weights=(("core", 1.0),), part="core",
    ))
    bones = tuple(
        gv.Bone(identifier, None, (0, 0, 0))
        for identifier in ("outer", "inner", "core")
    )
    entity = gv.VectorEntity(
        identifier="ancient-demon-seal",
        name="上古封魔大阵",
        kind="magic/seal",
        material="runes, cold fire and age-bright metal",
        glyphs=tuple(glyphs),
        bones=bones,
        description="双层反向旋转符文环、交错三角和发光阵心，边缘有一处裂口。",
        splat_radius=0,
        geometry_source="engine/world_rules.py:build_seal_array",
    )
    return WorldObject("magic", entity, "seal", "disc")


def build_sealed_imp():
    """A tiny horned creature trying to climb out of the broken seal."""
    cells = {}
    _add_ellipse(cells, 0, 3, 4, 6, "#b6424b", "body")
    _add_ellipse(cells, 0, 10, 4, 3, "#d15b54", "head")
    _add_line(cells, (-3, 12), (-6, 16), "/", "#d9b46c", "head")
    _add_line(cells, (3, 12), (6, 16), "\\", "#d9b46c", "head")
    _add_line(cells, (-3, 7), (-9, 5), "-", "#e26958", "limb/arm-left")
    _add_line(cells, (3, 7), (9, 8), "-", "#e26958", "limb/arm-right")
    _add_line(cells, (-2, -2), (-7, -6), "~", "#b6424b", "tail")
    _add_line(cells, (-7, -6), (-11, -3), "~", "#b6424b", "tail")
    cells[(-1, 10)] = ("⊙", "#ffe36d", "head")
    cells[(1, 10)] = ("⊙", "#ffe36d", "head")
    bones = (
        gv.Bone("root", None, (0, 0, 0)),
        gv.Bone("arm-left", "root", (-3, 7, 0)),
        gv.Bone("arm-right", "root", (3, 7, 0)),
        gv.Bone("tail", "root", (-2, -2, 0)),
    )
    entity = gv.VectorEntity(
        identifier="escaping-gear-imp",
        name="想逃出封阵的小恶魔",
        kind="animal/demon",
        material="demonic flesh, ember eyes and brass horns",
        glyphs=_solid(
            cells,
            thickness=0.9,
            bone_for_part={
                "body": "root", "head": "root",
                "limb/arm-left": "arm-left", "limb/arm-right": "arm-right",
                "tail": "tail",
            },
        ),
        bones=bones,
        description="小恶魔的上半身已越过裂口，双臂和尾巴仍在封阵边缘挣扎。",
        splat_radius=1,
        geometry_source="engine/world_rules.py:build_sealed_imp",
    )
    return WorldObject("animal", entity, "struggle", "ellipse")


def build_luminous_coral(seed=31):
    """A branching reef plant with a rooted stem and luminous tips."""
    cells = {}
    local = random.Random(seed)
    _add_line(cells, (0, -18), (0, -7), "|", "#4f9374", "stem")
    for side in (-1, 1):
        _add_line(
            cells,
            (0, -10),
            (side * 9, -1),
            "/" if side < 0 else "\\",
            "#65aa86",
            f"branch-{'left' if side < 0 else 'right'}",
        )
        for offset in (-4, 2, 8):
            _add_line(
                cells,
                (side * (5 + offset), -5),
                (side * (8 + offset), 2 + local.randint(-2, 2)),
                "╱" if side < 0 else "╲",
                "#79bc91",
                f"branch-{'left' if side < 0 else 'right'}",
            )
    for x, y, char in (
        (-18, 3, "✦"), (-12, 7, "·"), (-7, 0, "◇"),
        (0, 4, "✧"), (7, 1, "◇"), (13, 8, "·"), (19, 3, "✦"),
    ):
        cells[(x, y)] = (char, "#b9efbd", "frond")
    _add_rect(cells, -8, 8, -21, -19, "▒", "#315c52", "root")
    bones = (
        gv.Bone("root", None, (0, -20, 0)),
        gv.Bone("stem", "root", (0, -11, 0)),
        gv.Bone("branch-left", "stem", (-5, -5, 0)),
        gv.Bone("branch-right", "stem", (5, -5, 0)),
    )
    entity = gv.VectorEntity(
        identifier="luminous-reef-coral",
        name="发光礁珊瑚",
        kind="plant/coral",
        material="calcium reef branches and bioluminescent tissue",
        glyphs=_solid(
            cells,
            thickness=1.0,
            bone_for_part={
                "root": "root",
                "stem": "stem",
                "branch-left": "branch-left",
                "branch-right": "branch-right",
                "frond": "stem",
            },
        ),
        bones=bones,
        description="从礁石基质生长、随海流摆动的分枝珊瑚，末端发出冷光。",
        splat_radius=1,
        geometry_source="engine/world_rules.py:build_luminous_coral",
    )
    return WorldObject("plant", entity, "sway", "aabb")


def build_tide_compass():
    """A floating relic whose needle is driven by the shared rotation kernel."""
    cells = {}
    _add_ring(cells, 16, 96, "·", "#6eb8c7", "body")
    _add_ring(cells, 12, 72, "◇", "#c7d7b4", "ornament")
    for x, y in ((-16, 0), (16, 0), (0, 16), (0, -16)):
        cells[(x, y)] = ("✦", "#f0cf76", "ornament")
    _add_line(cells, (0, 0), (0, 10), "|", "#f1d47e", "needle")
    _add_line(cells, (0, 0), (4, -5), "/", "#e6aa65", "needle")
    cells[(0, 0)] = ("◉", "#fff0ad", "body")
    bones = (
        gv.Bone("root", None, (0, 0, 0)),
        gv.Bone("needle", "root", (0, 0, 0)),
    )
    entity = gv.VectorEntity(
        identifier="tide-compass-relic",
        name="潮汐罗盘",
        kind="artifact/compass",
        material="aged brass, sea glass and luminous runes",
        glyphs=_solid(
            cells,
            thickness=0.8,
            bone_for_part={
                "body": "root",
                "ornament": "root",
                "needle": "needle",
            },
        ),
        bones=bones,
        description="悬浮在遗迹旁的古代罗盘，指针持续寻找不可见的海流。",
        splat_radius=0,
        geometry_source="engine/world_rules.py:build_tide_compass",
    )
    return WorldObject("artifact", entity, "float", "ellipse")


def build_world_objects():
    return (
        build_sunken_ruin(),
        build_submersible(),
        build_seal_array(),
        build_sealed_imp(),
        build_luminous_coral(),
        build_tide_compass(),
    )
