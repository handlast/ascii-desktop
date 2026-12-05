"""Rebuild every fish baseline as editable glyph-field surfaces for engine review.

The released character patterns remain the visual source.  Each non-space cell
becomes paired front/back surface samples, a normal inferred from local relief,
and two neighbouring spine-bone weights.  Nothing here approves or installs a
model into the running wallpaper.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import time
from collections import deque
from dataclasses import replace
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import aquarium_scene
import ascii_model
import fish_art_baseline
import glyph_coverage
import glyph_scene_io
import glyph_shape
import glyph_vectors
import vector_scene
from glyph_vectors import (
    MOTION_FORMAT,
    Bone,
    GlyphVector,
    VectorEntity,
    capture_motion_scene,
    render_frame,
    save_markdown,
)


CELL_ASPECT = 2.1
DEPTHS = ("near", "mid", "far")
DEPTH_LABELS = {"near": "近景", "mid": "中景", "far": "远景"}
THIN_CHARS = set("/\\_|()<>~^=")
TRANSLUCENT_CHARS = set("░≈")
SPINE_BONES = 5
BODY_CHARS = set("█▓▒░▀▄")
FISH_SKIN_CHARS = ("≋", "≈", "~", "·", ":", "/", "\\", "+", "*", "=")


def _rgb_hex(value: int) -> str:
    """Convert the project's Windows COLORREF integer to CSS-style RGB."""
    return f"#{value & 255:02x}{(value >> 8) & 255:02x}{(value >> 16) & 255:02x}"


def _scale_hex(color: str, factor: float) -> str:
    red, green, blue = (int(color[index:index + 2], 16) for index in (1, 3, 5))
    return "#" + "".join(
        f"{max(0, min(255, round(channel * factor))):02x}"
        for channel in (red, green, blue)
    )


def _mask_distances(rows: tuple[str, ...]) -> dict[tuple[int, int], int]:
    occupied = {
        (column, row)
        for row, line in enumerate(rows)
        for column, char in enumerate(line)
        if not char.isspace()
    }
    queue = deque()
    distance = {}
    for column, row in occupied:
        if any(
            (column + dx, row + dy) not in occupied
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
        ):
            distance[(column, row)] = 1
            queue.append((column, row))
    while queue:
        column, row = queue.popleft()
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            point = (column + dx, row + dy)
            if point in occupied and point not in distance:
                distance[point] = distance[(column, row)] + 1
                queue.append(point)
    return distance


def _thickness(char: str, distance: int) -> float:
    body = 1.0 if char in "█▓" else 0.78 if char == "▒" else 0.5
    if char in TRANSLUCENT_CHARS:
        body *= 0.72
    if char in THIN_CHARS:
        body *= 0.45
    return 0.12 + body * min(distance, 5) / 5 * 2.0


def _normal(left: float, right: float, up: float, down: float) -> tuple[float, float, float]:
    vector = (-(right - left) * 0.5, (down - up) * 0.5, 1.0)
    length = math.sqrt(sum(component * component for component in vector))
    return tuple(component / length for component in vector)


def _alpha(char: str, species: str) -> int:
    if char in TRANSLUCENT_CHARS or species == "glassfish":
        return 176
    if char in THIN_CHARS:
        return 224
    if char in "▒▓":
        return 240
    return 255


def _part(char: str, depth: str, surface: str) -> str:
    role = "eye" if char in aquarium_scene.EYE_CHARS else "outline" if char in THIN_CHARS else "body"
    return f"{depth}-{surface}-{role}"


def _bones(rows: tuple[str, ...]) -> tuple[Bone, ...]:
    occupied = [
        column
        for line in rows
        for column, char in enumerate(line)
        if not char.isspace()
    ]
    left, right = min(occupied), max(occupied)
    step = (right - left) / (SPINE_BONES - 1)
    return tuple(
        Bone(
            identifier=f"spine-{index}",
            parent=None if index == 0 else f"spine-{index - 1}",
            rest_joint=(left + step * index, 0.0, 0.0),
        )
        for index in range(SPINE_BONES)
    )


def _weights(column: int, left: int, right: int) -> tuple[tuple[str, float], ...]:
    span = (right - left) / (SPINE_BONES - 1)
    position = (column - left) / span
    lower = max(0, min(SPINE_BONES - 1, math.floor(position)))
    upper = min(SPINE_BONES - 1, lower + 1)
    amount = position - lower if upper != lower else 0.0
    result = []
    if amount < 1.0:
        result.append((f"spine-{lower}", 1.0 - amount))
    if amount > 0.0:
        result.append((f"spine-{upper}", amount))
    return tuple(result)


def rebuild_model(species: str, depth: str) -> VectorEntity:
    rows = fish_art_baseline.MODELS[depth][species]
    occupied = [
        (column, row, char)
        for row, line in enumerate(rows)
        for column, char in enumerate(line)
        if not char.isspace()
    ]
    left = min(point[0] for point in occupied)
    right = max(point[0] for point in occupied)
    top = min(point[1] for point in occupied)
    bottom = max(point[1] for point in occupied)
    center_x = (left + right) / 2
    center_y = (top + bottom) / 2
    distances = _mask_distances(rows)
    heights = {
        (column, row): _thickness(char, distances[(column, row)])
        for column, row, char in occupied
    }
    bones = _bones(rows)
    palette = aquarium_scene.SPECIES_COLORS[species]
    glyphs = []
    for column, row, char in occupied:
        left_height = heights.get((column - 1, row), 0.0)
        right_height = heights.get((column + 1, row), 0.0)
        up_height = heights.get((column, row - 1), 0.0)
        down_height = heights.get((column, row + 1), 0.0)
        front_normal = _normal(left_height, right_height, up_height, down_height)
        back_normal = tuple(-component for component in front_normal)
        color = _rgb_hex(palette.get(char, palette["█"]))
        position_x = column - center_x
        position_y = (center_y - row) * CELL_ASPECT
        height = heights[(column, row)]
        weights = _weights(column, left, right)
        alpha = _alpha(char, species)
        for surface, side, normal in (
            ("front", 1.0, front_normal),
            ("back", -0.72, back_normal),
        ):
            glyphs.append(GlyphVector(
                position=(position_x, position_y, height * side),
                normal=normal,
                char=char,
                color=color if surface == "front" else _scale_hex(color, 0.72),
                alpha=alpha if surface == "front" else max(80, alpha - 40),
                weights=weights,
                part=_part(char, depth, surface),
            ))
    label = aquarium_scene.SPECIES_LABELS[species]
    entity = VectorEntity(
        identifier=f"fish-{species}-{depth}",
        name=f"{label}·{DEPTH_LABELS[depth]}",
        kind="fish-glyph-surface",
        material="translucent scale field" if species == "glassfish" else "layered fish skin",
        glyphs=tuple(glyphs),
        bones=bones,
        description=(
            f"由 {depth} 基线的 {len(occupied)} 个字符重建为前后表面；"
            "局部高度差提供法线，五节尾到头骨骼驱动游姿。"
        ),
        splat_radius=0,
        geometry_source="engine/fish_vector_rebuild.py:rebuild_model",
    )
    return entity


def _approved_part(species, char, layer, u, v):
    if char in aquarium_scene.EYE_CHARS:
        return "eye"
    if species in ("jellyfish", "smalljelly"):
        return "bell" if v < 0.62 else "tentacle"
    if species == "octopus":
        return "head" if v < 0.52 else "tentacle"
    if species == "squid":
        return "mantle" if u < 0.58 else "arm"
    if layer == "鳍膜":
        return "fin-upper" if v < 0.5 else "fin-lower"
    if layer == "识别特征":
        return "accent"
    if u < 0.14:
        return "tail"
    if v < 0.16:
        return "fin-upper"
    if v > 0.84:
        return "fin-lower"
    if u > 0.82:
        return "head"
    return "body"


def rebuild_approved_model(document, species, depth):
    """Rebuild the released layered sprite as a depth-shaded glyph surface."""
    model = document["models"][depth]
    width, height = model["width"], model["height"]
    cells = vector_scene._vector_cells(
        vector_scene._layer_visible_cells(model),
        step=1,
    )
    occupied = set(cells)
    distance = vector_scene._depth_map(occupied, width, height)
    glyphs = []
    for (grid_x, grid_y), (x, y, cell) in sorted(
        cells.items(), key=lambda item: (item[0][1], item[0][0]),
    ):
        char, color, alpha, _offset_x, _offset_y, layer = cell
        left = distance[grid_y][grid_x - 1] if (
            grid_x > 0 and (grid_x - 1, grid_y) in occupied
        ) else 0
        right = distance[grid_y][grid_x + 1] if (
            grid_x + 1 < width and (grid_x + 1, grid_y) in occupied
        ) else 0
        top = distance[grid_y - 1][grid_x] if (
            grid_y > 0 and (grid_x, grid_y - 1) in occupied
        ) else 0
        bottom = distance[grid_y + 1][grid_x] if (
            grid_y + 1 < height and (grid_x, grid_y + 1) in occupied
        ) else 0
        thickness = min(8.0, 0.5 + distance[grid_y][grid_x] * 1.15)
        if depth == "mid":
            thickness *= 0.82
        elif depth == "far":
            thickness *= 0.64
        normal = glyph_vectors._normalize((
            (left - right) * 0.16,
            (top - bottom) * 0.16,
            1.0,
        ))
        world_x = x - width / 2
        world_y = (height / 2 - y) * CELL_ASPECT
        weights = _weights(grid_x, 0, width - 1)
        u = (grid_x + 0.5) / max(1, width)
        v = (grid_y + 0.5) / max(1, height)
        part = _approved_part(species, char, layer, u, v)
        glyphs.append(GlyphVector(
            (world_x, world_y, thickness),
            normal,
            char,
            vector_scene._lift_color(color),
            alpha,
            weights,
            part,
        ))
        glyphs.append(GlyphVector(
            (world_x, world_y, -thickness * 0.72),
            tuple(-component for component in normal),
            char,
            vector_scene._darken_color(vector_scene._lift_color(color), 0.68),
            max(88, round(alpha * 0.72)),
            weights,
            part,
        ))
        if not all((
            grid_x > 0 and (grid_x - 1, grid_y) in occupied,
            grid_x + 1 < width and (grid_x + 1, grid_y) in occupied,
            grid_y > 0 and (grid_x, grid_y - 1) in occupied,
            grid_y + 1 < height and (grid_x, grid_y + 1) in occupied,
        )):
            glyphs.append(GlyphVector(
                (world_x, world_y, 0.0),
                glyph_vectors._normalize((left - right, top - bottom, 0.8)),
                "|" if abs(top - bottom) > abs(left - right) else "─",
                vector_scene._darken_color(vector_scene._lift_color(color), 0.78),
                max(100, round(alpha * 0.80)),
                weights,
                part,
            ))
    left = -width / 2
    step = (width - 1) / (SPINE_BONES - 1)
    bones = tuple(
        Bone(
            identifier=f"spine-{index}",
            parent=None if index == 0 else f"spine-{index - 1}",
            rest_joint=(left + step * index, 0.0, 0.0),
        )
        for index in range(SPINE_BONES)
    )
    label = aquarium_scene.SPECIES_LABELS[species]
    entity = VectorEntity(
        identifier=f"fish-approved-{species}-{depth}",
        name=f"{label}·{DEPTH_LABELS[depth]}",
        kind="fish-glyph-body",
        material="translucent layered skin" if species == "glassfish" else "layered fish skin",
        glyphs=tuple(glyphs),
        bones=bones,
        description=(
            f"由已验收 {depth} 分层字符模型重建；保留逐字符颜色、透明度和"
            "纹理层，按轮廓距离增加前后表面与侧壁。"
        ),
        splat_radius=1,
        geometry_source="engine/fish_vector_rebuild.py:rebuild_approved_model",
    )
    glyph_vectors._validate_entity(entity)
    return entity


def build_approved_batch():
    directory = Path(__file__).with_name("approved_models")
    models = {}
    for species in aquarium_scene.SPECIES_LABELS:
        document = ascii_model.load(directory / f"{species}.json")
        models[species] = {
            depth: rebuild_approved_model(document, species, depth)
            for depth in DEPTHS
        }
    return {
        depth: {
            species: models[species][depth]
            for species in aquarium_scene.SPECIES_LABELS
        }
        for depth in DEPTHS
    }


def validate_approved_batch(models):
    assert set(models) == set(DEPTHS)
    shape_records = []
    rendered = 0
    for depth in DEPTHS:
        assert set(models[depth]) == set(aquarium_scene.SPECIES_LABELS)
        for species, entity in models[depth].items():
            assert entity.bones
            assert len(entity.identifier) > 0
            assert all(glyph.part for glyph in entity.glyphs)
            assert all(glyph.weights for glyph in entity.glyphs)
            parts = {glyph.part for glyph in entity.glyphs}
            primary = {
                "jellyfish": "bell",
                "smalljelly": "bell",
                "octopus": "head",
                "squid": "mantle",
            }.get(species, "body")
            assert primary in parts
            for yaw in (-0.52, 0.0, 0.52):
                frame = _render_entity(entity, 112, 30, yaw=yaw)
                assert sum(
                    char != " " for line in frame["ascii"] for char in line
                )
                rendered += 1
            motion = {
                "format": MOTION_FORMAT,
                "tracks": [],
                "base_pose": {
                    "anchor": [56.0, 15.0, 0.0],
                    "rotation": [0.0, 0.0, 0.0],
                    "scale": [_fit_scale(entity, 112, 30)] * 3,
                },
            }
            document = capture_motion_scene(
                (entity,),
                {entity.identifier: motion},
                (0.0,),
                112,
                30,
                title=entity.name,
                include_trace=False,
            )
            geometry = glyph_shape.describe_source(
                glyph_scene_io.engine_source(document),
                0.0,
                resolution=16,
            )["entities"][0]
            shape_records.append({
                "id": entity.identifier,
                "species": species,
                "depth": depth,
                "glyph_count": geometry["glyph_count"],
                "extent_xyz": geometry["extent_xyz"],
                "parts": [part["part"] for part in geometry["parts"]],
            })
    return {
        "species": len(aquarium_scene.SPECIES_LABELS),
        "models": len(DEPTHS) * len(aquarium_scene.SPECIES_LABELS),
        "direction_renders": rendered,
        "shape_records": shape_records,
    }


def write_approved_ascai(models, output: Path) -> Path:
    entities = []
    motions = {}
    tile_width, tile_height = 92, 28
    for row, species in enumerate(aquarium_scene.SPECIES_LABELS):
        for column, depth in enumerate(DEPTHS):
            entity = models[depth][species]
            entities.append(entity)
            motions[entity.identifier] = {
                "format": MOTION_FORMAT,
                "base_pose": {
                    "anchor": [
                        tile_width / 2 + column * tile_width,
                        tile_height / 2 + row * tile_height,
                        0.0,
                    ],
                    "rotation": [0.0, 0.0, 0.0],
                    "scale": [_fit_scale(entity, tile_width, tile_height)] * 3,
                },
                "tracks": [
                    {
                        "target": ["rotation", 1],
                        "mode": "sine",
                        "amplitude": 0.08,
                        "omega": 0.7,
                        "phase": row * 0.31,
                    },
                    *[
                        {
                            "target": ["bones", f"spine-{bone}", axis],
                            "mode": "sine",
                            "amplitude": 0.014 + 0.010 * bone,
                            "omega": 1.05 + bone * 0.08,
                            "phase": row * 0.37 - bone * 0.52,
                        }
                        for bone in range(SPINE_BONES)
                        for axis in (1, 2)
                    ],
                ],
            }
    document = capture_motion_scene(
        entities,
        motions,
        (0.0, 0.65, 1.30),
        tile_width * len(DEPTHS),
        tile_height * len(aquarium_scene.SPECIES_LABELS),
        title="20 种本地鱼体分层字符体积重建 v1",
        include_trace=False,
    )
    document["environment"].extend([
        "each row is one species; columns are near, mid and far",
        "source silhouettes are retained while body color, depth and scale glyphs are rebuilt",
        "parts are stable semantic labels rather than screen or depth identifiers",
    ])
    path = output / "fish-approved-v1.ascai.md"
    save_markdown(document, path)
    return path


def generate_approved(output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    models = build_approved_batch()
    checks = validate_approved_batch(models)
    performance = benchmark(models)
    pages = write_contact_sheets(models, output)
    ascai_path = write_approved_ascai(models, output)
    glyph_counts = [item["glyphs"] for item in performance]
    metrics = {
        "format": "fish-approved-rebuild/1",
        "version": "approved-v1",
        "source": "engine/approved_models/*.json",
        "engine": "glyph-field/1",
        "species": checks["species"],
        "models": checks["models"],
        "direction_renders": checks["direction_renders"],
        "glyph_count": {
            "min": min(glyph_counts),
            "median": statistics.median(glyph_counts),
            "max": max(glyph_counts),
            "total": sum(glyph_counts),
        },
        "performance": {
            "canvas": "96x32",
            "runs_per_model": 9,
            "median_ms": round(
                statistics.median(item["median_ms"] for item in performance),
                4,
            ),
            "worst_median_ms": max(
                performance, key=lambda item: item["median_ms"],
            ),
            "models": performance,
        },
        "visual_review": "pending_operator",
        "installation": "not_approved",
        "shapes": checks["shape_records"],
        "contact_sheets": [str(path.resolve()) for path in pages],
        "ascai": str(ascai_path.resolve()),
    }
    metrics_path = output / "metrics.json"
    metrics_path.write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    shapes_path = output / "shapes.json"
    shapes_path.write_text(
        json.dumps({
            "format": "glyph-shape-collection/1",
            "source": "engine/fish_vector_rebuild.py:rebuild_approved_model",
            "models": checks["shape_records"],
        }, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "ok": True,
        "output": str(output.resolve()),
        "metrics": str(metrics_path.resolve()),
        "shapes": str(shapes_path.resolve()),
        "ascai": str(ascai_path.resolve()),
        "models": checks["models"],
        "direction_renders": checks["direction_renders"],
    }, ensure_ascii=False))
    return metrics


def build_batch() -> dict[str, dict[str, VectorEntity]]:
    return {
        depth: {
            species: rebuild_model(species, depth)
            for species in aquarium_scene.SPECIES_LABELS
        }
        for depth in DEPTHS
    }


def _projected_extent(entity: VectorEntity) -> tuple[float, float]:
    xs = [glyph.position[0] for glyph in entity.glyphs]
    ys = [abs(glyph.position[1]) / CELL_ASPECT for glyph in entity.glyphs]
    return max(xs) - min(xs) + 1, max(ys) - min(ys) + 1


def _fit_scale(entity: VectorEntity, columns: int, rows: int, margin: int = 3) -> float:
    width, height = _projected_extent(entity)
    return min(1.0, (columns - 2 - margin * 2) / width, (rows - 2) / height)


def _render_entity(
    entity: VectorEntity,
    columns: int,
    rows: int,
    *,
    yaw: float = 0.0,
    scale: float | None = None,
):
    fit = _fit_scale(entity, columns, rows) if scale is None else scale
    return render_frame(
        (entity,),
        {
            entity.identifier: {
                "anchor": (columns / 2, rows / 2, 0.0),
                "rotation": (0.0, yaw, 0.0),
                "scale": (fit,) * 3,
            }
        },
        columns,
        rows,
    )


def validate_batch(models: dict[str, dict[str, VectorEntity]]) -> dict:
    assert set(models) == set(DEPTHS)
    assert len(aquarium_scene.SPECIES_LABELS) == 20
    processed = 0
    preserved = 0
    for depth in DEPTHS:
        assert set(models[depth]) == set(aquarium_scene.SPECIES_LABELS)
        for species, entity in models[depth].items():
            processed += 1
            assert entity.bones and all(glyph.weights for glyph in entity.glyphs)
            assert all(abs(sum(weight for _, weight in glyph.weights) - 1.0) < 1e-9
                       for glyph in entity.glyphs)
            rows = fish_art_baseline.MODELS[depth][species]
            expected = sum(not char.isspace() for line in rows for char in line)
            assert len(entity.glyphs) == expected * 2
            render = _render_entity(entity, 72, 16)
            assert sum(char != " " for line in render["ascii"] for char in line) == expected
            preserved += 1
    return {
        "species": len(aquarium_scene.SPECIES_LABELS),
        "models": processed,
        "silhouettes_preserved": preserved,
        "bones_per_model": SPINE_BONES,
    }


def benchmark(models: dict[str, dict[str, VectorEntity]]) -> list[dict]:
    results = []
    for depth in DEPTHS:
        for species, entity in models[depth].items():
            for _ in range(2):
                _render_entity(entity, 96, 32)
            samples = []
            for _ in range(9):
                started = time.perf_counter_ns()
                _render_entity(entity, 96, 32)
                samples.append((time.perf_counter_ns() - started) / 1_000_000)
            ordered = sorted(samples)
            results.append({
                "species": species,
                "depth": depth,
                "glyphs": len(entity.glyphs),
                "median_ms": round(statistics.median(samples), 4),
                "p95_ms": round(ordered[math.ceil(len(ordered) * 0.95) - 1], 4),
            })
    return results


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    path = Path("C:/Windows/Fonts") / name
    return ImageFont.truetype(str(path), size)


def write_contact_sheets(models, output: Path) -> list[Path]:
    label_font = _font("msyh.ttc", 14)
    small_font = _font("msyh.ttc", 11)
    columns = ("近景", "近景 3/4", "中景", "远景")
    cell_width, cell_height = 6, 12
    tile_columns, tile_rows = 72, 16
    tile_width = tile_columns * cell_width
    tile_height = tile_rows * cell_height
    left, top, gap = 105, 55, 12
    page_size = 5
    species_names = tuple(aquarium_scene.SPECIES_LABELS)
    pages = []
    for page_index in range(math.ceil(len(species_names) / page_size)):
        members = species_names[page_index * page_size:(page_index + 1) * page_size]
        image = Image.new(
            "RGB",
            (left + len(columns) * tile_width + gap * 3, top + page_size * (tile_height + gap)),
            "#071820",
        )
        draw = ImageDraw.Draw(image)
        for index, label in enumerate(columns):
            x = left + index * (tile_width + gap)
            draw.text((x + 4, 22), label, font=label_font, fill="#c8f5f4")
        for row_index, species in enumerate(members):
            y0 = top + row_index * (tile_height + gap)
            draw.text(
                (10, y0 + tile_height // 2 - 8),
                aquarium_scene.SPECIES_LABELS[species],
                font=label_font,
                fill="#e8fbfb",
            )
            draw.text((12, y0 + tile_height // 2 + 10), species, font=small_font, fill="#72999d")
            for column_index, depth in enumerate(("near", "near", "mid", "far")):
                entity = models[depth][species]
                yaw = -0.50 if column_index == 1 else 0.0
                render = _render_entity(entity, tile_columns, tile_rows, yaw=yaw)
                x0 = left + column_index * (tile_width + gap)
                draw.rectangle((x0, y0, x0 + tile_width, y0 + tile_height), fill="#0a2029")
                for cell in render["trace"]:
                    x = x0 + cell["x"] * cell_width
                    y = y0 + cell["y"] * cell_height
                    draw.text((x, y - 1), cell["char"], font=small_font, fill=cell["color"])
        path = output / f"overview-{page_index + 1:02d}.png"
        image.save(path)
        pages.append(path)
    return pages


def _restyle(entity: VectorEntity, style: str) -> VectorEntity:
    styled = []
    for glyph in entity.glyphs:
        char = glyph.char
        if char in "█▓▒░≈≡*":
            column = round(glyph.position[0])
            row = round(glyph.position[1] / CELL_ASPECT)
            coordinate = column + row
            if style == "scale":
                char = ("/", "\\", "·", "+")[coordinate % 4]
            elif style == "pixel":
                char = "▀" if coordinate % 2 else "▄"
            elif style == "stipple":
                char = ("·", ":", "≈")[coordinate % 3]
            elif style == "coverage":
                # Alternate scale arcs and local directions instead of asking
                # a dense solid tile to choose a glyph; that collapses back to
                # a square grid in the near view.
                targets = (
                    glyph_coverage.glyph_mask("≋"),
                    glyph_coverage.glyph_mask("≈"),
                    glyph_coverage.glyph_mask("≈") | glyph_coverage.glyph_mask("/"),
                    glyph_coverage.glyph_mask("·") | glyph_coverage.glyph_mask("\\"),
                )
                target = targets[(column // 3 + row) % len(targets)]
                if char in {"░", "≈"}:
                    target &= glyph_coverage.glyph_mask("≈")
                char = glyph_coverage.best_glyph(target, candidates=FISH_SKIN_CHARS)
        styled.append(replace(glyph, char=char))
    return replace(entity, glyphs=tuple(styled))


def write_style_probe(models, output: Path) -> Path:
    species = ("shark", "blue_whale", "angel", "lionfish", "octopus", "anglerfish")
    columns = (("原字符", "source"), ("鳞纹符号", "scale"),
               ("半格像素", "pixel"), ("稀疏点线", "stipple"),
               ("覆盖匹配", "coverage"))
    label_font = _font("msyh.ttc", 14)
    small_font = _font("msyh.ttc", 11)
    cell_width, cell_height = 6, 12
    tile_columns, tile_rows = 72, 18
    tile_width, tile_height = tile_columns * cell_width, tile_rows * cell_height
    left, top, gap = 110, 55, 12
    image = Image.new(
        "RGB",
        (left + len(columns) * tile_width + gap * (len(columns) - 1),
         top + len(species) * (tile_height + gap)),
        "#071820",
    )
    draw = ImageDraw.Draw(image)
    for index, (label, _) in enumerate(columns):
        draw.text((left + index * (tile_width + gap) + 4, 22),
                  label, font=label_font, fill="#c8f5f4")
    for row, name in enumerate(species):
        y0 = top + row * (tile_height + gap)
        draw.text((10, y0 + tile_height // 2 - 8),
                  aquarium_scene.SPECIES_LABELS[name], font=label_font, fill="#e8fbfb")
        draw.text((12, y0 + tile_height // 2 + 10), name, font=small_font, fill="#72999d")
        for column, (_, style) in enumerate(columns):
            entity = models["near"][name]
            if style != "source":
                entity = _restyle(entity, style)
            render = _render_entity(entity, tile_columns, tile_rows)
            x0 = left + column * (tile_width + gap)
            draw.rectangle((x0, y0, x0 + tile_width, y0 + tile_height), fill="#0a2029")
            for cell in render["trace"]:
                draw.text((x0 + cell["x"] * cell_width, y0 + cell["y"] * cell_height - 1),
                          cell["char"], font=small_font, fill=cell["color"])
    path = output / "glyph-style-probe.png"
    image.save(path)
    return path


def write_ascai(models, output: Path) -> Path:
    entities = []
    motions = {}
    tile_width, tile_height = 70, 14
    for row, species in enumerate(aquarium_scene.SPECIES_LABELS):
        for column, depth in enumerate(DEPTHS):
            entity = models[depth][species]
            entities.append(entity)
            motions[entity.identifier] = {
                "format": MOTION_FORMAT,
                "base_pose": {
                    "anchor": [tile_width / 2 + column * tile_width,
                               tile_height / 2 + row * tile_height, 0.0],
                    "rotation": [0.0, 0.0, 0.0],
                    "scale": [_fit_scale(entity, tile_width, tile_height)] * 3,
                },
                "tracks": [
                    {"target": ["rotation", 1], "mode": "sine",
                     "amplitude": 0.10, "omega": 0.8, "phase": row * 0.37},
                    *[
                        {"target": ["bones", f"spine-{bone}", axis], "mode": "sine",
                         "amplitude": 0.018 + 0.012 * bone,
                         "omega": 1.15 + bone * 0.09,
                         "phase": row * 0.41 - bone * 0.55}
                        for bone in range(SPINE_BONES)
                        for axis in (1, 2)
                    ],
                ],
            }
    document = capture_motion_scene(
        entities,
        motions,
        (0.0, 0.65, 1.30),
        tile_width * 3,
        tile_height * len(aquarium_scene.SPECIES_LABELS),
        title="20 种鱼字符向量批量重建",
        include_trace=False,
    )
    document["environment"].extend([
        "each row is one species; columns are near, mid and far",
        "source silhouettes come from fish_art_baseline.py and are not screenshots",
        "front/back surfaces are independently depth-buffered",
    ])
    path = output / "fish-vector-batch.ascai.md"
    save_markdown(document, path)
    return path


def generate(output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    models = build_batch()
    checks = validate_batch(models)
    performance = benchmark(models)
    pages = write_contact_sheets(models, output)
    style_probe = write_style_probe(models, output)
    ascai = write_ascai(models, output)
    glyph_counts = [item["glyphs"] for item in performance]
    metrics = {
        "format": "fish-vector-rebuild/1",
        "source": "engine/fish_art_baseline.py",
        "engine": "glyph-field/1",
        **checks,
        "glyph_count": {
            "min": min(glyph_counts),
            "median": statistics.median(glyph_counts),
            "max": max(glyph_counts),
            "total": sum(glyph_counts),
        },
        "performance": {
            "canvas": "96x32",
            "runs_per_model": 9,
            "median_ms": round(statistics.median(item["median_ms"] for item in performance), 4),
            "worst_median_ms": max(performance, key=lambda item: item["median_ms"]),
            "models": performance,
        },
        "visual_review": "pending_operator",
        "installation": "not_approved",
        "contact_sheets": [str(path.resolve()) for path in pages],
        "style_probe": str(style_probe.resolve()),
        "ascai": str(ascai.resolve()),
    }
    metrics_path = output / "metrics.json"
    metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "output": str(output.resolve()),
        "metrics": str(metrics_path.resolve()),
        "ascai": str(ascai.resolve()),
        "contact_sheets": len(pages),
        "style_probe": str(style_probe.resolve()),
    }, ensure_ascii=False))
    return metrics


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
    )
    parser.add_argument(
        "--approved",
        action="store_true",
        help="rebuild all released layered models as volumetric glyph bodies",
    )
    parser.add_argument("--check", action="store_true", help="只运行模型逻辑检查，不写文件")
    args = parser.parse_args(argv)
    output = args.output or Path(
        "engine/model_drafts/2026-12-05-fish-approved-v1"
        if args.approved else
        "engine/model_drafts/2026-12-04-fish-vector-rebuild"
    )
    if args.check:
        if args.approved:
            checks = validate_approved_batch(build_approved_batch())
        else:
            checks = validate_batch(build_batch())
        print(json.dumps({"ok": True, **checks}, ensure_ascii=False))
        return 0
    if args.approved:
        generate_approved(output)
    else:
        generate(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
