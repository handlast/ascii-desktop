"""Numeric, language-model-readable shape encoding from posed glyph centers."""

import math

AXES = ("x", "y", "z")
FORMAT = "glyph-shape/1"


def _rounded(values):
    return [round(value, 5) for value in values]


def _bounds(points):
    axes = tuple(zip(*points))
    return tuple(min(axis) for axis in axes), tuple(max(axis) for axis in axes)


def _runs(indices):
    result = []
    for index in sorted(indices):
        if result and index == result[-1][1] + 1:
            result[-1][1] = index
        else:
            result.append([index, index])
    return result


def _projection(points, axes, low, cell_units, bins):
    horizontal, vertical = axes
    rows = [set() for _ in range(bins[vertical])]
    for point in points:
        x = min(bins[horizontal] - 1,
                math.floor((point[horizontal] - low[horizontal]) / cell_units))
        y = min(bins[vertical] - 1,
                math.floor((point[vertical] - low[vertical]) / cell_units))
        rows[y].add(x)
    return {
        "column_axis": AXES[horizontal], "row_axis": AXES[vertical],
        "columns": bins[horizontal], "rows_low_to_high": [_runs(row) for row in rows],
    }


def _profiles(points, axis, low, high):
    transverse = tuple(i for i in range(3) if i != axis)
    length = high[axis] - low[axis]
    count = 7 if length else 1
    slices = [[] for _ in range(count)]
    for point in points:
        cell = (min(count - 1, int((point[axis] - low[axis]) / length * count))
                if length else 0)
        slices[cell].append(point)
    return {
        "axis": AXES[axis], "transverse_axes": [AXES[i] for i in transverse],
        "equal_slices_low_to_high": [
            None if not sample else {
                "glyph_count": len(sample), "spans": _rounded(
                    max(point[i] for point in sample) - min(point[i] for point in sample)
                    for i in transverse),
            } for sample in slices
        ],
    }


def _geometry(index, item, grouped, resolution, anonymous):
    points = [point for vertices in grouped.values() for point in vertices]
    low, high = _bounds(points)
    extent = [hi - lo for lo, hi in zip(low, high)]
    longest = max(range(3), key=lambda i: extent[i])
    step = extent[longest] / resolution if extent[longest] else 1.0
    bins = [max(1, min(resolution, math.ceil(span / step))) for span in extent]
    parts = []
    if not anonymous:
        for label, vertices in grouped.items():
            part_low, part_high = _bounds(vertices)
            parts.append({
                "part": label, "glyph_count": len(vertices),
                "min_from_entity_min": _rounded(a - b for a, b in zip(part_low, low)),
                "max_from_entity_min": _rounded(a - b for a, b in zip(part_high, low)),
            })
    result = {
        "id": f"object-{index + 1}" if anonymous else item["id"],
        "glyph_count": len(points), "origin_xyz": _rounded(low), "extent_xyz": _rounded(extent),
        "bin_size_glyph_units": step,
        "projections": {
            name: _projection(points, axes, low, step, bins)
            for name, axes in (("xy", (0, 1)), ("xz", (0, 2)), ("yz", (1, 2)))
        },
        "long_axis_profile": _profiles(points, longest, low, high),
    }
    if not anonymous:
        result.update(name=item["name"], parts=parts)
    return result


def describe_source(source, timestamp, *, resolution=24, anonymous=False,
                    cell_shift=(0, 0), displayed_at=None):
    """Project native vectors before screen clipping. Never uses an image."""
    from glyph_scene_io import render_source

    if type(resolution) is not int or not 8 <= resolution <= 64:
        raise ValueError("形状网格分辨率必须为 8–64 的整数")
    if not math.isfinite(timestamp):
        raise ValueError("时间必须有限")
    dx, dy = cell_shift
    if type(dx) is not int or type(dy) is not int:
        raise ValueError("画面平移必须是整数格")
    dy_world = -dy * source["canvas"]["cell_aspect"]
    groups = {item["id"]: {} for item in source["entities"]}

    def collect(entity, index, world):
        group = None if anonymous else entity.glyphs[index].part or None
        if not all(math.isfinite(value) for value in world):
            raise ValueError("字符变形后坐标必须有限")
        # Use unshifted geometry for numeric encoding so an integer shift cannot
        # move points across a bin boundary through floating-point cancellation.
        groups[entity.identifier].setdefault(group, []).append(world)

    render_source(source, timestamp, on_world_glyph=collect)
    entities = []
    for index, item in enumerate(source["entities"]):
        geom = _geometry(index, item, groups[item["id"]], resolution, anonymous)
        if dx or dy:
            low, _ = _bounds([point for part in groups[item["id"]].values() for point in part])
            geom["origin_xyz"] = _rounded((low[0] + dx, low[1] + dy_world, low[2]))
        entities.append(geom)
    return {
        "format": FORMAT, "timestamp_seconds": timestamp if displayed_at is None else displayed_at,
        "projection_sample_seconds": timestamp, "cell_shift": [dx, dy],
        "anonymous": anonymous,
        "reading_contract": {
            "coordinates": "World space x right, y up, z toward viewer; horizontal column is one glyph unit.",
            "geometry": "Posed character sample centers, including occluded and off-screen glyphs. Not a screenshot.",
            "projections": "Each row contains inclusive zero-based occupied column runs [first,last]. Rows are ordered from low to high on row_axis. Empty row has no glyph samples. All views use the same bin size per entity.",
            "scaling": "Each axis starts at origin_xyz; use origin and bin size for approximate positions. The exact uppermost bound belongs to the last bin.",
            "profile": "Seven equal intervals along the longest global axis (one if degenerate). Spans are distances between extreme character centers on the two transverse axes, not solid cross-sections.",
            "limitations": "Summarized samples are not a solid mesh, proof of connectivity, or a unique 3D reconstruction. Identify shapes from evidence and state uncertainty.",
        },
        "entities": entities,
    }
