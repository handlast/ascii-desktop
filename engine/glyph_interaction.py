"""Sample approximate world-space contacts and let scene objects react."""

from itertools import product
import math

from glyph_scene_io import prepare_source


FORMAT = "glyph-contact/1"
_NEIGHBORS = tuple(product((-1, 0, 1), repeat=3))


def _radius(value):
    if type(value) not in (int, float) or not 0.000001 <= value <= 10000:
        raise ValueError("碰撞半径必须为 0.000001–10000 个世界字符单位")
    return float(value)


def _bucket_key(point, cell_size):
    return tuple(math.floor(component / cell_size) for component in point)


def _buckets(samples, cell_size):
    result = {}
    for index, label, point in samples:
        result.setdefault(_bucket_key(point, cell_size), []).append((index, label, point))
    return result


def _world_bounds(samples, radius):
    axes = tuple(zip(*(point for _index, _label, point in samples)))
    return tuple((min(axis) - radius, max(axis) + radius) for axis in axes)


def _overlaps(bounds_a, bounds_b):
    (ax0, ax1), (ay0, ay1), (az0, az1) = bounds_a
    (bx0, bx1), (by0, by1), (bz0, bz1) = bounds_b
    return (ax0 <= bx1 and bx0 <= ax1 and ay0 <= by1 and by0 <= ay1
            and az0 <= bz1 and bz0 <= az1)


def _candidate_pairs(bounds):
    """Sweep AABBs along X, then verify Y/Z; sort output for stable event order."""
    order = sorted(bounds, key=lambda entity: (bounds[entity][0][0], entity))
    result = []
    for i, a in enumerate(order):
        x_max = bounds[a][0][1]
        for j in range(i + 1, len(order)):
            b = order[j]
            if bounds[b][0][0] > x_max:
                break
            if _overlaps(bounds[a], bounds[b]):
                result.append(tuple(sorted((a, b))))
    return sorted(result)


def _part_contacts(samples, grid, cell_size, contact_dist):
    contacts = {}
    threshold = contact_dist * contact_dist
    for idx, label, xyz in samples:
        cell = _bucket_key(xyz, cell_size)
        for ox, oy, oz in _NEIGHBORS:
            for other, label_b, xyz_b in grid.get((cell[0] + ox, cell[1] + oy, cell[2] + oz), ()):
                key = (label, label_b)
                if key in contacts:
                    continue
                dist_sq = sum((a - b) ** 2 for a, b in zip(xyz, xyz_b))
                if dist_sq <= threshold:
                    contacts[key] = {
                        "parts": [label, label_b], "glyph_indices": [idx, other],
                        "witness_center_distance": math.sqrt(dist_sq),
                        "world_contact_xyz": [(a + b) / 2 for a, b in zip(xyz, xyz_b)],
                    }
    return list(contacts.values())


class PreparedContacts:
    """Decode scene geometry once for subsequent discrete contact samples."""

    def __init__(self, source, *, radius=0.75, radii=None, include_cross_occlusions=True):
        self._ids = tuple(sorted(item["id"] for item in source["entities"]))
        default_radius = _radius(radius)
        if radii is None:
            radii = {}
        if not isinstance(radii, dict) or radii.keys() - set(self._ids):
            raise ValueError("碰撞半径的覆盖项必须使用有效实体 ID")
        self._sizes = {entity: _radius(radii.get(entity, default_radius)) for entity in self._ids}
        self._cell_size = 4 * max(self._sizes.values(), default=default_radius)
        self._source = prepare_source(source)
        self._include_cross_occlusions = include_cross_occlusions

    def sample(self, timestamp, *, base_pose_overrides=None):
        """Return contact report and render from the same sampled pose.

        Each collision volume is a union of fixed-world-radius balls centered
        on deformed glyphs, including occluded and offscreen points. Balls are
        not a fitted solid mesh and are never screen splats.
        """
        if type(timestamp) not in (int, float) or not math.isfinite(timestamp):
            raise ValueError("碰撞取样时间必须有限")
        samples = {entity: [] for entity in self._ids}

        def collect(entity, index, point):
            if any(not math.isfinite(value) or abs(value) > 1e12 for value in point):
                raise ValueError("碰撞采样坐标必须有限且绝对值不超过 1e12")
            samples[entity.identifier].append((index, entity.glyphs[index].part or None, point))

        frame = self._source.render(
            timestamp, on_world_glyph=collect,
            include_cross_occlusions=self._include_cross_occlusions,
            base_pose_overrides=base_pose_overrides,
        )
        bounds = {entity: _world_bounds(group, self._sizes[entity])
                  for entity, group in samples.items() if group}
        grids = {}
        pairs = []
        candidates = _candidate_pairs(bounds)
        for a, b in candidates:
            if b not in grids:
                grids[b] = _buckets(samples[b], self._cell_size)
            parts = _part_contacts(samples[a], grids[b], self._cell_size,
                                   self._sizes[a] + self._sizes[b])
            if parts:
                pairs.append({"entities": [a, b], "witnesses_by_part_pair": parts})
        return ({
            "format": FORMAT, "timestamp_seconds": timestamp,
            "approximation": "union_of_balls_at_deformed_glyph_centers",
            "units": "world_glyph_units",
            "radii": dict(self._sizes), "contacts": pairs,
            "broad_phase": {"candidates": len(candidates),
                            "all_entity_pairs": len(bounds) * (len(bounds) - 1) // 2},
            "reading_contract": (
                "A padded 3D bounding box only rejects distant pairs. Samples are contacts when their "
                "3D center distance is at most their two radii combined. Witnesses are deterministic "
                "examples, not a closest point or a physics impulse. Radii stay fixed in world space "
                "while centers move and deform. The check is discrete and can miss between samples."
            ),
        }, frame)


def sample_contacts(source, timestamp, *, radius=0.75, radii=None):
    """One-shot contact check; use PreparedContacts for repeated samples."""
    return PreparedContacts(source, radius=radius, radii=radii).sample(timestamp)


class ContactTracker:
    """Classify per-entity pair events across increasing sample timestamps."""

    def __init__(self):
        self._previous = set()
        self._time = None

    def update(self, report):
        timestamp = report["timestamp_seconds"]
        if self._time is not None and timestamp <= self._time:
            raise ValueError("碰撞事件的取样时间必须严格递增")
        points = {
            tuple(sorted(pair["entities"])):
                pair["witnesses_by_part_pair"][0]["world_contact_xyz"]
            for pair in report["contacts"]
        }
        current = set(points)
        events = [
            {"type": event, "entities": list(pair), "timestamp_seconds": timestamp,
             **({"world_contact_xyz": list(points[pair])} if pair in points else {})}
            for event, subset in (
                ("enter", current - self._previous),
                ("stay", current & self._previous),
                ("exit", self._previous - current),
            )
            for pair in sorted(subset)
        ]
        self._time, self._previous = timestamp, current
        return events


def indicator_frame(frame, report, sensor, target, *, idle="o", active="!"):
    """A sensor responds to contact by changing its displayed glyph, not its pose."""
    if sensor == target or {sensor, target} - report["radii"].keys():
        raise ValueError("传感器和目标必须是不同的已知实体")
    if any(not isinstance(g, str) or len(g) != 1 or not g.isprintable() or g.isspace()
           for g in (idle, active)):
        raise ValueError("指示符必须是一个非空白字符")
    contact = any({sensor, target} == set(pair["entities"]) for pair in report["contacts"])
    symbol = active if contact else idle
    rows = [list(row) for row in frame["ascii"]]
    for cell in frame["trace"]:
        if cell["entity"] == sensor:
            rows[cell["y"]][cell["x"]] = symbol
    return {
        "sensor_id": sensor, "target_id": target, "active": contact,
        "indicator_glyph": symbol, "ascii": ["".join(row) for row in rows],
    }
