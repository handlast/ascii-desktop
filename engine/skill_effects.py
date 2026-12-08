"""Data-driven skill commands and effect resolution for Sunfall Vale."""

from __future__ import annotations

import math
from dataclasses import dataclass, field


SKILL_SPEC_FORMAT = "skill-spec/1"
EFFECT_CHANNELS = frozenset({
    "hp_damage",
    "poise_damage",
    "control",
    "buff",
    "terrain",
    "movement",
    "summon",
})
VECTOR_CONTROL_MODES = frozenset({"slice", "bind", "attract", "attract_bind"})
DESTRUCTION_MODES = frozenset({"erase", "blast", "uproot", "shred"})


@dataclass(frozen=True)
class DestructionSpec:
    """Declare the bounded environment response of one skill."""

    mode: str
    radius_scale: float = 1.0
    max_radius: float = 11.0
    strength_scale: float = 1.0

    def __post_init__(self):
        if self.mode not in DESTRUCTION_MODES:
            raise ValueError(f"unknown destruction mode: {self.mode!r}")
        for value in (
            self.radius_scale,
            self.max_radius,
            self.strength_scale,
        ):
            if not math.isfinite(float(value)) or value <= 0.0:
                raise ValueError("destruction scales must be finite and positive")


@dataclass(frozen=True)
class VectorControlSpec:
    mode: str
    strength: float
    mass_limit: float | None = None

    def __post_init__(self):
        if self.mode not in VECTOR_CONTROL_MODES:
            raise ValueError(f"unknown vector control mode: {self.mode!r}")
        if not math.isfinite(float(self.strength)) or self.strength <= 0.0:
            raise ValueError("vector control strength must be positive")
        if self.mass_limit is not None and self.mass_limit <= 0.0:
            raise ValueError("vector control mass limit must be positive")


@dataclass(frozen=True)
class SkillSpec:
    identifier: str
    channels: tuple[str, ...]
    hp_damage: float = 0.0
    poise_damage: float = 0.0
    control_seconds: float = 0.0
    vector_control: VectorControlSpec | None = None
    destruction: DestructionSpec | None = None

    def __post_init__(self):
        if self.identifier != "skill-spec/1":
            raise ValueError("unsupported skill specification")
        if not self.channels:
            raise ValueError("a skill must declare at least one effect channel")
        unknown = set(self.channels) - EFFECT_CHANNELS
        if unknown:
            raise ValueError(f"unknown effect channels: {sorted(unknown)}")
        if len(set(self.channels)) != len(self.channels):
            raise ValueError("effect channels must be unique")
        for value in (self.hp_damage, self.poise_damage, self.control_seconds):
            if not math.isfinite(float(value)) or value < 0.0:
                raise ValueError("skill amounts must be finite and non-negative")
        if self.vector_control is None:
            raise ValueError("every skill must declare vector control")
        if self.destruction is not None and "terrain" not in self.channels:
            raise ValueError(
                "skills with destruction must declare the terrain channel"
            )


SPATIAL_SLASH = SkillSpec(
    identifier=SKILL_SPEC_FORMAT,
    channels=("hp_damage", "poise_damage", "terrain"),
    hp_damage=90.0,
    poise_damage=42.0,
    vector_control=VectorControlSpec("slice", 1.0),
)
GOLDEN_CHAIN = SkillSpec(
    identifier=SKILL_SPEC_FORMAT,
    channels=("control", "poise_damage"),
    poise_damage=55.0,
    control_seconds=6.0,
    vector_control=VectorControlSpec("bind", 0.075),
)
BLACK_HOLE = SkillSpec(
    identifier=SKILL_SPEC_FORMAT,
    channels=("movement", "terrain"),
    vector_control=VectorControlSpec(
        "attract",
        strength=0.36,
        mass_limit=1200.0,
    ),
    destruction=DestructionSpec(
        "uproot",
        radius_scale=9.0 / 13.0,
        max_radius=9.0,
    ),
)


def vector_mass(glyph_count, average_coverage=1.0):
    """Mass is the actual character-vector quantity, not the actor's world scale."""
    if glyph_count < 0 or average_coverage < 0.0:
        raise ValueError("vector mass inputs must be non-negative")
    return float(glyph_count) * float(average_coverage)


@dataclass(frozen=True)
class VectorPullResult:
    applied: bool
    mass: float
    capacity: float | None
    offsets: tuple[tuple[float, float, float], ...]
    reason: str


def attract_all_vectors(points, center, glyph_count, spec=BLACK_HOLE.vector_control):
    """Pull every vector toward one point, or reject the whole body as too heavy."""
    if spec.mode != "attract":
        raise ValueError("attract_all_vectors requires an attract vector control")
    mass = vector_mass(glyph_count)
    if spec.mass_limit is not None and mass > spec.mass_limit:
        return VectorPullResult(
            applied=False,
            mass=mass,
            capacity=spec.mass_limit,
            offsets=tuple((0.0, 0.0, 0.0) for _ in points),
            reason="too-heavy",
        )
    occupancy = (
        0.0
        if spec.mass_limit is None
        else min(0.92, mass / spec.mass_limit * 0.92)
    )
    factor = spec.strength * (1.0 - occupancy)
    offsets = tuple(
        tuple(
            (float(center[index]) - float(point[index])) * factor
            for index in range(3)
        )
        for point in points
    )
    return VectorPullResult(
        applied=True,
        mass=mass,
        capacity=spec.mass_limit,
        offsets=offsets,
        reason="attracted",
    )


@dataclass(frozen=True)
class SkillCommand:
    """A renderer-independent instruction emitted by one skill cast."""

    cast_id: str
    target_id: str
    channel: str
    amount: float = 0.0
    source: str = ""
    payload: tuple[tuple[str, object], ...] = ()

    def __post_init__(self):
        if not self.cast_id or not self.target_id:
            raise ValueError("skill commands require cast and target identifiers")
        if self.channel not in EFFECT_CHANNELS:
            raise ValueError(f"unknown effect channel: {self.channel!r}")
        if not math.isfinite(float(self.amount)):
            raise ValueError("skill command amount must be finite")

    def get(self, key, default=None):
        return dict(self.payload).get(key, default)


@dataclass(frozen=True)
class BuffModifier:
    identifier: str
    hp_multiplier: float = 1.0
    poise_multiplier: float = 1.0
    defense_multiplier: float = 1.0
    speed_multiplier: float = 1.0
    duration: float = 0.0

    def __post_init__(self):
        for name in (
            "hp_multiplier",
            "poise_multiplier",
            "defense_multiplier",
            "speed_multiplier",
        ):
            value = float(getattr(self, name))
            if not math.isfinite(value) or value <= 0.0:
                raise ValueError(f"{name} must be finite and positive")


@dataclass
class EffectHit:
    target_id: str
    channel: str
    requested: float
    applied: float


@dataclass
class EffectResult:
    hits: list[EffectHit] = field(default_factory=list)
    skipped_duplicates: int = 0

def _buff_value(command):
    payload = dict(command.payload)
    return BuffModifier(
        identifier=str(payload.get("identifier", command.cast_id)),
        hp_multiplier=float(payload.get("hp_multiplier", 1.0)),
        poise_multiplier=float(payload.get("poise_multiplier", 1.0)),
        defense_multiplier=float(payload.get("defense_multiplier", 1.0)),
        speed_multiplier=float(payload.get("speed_multiplier", 1.0)),
        duration=float(payload.get("duration", command.amount)),
    )


class SkillEffectEngine:
    """Resolve channel commands once per target while preserving modifier order."""

    def __init__(self):
        self._seen: set[tuple[str, str, str]] = set()

    def reset(self):
        self._seen.clear()

    def apply(self, commands, targets) -> EffectResult:
        result = EffectResult()
        ordered = sorted(
            commands,
            key=lambda item: (
                item.channel != "buff",
                item.target_id,
                item.channel,
                item.source,
            ),
        )
        hp_multipliers = {identifier: 1.0 for identifier in targets}
        poise_multipliers = {identifier: 1.0 for identifier in targets}
        accepted = []
        for command in ordered:
            key = (command.cast_id, command.target_id, command.channel)
            if key in self._seen:
                result.skipped_duplicates += 1
                continue
            self._seen.add(key)
            accepted.append(command)
            if command.channel == "buff":
                modifier = _buff_value(command)
                hp_multipliers[command.target_id] *= modifier.hp_multiplier
                poise_multipliers[command.target_id] *= modifier.poise_multiplier

        # Products are commutative, so reversing independent buff commands
        # produces the same damage and poise result.
        for command in accepted:
            target = targets.get(command.target_id)
            if target is None:
                continue
            if command.channel == "buff":
                target.add_buff(_buff_value(command))
            elif command.channel == "hp_damage":
                applied = target.apply_hp_damage(
                    max(0.0, command.amount * hp_multipliers[command.target_id])
                )
                result.hits.append(EffectHit(
                    command.target_id,
                    command.channel,
                    command.amount,
                    applied,
                ))
            elif command.channel == "poise_damage":
                applied = target.apply_poise_damage(
                    max(0.0, command.amount * poise_multipliers[command.target_id])
                )
                result.hits.append(EffectHit(
                    command.target_id,
                    command.channel,
                    command.amount,
                    applied,
                ))
            elif command.channel == "control":
                applied = target.apply_control(
                    command.amount,
                    command.source,
                    dict(command.payload),
                )
                result.hits.append(EffectHit(
                    command.target_id,
                    command.channel,
                    command.amount,
                    applied,
                ))
        return result


@dataclass(frozen=True)
class SpatialCurve:
    """A renderer-independent polyline sampled from the press-time camera."""

    points: tuple[tuple[float, float, float], ...]
    segment_lengths: tuple[float, ...]
    path_distance: float

    def sample_segments(self):
        for start, end, length in zip(
            self.points,
            self.points[1:],
            self.segment_lengths,
        ):
            yield start, end, length


def _sub(left, right):
    return tuple(a - b for a, b in zip(left, right))


def _norm(vector):
    length = math.sqrt(sum(value * value for value in vector))
    if length <= 1e-12:
        return (0.0, 0.0, -1.0)
    return tuple(value / length for value in vector)


def _rotate_direction(forward, right, yaw_delta, pitch_delta):
    cosine = math.cos(yaw_delta)
    sine = math.sin(yaw_delta)
    yawed = (
        forward[0] * cosine + right[0] * sine,
        forward[1],
        forward[2] * cosine + right[2] * sine,
    )
    right_axis = _norm((
        yawed[1] * 0.0 - yawed[2] * 1.0,
        yawed[2] * 0.0 - yawed[0] * 0.0,
        yawed[0] * 1.0 - yawed[1] * 0.0,
    ))
    pitch_cosine = math.cos(pitch_delta)
    pitch_sine = math.sin(pitch_delta)
    cross = (
        right_axis[1] * yawed[2] - right_axis[2] * yawed[1],
        right_axis[2] * yawed[0] - right_axis[0] * yawed[2],
        right_axis[0] * yawed[1] - right_axis[1] * yawed[0],
    )
    projection = sum(a * b for a, b in zip(right_axis, yawed))
    rotated = (
        yawed[0] * pitch_cosine
        + cross[0] * pitch_sine
        + right_axis[0] * projection * (1.0 - pitch_cosine),
        yawed[1] * pitch_cosine
        + cross[1] * pitch_sine
        + right_axis[1] * projection * (1.0 - pitch_cosine),
        yawed[2] * pitch_cosine
        + cross[2] * pitch_sine
        + right_axis[2] * projection * (1.0 - pitch_cosine),
    )
    return _norm(rotated)


def _resample(points, target_distance):
    if len(points) < 2:
        points = (points[0], points[0])
    lengths = [
        math.dist(left, right)
        for left, right in zip(points, points[1:])
    ]
    total = sum(lengths)
    if total <= 1e-9:
        end = tuple(
            points[0][index] + (points[1][index] - points[0][index])
            for index in range(3)
        )
        direction = _norm(_sub(end, points[0]))
        end = tuple(
            points[0][index] + direction[index] * target_distance
            for index in range(3)
        )
        return (points[0], end), (target_distance,)
    sampled = [points[0]]
    for left, right, length in zip(points, points[1:], lengths):
        steps = max(1, int(math.ceil(length / 2.5)))
        for step in range(1, steps + 1):
            ratio = step / steps
            sampled.append(tuple(
                left[index] + (right[index] - left[index]) * ratio
                for index in range(3)
            ))
    resampled = [sampled[0]]
    remaining = target_distance
    for left, right in zip(sampled, sampled[1:]):
        segment = math.dist(left, right)
        if segment <= 0.0:
            continue
        take = min(remaining, segment)
        ratio = take / segment
        resampled.append(tuple(
            left[index] + (right[index] - left[index]) * ratio
            for index in range(3)
        ))
        remaining -= take
        if remaining <= 1e-9:
            break
    segments = tuple(
        math.dist(left, right)
        for left, right in zip(resampled, resampled[1:])
    )
    return tuple(resampled), segments


def build_spatial_curve(
    camera,
    gesture,
    pointer_distance,
    *,
    minimum=10.0,
    maximum=32.0,
):
    """Build a stable 3-D curve from the camera snapshot at mouse-down."""
    if minimum <= 0.0 or maximum < minimum:
        raise ValueError("invalid slash range")
    eye, forward, right, _up = camera.basis()
    samples = list(gesture or [(0.0, 0.0)])
    if len(samples) > 32:
        stride = (len(samples) - 1) / 31.0
        samples = [
            samples[int(round(index * stride))]
            for index in range(32)
        ]
    if len(samples) == 1:
        samples.append(samples[0])
    stretched = min(
        maximum,
        minimum + (maximum - minimum) * min(1.0, max(0.0, pointer_distance) / 180.0),
    )
    raw = [eye]
    point = eye
    step = stretched / len(samples)
    for yaw_delta, pitch_delta in samples:
        direction = _rotate_direction(
            forward,
            right,
            float(yaw_delta),
            float(pitch_delta),
        )
        point = tuple(
            point[index] + direction[index] * step
            for index in range(3)
        )
        raw.append(point)
    points, segment_lengths = _resample(raw, stretched)
    return SpatialCurve(
        points=points,
        segment_lengths=segment_lengths,
        path_distance=sum(segment_lengths),
    )
