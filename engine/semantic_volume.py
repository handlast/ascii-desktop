"""Parametric volumetric compiler for anatomy-first character creatures."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from PIL import Image, ImageDraw

import glyph_coverage
import glyph_vectors as gv
import semantic_composition
import semantic_engine
import semantic_identity


ASPECT = 2.1
SPINE_BONES = 6
FORMAT = "semantic-glyph-volume/1"


@dataclass(frozen=True)
class BodyZone:
    part: str
    start: float
    end: float
    dorsal: str
    flank: str
    belly: str


@dataclass(frozen=True)
class Profile:
    species: str
    length: float
    height: float
    depth: float
    profile: tuple[tuple[float, float, float], ...]
    zones: tuple[BodyZone, ...]
    description: tuple[str, ...]
    centerline: tuple[tuple[float, float, float], ...] = (
        (0.0, 0.0, 0.0),
        (1.0, 0.0, 0.0),
    )
    u_samples: tuple[int, int, int] = (80, 46, 24)
    ring_samples: tuple[int, int, int] = (32, 19, 11)


def _mix(first, second, amount):
    amount = max(0.0, min(1.0, amount))
    a = gv._hex_rgb(first)
    b = gv._hex_rgb(second)
    return gv._rgb_hex(tuple(x * (1 - amount) + y * amount
                            for x, y in zip(a, b)))


def _scale(color, amount):
    return gv._rgb_hex(tuple(value * amount for value in gv._hex_rgb(color)))


def _profile_at(points, u):
    for (u0, y0, z0), (u1, y1, z1) in zip(points, points[1:]):
        if u0 <= u <= u1:
            amount = (u - u0) / max(1e-9, u1 - u0)
            return y0 + (y1 - y0) * amount, z0 + (z1 - z0) * amount
    return points[-1][1], points[-1][2]


def _zone(profile, u):
    for zone in profile.zones:
        if zone.start <= u <= zone.end:
            return zone
    return profile.zones[-1]


def _center_at(points, u):
    for (u0, y0, z0), (u1, y1, z1) in zip(points, points[1:]):
        if u0 <= u <= u1:
            amount = (u - u0) / max(1e-9, u1 - u0)
            return y0 + (y1 - y0) * amount, z0 + (z1 - z0) * amount
    return points[-1][1], points[-1][2]


def _spine_weights(x, width):
    span = width / (SPINE_BONES - 1)
    value = (width / 2 - x) / span
    lower = max(0, min(SPINE_BONES - 1, int(math.floor(value))))
    upper = min(SPINE_BONES - 1, lower + 1)
    amount = max(0.0, min(1.0, value - lower))
    if lower == upper:
        return ((f"spine-{lower}", 1.0),)
    return (
        (f"spine-{lower}", 1.0 - amount),
        (f"spine-{upper}", amount),
    )


def _part_role(part, fallback):
    if part == "jaw":
        return "mouth"
    if part.startswith(("tooth", "spike", "spine", "dorsal-ray")):
        return "protection"
    if "lure" in part:
        return "light" if part.endswith("bulb") else "appendage"
    if part.startswith(("arm", "tentacle", "oral-arm", "tail", "wing")):
        return "limb"
    if "fin" in part or "crest" in part:
        return "fin"
    return fallback


class VolumeBuilder:
    def __init__(self, width, height, lod):
        self.width = width
        self.height = height
        self.lod = lod
        self.glyphs = []
        self.bones = [gv.Bone("body", None, (0, 0, 0))]
        self.bones.extend(
            gv.Bone(
                f"spine-{index}",
                "body" if index == 0 else f"spine-{index - 1}",
                (width / 2 - width * index / (SPINE_BONES - 1), 0, 0),
            )
            for index in range(SPINE_BONES)
        )
        self.part_meta = {}
        self._palette = {}

    def _part(self, part, role, material, color):
        self.part_meta.setdefault(part, {
            "id": part,
            "role": role,
            "material": material,
            "color": color,
        })

    def body(self, profile: Profile):
        lod_index = ("near", "mid", "far").index(self.lod)
        u_count = profile.u_samples[lod_index]
        ring_count = profile.ring_samples[lod_index]
        for part in {zone.part for zone in profile.zones}:
            zone = next(item for item in profile.zones if item.part == part)
            role = "head" if part == "head" else "body"
            self._part(part, role, f"{profile.species} skin", zone.flank)
        for i in range(u_count):
            u = i / max(1, u_count - 1)
            normalized_y, normalized_z = _profile_at(profile.profile, u)
            half_y = profile.height * normalized_y
            half_z = profile.depth * normalized_z
            zone = _zone(profile, u)
            x = -profile.length / 2 + profile.length * u
            center_y, center_z = _center_at(profile.centerline, u)
            for j in range(ring_count):
                theta = math.tau * (j + 0.5 * (i % 2)) / ring_count
                c, s = math.cos(theta), math.sin(theta)
                y = center_y + half_y * c
                z = center_z + half_z * s
                u0 = max(0.0, u - 1 / max(1, u_count - 1))
                u1 = min(1.0, u + 1 / max(1, u_count - 1))
                y0, z0 = _profile_at(profile.profile, u0)
                y1, z1 = _profile_at(profile.profile, u1)
                center_y0, center_z0 = _center_at(profile.centerline, u0)
                center_y1, center_z1 = _center_at(profile.centerline, u1)
                tangent_u = (
                    profile.length * (u1 - u0),
                    center_y1 - center_y0
                    + (profile.height * y1 - profile.height * y0) * c,
                    center_z1 - center_z0
                    + (profile.depth * z1 - profile.depth * z0) * s,
                )
                tangent_theta = (0.0, -half_y * s, half_z * c)
                normal = gv._normalize((
                    tangent_theta[1] * tangent_u[2]
                    - tangent_theta[2] * tangent_u[1],
                    tangent_theta[2] * tangent_u[0]
                    - tangent_theta[0] * tangent_u[2],
                    tangent_theta[0] * tangent_u[1]
                    - tangent_theta[1] * tangent_u[0],
                ))
                if c > 0.38:
                    color = zone.dorsal
                    char = "▓" if z >= 0 else "▒"
                elif c < -0.34:
                    color = zone.belly
                    char = "▒" if z >= 0 else "░"
                else:
                    color = zone.flank
                    char = "▓" if z >= 0 else "▒"
                if z > 0:
                    mark = (i * 7 + j * 11) % 37
                    if mark == 0:
                        char = "≈"
                    elif mark == 1:
                        char = "·"
                    elif mark == 2:
                        color = _mix(color, "#dbf3ed", 0.22)
                weights = _spine_weights(x, profile.length)
                self.glyphs.append(gv.GlyphVector(
                    (x, y, z), normal, char, color, 255, weights,
                    zone.part,
                ))

    def surface_band(self, *, part, u, color, char="│", width=1,
                     y_extent=0.92, samples=None):
        profile = self.profile
        if part not in self.part_meta:
            self._part(part, _part_role(part, "marking"), f"{part} marking", color)
        if not 0.0 <= u <= 1.0:
            raise ValueError("表面带位置必须在 0–1")
        normalized_y, normalized_z = _profile_at(profile.profile, u)
        half_y = profile.height * normalized_y
        half_z = profile.depth * normalized_z
        center_y, center_z = _center_at(profile.centerline, u)
        x = -profile.length / 2 + profile.length * u
        samples = samples or {"near": 25, "mid": 14, "far": 8}[self.lod]
        for column in range(-width, width + 1):
            offset_x = x + column * 0.52
            for index in range(samples):
                ratio = -y_extent + 2 * y_extent * index / max(1, samples - 1)
                y = center_y + half_y * ratio
                front = math.sqrt(max(0.0, 1.0 - ratio * ratio))
                z = center_z + half_z * front + 0.26
                normal = gv._normalize((0.0, ratio, front))
                self.glyphs.append(gv.GlyphVector(
                    (offset_x, y, z),
                    normal,
                    char,
                    color,
                    235,
                    _spine_weights(x, profile.length),
                    part,
                ))

    def surface_line(self, *, part, y_ratio, color, char="≈",
                     start=0.06, end=0.94, samples=None):
        profile = self.profile
        if part not in self.part_meta:
            self._part(part, _part_role(part, "marking"), f"{part} marking", color)
        if not -1.0 <= y_ratio <= 1.0:
            raise ValueError("表面线高度必须在 -1–1")
        samples = samples or {"near": 38, "mid": 22, "far": 12}[self.lod]
        for index in range(samples):
            u = start + (end - start) * index / max(1, samples - 1)
            normalized_y, normalized_z = _profile_at(profile.profile, u)
            half_y = profile.height * normalized_y
            half_z = profile.depth * normalized_z
            center_y, center_z = _center_at(profile.centerline, u)
            x = -profile.length / 2 + profile.length * u
            y = center_y + half_y * y_ratio
            front = math.sqrt(max(0.0, 1.0 - y_ratio * y_ratio))
            z = center_z + half_z * front + 0.24
            self.glyphs.append(gv.GlyphVector(
                (x, y, z),
                gv._normalize((0.0, y_ratio, front)),
                char,
                color,
                230,
                _spine_weights(x, profile.length),
                part,
            ))

    def surface_marker(self, *, part, role, material, color, char,
                       u, y_ratio=0.0, z_offset=.32, alpha=245):
        profile = self.profile
        normalized_y, normalized_z = _profile_at(profile.profile, u)
        half_y = profile.height * normalized_y
        half_z = profile.depth * normalized_z
        center_y, center_z = _center_at(profile.centerline, u)
        x = -profile.length / 2 + profile.length * u
        y = center_y + half_y * y_ratio
        front = math.sqrt(max(0.0, 1.0 - y_ratio * y_ratio))
        z = center_z + half_z * front + z_offset
        self._part(part, role, material, color)
        self.glyphs.append(gv.GlyphVector(
            (x, y, z),
            gv._normalize((0.0, y_ratio, front)),
            char,
            color,
            alpha,
            _spine_weights(x, profile.length),
            part,
        ))

    def tube(self, *, part, points, radius, color, steps=None, sides=None,
             bone=None, parent="body", char_body="▒", char_tip=None):
        steps = steps or {"near": 28, "mid": 16, "far": 9}[self.lod]
        sides = sides or {"near": 7, "mid": 5, "far": 4}[self.lod]
        identifier = bone or part
        if identifier not in {item.identifier for item in self.bones}:
            self.bones.append(gv.Bone(identifier, parent, points[0]))
        self._part(part, _part_role(part, "appendage"),
                   f"{part} material", color)
        samples = []
        for index in range(steps):
            t = index / max(1, steps - 1)
            x = (points[0][0] * (1-t)**3 + 3*points[1][0]*(1-t)**2*t
                 + 3*points[2][0]*(1-t)*t*t + points[3][0]*t**3)
            y = (points[0][1] * (1-t)**3 + 3*points[1][1]*(1-t)**2*t
                 + 3*points[2][1]*(1-t)*t*t + points[3][1]*t**3)
            z = (points[0][2] * (1-t)**3 + 3*points[1][2]*(1-t)**2*t
                 + 3*points[2][2]*(1-t)*t*t + points[3][2]*t**3)
            samples.append((x, y, z))
        for index, (x, y, z) in enumerate(samples):
            previous = samples[max(0, index - 1)]
            following = samples[min(len(samples) - 1, index + 1)]
            tangent = gv._normalize(tuple(b - a for a, b in zip(previous, following)))
            helper = (0, 1, 0) if abs(tangent[1]) < .9 else (1, 0, 0)
            normal_a = gv._normalize((
                tangent[1] * helper[2] - tangent[2] * helper[1],
                tangent[2] * helper[0] - tangent[0] * helper[2],
                tangent[0] * helper[1] - tangent[1] * helper[0],
            ))
            normal_b = (
                tangent[1] * normal_a[2] - tangent[2] * normal_a[1],
                tangent[2] * normal_a[0] - tangent[0] * normal_a[2],
                tangent[0] * normal_a[1] - tangent[1] * normal_a[0],
            )
            t = index / max(1, len(samples) - 1)
            local_radius = radius * (1.0 - .82 * t)
            for side in range(sides):
                angle = math.tau * side / sides
                n = gv._normalize(tuple(
                    normal_a[axis] * math.cos(angle)
                    + normal_b[axis] * math.sin(angle)
                    for axis in range(3)
                ))
                position = (x + n[0] * local_radius,
                            y + n[1] * local_radius,
                            z + n[2] * local_radius)
                char = char_body
                if char_tip and t > .74:
                    char = char_tip
                self.glyphs.append(gv.GlyphVector(
                    position, n, char, color, 255,
                    ((identifier, 1.0),), part,
                ))

    def sheet(self, *, part, points, color, thickness=.9, alpha=220,
              char="░", edge="/", z_bias=0.0, role=None):
        self._part(
            part,
            role or _part_role(part, "fin"),
            f"{part} membrane",
            color,
        )
        scale = 3
        image = Image.new("1", (self.width * scale, self.height * scale), 0)
        draw = ImageDraw.Draw(image)
        pixels = [
            ((x + self.width / 2) / self.width * image.width,
             (self.height / 2 - y / ASPECT) / self.height * image.height)
            for x, y in points
        ]
        draw.polygon(pixels, fill=1)
        draw.line(pixels + [pixels[0]], fill=1, width=max(1, scale // 2))
        mask = __import__("numpy").asarray(image, dtype=bool)
        for row in range(self.height):
            for column in range(self.width):
                block = mask[row*scale:(row+1)*scale, column*scale:(column+1)*scale]
                occupied = int(block.sum())
                if not occupied:
                    continue
                target = int("".join("1" if value else "0"
                                     for value in block.ravel()), 2)
                glyph = (edge if occupied < block.size else char)
                if glyph == edge and edge not in {"▰", "▱"}:
                    glyph = glyph_coverage.best_glyph(
                        target, candidates=(edge, "/", "\\", "-", "·"),
                    )
                x = column + .5 - self.width / 2
                y = (self.height / 2 - row - .5) * ASPECT
                z = z_bias + thickness * (.25 + .75 * occupied / block.size)
                self.glyphs.append(gv.GlyphVector(
                    (x, y, z), (0, 0, 1), glyph, color, alpha,
                    _spine_weights(x, self.width), part,
                ))
                self.glyphs.append(gv.GlyphVector(
                    (x, y, -z), (0, 0, -1), glyph, _scale(color, .68),
                    max(100, alpha - 35), _spine_weights(x, self.width), part,
                ))

    def sheet_xz(self, *, part, points, y_center, color, thickness=.55,
                 alpha=225, char="▒", edge="/"):
        """Rasterize a horizontal membrane, used for whale flukes."""
        self._part(part, "fin", f"{part} horizontal membrane", color)
        resolution = 3
        image = Image.new(
            "1",
            (self.width * resolution, self.height * resolution),
            0,
        )
        draw = ImageDraw.Draw(image)
        pixels = [
            (
                (x + self.width / 2) / self.width * image.width,
                (self.height / 2 - z) / self.height * image.height,
            )
            for x, z in points
        ]
        draw.polygon(pixels, fill=1)
        draw.line(pixels + [pixels[0]], fill=1, width=max(1, resolution // 2))
        mask = __import__("numpy").asarray(image, dtype=bool)
        for row in range(self.height):
            for column in range(self.width):
                block = mask[
                    row * resolution:(row + 1) * resolution,
                    column * resolution:(column + 1) * resolution,
                ]
                occupied = int(block.sum())
                if not occupied:
                    continue
                target = int("".join(
                    "1" if value else "0" for value in block.ravel()
                ), 2)
                glyph = edge if occupied < block.size else char
                if glyph == edge and edge not in {"▰", "▱"}:
                    glyph = glyph_coverage.best_glyph(
                        target,
                        candidates=(edge, "/", "\\", "-", "·"),
                    )
                x = column + .5 - self.width / 2
                z = self.height / 2 - row - .5
                weights = _spine_weights(x, self.width)
                self.glyphs.append(gv.GlyphVector(
                    (x, y_center + thickness, z),
                    (0, 1, 0),
                    glyph,
                    color,
                    alpha,
                    weights,
                    part,
                ))
                self.glyphs.append(gv.GlyphVector(
                    (x, y_center - thickness, z),
                    (0, -1, 0),
                    glyph,
                    _scale(color, .72),
                    max(100, alpha - 35),
                    weights,
                    part,
                ))

    def eye(self, *, part, x, y, z, color="#ffe36a"):
        self._part(part, "sensor", "glossy eye", color)
        weights = _spine_weights(x, self.width)
        for dx, dy, char, glow in (
            (0, 0, "◉", color),
            (-1.05, 0, "(", _scale(color, .72)),
            (1.05, 0, ")", _scale(color, .72)),
            (0, 1.0, "─", _scale(color, .90)),
            (0, -1.0, "─", _scale(color, .58)),
            (-.82, .72, "\\", _scale(color, .72)),
            (.82, .72, "/", _scale(color, .72)),
            (-.82, -.72, "/", _scale(color, .64)),
            (.82, -.72, "\\", _scale(color, .64)),
        ):
            self.glyphs.append(gv.GlyphVector(
                (x + dx, y + dy * ASPECT, z + .3),
                (0, .2, 1), char, glow, 255, weights, part,
            ))

    def light(self, *, part, x, y, z, color="#e7e58a", char="✦"):
        self._part(part, "light", "bioluminescent organ", color)
        weights = _spine_weights(x, self.width)
        for dx, dy, symbol, glow in (
            (0, 0, char, color),
            (-.8, 0, "·", _scale(color, .64)),
            (.8, 0, "·", _scale(color, .64)),
            (0, .8, "°", _scale(color, .72)),
            (0, -.8, "°", _scale(color, .58)),
        ):
            self.glyphs.append(gv.GlyphVector(
                (x + dx, y + dy * ASPECT, z + .35),
                (0, .12, 1),
                symbol,
                glow,
                255,
                weights,
                part,
            ))

    def compile(self, profile, *, identity, composition):
        glyphs = tuple(
            replace(glyph, normal=gv._normalize(glyph.normal))
            for glyph in self.glyphs
        )
        entity = gv.VectorEntity(
            identifier=f"semantic-volume-{profile.species}-{self.lod}",
            name=f"{profile.species} {self.lod}",
            kind=f"animal/{profile.species}",
            material="closed parametric anatomical surface",
            glyphs=glyphs,
            bones=tuple(self.bones),
            description="; ".join(identity),
            splat_radius=1,
            geometry_source=f"engine/semantic_volume.py:{profile.species}",
        )
        gv._validate_entity(entity)
        document = {
            "format": FORMAT,
            "id": entity.identifier,
            "species": profile.species,
            "lod": self.lod,
            "canvas": {
                "width": self.width,
                "height": self.height,
                "cell_aspect": ASPECT,
            },
            "identity": list(identity),
            "parts": list(self.part_meta.values()),
            "composition": composition,
            "anatomy": {
                "length": round(profile.length, 4),
                "maximum_height": round(profile.height * 2.0, 4),
                "maximum_depth": round(profile.depth * 2.0, 4),
                "body_aspect": round(
                    profile.length / max(1e-9, profile.height * 2.0),
                    4,
                ),
                "centerline": [
                    [round(u, 4), round(y, 4), round(z, 4)]
                    for u, y, z in profile.centerline
                ],
            },
            "surface": {
                "body": "closed cross-section surface with continuous normals",
                "appendages": "tapered tube surfaces",
                "fins": "double-sided membranes",
                "glyph_parts": "Every glyph carries a semantic part id.",
            },
        }
        document["semantic_graph"] = semantic_composition.describe(
            entity,
            category=composition.get("category", "animal"),
            behavior=composition.get("locomotion", ["swim"])[0],
            collision=composition.get("collision", "ellipse"),
            parts=document["parts"],
            identity=identity,
        )
        document["semantic_graph"]["anatomy"] = document["anatomy"]
        return semantic_engine.SemanticAsset(
            profile.species, self.lod, entity, document,
        )


@dataclass(frozen=True)
class _ProfileArgs:
    species: str
    length: float
    height: float
    depth: float
    body_profile: tuple[tuple[float, float, float], ...]
    zones: tuple[BodyZone, ...]
    description: tuple[str, ...]
    centerline: tuple[tuple[float, float, float], ...] = (
        (0.0, 0.0, 0.0),
        (1.0, 0.0, 0.0),
    )


def _build(profile, lod, details):
    width, height = semantic_engine.LODS[lod]
    scale = {"near": 1.0, "mid": 0.5, "far": 0.25}[lod]
    width = max(width, math.ceil(profile.length * scale + 12))
    height = max(
        height,
        math.ceil(profile.height * scale * 4.2 + 6),
    )
    builder = VolumeBuilder(width, height, lod)
    geometry = Profile(
        species=profile.species,
        length=profile.length * scale,
        height=profile.height * scale * ASPECT,
        depth=profile.depth * scale,
        profile=profile.body_profile,
        zones=profile.zones,
        description=profile.description,
        centerline=tuple(
            (u, y * scale, z * scale)
            for u, y, z in profile.centerline
        ),
    )
    builder.profile = geometry
    builder.bones[1:] = [
        gv.Bone(
            f"spine-{index}",
            "body" if index == 0 else f"spine-{index - 1}",
            (
                geometry.length / 2
                - geometry.length * index / (SPINE_BONES - 1),
                *_center_at(
                    geometry.centerline,
                    index / (SPINE_BONES - 1),
                ),
            ),
        )
        for index in range(SPINE_BONES)
    ]
    builder.body(geometry)
    details(builder, width, height, scale)
    return builder.compile(
        geometry,
        identity=profile.description,
        composition={
            "category": "animal",
            "parts_required": sorted({zone.part for zone in profile.zones}),
            "locomotion": ["swim", "turn"],
            "collision": "ellipse",
        },
    )


def _shark(lod):
    p = _ProfileArgs(
        "shark", 112, 9.5, 8.5,
        ((0, .06, .05), (.12, .36, .30), (.46, .95, .92),
         (.76, .82, .86), (1, .10, .12)),
        (
            BodyZone("body", 0, .70, "#326b7b", "#5793a0", "#c0d5d2"),
            BodyZone("head", .70, 1, "#3b7480", "#65a1aa", "#d0dfda"),
        ),
        ("torpedo body", "high dorsal fin", "crescent tail", "side eye"),
        centerline=(
            (0, -.4, .8), (.2, -.2, .4),
            (.55, .2, .1), (1, 0, 0),
        ),
    )
    def details(b, width, height, scale):
        length, level = p.length * scale, p.height * scale * ASPECT
        b.surface_line(
            part="body", y_ratio=.24, color="#a5d1d0", char="≈",
            start=.08, end=.76, samples={"near": 32, "mid": 19, "far": 10}[lod],
        )
        for u in (.70, .73, .76):
            b.surface_band(
                part="gill", u=u, color="#96d4d3", char="│",
                width=0, y_extent=.30,
                samples={"near": 8, "mid": 5, "far": 3}[lod],
            )
        b.sheet(part="tail-fin", points=(
            (-length*.47, 1), (-length*.51, level*1.55),
            (-length*.43, level*.15), (-length*.51, -level*1.30),
            (-length*.45, -level*.08),
        ), color="#5b929e", char="▒", edge="\\", alpha=225)
        b.sheet(part="dorsal-fin", points=(
            (-length*.18, level*.55), (length*.02, level*1.75),
            (length*.22, level*.38),
        ), color="#79aab1", char="▒", edge="/", alpha=230)
        b.sheet(part="pectoral-fin", points=(
            (length*.02, -level*.32), (length*.23, -level*1.58),
            (-length*.08, -level*.38),
        ), color="#548d9b", char="▒", edge="/", alpha=225)
        for side in (-1, 1):
            b.eye(part="eye" if side > 0 else "eye-far",
                  x=length*.44, y=level*.45, z=side*12.5*scale)
    return _build(p, lod, details)


def _anglerfish(lod):
    p = _ProfileArgs(
        "anglerfish", 86, 17, 15,
        ((0, .09, .08), (.12, .48, .42), (.42, .92, .96),
         (.72, .88, .90), (1, .20, .22)),
        (
            BodyZone("body", 0, .62, "#8b4545", "#bd625b", "#e3c49f"),
            BodyZone("head", .62, 1, "#984b49", "#ca6e61", "#edd0a8"),
        ),
        ("round body", "huge jaw", "teeth", "dorsal lure", "rear eye"),
        centerline=(
            (0, -.6, .4), (.18, -.2, .2),
            (.62, .2, 0), (1, -.5, 0),
        ),
    )
    def details(b, width, height, scale):
        length, level = p.length * scale, p.height * scale * ASPECT
        b.surface_line(
            part="head", y_ratio=.30, color="#e0a08b", char="≈",
            start=.58, end=.93, samples={"near": 18, "mid": 11, "far": 6}[lod],
        )
        b.sheet(part="tail-fin", points=(
            (-length*.48, 1), (-length*.51, level*.85),
            (-length*.42, .1), (-length*.51, -level*.75),
            (-length*.44, -.1),
        ), color="#aa5f56", char="▒", edge="\\", alpha=225)
        b.sheet(part="pectoral-fin", points=(
            (-length*.10, -level*.65), (length*.05, -level*1.55),
            (length*.20, -level*.70),
        ), color="#a0534c", char="▒", edge="/", alpha=225)
        b.sheet(part="jaw", points=(
            (length*.05, -level*.25), (length*.45, -level*.58),
            (length*.44, -level*1.0), (length*.02, -level*.55),
        ), color="#e7cba8", char="▒", edge="-", alpha=245,
           role="mouth",
           z_bias=p.depth * scale * 1.08)
        for index in range(6):
            x = length * (.08 + index * .055)
            b.tube(
                part=f"tooth-{index}", points=(
                    (x, -level*.66, level*.65),
                    (x + .8, -level*.92, level*.68),
                    (x + .5, -level*1.02, level*.70),
                    (x + .2, -level*.70, level*.68),
                ), radius=.8*scale, color="#f2ead5",
                steps={"near":5, "mid":4, "far":3}[lod],
                sides=4, bone=f"tooth-{index}", char_body="v",
            )
        b.tube(part="lure-stalk", points=(
            (-length*.10, level*.55, 2),
            (-length*.02, level*1.45, 3),
            (length*.15, level*1.85, 4),
            (length*.30, level*1.55, 5),
        ), radius=1.15*scale, color="#c8c8a4",
           steps={"near":18, "mid":11, "far":7}[lod], sides=4,
           bone="lure", char_body="|")
        b.light(
            part="lure-bulb",
            x=length*.30,
            y=level*1.55,
            z=6.5*scale,
            color="#f0e98e",
            char="✦",
        )
        b.eye(part="eye", x=length*.38, y=level*.48, z=18*scale)
    return _build(p, lod, details)


def _lionfish(lod):
    p = _ProfileArgs(
        "lionfish", 98, 13, 12,
        ((0, .08, .08), (.12, .42, .38), (.46, .92, .86),
         (.78, .75, .72), (1, .16, .18)),
        (
            BodyZone("body", 0, .72, "#97483b", "#c15d46", "#e1c19b"),
            BodyZone("head", .72, 1, "#a34d3e", "#cd684f", "#ebcba4"),
        ),
        ("striped body", "venomous radial spines", "pectoral fan", "eye"),
        centerline=(
            (0, -.5, .5), (.18, -.2, .25),
            (.62, .2, .05), (1, 0, 0),
        ),
    )
    def details(b, width, height, scale):
        length, level = p.length * scale, p.height * scale * ASPECT
        for index, u in enumerate((.12, .27, .42, .57, .72)):
            b.surface_band(
                part="body-bands",
                u=u,
                color="#ebd2ad",
                char="▒",
                width=1,
                y_extent=.84,
                samples={"near": 20, "mid": 12, "far": 7}[lod],
            )
        b.sheet(part="tail-fin", points=(
            (-length*.47, .4), (-length*.51, level*.70),
            (-length*.42, .1), (-length*.51, -level*.65),
            (-length*.45, -.15),
        ), color="#c05e49", char="▒", edge="\\", alpha=225)
        for index in range(16):
            start_x = -length * .35 + index * length * .045
            top = 1 if index < 8 else -1
            b.tube(
                part=f"spine-{index}", points=(
                    (start_x, top*level*.65, 2),
                    (start_x+top*2, top*level*1.15, 3),
                    (start_x+top*4, top*level*1.70, 4),
                    (start_x+top*5, top*level*2.05, 4),
                ), radius=.62*scale, color="#d67550",
                steps={"near":8, "mid":5, "far":3}[lod], sides=4,
                bone=f"spine-ray-{index}",
                char_body="│",
                char_tip="^",
            )
        b.sheet(part="pectoral-fan", points=(
            (length*.02, level*.3), (length*.34, level*1.55),
            (length*.38, level*.08), (length*.31, -level*1.4),
            (length*.0, -level*.25),
        ), color="#d48649", char="·", edge="/", alpha=165,
           z_bias=p.depth * scale * .72)
        b.eye(part="eye", x=length*.38, y=level*.42, z=14.5*scale)
    return _build(p, lod, details)


def _puffer(lod):
    p = _ProfileArgs(
        "puffer", 68, 18, 18,
        ((0, .08, .08), (.12, .45, .43), (.38, .94, .92),
         (.66, .88, .87), (1, .18, .18)),
        (
            BodyZone("body", 0, .70, "#887044", "#bd9b5e", "#eadcb9"),
            BodyZone("head", .70, 1, "#907748", "#c7a767", "#f0e2c0"),
        ),
        ("round inflated body", "radial spines", "small beak", "side eye"),
        centerline=(
            (0, -.4, .2), (.3, .1, 0),
            (.72, -.1, 0), (1, 0, 0),
        ),
    )
    def details(b, width, height, scale):
        length, level = p.length * scale, p.height * scale * ASPECT
        b.sheet(part="tail-fin", points=(
            (-length*.48, .3), (-length*.51, level*.55),
            (-length*.45, .05), (-length*.51, -level*.48),
            (-length*.46, -.1),
        ), color="#b08d52", char="▒", edge="\\", alpha=215)
        for index in range(20):
            angle = math.tau * index / 20
            radius_x = length * .39
            radius_y = level * .92
            b.tube(part=f"spike-{index}", points=(
                (radius_x*.86*math.cos(angle), radius_y*.82*math.sin(angle), 1),
                (radius_x*1.02*math.cos(angle), radius_y*1.0*math.sin(angle), 2),
                (radius_x*1.22*math.cos(angle), radius_y*1.24*math.sin(angle), 2),
                (radius_x*1.36*math.cos(angle), radius_y*1.42*math.sin(angle), 3),
            ), radius=.68*scale, color="#c58a50",
               steps={"near":5, "mid":4, "far":3}[lod], sides=4,
               bone=f"spike-{index}", char_body="^")
        b.surface_marker(
            part="mouth",
            role="mouth",
            material="fused beak",
            color="#ead4ab",
            char="o",
            u=.91,
            y_ratio=-.16,
        )
        b.eye(part="eye", x=length*.33, y=level*.42, z=21.5*scale)
    return _build(p, lod, details)


def _octopus(lod):
    p = _ProfileArgs(
        "octopus", 72, 18, 16,
        ((0, .12, .1), (.15, .42, .38), (.42, .95, .95),
         (.72, .88, .88), (1, .30, .28)),
        (
            BodyZone("body", 0, .55, "#943c5b", "#c9647f", "#eec0c6"),
            BodyZone("head", .55, 1, "#a24764", "#d5748c", "#f2cbd0"),
        ),
        ("large mantle", "round head", "two eyes", "eight tube arms"),
    )
    def details(b, width, height, scale):
        length, level = p.length * scale, p.height * scale * ASPECT
        for index in range(8):
            side = -1 if index < 4 else 1
            offset = index % 4
            b.tube(
                part=f"arm-{index}", points=(
                    (side*length*.05, -level*.35, 2),
                    (side*length*(.28+offset*.04), -level*.62, 1),
                    (side*length*(.36+offset*.05), -level*1.02, 0),
                    (side*length*(.25+offset*.09), -level*1.28-offset*2, -1),
                ), radius=(2.9-offset*.25)*scale, color="#b84f69",
                steps={"near":18, "mid":10, "far":6}[lod], sides=5,
                bone=f"arm-{index}",
                char_body="▒",
                char_tip="~",
            )
        for side, label in ((-1, "eye-left"), (1, "eye-right")):
            b.eye(part=label, x=side*length*.14, y=level*.32,
                  z=18*scale)
    return _build(p, lod, details)


def _oarfish(lod):
    p = _ProfileArgs(
        "oarfish", 118, 8, 7,
        ((0, .12, .1), (.08, .42, .35), (.45, .92, .85),
         (.82, .84, .78), (1, .42, .35)),
        (
            BodyZone("body", 0, .78, "#809ba4", "#a9c4ca", "#e0eae8"),
            BodyZone("head", .78, 1, "#8eaab2", "#b9d2d6", "#e9f0ee"),
        ),
        ("very long ribbon body", "continuous dorsal crest", "small head", "eye"),
        centerline=(
            (0, 8, 0), (.12, 11, .3),
            (.28, -8, 0), (.44, 9, -.3),
            (.62, -7, 0), (.78, 5, .2),
            (1, 0, 0),
        ),
    )
    def details(b, width, height, scale):
        length, level = p.length * scale, p.height * scale * ASPECT
        tail_y = _center_at(p.centerline, 0.0)[0] * scale
        b.sheet(part="tail-fin", points=(
            (-length*.45, tail_y + 1.0), (-length*.51, tail_y + level*.95),
            (-length*.43, tail_y + .05), (-length*.51, tail_y - level*.82),
            (-length*.44, tail_y - .1),
        ), color="#ce7379", char="▒", edge="\\", alpha=225)
        upper, lower = [], []
        for index in range(19):
            u = .06 + .86 * index / 18
            normalized_y, _ = _profile_at(p.body_profile, u)
            center_y, _ = _center_at(p.centerline, u)
            x = -length / 2 + length * u
            half_y = p.height * normalized_y * ASPECT * scale
            upper.append((x, center_y * scale + half_y * 1.22))
            lower.append((x, center_y * scale + half_y * .66))
        b.sheet(
            part="dorsal-crest",
            points=tuple(upper + list(reversed(lower))),
            color="#dc7476",
            char="▒",
            edge="/",
            alpha=225,
        )
        b.surface_line(
            part="lateral-line", y_ratio=-.22, color="#dbe8e5", char="─",
            start=.10, end=.90, samples={"near": 44, "mid": 25, "far": 13}[lod],
        )
        b.eye(part="eye", x=length*.40, y=level*.42, z=8.5*scale)
    return _build(p, lod, details)


def _humpback_whale(lod):
    p = _ProfileArgs(
        "whale", 136, 8.5, 12,
        ((0, .05, .04), (.12, .36, .30), (.42, .95, .90),
         (.72, .88, .92), (1, .42, .45)),
        (
            BodyZone("body", 0, .72, "#334d63", "#536e82", "#c3ceca"),
            BodyZone("head", .72, 1, "#3a566c", "#627e91", "#d4d9d2"),
        ),
        (
            "stocky humpback body", "very long pale pectoral flippers",
            "broad fluke", "ventral grooves", "head tubercles",
        ),
        centerline=(
            (0, -1.0, .3), (.24, -.2, .2),
            (.68, .3, .1), (1, 0, 0),
        ),
    )
    def details(b, width, height, scale):
        length, level = p.length * scale, p.height * scale * ASPECT
        tail_y = _center_at(p.centerline, 0.0)[0] * scale
        b.sheet_xz(part="tail-fluke", points=(
            (-length*.40, 0),
            (-length*.53, level*1.18),
            (-length*.57, level*.20),
            (-length*.54, -level*1.24),
            (-length*.41, -.05),
        ), y_center=tail_y, color="#587486", char="▒", edge="\\")
        b.sheet(part="dorsal-fin", points=(
            (-length*.22, level*.55), (-length*.13, level*1.48),
            (-length*.04, level*.46),
        ), color="#405c6f", char="▒", edge="/", alpha=225)
        b.sheet(part="pectoral-fin", points=(
            (length*.18, -level*.25), (length*.37, -level*2.10),
            (length*.04, -level*.82),
        ), color="#c6d6d2", char="▒", edge="\\", alpha=230)
        for ratio in (-.38, -.55, -.72):
            b.surface_line(
                part="ventral-grooves",
                y_ratio=ratio,
                color="#dfe5de",
                char="─",
                start=.40,
                end=.96,
                samples={"near": 28, "mid": 16, "far": 9}[lod],
            )
        for index, (u, ratio) in enumerate((
            (.86, .22), (.90, -.05), (.94, .18), (.97, -.12),
        )):
            b.surface_marker(
                part="tubercles",
                role="marking",
                material="sensory head nodules",
                color="#9fb7b7",
                char="·",
                u=u,
                y_ratio=ratio,
            )
        b.eye(
            part="eye",
            x=length*.39,
            y=level*.38,
            z=13.5*scale,
            color="#d9d98a",
        )
    return _build(p, lod, details)


def _blue_whale(lod):
    p = _ProfileArgs(
        "blue_whale", 160, 6.8, 9,
        ((0, .05, .04), (.10, .30, .26), (.38, .91, .86),
         (.74, .84, .82), (1, .48, .42)),
        (
            BodyZone("body", 0, .74, "#315c80", "#5686a2", "#d5ddd9"),
            BodyZone("head", .74, 1, "#386783", "#6799b0", "#e0e5dd"),
        ),
        (
            "very long blue body", "small swept dorsal fin",
            "wide fluke", "long throat pleats", "small eye",
        ),
        centerline=(
            (0, -.8, .2), (.18, -.2, .15),
            (.54, .2, .05), (.82, .1, 0), (1, 0, 0),
        ),
    )
    def details(b, width, height, scale):
        length, level = p.length * scale, p.height * scale * ASPECT
        tail_y = _center_at(p.centerline, 0.0)[0] * scale
        b.sheet_xz(part="tail-fluke", points=(
            (-length*.42, 0),
            (-length*.55, level*1.30),
            (-length*.59, level*.20),
            (-length*.56, -level*1.24),
            (-length*.43, -.05),
        ), y_center=tail_y, color="#5a8ca6", char="▒", edge="\\")
        b.sheet(part="dorsal-fin", points=(
            (-length*.26, level*.42), (-length*.21, level*1.05),
            (-length*.14, level*.38),
        ), color="#426f88", char="▒", edge="/", alpha=220)
        b.sheet(part="pectoral-fin", points=(
            (length*.12, -level*.18), (length*.28, -level*1.35),
            (length*.02, -level*.55),
        ), color="#729eb1", char="▒", edge="\\", alpha=220)
        for ratio in (-.34, -.48, -.62, -.76):
            b.surface_line(
                part="ventral-grooves",
                y_ratio=ratio,
                color="#dbe4e2",
                char="─",
                start=.34,
                end=.97,
                samples={"near": 34, "mid": 19, "far": 10}[lod],
            )
        b.eye(
            part="eye",
            x=length*.40,
            y=level*.34,
            z=10.5*scale,
            color="#d6d98f",
        )
    return _build(p, lod, details)


def _tuna(lod):
    p = _ProfileArgs(
        "tuna", 112, 9, 9.5,
        ((0, .06, .05), (.12, .40, .34), (.52, .95, .92),
         (.80, .80, .82), (1, .18, .20)),
        (
            BodyZone("body", 0, .72, "#1f4f68", "#4c849b", "#d7dfdb"),
            BodyZone("head", .72, 1, "#265b73", "#5c94a7", "#e0e5df"),
        ),
        (
            "streamlined tuna body", "crescent tail",
            "swept dorsal and anal fins", "finlet rows", "lateral line",
        ),
        centerline=(
            (0, -.2, .1), (.24, 0, .05),
            (.72, .1, 0), (1, 0, 0),
        ),
    )
    def details(b, width, height, scale):
        length, level = p.length * scale, p.height * scale * ASPECT
        b.sheet(part="tail-fin", points=(
            (-length*.44, .2), (-length*.53, level*1.22),
            (-length*.46, level*.12), (-length*.53, -level*1.12),
            (-length*.45, -.15),
        ), color="#315f75", char="▒", edge="\\", alpha=225)
        b.sheet(part="dorsal-fin", points=(
            (-length*.20, level*.66), (-length*.08, level*1.48),
            (length*.10, level*.55),
        ), color="#2e657d", char="▒", edge="/", alpha=225)
        b.sheet(part="anal-fin", points=(
            (-length*.16, -level*.72), (length*.04, -level*1.35),
            (length*.18, -level*.58),
        ), color="#3e7185", char="▒", edge="\\", alpha=215)
        b.sheet(part="pectoral-fin", points=(
            (length*.10, -level*.18), (length*.24, -level*1.15),
            (length*.02, -level*.55),
        ), color="#789aa5", char="▒", edge="/", alpha=215)
        for index, u in enumerate((.18, .28, .38, .48, .58)):
            b.surface_marker(
                part="finlet-top",
                role="fin",
                material="finlet",
                color="#9cc4c6",
                char="^",
                u=u,
                y_ratio=.90,
            )
        for index, u in enumerate((.22, .32, .42, .52)):
            b.surface_marker(
                part="finlet-bottom",
                role="fin",
                material="finlet",
                color="#8bb4ba",
                char="v",
                u=u,
                y_ratio=-.90,
            )
        b.surface_line(
            part="lateral-line",
            y_ratio=.16,
            color="#b9d9d7",
            char="─",
            start=.10,
            end=.86,
            samples={"near": 38, "mid": 21, "far": 11}[lod],
        )
        b.eye(
            part="eye",
            x=length*.40,
            y=level*.36,
            z=11*scale,
            color="#e2d67f",
        )
    return _build(p, lod, details)


def _grouper(lod):
    p = _ProfileArgs(
        "grouper", 92, 15, 14,
        ((0, .08, .07), (.14, .48, .42), (.46, .96, .92),
         (.74, .90, .93), (1, .36, .36)),
        (
            BodyZone("body", 0, .62, "#4e4d3a", "#797057", "#c9c3a7"),
            BodyZone("head", .62, 1, "#595743", "#8a8063", "#d5cdb2"),
        ),
        (
            "heavy grouper body", "oversized head and mouth",
            "rounded continuous dorsal fin", "dark spots", "fan tail",
        ),
        centerline=(
            (0, -.5, .3), (.18, -.1, .15),
            (.62, .25, .05), (1, -.2, 0),
        ),
    )
    def details(b, width, height, scale):
        length, level = p.length * scale, p.height * scale * ASPECT
        b.sheet(part="tail-fin", points=(
            (-length*.44, .3), (-length*.52, level*.95),
            (-length*.47, .05), (-length*.52, -level*.82),
            (-length*.43, -.15),
        ), color="#665f45", char="▒", edge="\\", alpha=220)
        b.sheet(part="dorsal-fin", points=(
            (-length*.35, level*.72), (-length*.08, level*1.40),
            (length*.25, level*.62), (length*.20, level*.48),
            (-length*.20, level*.50),
        ), color="#6f684d", char="▒", edge="/", alpha=220)
        b.sheet(part="pectoral-fin", points=(
            (length*.05, -level*.30), (length*.18, -level*1.18),
            (-length*.03, -level*.65),
        ), color="#81775a", char="▒", edge="\\", alpha=215)
        b.sheet(part="jaw", points=(
            (length*.17, -level*.42), (length*.47, -level*.56),
            (length*.44, -level*1.38), (length*.14, -level*.92),
        ), color="#d7c8a0", char="▒", edge="-", alpha=235,
           role="mouth", z_bias=p.depth * scale * 1.02)
        for offset, ratio in ((.00, .18), (.00, -.10), (-.02, -.32)):
            b.surface_marker(
                part="spots",
                role="marking",
                material="dark dermal spots",
                color="#2f3026",
                char="·",
                u=.78 + offset,
                y_ratio=ratio,
            )
        for index, u in enumerate((.28, .41, .54, .67, .80)):
            b.surface_marker(
                part="spots",
                role="marking",
                material="dark dermal spots",
                color="#38392d",
                char="·",
                u=u,
                y_ratio=.35 - (index % 2) * .32,
            )
        b.surface_marker(
            part="mouth",
            role="mouth",
            material="wide mouth",
            color="#cbbd99",
            char="o",
            u=.94,
            y_ratio=-.18,
        )
        for u in (.76, .80, .84):
            b.surface_band(
                part="gill",
                u=u,
                color="#b8ae8c",
                char="│",
                width=0,
                y_extent=.30,
                samples={"near": 9, "mid": 5, "far": 3}[lod],
            )
        b.eye(
            part="eye",
            x=length*.40,
            y=level*.40,
            z=16*scale,
            color="#dbc57a",
        )
    return _build(p, lod, details)


def _angelfish(lod):
    p = _ProfileArgs(
        "angel", 78, 20, 5,
        ((0, .05, .05), (.12, .42, .34), (.46, .98, .96),
         (.74, .82, .78), (1, .28, .30)),
        (
            BodyZone("body", 0, .70, "#4b4c55", "#8d8b7c", "#e1d9c8"),
            BodyZone("head", .70, 1, "#555660", "#9b9788", "#e8e0cf"),
        ),
        (
            "vertically compressed diamond body", "long dorsal fin",
            "long anal fin", "trailing pelvic pair", "vertical warning bands",
        ),
        centerline=(
            (0, -.2, .1), (.28, .1, .05),
            (.72, -.1, 0), (1, 0, 0),
        ),
    )
    def details(b, width, height, scale):
        length, level = p.length * scale, p.height * scale * ASPECT
        b.sheet(part="tail-fin", points=(
            (-length*.44, .15), (-length*.52, level*.62),
            (-length*.47, .05), (-length*.52, -level*.54),
            (-length*.44, -.1),
        ), color="#7e7e74", char="▒", edge="\\", alpha=215)
        b.sheet(part="dorsal-fin", points=(
            (-length*.36, level*.55), (-length*.13, level*1.72),
            (length*.25, level*1.28), (length*.34, level*.40),
        ), color="#858279", char="▒", edge="/", alpha=215)
        b.sheet(part="anal-fin", points=(
            (-length*.35, -level*.54), (-length*.08, -level*1.55),
            (length*.18, -level*1.38), (length*.27, -level*.42),
        ), color="#777a76", char="▒", edge="\\", alpha=210)
        b.sheet(part="pelvic-fin", points=(
            (length*.06, -level*.42), (length*.18, -level*1.62),
            (length*.26, -level*.50),
        ), color="#a89979", char="░", edge="/", alpha=190)
        for u in (.20, .34, .48, .62):
            b.surface_band(
                part="body-bands",
                u=u,
                color="#ece2ce",
                char="▒",
                width=1,
                y_extent=.82,
                samples={"near": 22, "mid": 13, "far": 7}[lod],
            )
        b.eye(
            part="eye",
            x=length*.40,
            y=level*.34,
            z=6.5*scale,
            color="#e6ce78",
        )
    return _build(p, lod, details)


def _mandarin(lod):
    p = _ProfileArgs(
        "mandarin", 68, 12, 10,
        ((0, .07, .06), (.14, .44, .38), (.48, .94, .92),
         (.76, .82, .84), (1, .26, .28)),
        (
            BodyZone("body", 0, .66, "#246d75", "#3c9390", "#d8bb78"),
            BodyZone("head", .66, 1, "#2a7679", "#48a09a", "#e1c17d"),
        ),
        (
            "small dragonet body", "long spiny dorsal crest",
            "large fan pectoral fin", "orange warning bands",
            "turquoise dermal spots",
        ),
        centerline=(
            (0, -.3, .15), (.24, .1, .05),
            (.70, -.1, 0), (1, 0, 0),
        ),
    )
    def details(b, width, height, scale):
        length, level = p.length * scale, p.height * scale * ASPECT
        b.sheet(part="tail-fin", points=(
            (-length*.44, .2), (-length*.52, level*.72),
            (-length*.47, .04), (-length*.52, -level*.66),
            (-length*.44, -.12),
        ), color="#cf855f", char="▒", edge="\\", alpha=220)
        b.sheet(part="pectoral-fan", points=(
            (length*.02, -level*.18), (length*.28, level*1.32),
            (length*.34, level*.05), (length*.27, -level*1.20),
            (length*.00, -level*.28),
        ), color="#4aa3a0", char="·", edge="/", alpha=170,
           z_bias=p.depth * scale * .65)
        for index, u in enumerate((.18, .28, .38, .48, .58, .68)):
            b.tube(
                part=f"dorsal-ray-{index}",
                points=(
                    (-length*.28 + length*.10*index, level*.70, 0),
                    (-length*.26 + length*.10*index, level*1.15, .5),
                    (-length*.22 + length*.10*index, level*1.52, 0),
                    (-length*.18 + length*.10*index, level*1.72, -.5),
                ),
                radius=.45*scale,
                color="#d28252",
                steps={"near": 5, "mid": 4, "far": 3}[lod],
                sides=4,
                bone=f"dorsal-ray-{index}",
                char_body="|",
                char_tip="^",
            )
        for u in (.18, .34, .50, .66):
            b.surface_band(
                part="warning-bands",
                u=u,
                color="#dd8c58",
                char="▒",
                width=1,
                y_extent=.72,
                samples={"near": 18, "mid": 11, "far": 6}[lod],
            )
        for u, ratio in (
            (.24, .22), (.32, -.25), (.42, .14), (.56, .28),
            (.64, -.15), (.78, .10), (.84, -.22),
        ):
            b.surface_marker(
                part="turquoise-spots",
                role="marking",
                material="turquoise dermal spots",
                color="#62d0c1",
                char="·",
                u=u,
                y_ratio=ratio,
            )
        b.eye(
            part="eye",
            x=length*.41,
            y=level*.36,
            z=11*scale,
            color="#efd17c",
        )
    return _build(p, lod, details)


def _small_fish(
    species, lod, *, length, height, depth, zones, description,
    dorsal_color, tail_color, marking=None, mark_color="#d8dfd5",
):
    p = _ProfileArgs(
        species, length, height, depth,
        ((0, .04, .04), (.13, .42, .36), (.48, .95, .92),
         (.78, .78, .80), (1, .16, .18)),
        zones,
        description,
        centerline=(
            (0, -.15, .1), (.30, .08, .04),
            (.72, -.08, 0), (1, 0, 0),
        ),
    )
    def details(b, width, height_px, scale):
        body_length = p.length * scale
        level = p.height * scale * ASPECT
        b.sheet(part="tail-fin", points=(
            (-body_length*.44, .1), (-body_length*.52, level*.68),
            (-body_length*.46, .02), (-body_length*.52, -level*.62),
            (-body_length*.44, -.1),
        ), color=tail_color, char="▒", edge="\\", alpha=220)
        b.sheet(part="dorsal-fin", points=(
            (-body_length*.18, level*.58), (-body_length*.02, level*1.08),
            (body_length*.16, level*.50),
        ), color=dorsal_color, char="▒", edge="/", alpha=215)
        b.sheet(part="pectoral-fin", points=(
            (body_length*.04, -level*.22), (body_length*.16, -level*.84),
            (-body_length*.02, -level*.50),
        ), color=dorsal_color, char="░", edge="\\", alpha=180)
        if marking:
            b.surface_line(
                part=marking,
                y_ratio=.02 if marking != "skeleton" else -.10,
                color=mark_color,
                char="─" if marking == "skeleton" else "≈",
                start=.08,
                end=.88,
                samples={"near": 24, "mid": 14, "far": 8}[lod],
            )
        b.eye(
            part="eye",
            x=body_length*.40,
            y=level*.34,
            z=(depth + 1.2) * scale,
            color="#e7d682",
        )
    return _build(p, lod, details)


def _minnow(lod):
    return _small_fish(
        "minnow",
        lod,
        length=46,
        height=4.8,
        depth=5.5,
        zones=(
            BodyZone("body", 0, .70, "#4e5436", "#85885a", "#d3d0ae"),
            BodyZone("head", .70, 1, "#565d3c", "#919461", "#ddd9b6"),
        ),
        description=(
            "slender minnow body", "warm lateral stripe",
            "small forked tail", "forward eye",
        ),
        dorsal_color="#9f8145",
        tail_color="#7c8157",
        marking="lateral-stripe",
        mark_color="#d7b869",
    )


def _sardine(lod):
    return _small_fish(
        "sardine",
        lod,
        length=43,
        height=4.5,
        depth=7.6,
        zones=(
            BodyZone("body", 0, .72, "#244e67", "#7296a8", "#e0e6e3"),
            BodyZone("head", .72, 1, "#2a5870", "#80a2b1", "#e8ece7"),
        ),
        description=(
            "silver-blue sardine body", "dark lateral stripe",
            "compact fork tail", "high reflective flank",
        ),
        dorsal_color="#547b8d",
        tail_color="#496d80",
        marking="lateral-stripe",
        mark_color="#d9e5e4",
    )


def _glassfish(lod):
    return _small_fish(
        "glassfish",
        lod,
        length=37,
        height=3.9,
        depth=5.2,
        zones=(
            BodyZone("body", 0, .68, "#4f7a7d", "#8fc3c3", "#d9ebe6"),
            BodyZone("head", .68, 1, "#588487", "#9dd0ce", "#e2f0eb"),
        ),
        description=(
            "small translucent body", "visible axial skeleton",
            "pale fin rays", "forward eye",
        ),
        dorsal_color="#91bdb9",
        tail_color="#82aaa8",
        marking="skeleton",
        mark_color="#edf4ec",
    )


def _jellyfish(lod):
    width, height = semantic_engine.LODS[lod]
    scale = {"near": 1.0, "mid": 0.5, "far": 0.25}[lod]
    builder = VolumeBuilder(width, height, lod)
    bell_height = 17 * scale
    bell_rx = 28 * scale
    bell_rz = 19 * scale
    builder.bones = [
        gv.Bone("body", None, (0, 0, 0)),
        gv.Bone("bell", "body", (0, bell_height, 0)),
    ]
    profile = Profile(
        species="jellyfish",
        length=40 * scale,
        height=17 * scale * ASPECT,
        depth=19 * scale,
        profile=((0, .22, .22), (.45, .96, .96), (1, .25, .25)),
        zones=(BodyZone(
            "bell", 0, 1, "#7c5475", "#b8789b", "#e5c4d4"
        ),),
        description=(
            "translucent hemispherical bell", "eight pendant tentacles",
            "four oral arms", "radial inner organs",
        ),
    )
    builder.profile = profile
    builder._part("bell", "body", "translucent mesoglea", "#b8789b")
    builder._part("inner-bell", "light", "radial gonads", "#d8b7d5")
    rings = {"near": 15, "mid": 9, "far": 5}[lod]
    segments = {"near": 38, "mid": 23, "far": 13}[lod]
    builder.glyphs.append(gv.GlyphVector(
        (0, bell_height, 0),
        (0, 1, 0),
        "░",
        "#d9b3cd",
        210,
        (("bell", 1.0),),
        "bell",
    ))
    for ring in range(1, rings + 1):
        phi = (math.pi / 2) * ring / rings
        radial = math.sin(phi)
        y = bell_height * math.cos(phi)
        edge = ring / rings
        char = "≈" if edge > .84 else "▒" if edge > .35 else "░"
        color = _mix("#8c5f82", "#e2bfd4", 1.0 - edge * .65)
        for segment in range(segments):
            theta = math.tau * segment / segments
            x = bell_rx * radial * math.cos(theta)
            z = bell_rz * radial * math.sin(theta)
            normal = gv._normalize((
                x / max(1e-6, bell_rx * bell_rx),
                y / max(1e-6, bell_height * bell_height),
                z / max(1e-6, bell_rz * bell_rz),
            ))
            builder.glyphs.append(gv.GlyphVector(
                (x, y, z),
                normal,
                char,
                color,
                205 if lod != "far" else 235,
                (("bell", 1.0),),
                "bell",
            ))
    for x, y, char in (
        (-8, 9, "✦"), (-3, 6, "·"), (4, 7, "✦"),
        (9, 4, "·"), (-12, 3, "·"), (1, 12, "·"),
    ):
        qx = x * scale / bell_rx
        qy = y * scale / bell_height
        front = math.sqrt(max(0.0, 1.0 - qx * qx - qy * qy))
        builder.glyphs.append(gv.GlyphVector(
            (x * scale, y * scale, bell_rz * front + .4),
            gv._normalize((qx, qy, front)),
            char,
            "#e5c7e2",
            225,
            (("bell", 1.0),),
            "inner-bell",
        ))
    for index in range(8):
        angle = math.tau * index / 8
        start = (
            bell_rx * .93 * math.cos(angle),
            -.2 * scale,
            bell_rz * .93 * math.sin(angle),
        )
        end = (
            (bell_rx * (.50 + .08 * (index % 3))) * math.cos(angle),
            -30 * scale - (index % 2) * 2 * scale,
            (bell_rz * (.50 + .06 * (index % 4))) * math.sin(angle),
        )
        builder.tube(
            part=f"tentacle-{index}",
            points=(
                start,
                (
                    (start[0] + end[0]) * .5 + 3 * scale,
                    -9 * scale,
                    (start[2] + end[2]) * .5,
                ),
                (
                    end[0] + 2 * scale,
                    -20 * scale,
                    end[2] - 2 * scale,
                ),
                end,
            ),
            radius=1.35 * scale,
            color="#b57a9b",
            steps={"near": 20, "mid": 12, "far": 7}[lod],
            sides={"near": 5, "mid": 4, "far": 3}[lod],
            bone=f"tentacle-{index}",
            char_body="~",
            char_tip="·",
        )
    for index in range(4):
        angle = math.tau * index / 4 + math.pi / 4
        builder.tube(
            part=f"oral-arm-{index}",
            points=(
                (-2 * scale, -1 * scale, 1 * scale),
                (
                    8 * scale * math.cos(angle),
                    -8 * scale,
                    8 * scale * math.sin(angle),
                ),
                (
                    12 * scale * math.cos(angle),
                    -16 * scale,
                    12 * scale * math.sin(angle),
                ),
                (
                    8 * scale * math.cos(angle),
                    -23 * scale,
                    8 * scale * math.sin(angle),
                ),
            ),
            radius=2.1 * scale,
            color="#d8a2bb",
            steps={"near": 16, "mid": 10, "far": 6}[lod],
            sides={"near": 5, "mid": 4, "far": 3}[lod],
            bone=f"oral-arm-{index}",
            char_body="░",
            char_tip="~",
        )
    asset = builder.compile(
        profile,
        identity=profile.description,
        composition={
            "category": "animal",
            "locomotion": ["drift"],
            "collision": "ellipse",
        },
    )
    asset.document["surface"]["body"] = "open hemispherical bell surface"
    return asset


def _ray(lod):
    width, height = semantic_engine.LODS[lod]
    scale = {"near": 1.0, "mid": 0.5, "far": 0.25}[lod]
    builder = VolumeBuilder(width, height, lod)
    radius_x = 23 * scale
    radius_y = 34 * scale
    thickness = 4.2 * scale
    builder.bones = [
        gv.Bone("body", None, (0, 0, 0)),
        gv.Bone("wing-left", "body", (0, radius_y * .25, 0)),
        gv.Bone("wing-right", "body", (0, -radius_y * .25, 0)),
        gv.Bone("tail", "body", (-radius_x * .82, 0, 0)),
        gv.Bone("cephalic-fin-left", "body", (radius_x * .72, 4 * scale, 0)),
        gv.Bone("cephalic-fin-right", "body", (radius_x * .72, -4 * scale, 0)),
    ]
    profile = Profile(
        species="ray",
        length=radius_x * 2,
        height=radius_y,
        depth=thickness,
        profile=((0, .08, .18), (.45, .95, 1.0), (1, .22, .35)),
        zones=(BodyZone(
            "body", 0, 1, "#354b5c", "#587686", "#d0d5ce"
        ),),
        description=(
            "flattened diamond body disc", "broad paired pectoral wings",
            "long whip tail", "paired cephalic fins", "dorsal eyes",
        ),
    )
    builder.profile = profile
    for part, role, material, color in (
        ("body", "body", "ray cartilage body", "#405767"),
        ("head", "head", "ray cephalic disc", "#4b6270"),
        ("wing-left", "fin", "pectoral wing membrane", "#587381"),
        ("wing-right", "fin", "pectoral wing membrane", "#587381"),
        ("eye-left", "sensor", "glossy eye", "#e5d283"),
        ("eye-right", "sensor", "glossy eye", "#e5d283"),
    ):
        builder._part(part, role, material, color)
    rings = {"near": 12, "mid": 8, "far": 5}[lod]
    segments = {"near": 44, "mid": 28, "far": 16}[lod]
    for ring in range(1, rings + 1):
        radial = ring / rings
        rim = max(0.0, 1.0 - radial * radial)
        for segment in range(segments):
            angle = math.tau * segment / segments
            cosine = math.cos(angle)
            sine = math.sin(angle)
            shaped_x = math.copysign(abs(cosine) ** 1.28, cosine)
            shaped_y = math.copysign(abs(sine) ** 1.28, sine)
            x = radius_x * radial * shaped_x
            y = radius_y * radial * shaped_y
            if x > radius_x * .55:
                part, bone, color = "head", "body", "#4b6270"
            elif y > radius_y * .22:
                part, bone, color = "wing-left", "wing-left", "#587381"
            elif y < -radius_y * .22:
                part, bone, color = "wing-right", "wing-right", "#587381"
            else:
                part, bone, color = "body", "body", "#405767"
            char = "▒" if radial > .72 else "▓"
            for side in (1, -1):
                z = side * thickness * math.sqrt(rim)
                normal = gv._normalize((
                    x / max(1e-6, radius_x * radius_x),
                    y / max(1e-6, radius_y * radius_y),
                    z / max(1e-6, thickness * thickness),
                ))
                builder.glyphs.append(gv.GlyphVector(
                    (x, y, z),
                    normal,
                    char if side > 0 else "░",
                    color if side > 0 else _mix(color, "#d3d7cc", .48),
                    225 if side > 0 else 180,
                    ((bone, 1.0),),
                    part,
                ))
    for part, bone, color in (
        ("body", "body", "#405767"),
        ("head", "body", "#4b6270"),
    ):
        for side in (1, -1):
            builder.glyphs.append(gv.GlyphVector(
                (0 if part == "body" else radius_x * .38, 0, side * thickness),
                (0, 0, side),
                "▓",
                color if side > 0 else _mix(color, "#d3d7cc", .48),
                225 if side > 0 else 180,
                ((bone, 1.0),),
                part,
            ))
    builder.tube(
        part="tail",
        points=(
            (-radius_x * .80, 0, 0),
            (-radius_x * 1.45, 1.0 * scale, 0),
            (-radius_x * 2.40, -1.0 * scale, 0),
            (-radius_x * 3.05, .5 * scale, 0),
        ),
        radius=1.15 * scale,
        color="#6d7f83",
        steps={"near": 22, "mid": 13, "far": 8}[lod],
        sides={"near": 5, "mid": 4, "far": 3}[lod],
        bone="tail",
        char_body="─",
        char_tip="·",
    )
    for side, label in ((1, "left"), (-1, "right")):
        builder.tube(
            part=f"cephalic-fin-{label}",
            points=(
                (radius_x * .70, side * 4 * scale, 0),
                (radius_x * .92, side * 7 * scale, 1 * scale),
                (radius_x * 1.12, side * 6 * scale, 2 * scale),
                (radius_x * 1.22, side * 4 * scale, 1 * scale),
            ),
            radius=1.5 * scale,
            color="#7d8f91",
            steps={"near": 10, "mid": 7, "far": 4}[lod],
            sides={"near": 4, "mid": 3, "far": 3}[lod],
            bone=f"cephalic-fin-{label}",
            char_body="▒",
            char_tip="·",
        )
        eye_part = f"eye-{label}"
        for dx, dy, char in (
            (0, 0, "◉"), (-.65, 0, "("), (.65, 0, ")"),
        ):
            builder.glyphs.append(gv.GlyphVector(
                (
                    radius_x * .55 + dx,
                    side * 5.5 * scale + dy * scale,
                    thickness * .94,
                ),
                (0, 0, 1),
                char,
                "#e5d283" if char == "◉" else "#b7b978",
                245,
                (("body", 1.0),),
                eye_part,
            ))
    asset = builder.compile(
        profile,
        identity=profile.description,
        composition={
            "category": "animal",
            "locomotion": ["swim", "turn"],
            "collision": "ellipse",
        },
    )
    asset.document["surface"]["body"] = "flattened dorsal and ventral disc shells"
    asset.document["surface"]["appendages"] = "whip tail and paired cephalic fins"
    return asset


BUILDERS = {
    "shark": _shark,
    "anglerfish": _anglerfish,
    "lionfish": _lionfish,
    "puffer": _puffer,
    "octopus": _octopus,
    "oarfish": _oarfish,
    "whale": _humpback_whale,
    "blue_whale": _blue_whale,
    "tuna": _tuna,
    "grouper": _grouper,
    "angel": _angelfish,
    "mandarin": _mandarin,
    "minnow": _minnow,
    "sardine": _sardine,
    "glassfish": _glassfish,
    "jellyfish": _jellyfish,
    "ray": _ray,
}


def build_species(species, lod):
    if species not in BUILDERS:
        raise ValueError(f"未知体积物种: {species}")
    if lod not in semantic_engine.LODS:
        raise ValueError(f"未知 LOD: {lod}")
    asset, report = semantic_identity.enforce(BUILDERS[species](lod))
    asset.document["identity_gate"] = report
    asset.document["semantic_graph"]["identity_gate"] = report
    return asset


def build_pilot_models():
    return {
        lod: {species: build_species(species, lod) for species in BUILDERS}
        for lod in ("near", "mid", "far")
    }
