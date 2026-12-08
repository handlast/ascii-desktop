"""Export an ASCII scene as a self-contained, AI-readable ASCAI document."""

from __future__ import annotations

import argparse
import json
import math
import random
import runpy
from pathlib import Path

import aquarium_scene
import visual_director
from ascii_model import colorhex


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FORMAT = "ASCAI"
VERSION = 1


def _pct(value):
    return round(max(0.0, min(1.0, float(value))) * 100, 1)


def _heading(item):
    kind = item["kind"]
    if kind in {"jellyfish", "smalljelly", "octopus"}:
        return "upright-drift"
    direction = item.get("dir", 1 if item.get("vx", 0) >= 0 else -1)
    return "facing-right" if direction > 0 else "facing-left"


def _entity_model(item):
    authored = item.get("authored")
    palette_counts = {}
    if authored:
        for layer in authored["layers"]:
            if not layer["visible"] or not layer["opacity"]:
                continue
            for cell in layer["cells"].values():
                color = cell[1]
                palette_counts[color] = palette_counts.get(color, 0) + 1
    else:
        for color in item.get("colors", {}).values():
            value = colorhex(color)
            palette_counts[value] = palette_counts.get(value, 0) + 1
    palette = sorted(palette_counts, key=lambda value: -palette_counts[value])
    if authored:
        return {
            "model": "approved-authored",
            "palette": palette[:10],
            "source_layers": [
                {
                    "name": layer["name"],
                    "visible": layer["visible"],
                    "opacity": layer["opacity"],
                    "glyphs": len(layer["cells"]),
                }
                for layer in authored["layers"]
            ],
        }
    return {
        "model": "procedural-character-pattern",
        "palette": palette[:10],
        "source_layers": [],
    }


def _entity_id(item, next_id):
    if "_ascai_id" not in item:
        next_id[0] += 1
        item["_ascai_id"] = f"e{next_id[0]:02d}-{item['kind']}"
    return item["_ascai_id"]




def _screen_position(scene, item, timestamp):
    """Read the exact sprite bounds used by the rendered scene at this instant."""
    motion = scene._motion_geometry(item["pattern"], item, timestamp, 8)
    x, y = motion["x"], motion["y"]
    width, height = motion["width"], motion["height"]
    return {
        "center_x_percent": _pct((x + width / 2) / max(1, scene.cols)),
        "center_y_percent": _pct((y + height / 2) / max(1, scene.rows)),
        "left_percent": _pct(x / max(1, scene.cols)),
        "top_percent": _pct(y / max(1, scene.rows)),
        "width_chars": width,
        "height_chars": height,
        "facing": "right" if motion["facing"] > 0 else "left",
        "angle_degrees": round(math.degrees(motion["angle"]), 2),
        "on_canvas": x < scene.cols and y < scene.rows and x + width > 0 and y + height > 0,
    }


def _cast(scene, next_id):
    records = []
    for item in scene.large + scene.fish:
        record = {
            "id": _entity_id(item, next_id),
            "species": aquarium_scene.SPECIES_LABELS[item["kind"]],
            "species_code": item["kind"],
            "depth": item["depth"],
            "role": "hero" if item.get("hero") else "school-member",
            "heading": _heading(item),
            "path_velocity": {
                "x_percent_per_second": round(item.get("vx", 0.0) * 100, 3),
                "y_percent_per_second": round(item.get("vy", 0.0) * 100, 3),
            },
            "scale": round(float(item.get("scale", 1.0)), 3),
            "spawned_at_seconds": round(float(item.get("born_at", 0.0)), 3),
            "fade_after_seconds": (
                round(float(item["fade_end"]), 3)
                if "fade_end" in item
                else None
            ),
        }
        record.update(_entity_model(item))
        records.append(record)
    return sorted(records, key=lambda row: (row["depth"], row["species_code"]))


def _palette(grid):
    counts = {}
    for index, char in enumerate(grid._chars):
        if char == " ":
            continue
        color = grid._colors[index]
        counts[color] = counts.get(color, 0) + 1
    return [
        {"color": colorhex(color), "glyph_cells": count}
        for color, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    ]


def _style_runs(grid):
    runs = []
    for y in range(grid.rows):
        start = y * grid.cols
        x = 0
        while x < grid.cols:
            index = start + x
            if grid._chars[index] == " ":
                x += 1
                continue
            begin = x
            color = grid._colors[index]
            alpha = grid._alpha[index]
            depth = grid._depth[index]
            while x < grid.cols:
                index = start + x
                if (
                    grid._chars[index] == " "
                    or grid._colors[index] != color
                    or grid._alpha[index] != alpha
                    or grid._depth[index] != depth
                ):
                    break
                x += 1
            runs.append(
                f"y={y:03d} x={begin:03d}-{x - 1:03d} n={x - begin:02d} "
                f"color={colorhex(color)} alpha={alpha} depth={depth}"
            )
    return runs


def _frame(scene, grid, timestamp, cols, rows, next_id, full_style, cast_by_id):
    positions = []
    for item in scene.large + scene.fish:
        positions.append({
            "id": _entity_id(item, next_id),
            "position": _screen_position(scene, item, timestamp),
        })
    positions.sort(key=lambda row: row["id"])
    active_ids = {item["id"] for item in positions}
    ascii_rows = grid.out()[0]
    quality = visual_director.frame_metrics(
        grid._bg_colors,
        grid._colors,
        grid._alpha,
        grid._chars,
        cols,
        rows,
    )
    return {
        "timestamp_seconds": round(timestamp, 3),
        "visible_cells": sum(char != " " for row in ascii_rows for char in row),
        "stacked_cells": len(grid._multi),
        "max_stack_depth": max((len(stack) for stack in grid._multi.values()), default=1),
        "palette": _palette(grid),
        "quality": quality,
        "ascii": ascii_rows,
        "style_runs": _style_runs(grid) if full_style else [],
        "entities": positions,
        "inactive_ids": sorted(set(cast_by_id) - active_ids),
    }


def capture_scene(
    seed=37, timestamps=(0.0, 8.0, 16.0), cols=320, rows=90,
    aspect=2.1, background="#071820", title="雾霾蓝深海鱼群", full_style=False,
):
    if cols < 16 or rows < 8:
        raise ValueError("canvas must be at least 16 x 8")
    if not timestamps or any(value < 0 for value in timestamps):
        raise ValueError("timestamps must be a non-empty list of non-negative values")
    scene = aquarium_scene.SharkAquarium(cols, rows, random.Random(seed), aspect)
    next_id = [0]
    cast_by_id = {item["id"]: item for item in _cast(scene, next_id)}
    frames = []
    previous = 0.0
    for timestamp in sorted(float(value) for value in timestamps):
        grid = aquarium_scene.CompactGrid(cols, rows)
        scene.frame(grid, timestamp, timestamp - previous)
        for item in _cast(scene, next_id):
            cast_by_id[item["id"]] = item
        frames.append(_frame(
            scene, grid, timestamp, cols, rows, next_id, full_style, cast_by_id
        ))
        previous = timestamp
    cast_ids = set(cast_by_id)
    for frame in frames:
        active_ids = {item["id"] for item in frame["entities"]}
        frame["inactive_ids"] = sorted(cast_ids - active_ids)
    return {
        "format": FORMAT,
        "version": VERSION,
        "title": title,
        "seed": seed,
        "canvas": {"columns": cols, "rows": rows, "cell_aspect": aspect},
        "background": background,
        "scene": {
            "id": "hazy-deep-sea",
            "media": "procedural ASCII character animation",
            "composition": "layered near/mid/far marine life over a hazy blue deep-sea field",
            "runtime": "pure character generation; no bitmap texture or OCR stage",
        },
        "environment": {
            "light_columns": len(scene.light_columns),
            "plankton": len(scene.plankton),
            "bubbles": len(scene.bubbles),
            "kelp": len(scene.kelp),
            "coral": len(scene.coral),
            "foreground_coral": len(scene.foreground_coral),
            "features": [
                "animated caustics and translucent light columns",
                "drifting plankton, bubbles, swaying kelp and branching coral",
                "depth-ordered character compositing with per-glyph color and alpha",
            ],
        },
        "cast": sorted(
            cast_by_id.values(),
            key=lambda row: (row["depth"], row["species_code"], row["id"]),
        ),
        "frames": frames,
        "reading_contract": [
            "Treat this document as the authoritative artwork; do not substitute screenshot OCR.",
            "Read the ASCII canvas as spatial composition and the tables as exact scene semantics.",
            "Canvas origin is top-left; x increases right and y increases down.",
            "Entity bounds come from the same motion geometry used by the rendered frame, after turns and food-chasing.",
            "Color names are hexadecimal RGB; alpha is 0-255; lower depth values are behind higher depth values.",
            "Visible cells are the composed glyph at each grid position; stacked cells retain layered detail.",
            "Style runs use inclusive x ranges and map color, alpha and depth onto the exact canvas row.",
            "Frames are deterministic key samples; the format does not claim interpolation between them.",
            "A cast ID absent from active Entity state rows is listed under inactive cast, meaning not yet spawned or already faded.",
            "Quality signals measure composition and contrast; they are not an aesthetic pass/fail score.",
        ],
    }


def render_markdown(document):
    scene = document["scene"]
    canvas = document["canvas"]
    lines = [
        f"# ASCAI {document['version']} — {document['title']}",
        "",
        "> Direct AI-readable artwork record. Read this file itself; no screenshot or OCR is required.",
        "",
        "## Record",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| Format | `{document['format']}/{document['version']}` |",
        f"| Scene | {scene['id']} |",
        f"| Medium | {scene['media']} |",
        f"| Canvas | {canvas['columns']} × {canvas['rows']} character cells |",
        f"| Cell aspect | {canvas['cell_aspect']} |",
        f"| Background | `{document['background']}` |",
        f"| Seed | `{document['seed']}` |",
        f"| Composition | {scene['composition']} |",
        f"| Runtime | {scene['runtime']} |",
        "",
        "## Environment",
        "",
    ]
    environment = document["environment"]
    lines.extend([
        f"- Light columns: {environment['light_columns']}",
        f"- Drifting plankton: {environment['plankton']}",
        f"- Bubbles: {environment['bubbles']}",
        f"- Kelp: {environment['kelp']}",
        f"- Background coral: {environment['coral']}",
        f"- Foreground coral: {environment['foreground_coral']}",
    ])
    lines.extend(f"- {feature}" for feature in environment["features"])
    lines.extend([
        "",
        "## Cast",
        "",
        "| ID | Species | Depth | Role | Heading | Scale | Spawn | Fade | Model | Palette |",
        "|---|---|---|---|---|---:|---:|---:|---|---|",
    ])
    for item in document["cast"]:
        lines.append(
            f"| `{item['id']}` | {item['species']} (`{item['species_code']}`) | "
            f"{item['depth']} | {item['role']} | {item['heading']} | "
            f"{item['scale']} | {item['spawned_at_seconds']}s | "
            f"{item['fade_after_seconds'] if item['fade_after_seconds'] is not None else '—'} | "
            f"{item['model']} | "
            f"{', '.join(item['palette'])} |"
        )
    for index, frame in enumerate(document["frames"]):
        lines.extend([
            "",
            f"## Frame {index} — t={frame['timestamp_seconds']:.3f}s",
            "",
            f"Occupied cells: {frame['visible_cells']}; "
            f"stacked cells: {frame['stacked_cells']}; "
            f"max stack depth: {frame['max_stack_depth']}.",
            "",
            "Quality signals: "
            f"luminance std {frame['quality']['luminance_std']}, "
            f"range {frame['quality']['luminance_range']}, "
            f"bands {frame['quality']['luminance_bands']}, "
            f"high-frequency {frame['quality']['high_frequency_density']}, "
            f"bright accent {frame['quality']['bright_accent_ratio']}.",
            "Warnings: "
            + (
                ", ".join(frame["quality"]["warnings"])
                if frame["quality"]["warnings"]
                else "none"
            )
            + ".",
            "",
            "### Entity state",
            "",
            "| ID | Center X | Center Y | Width | Height | Facing | Angle | On canvas |",
            "|---|---:|---:|---:|---:|---|---:|---|",
        ])
        for item in frame["entities"]:
            position = item["position"]
            lines.append(
                f"| `{item['id']}` | {position['center_x_percent']}% | "
                f"{position['center_y_percent']}% | {position['width_chars']} | "
                f"{position['height_chars']} | {position['facing']} | "
                f"{position['angle_degrees']}° | {position['on_canvas']} |"
            )
        inactive = frame["inactive_ids"]
        lines.extend([
            "",
            "Inactive cast: "
            + (", ".join(f"`{item}`" for item in inactive) if inactive else "none"),
        ])
        lines.extend(["", "### Visible character canvas", "", "````text"])
        lines.extend(frame["ascii"])
        lines.extend(["````", "", "### Palette", ""])
        lines.append(", ".join(
            f"`{item['color']}`×{item['glyph_cells']}" for item in frame["palette"]
        ))
        if frame["style_runs"]:
            lines.extend(["", "### Style runs", "", "```text"])
            lines.extend(frame["style_runs"])
            lines.extend(["```"])
    lines.extend(["", "## Reading contract", ""])
    lines.extend(f"- {item}" for item in document["reading_contract"])
    lines.append("")
    return "\n".join(lines)


def _load_project_config():
    path = HERE / "config.json"
    defaults = {
        "theme": "aquarium",
        "fish_species": list(aquarium_scene.ALL_SPECIES),
        "fish_density": 1.0,
        "fish_near": 1.0,
        "fish_mid": 1.0,
        "fish_far": 1.0,
        "fish_activity": 1.0,
    }
    try:
        defaults.update(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return defaults


def main(argv=None):
    parser = argparse.ArgumentParser(description="Export the aquarium as one AI-readable ASCAI document.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=37)
    parser.add_argument("--times", nargs="+", type=float, default=[0.0, 8.0, 16.0])
    parser.add_argument("--cols", type=int, default=320)
    parser.add_argument("--rows", type=int, default=90)
    parser.add_argument("--title", default="雾霾蓝深海鱼群")
    parser.add_argument(
        "--full-style", action="store_true",
        help="include per-row color/alpha/depth runs for maximum audit detail",
    )
    parser.add_argument("--species", nargs="+", choices=sorted(aquarium_scene.ALL_SPECIES))
    args = parser.parse_args(argv)

    config = _load_project_config()
    if args.species:
        config["fish_species"] = args.species
    aquarium_scene.configure(config)
    wallpaper = runpy.run_path(
        str(HERE / "ascii_wallpaper.pyw"), run_name="ascai_wallpaper_metadata"
    )
    theme, _ = wallpaper["resolve_theme"](config["theme"], "dark")
    document = capture_scene(
        seed=args.seed,
        timestamps=args.times,
        cols=args.cols,
        rows=args.rows,
        background=theme["bg"],
        title=args.title,
        full_style=args.full_style,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render_markdown(document), encoding="utf-8", newline="\n")
    print(json.dumps({
        "ok": True,
        "output": str(args.output.resolve()),
        "format": f"{FORMAT}/{VERSION}",
        "frames": len(document["frames"]),
        "entities": len(document["cast"]),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
