"""Original colossus, arena geometry and combat state for Sunfall Vale."""

from __future__ import annotations

import math
import random
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from skill_effects import BuffModifier


ARENA_CENTER = (55.0, -35.0)
ARENA_RADIUS = 30.0
BOSS_AGGRO_RADIUS = ARENA_RADIUS + 4.0
BOSS_HEIGHT = 17.2
BOSS_MAX_HP = 750.0
BOSS_MAX_POISE = 300.0


def _normalize(vector):
    length = math.sqrt(sum(value * value for value in vector))
    if length <= 1e-12:
        return (0.0, 1.0, 0.0)
    return tuple(value / length for value in vector)


def _sub(left, right):
    return tuple(a - b for a, b in zip(left, right))


def _cross(left, right):
    return (
        left[1] * right[2] - left[2] * right[1],
        left[2] * right[0] - left[0] * right[2],
        left[0] * right[1] - left[1] * right[0],
    )


def _distance_to_segment(point, start, end):
    segment = _sub(end, start)
    length_squared = sum(value * value for value in segment)
    if length_squared <= 1e-12:
        return math.dist(point, start), 0.0
    relative = _sub(point, start)
    ratio = max(0.0, min(1.0, sum(
        a * b for a, b in zip(relative, segment)
    ) / length_squared))
    closest = tuple(
        start[index] + segment[index] * ratio
        for index in range(3)
    )
    return math.dist(point, closest), ratio


@dataclass
class ArenaRingCollider:
    x: float
    z: float
    radius: float
    gate_angle: float = math.pi * 0.5
    gate_half_angle: float = math.radians(11.0)
    gate_open: bool = True
    thickness: float = 1.7
    label: str = "arena-ring"

    def contains_boundary(self, x, z, clearance=0.55):
        dx, dz = x - self.x, z - self.z
        radial = math.hypot(dx, dz)
        if abs(radial - self.radius) > self.thickness + clearance:
            return False
        angle = math.atan2(dz, dx)
        delta = abs((angle - self.gate_angle + math.pi) % math.tau - math.pi)
        if self.gate_open and delta <= self.gate_half_angle:
            return False
        return True


@dataclass(frozen=True)
class BossCollider:
    x: float
    z: float
    radius: float
    label: str = "boss"


@dataclass
class ArmorPlate:
    identifier: str
    glyph_indexes: tuple[int, ...]
    destroyed: bool = False


@dataclass
class MonsterActor:
    identifier: str
    preset: str
    anchor: tuple[float, float]
    glyph_indexes: tuple[int, ...]
    base_y: float
    max_hp: float
    hp: float
    speed: float = 1.0
    size: float = 1.0
    move_axis: tuple[float, float] = (1.0, 0.0)
    move_span: float = 0.0
    max_poise: float = 0.0
    poise: float = 0.0
    freeze_remaining: float = 0.0
    vector_mode: str = ""
    vector_strength: float = 0.0
    vector_anchor: tuple[float, float, float] = (0.0, 0.0, 0.0)
    vector_control_remaining: float = 0.0
    time_lock_remaining: float = 0.0
    dead: bool = False
    roster_visible: bool = True
    bleed_per_second: float = 0.0
    severed: bool = False
    armor: tuple[ArmorPlate, ...] = ()
    core_indexes: tuple[int, ...] = ()
    phase: int = 1
    stagger_remaining: float = 0.0
    last_hit: float = 0.0
    last_event: str = ""
    buffs: list[BuffModifier] = field(default_factory=list)
    part_glyphs: dict[str, tuple[int, ...]] = field(
        default_factory=dict,
        repr=False,
    )
    upper_glyphs: tuple[int, ...] = ()
    lower_glyphs: tuple[int, ...] = ()
    severed_parts: set[str] = field(default_factory=set)
    cut_offsets: dict[int, tuple[float, float, float]] = field(
        default_factory=dict,
        repr=False,
    )
    center_height: float = 1.8
    patrol_phase: float = 0.0

    @property
    def alive(self):
        return not self.dead and self.hp > 0.0

    @property
    def frozen(self):
        return self.freeze_remaining > 0.0

    @property
    def armor_intact(self):
        return sum(not plate.destroyed for plate in self.armor)

    def hp_multiplier(self):
        multiplier = 1.5 if self.stagger_remaining > 0.0 else 1.0
        if self.preset == "colossus" and self.phase == 2:
            multiplier *= 1.18
        for buff in self.buffs:
            multiplier *= buff.hp_multiplier
        return multiplier

    def poise_multiplier(self):
        multiplier = 1.0
        if self.preset == "colossus" and self.phase == 2:
            multiplier *= 1.12
        for buff in self.buffs:
            multiplier *= buff.poise_multiplier
        return multiplier

    def apply_hp_damage(self, amount):
        amount = max(0.0, float(amount))
        if not self.alive or amount <= 0.0:
            return 0.0
        applied = min(self.hp, amount * self.hp_multiplier())
        self.hp -= applied
        self.last_hit = applied
        if self.preset == "thrall" and not self.severed and applied > 0.0:
            self.severed = True
            self.bleed_per_second = 12.0
        if self.hp <= 1e-6:
            self.hp = 0.0
            self.dead = True
            self.last_event = "defeated"
        return applied

    def apply_poise_damage(self, amount):
        if not self.alive or self.preset != "colossus":
            return 0.0
        if self.stagger_remaining > 0.0:
            return 0.0
        applied = min(self.poise, max(0.0, float(amount)) * self.poise_multiplier())
        self.poise -= applied
        if self.poise <= 1e-6:
            self.poise = 0.0
            self.stagger_remaining = 4.0
            self.last_event = "stagger"
        return applied

    def apply_control(self, seconds, source, payload):
        if not self.alive:
            return 0.0
        requested = max(0.0, float(seconds))
        if self.preset == "colossus":
            requested *= 0.5
            if payload.get("core_charge"):
                requested = max(requested, 4.0)
                self.stagger_remaining = max(self.stagger_remaining, 4.0)
                self.last_event = "interrupted"
        if source == "golden-chain" and requested > 0.0:
            self.freeze_remaining = max(self.freeze_remaining, requested)
            self.vector_control_remaining = max(
                self.vector_control_remaining,
                requested,
            )
            self.vector_mode = str(payload.get("vector_mode", ""))
            self.vector_strength = max(
                0.0,
                float(payload.get("vector_strength", 0.0)),
            )
            self.vector_anchor = self.center()
            self.last_event = "controlled"
        return min(seconds, requested)

    def add_buff(self, modifier):
        if multiplier_positive(modifier):
            self.buffs.append(modifier)

    def destroy_armor(self, indexes=None):
        destroyed = []
        for index, plate in enumerate(self.armor):
            if plate.destroyed:
                continue
            if indexes is not None and index not in indexes:
                continue
            plate.destroyed = True
            destroyed.append(plate)
        if self.phase == 1 and all(plate.destroyed for plate in self.armor):
            self.phase = 2
            self.last_event = "phase-two"
        return destroyed

    def reset(self):
        self.hp = self.max_hp
        self.poise = self.max_poise
        self.freeze_remaining = 0.0
        self.vector_mode = ""
        self.vector_strength = 0.0
        self.vector_anchor = (0.0, 0.0, 0.0)
        self.vector_control_remaining = 0.0
        self.time_lock_remaining = 0.0
        self.dead = False
        self.bleed_per_second = 0.0
        self.severed = False
        self.phase = 1
        self.stagger_remaining = 0.0
        self.last_event = ""
        self.severed_parts.clear()
        self.cut_offsets.clear()
        for plate in self.armor:
            plate.destroyed = False

    def center(self):
        return (
            self.anchor[0],
            self.base_y + self.center_height,
            self.anchor[1],
        )


def multiplier_positive(modifier):
    return all(
        value > 0.0
        for value in (
            modifier.hp_multiplier,
            modifier.poise_multiplier,
            modifier.defense_multiplier,
            modifier.speed_multiplier,
        )
    )


@dataclass(frozen=True)
class BossWarning:
    kind: str
    origin: tuple[float, float, float]
    direction: tuple[float, float, float]
    radius: float
    duration: float
    age: float = 0.0
    gate: tuple[float, float] = (0.0, 0.0)
    gate_radius: float = 0.0

    @property
    def progress(self):
        return min(1.0, self.age / max(1e-6, self.duration))


@dataclass
class Shockwave:
    center: tuple[float, float]
    radius: float = 0.0
    speed: float = 13.5
    max_radius: float = 22.0
    hit_player: bool = False


class BossController:
    """Phase-aware boss AI. Geometry remains in the shared glyph rasterizer."""

    def __init__(self, actor, rng=None):
        self.actor = actor
        self.rng = rng or random.Random(7351)
        self.attack_cooldown = 0.35
        self.warning = None
        self.charging_core = False
        self.charge_timer = 0.0
        self.shockwaves = []
        self.flash = 0.0
        self.challenge_active = False
        self.combat_elapsed = 0.0

    @property
    def phase(self):
        return self.actor.phase

    @property
    def hp(self):
        return self.actor.hp

    @property
    def poise(self):
        return self.actor.poise

    @property
    def stagger_remaining(self):
        return self.actor.stagger_remaining

    @property
    def dead(self):
        return self.actor.dead

    def reset(self, *, challenge=False):
        self.actor.reset()
        self.attack_cooldown = 0.35
        self.warning = None
        self.charging_core = False
        self.charge_timer = 0.0
        self.shockwaves.clear()
        self.flash = 0.0
        self.challenge_active = challenge
        self.combat_elapsed = 0.0

    def start_challenge(self):
        self.reset(challenge=True)

    def interrupt_charge(self):
        if not self.charging_core:
            return False
        self.charging_core = False
        self.charge_timer = 0.0
        self.warning = None
        self.actor.stagger_remaining = max(4.0, self.actor.stagger_remaining)
        self.actor.last_event = "interrupted"
        return True

    def update(
        self,
        dt,
        *,
        player_position,
        ground_fn,
        damage_player,
        in_arena,
        rasterizer=None,
    ):
        events = []
        if not self.actor.alive:
            return events
        dt = max(0.0, min(float(dt), 0.08))
        if self.actor.time_lock_remaining > 0.0:
            self.actor.time_lock_remaining = max(
                0.0,
                self.actor.time_lock_remaining - dt,
            )
            return events
        self._apply_motion(rasterizer)
        self.flash = max(0.0, self.flash - dt)
        if self.actor.vector_control_remaining > 0.0:
            self.actor.vector_control_remaining = max(
                0.0,
                self.actor.vector_control_remaining - dt,
            )
            if self.actor.vector_control_remaining <= 0.0:
                self.actor.vector_mode = ""
                self.actor.vector_strength = 0.0
        if self.actor.freeze_remaining > 0.0:
            self.actor.freeze_remaining = max(
                0.0,
                self.actor.freeze_remaining - dt,
            )
            if self.actor.freeze_remaining <= 0.0:
                self.actor.vector_mode = ""
                self.actor.vector_strength = 0.0
            if self.actor.last_event == "interrupted":
                events.append("The core charge collapses in golden chains.")
            return events
        if self.actor.stagger_remaining > 0.0:
            self.actor.stagger_remaining = max(
                0.0,
                self.actor.stagger_remaining - dt,
            )
            if self.actor.stagger_remaining <= 0.0:
                self.actor.poise = self.actor.max_poise
                events.append("The colossus regains its footing.")
            return events
        if not self.challenge_active or not in_arena:
            return events

        self.combat_elapsed += dt
        px, py, pz = player_position
        if self.warning is not None:
            warning = self.warning
            age = min(warning.duration, warning.age + dt)
            self.warning = BossWarning(
                warning.kind,
                warning.origin,
                warning.direction,
                warning.radius,
                warning.duration,
                age,
                warning.gate,
                warning.gate_radius,
            )
            if age >= warning.duration:
                hit, message = self._resolve_warning(
                    warning,
                    player_position,
                    ground_fn,
                )
                if hit:
                    damage_player(
                        self._attack_damage(warning.kind),
                        warning.origin,
                    )
                if message:
                    events.append(message)
                self.warning = None
                self.attack_cooldown = (
                    0.9 if self.phase == 2 else 1.45
                )

        if self.charging_core:
            self.charge_timer = max(0.0, self.charge_timer - dt)
            if self.charge_timer <= 0.0:
                self.charging_core = False
                self.warning = BossWarning(
                    kind="core-burst",
                    origin=self.actor.center(),
                    direction=(0.0, 0.0, 0.0),
                    radius=ARENA_RADIUS * 0.66,
                    duration=1.15,
                )
                events.append("The exposed core detonates.")

        for wave in list(self.shockwaves):
            previous = wave.radius
            wave.radius = min(
                wave.max_radius,
                wave.radius + wave.speed * dt,
            )
            distance = math.hypot(px - wave.center[0], pz - wave.center[1])
            if (
                not wave.hit_player
                and previous - 0.7 <= distance <= wave.radius + 0.7
            ):
                jump_height = py - ground_fn(px, pz)
                if jump_height < 0.92:
                    wave.hit_player = True
                    damage_player(18.0, (wave.center[0], 0.0, wave.center[1]))
                    events.append("The quake ring breaks your guard.")
            if wave.radius >= wave.max_radius:
                self.shockwaves.remove(wave)

        self.attack_cooldown = max(0.0, self.attack_cooldown - dt)
        if (
            self.warning is None
            and not self.charging_core
            and self.attack_cooldown <= 0.0
        ):
            if self.actor.hp <= self.actor.max_hp * 0.30:
                self.charging_core = True
                self.charge_timer = 4.0
                events.append("CORE CONVERGES — bind the colossus!")
            else:
                self._choose_attack(player_position)

        return events

    def _apply_motion(self, rasterizer):
        if rasterizer is None:
            return
        indexes = np.asarray(self.actor.glyph_indexes, dtype=np.intp)
        if not len(indexes):
            return
        breathe = 0.05 * math.sin(self.combat_elapsed * 1.8)
        positions = rasterizer.positions[indexes]
        scale = self.actor.size - 1.0
        rasterizer.offsets[indexes, 0] = (
            (positions[:, 0] - self.actor.anchor[0]) * scale
        )
        rasterizer.offsets[indexes, 1] = (
            breathe + (positions[:, 1] - self.actor.base_y) * scale
        )
        rasterizer.offsets[indexes, 2] = (
            (positions[:, 2] - self.actor.anchor[1]) * scale
        )
        if self.actor.vector_mode == "bind":
            center = np.asarray(self.actor.center(), dtype=np.float32)
            world_positions = positions + rasterizer.offsets[indexes]
            rasterizer.offsets[indexes] += (
                center[None, :] - world_positions
            ) * self.actor.vector_strength
        elif self.actor.vector_mode in ("attract", "attract_bind"):
            center = np.asarray(self.actor.vector_anchor, dtype=np.float32)
            world_positions = positions + rasterizer.offsets[indexes]
            rasterizer.offsets[indexes] += (
                center[None, :] - world_positions
            ) * self.actor.vector_strength
        for plate in self.actor.armor:
            if not plate.destroyed:
                continue
            plate_indexes = np.asarray(plate.glyph_indexes, dtype=np.intp)
            rasterizer.offsets[plate_indexes, 1] = -2.2
            rasterizer.offsets[plate_indexes, 0] = (
                2.4 if plate_indexes[0] % 2 else -2.4
            )

    def _choose_attack(self, player_position):
        cx, _cy, cz = self.actor.center()
        px, _py, pz = player_position
        distance = math.hypot(px - cx, pz - cz)
        roll = self.rng.random()
        if distance < 9.5 and roll < 0.72:
            direction = _normalize((px - cx, 0.0, pz - cz))
            self.warning = BossWarning(
                "sweep",
                self.actor.center(),
                direction,
                radius=10.5,
                duration=0.82 if self.phase == 2 else 1.05,
            )
        elif roll < 0.48:
            self.warning = BossWarning(
                "quake",
                (cx, self.actor.base_y, cz),
                (0.0, 0.0, 0.0),
                radius=22.0,
                duration=0.95,
            )
        else:
            self.warning = BossWarning(
                "rocks",
                self.actor.center(),
                (0.0, 0.0, 0.0),
                radius=3.2,
                duration=1.15 if self.phase == 2 else 1.38,
                gate=(px, pz),
                gate_radius=3.2,
            )

    def _attack_damage(self, kind):
        damage = {
            "sweep": 24.0,
            "quake": 18.0,
            "rocks": 20.0,
            "core-burst": 42.0,
        }.get(kind, 16.0)
        return damage * (1.16 if self.phase == 2 else 1.0)

    def _resolve_warning(self, warning, player_position, ground_fn):
        px, py, pz = player_position
        ox, _oy, oz = warning.origin
        if warning.kind == "sweep":
            dx, dz = px - ox, pz - oz
            distance = math.hypot(dx, dz)
            if distance > warning.radius:
                return False, ""
            if distance > 1e-6:
                dot = (
                    dx / distance * warning.direction[0]
                    + dz / distance * warning.direction[2]
                )
                if dot < math.cos(math.radians(58.0)):
                    return False, ""
            return True, "The stone arm tears across the arena."
        if warning.kind == "quake":
            jump_height = py - ground_fn(px, pz)
            if jump_height >= 0.92:
                return False, "You clear the first quake."
            self.shockwaves.append(Shockwave(
                center=(warning.origin[0], warning.origin[2]),
            ))
            return False, "The arena floor buckles outward."
        if warning.kind == "rocks":
            gx, gz = warning.gate
            if math.hypot(px - gx, pz - gz) <= warning.gate_radius:
                return True, "The falling stones strike true."
            return False, "Falling stones miss the marked ground."
        if warning.kind == "core-burst":
            distance = math.hypot(px - ox, pz - oz)
            return (
                distance <= warning.radius,
                "The core burst floods the stone ring.",
            )
        return False, ""

    def destroy_or_chip_armor(self, hit_point):
        intact = [
            (index, plate)
            for index, plate in enumerate(self.actor.armor)
            if not plate.destroyed
        ]
        if not intact:
            return []
        centers = {
            0: "boss-armor-heart",
            1: "boss-armor-left",
            2: "boss-armor-right",
        }
        chosen = min(
            intact,
            key=lambda item: abs(hit_point[0] - self.actor.center()[0])
            + (0 if item[1].identifier == centers[0] else 1.5),
        )[0]
        destroyed = self.actor.destroy_armor({chosen})
        if self.actor.phase == 2:
            return destroyed
        return destroyed

    def _sync_visibility(self, rasterizer):
        if rasterizer is None:
            return
        indexes = list(self.actor.glyph_indexes)
        visible = self.actor.roster_visible and self.actor.alive
        rasterizer.active[indexes] = visible
        if self.actor.core_indexes:
            core_visible = (
                visible
                and self.actor.phase == 2
                and all(plate.destroyed for plate in self.actor.armor)
            )
            rasterizer.active[list(self.actor.core_indexes)] = core_visible


def _add_ellipsoid(
    builder,
    center,
    radii,
    *,
    part,
    color,
    char,
    latitude_steps,
    longitude_steps,
):
    cx, cy, cz = center
    rx, ry, rz = radii
    for latitude in range(latitude_steps):
        phi = math.pi * (latitude + 0.5) / latitude_steps
        for longitude in range(longitude_steps):
            theta = math.tau * (
                longitude + (0.5 if latitude % 2 else 0.0)
            ) / longitude_steps
            normal = _normalize((
                math.sin(phi) * math.cos(theta) / max(rx, 0.01),
                math.cos(phi) / max(ry, 0.01),
                math.sin(phi) * math.sin(theta) / max(rz, 0.01),
            ))
            builder.add(
                (
                    cx + rx * math.sin(phi) * math.cos(theta),
                    cy + ry * math.cos(phi),
                    cz + rz * math.sin(phi) * math.sin(theta),
                ),
                normal,
                char,
                color,
                part,
            )


def add_colossus(builder, ground_fn, x=ARENA_CENTER[0], z=ARENA_CENTER[1]):
    start = len(builder.glyphs)
    base = ground_fn(x, z)
    part_indexes = defaultdict(list)

    def add(position, normal, char, color, part):
        index = len(builder.glyphs)
        builder.add(position, normal, char, color, part)
        part_indexes[part].append(index)

    def ellipsoid(spec):
        cx, cy, cz, rx, ry, rz, part, char, color, lat, lon = spec
        for latitude in range(lat):
            phi = math.pi * (latitude + 0.5) / lat
            for longitude in range(lon):
                theta = math.tau * (
                    longitude + (0.5 if latitude % 2 else 0.0)
                ) / lon
                normal = _normalize((
                    math.sin(phi) * math.cos(theta) / rx,
                    math.cos(phi) / ry,
                    math.sin(phi) * math.sin(theta) / rz,
                ))
                add(
                    (
                        x + cx + rx * math.sin(phi) * math.cos(theta),
                        base + cy + ry * math.cos(phi),
                        z + cz + rz * math.sin(phi) * math.sin(theta),
                    ),
                    normal,
                    char,
                    color,
                    part,
                )

    # Core mass and silhouette.
    ellipsoid((0.0, 9.2, 0.0, 4.6, 6.3, 3.8, "boss-torso", "▓", "#555950", 10, 36))
    ellipsoid((0.0, 13.6, 0.1, 4.6, 2.1, 3.3, "boss-chest", "▒", "#67685b", 7, 30))
    ellipsoid((0.0, 4.5, 0.0, 3.6, 2.8, 3.0, "boss-pelvis", "▓", "#4c504a", 6, 28))
    ellipsoid((0.0, 15.9, 0.7, 1.65, 1.45, 1.45, "boss-head", "◆", "#747367", 5, 16))
    ellipsoid((0.0, 8.2, 3.55, 1.25, 1.55, 0.65, "boss-core", "*", "#ff9d42", 7, 22))

    # Heavy shoulders and long asymmetric arms.
    for side, suffix in ((-1.0, "left"), (1.0, "right")):
        ellipsoid((
            side * 4.4, 13.1, 0.2, 2.25, 2.0, 2.1,
            f"boss-shoulder-{suffix}", "▓", "#62655b", 5, 20,
        ))
        ellipsoid((
            side * 5.7, 10.0, 0.45, 1.55, 3.1, 1.55,
            f"boss-upper-arm-{suffix}", "▓", "#565a52", 6, 18,
        ))
        ellipsoid((
            side * 6.7, 5.8, 1.5, 1.35, 2.8, 1.45,
            f"boss-forearm-{suffix}", "▒", "#4e544d", 6, 16,
        ))
        ellipsoid((
            side * 7.0, 2.1, 2.2, 1.65, 1.15, 1.8,
            f"boss-fist-{suffix}", "▓", "#656258", 4, 14,
        ))
        ellipsoid((
            side * 2.1, 2.5, 0.0, 1.65, 2.9, 1.7,
            f"boss-thigh-{suffix}", "▓", "#4e534d", 7, 18,
        ))
        ellipsoid((
            side * 2.3, -2.5, 0.7, 1.45, 2.7, 1.55,
            f"boss-shin-{suffix}", "▒", "#464d48", 6, 16,
        ))
        ellipsoid((
            side * 2.5, -4.9, 1.5, 1.8, 0.75, 2.3,
            f"boss-foot-{suffix}", "=", "#55554e", 3, 12,
        ))

    # Three separately addressable armor shells.
    armor_specs = (
        ("boss-armor-heart", 0.0, -0.4, 4.25),
        ("boss-armor-left", -2.5, 0.45, 3.5),
        ("boss-armor-right", 2.5, 0.45, 3.5),
    )
    plates = []
    for identifier, ox, oz, radius in armor_specs:
        plate_start = len(builder.glyphs)
        for row in range(10):
            phi = math.radians(22.0 + row * 12.0)
            for column in range(11):
                theta = math.radians(-32.0 + column * 6.4)
                px = x + ox + radius * math.cos(phi) * math.sin(theta)
                py = base + 9.0 + radius * math.sin(phi) * 1.15
                pz = z + oz + radius * math.cos(phi) * math.cos(theta)
                normal = _normalize((px - x - ox, py - base - 9.0, pz - z - oz))
                edge = row in (0, 9) or column in (0, 10)
                add(
                    (px, py, pz),
                    normal,
                    "#" if edge else "▓",
                    "#77725f" if edge else "#686856",
                    identifier,
                )
        plates.append(ArmorPlate(
            identifier,
            tuple(range(plate_start, len(builder.glyphs))),
        ))

    # Moss, fissures and crown fragments break the large rocky silhouette.
    rng = random.Random(99173)
    for _ in range(150):
        phi = rng.uniform(0.2, math.pi - 0.2)
        theta = rng.uniform(0.0, math.tau)
        add(
            (
                x + 4.75 * math.sin(phi) * math.cos(theta),
                base + 9.2 + 6.4 * math.cos(phi),
                z + 3.9 * math.sin(phi) * math.sin(theta),
            ),
            (math.sin(phi) * math.cos(theta), math.cos(phi), math.sin(phi) * math.sin(theta)),
            "," if rng.random() < 0.62 else "'",
            "#476b43" if rng.random() < 0.7 else "#789252",
            "boss-moss",
        )
    for strand in range(12):
        angle = math.tau * strand / 12.0
        for level in range(16):
            ratio = level / 15.0
            add(
                (
                    x + (2.5 + ratio * 1.5) * math.cos(angle + ratio * 0.5),
                    base + 13.8 - ratio * 9.7,
                    z + 3.85 + 0.18 * math.sin(level),
                ),
                (math.cos(angle), 0.0, math.sin(angle)),
                "\\" if level % 2 else "/",
                "#d77c4a" if level % 3 else "#ffb35f",
                "boss-crack",
            )
    for horn_side in (-1.0, 1.0):
        for level in range(8):
            add(
                (
                    x + horn_side * (0.85 + level * 0.22),
                    base + 16.0 + level * 0.18,
                    z + 0.7 + level * 0.08,
                ),
                (horn_side, 0.3, 0.2),
                "/" if horn_side > 0 else "\\",
                "#8b8774",
                "boss-crown",
            )

    glyph_indexes = tuple(range(start, len(builder.glyphs)))
    center_height = 8.6
    upper_cut = base + 9.0
    upper = tuple(
        index
        for index in glyph_indexes
        if builder.glyphs[index].position[1] >= upper_cut
    )
    lower = tuple(
        index
        for index in glyph_indexes
        if builder.glyphs[index].position[1] < upper_cut
    )
    actor = MonsterActor(
        identifier="sunfall-colossus",
        preset="colossus",
        anchor=(x, z),
        glyph_indexes=glyph_indexes,
        base_y=base,
        max_hp=BOSS_MAX_HP,
        hp=BOSS_MAX_HP,
        speed=1.0,
        size=1.0,
        max_poise=BOSS_MAX_POISE,
        poise=BOSS_MAX_POISE,
        armor=tuple(plates),
        core_indexes=tuple(part_indexes["boss-core"]),
        center_height=center_height,
        upper_glyphs=upper,
        lower_glyphs=lower,
        part_glyphs={key: tuple(value) for key, value in part_indexes.items()},
    )
    builder.colliders.append(BossCollider(x, z, 3.8))
    return actor


def add_thrall(
    builder,
    ground_fn,
    x,
    z,
    *,
    identifier,
    roster_visible=True,
):
    start = len(builder.glyphs)
    base = ground_fn(x, z)

    def ellipsoid(cx, cy, cz, rx, ry, rz, part, char, color):
        for latitude in range(1, 6):
            phi = math.pi * latitude / 6.0
            for longitude in range(12):
                theta = math.tau * longitude / 12.0
                builder.add(
                    (
                        x + cx + rx * math.sin(phi) * math.cos(theta),
                        base + cy + ry * math.cos(phi),
                        z + cz + rz * math.sin(phi) * math.sin(theta),
                    ),
                    _normalize((
                        math.sin(phi) * math.cos(theta) / rx,
                        math.cos(phi) / ry,
                        math.sin(phi) * math.sin(theta) / rz,
                    )),
                    char,
                    color,
                    part,
                )

    ellipsoid(0.0, 0.92, 0.0, 0.8, 0.62, 0.64, "mist-thrall-body", "▒", "#665875")
    ellipsoid(0.72, 1.35, 0.0, 0.48, 0.5, 0.5, "mist-thrall-head", "▓", "#8b789d")
    for side in (-0.42, 0.42):
        for level in range(4):
            builder.add(
                (x + side, base + 0.08 + level * 0.2, z),
                (0.0, 0.0, 1.0),
                "|",
                "#4b405a",
                "mist-thrall-leg",
            )
    indexes = tuple(range(start, len(builder.glyphs)))
    upper_cut = base + 0.95
    return MonsterActor(
        identifier=identifier,
        preset="thrall",
        anchor=(x, z),
        glyph_indexes=indexes,
        base_y=base,
        max_hp=24.0,
        hp=24.0,
        speed=1.25,
        size=1.0,
        move_axis=(0.0, 1.0),
        move_span=2.2,
        roster_visible=roster_visible,
        center_height=1.0,
        upper_glyphs=tuple(
            index
            for index in indexes
            if builder.glyphs[index].position[1] > upper_cut
        ),
        lower_glyphs=tuple(
            index
            for index in indexes
            if builder.glyphs[index].position[1] <= upper_cut
        ),
        part_glyphs={
            part: tuple(
                index
                for index in indexes
                if builder.glyphs[index].part == part
            )
            for part in {
                builder.glyphs[index].part
                for index in indexes
            }
        },
    )


def add_arena(builder, ground_fn, center=ARENA_CENTER, radius=ARENA_RADIUS):
    cx, cz = center
    gate_angle = math.pi * 0.5

    # Rune floor and concentric battle boundary.
    for ring_radius, count, char in (
        (radius - 1.2, 96, "="),
        (radius * 0.72, 64, "."),
        (radius * 0.33, 42, "·"),
    ):
        for index in range(count):
            angle = math.tau * index / count
            x = cx + ring_radius * math.cos(angle)
            z = cz + ring_radius * math.sin(angle)
            builder.add(
                (x, ground_fn(x, z) + 0.08, z),
                (0.0, 1.0, 0.0),
                char,
                "#766e58" if index % 4 else "#d1a354",
                "arena-rune",
            )

    randomizer = random.Random(20261207)
    for index in range(28):
        angle = math.tau * index / 28.0
        delta = abs((angle - gate_angle + math.pi) % math.tau - math.pi)
        if delta < math.radians(9.5):
            continue
        px = cx + radius * math.cos(angle)
        pz = cz + radius * math.sin(angle)
        pillar_base = ground_fn(px, pz)
        height = randomizer.uniform(2.8, 7.6)
        broken = randomizer.random() < 0.52
        for level in range(6):
            ratio = level / 5.0
            builder.add(
                (
                    px + math.sin(level * 1.7 + index) * 0.16,
                    pillar_base + height * ratio,
                    pz + math.cos(level * 1.3 + index) * 0.16,
                ),
                _normalize((math.cos(angle), 0.0, math.sin(angle))),
                "|" if not broken else "\\" if level > 3 else "|",
                "#5d5d56" if level < 4 else "#83806f",
                "arena-pillar",
            )
    gate_x = cx + radius * math.cos(gate_angle)
    gate_z = cz + radius * math.sin(gate_angle)
    gate_base = ground_fn(gate_x, gate_z)
    for side in (-1.0, 1.0):
        tx = gate_x + side * 3.2
        tz = gate_z
        for level in range(8):
            builder.add(
                (
                    tx,
                    gate_base + level * 0.85,
                    tz,
                ),
                (0.0, 0.0, 1.0),
                "|",
                "#7b5a43",
                "arena-gate",
            )
    monument_x = gate_x - 5.2
    monument_z = gate_z + 1.5
    monument_base = ground_fn(monument_x, monument_z)
    for level in range(7):
        for width in range(-1, 2):
            builder.add(
                (
                    monument_x + width * 0.38,
                    monument_base + level * 0.55,
                    monument_z,
                ),
                (0.0, 0.0, 1.0),
                "|" if level < 5 else "=",
                "#777060" if width else "#a78d62",
                "arena-monument",
            )
    for width in range(-3, 4):
        builder.add(
            (monument_x + width * 0.42, monument_base + 3.95, monument_z),
            (0.0, 1.0, 0.0),
            "◆" if width == 0 else "=",
            "#d5aa62",
            "arena-monument",
        )
    collider = ArenaRingCollider(
        x=cx,
        z=cz,
        radius=radius,
        gate_angle=gate_angle,
    )
    builder.colliders.append(collider)
    return collider
