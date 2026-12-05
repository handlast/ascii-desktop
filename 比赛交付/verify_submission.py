"""Verify the offline hackathon artifacts without opening the desktop UI."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from PIL import Image


HERE = Path(__file__).resolve().parent
ROOT = HERE if (HERE / "engine").is_dir() else HERE.parent
ENGINE = ROOT / "engine"
sys.path.insert(0, str(ENGINE))

import aquarium_scene  # noqa: E402
import ascai  # noqa: E402
import glyph_vectors  # noqa: E402


DEEP_SEA = HERE / "Ascll-DeepSea.ascai.md"
VECTOR_DEMO = HERE / "Ascll-Vector-Demo.ascai.md"
POSTER = HERE / "demo-poster.png"
ANIMATION = HERE / "demo-loop.gif"
CONTACT_SHEET = HERE / "demo-contact-sheet.jpg"
REQUIRED_DOCS = (
    HERE / "README.md",
    HERE / "RUNBOOK.md",
    HERE / "AI_DISCLOSURE.md",
    HERE / "JUDGING_MAP.md",
    HERE / "THIRD_PARTY.md",
    HERE / "AI_REVIEW_PROOF.md",
)
DEEP_ARGS = {
    "seed": 37,
    "timestamps": (0.0, 8.0, 16.0, 24.0),
    "cols": 192,
    "rows": 54,
    "background": "#071820",
    "title": "雾霾蓝深海鱼群",
    "full_style": True,
}


def _configure_all_species():
    aquarium_scene.configure({
        "theme": "aquarium",
        "fish_species": list(aquarium_scene.ALL_SPECIES),
        "fish_density": 1.0,
        "fish_near": 1.0,
        "fish_mid": 1.0,
        "fish_far": 1.0,
        "fish_activity": 1.0,
    })


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _require(condition, message):
    if not condition:
        raise AssertionError(message)


def _frame_stats(document):
    cast = {item["id"]: item for item in document["cast"]}
    cast_ids = set(cast)
    stats = []
    for frame in document["frames"]:
        visible = [item for item in frame["entities"] if item["position"]["on_canvas"]]
        active_ids = {item["id"] for item in frame["entities"]}
        _require(
            active_ids | set(frame["inactive_ids"]) == cast_ids,
            "frame lifecycle does not partition the complete cast",
        )
        by_depth = {
            depth: sum(cast[item["id"]]["depth"] == depth for item in visible)
            for depth in ("near", "mid", "far")
        }
        stats.append({
            "timestamp_seconds": frame["timestamp_seconds"],
            "visible_cells": frame["visible_cells"],
            "stacked_cells": frame["stacked_cells"],
            "on_canvas_by_depth": by_depth,
            "off_canvas_ids": [
                item["id"] for item in frame["entities"]
                if not item["position"]["on_canvas"]
            ],
            "inactive_ids": frame["inactive_ids"],
        })
    return stats


def _verify_deep_sea():
    _configure_all_species()
    first = ascai.capture_scene(**DEEP_ARGS)
    second = ascai.capture_scene(**DEEP_ARGS)
    _require(
        ascai.render_markdown(first) == ascai.render_markdown(second),
        "deep-sea ASCAI is not deterministic",
    )
    deep_text = DEEP_SEA.read_text(encoding="utf-8")
    _require(
        ascai.render_markdown(first) == deep_text,
        "deep-sea ASCAI is stale; regenerate it with engine/ascai.py",
    )
    for heading in ("## Record", "## Environment", "## Cast", "## Reading contract"):
        _require(heading in deep_text, f"deep-sea ASCAI is missing {heading}")
    _require("## Style runs" in deep_text, "deep-sea ASCAI is missing style runs")
    _require("data:image" not in deep_text, "ASCAI must not embed screenshot data")
    _require(len(first["cast"]) == 21, "deep-sea sample must contain all 21 cast entities")
    _require(
        {item["species_code"] for item in first["cast"]}
        == set(aquarium_scene.ALL_SPECIES),
        "deep-sea sample does not cover all 20 species",
    )
    stats = _frame_stats(first)
    for frame in first["frames"]:
        _require(len(frame["ascii"]) == DEEP_ARGS["rows"], "row count mismatch")
        _require(
            all(len(row) == DEEP_ARGS["cols"] for row in frame["ascii"]),
            "character row width mismatch",
        )
        _require(frame["visible_cells"] > 0, "empty character frame")
        _require(frame["style_runs"], "full-style artifact has no color/depth runs")
    _require(
        all(frame["on_canvas_by_depth"]["near"] >= 1 for frame in stats),
        "a deep-sea frame has no near-field subject on canvas",
    )
    return first, stats


def _verify_vector_demo():
    first = glyph_vectors.capture_demo(columns=128, rows=64)
    second = glyph_vectors.capture_demo(columns=128, rows=64)
    _require(
        glyph_vectors.render_markdown(first) == glyph_vectors.render_markdown(second),
        "vector ASCAI is not deterministic",
    )
    vector_text = VECTOR_DEMO.read_text(encoding="utf-8")
    _require(
        glyph_vectors.render_markdown(first) == vector_text,
        "vector ASCAI is stale; regenerate it with engine/glyph_vectors.py",
    )
    for heading in (
        "## Record",
        "## Environment",
        "## Cast",
        "## Glyph field",
        "## Motion",
        "## Frame 0",
        "## Reading contract",
    ):
        _require(heading in vector_text, f"vector ASCAI is missing {heading}")
    for field in (
        '"projection"',
        '"bone_rotation_space"',
        '"rest_joint_space"',
        '"skinning"',
        '"tie_break"',
        '"splat_semantics"',
        '"interpolation"',
    ):
        _require(field in vector_text, f"vector ASCAI contract is missing {field}")
    _require(
        first["geometry"]["format"] == glyph_vectors.GEOMETRY_FORMAT,
        "vector geometry format mismatch",
    )
    _require(len(first["geometry"]["entities"]) == 2, "vector demo entity count mismatch")
    _require(
        all(frame["visible_cells"] for frame in first["frames"]),
        "vector demo contains an empty frame",
    )
    return first


def _verify_media():
    for path in (*REQUIRED_DOCS, POSTER, ANIMATION, CONTACT_SHEET):
        _require(path.is_file() and path.stat().st_size > 0, f"missing submission file: {path}")
    with Image.open(POSTER) as image:
        _require(image.size == (1280, 720), "demo poster must be 1280 x 720")
    with Image.open(ANIMATION) as image:
        _require(image.n_frames >= 12, "offline animation has too few frames")
        _require(image.size[0] >= 640, "offline animation is too small")
    with Image.open(CONTACT_SHEET) as image:
        _require(image.height > image.width, "contact sheet must be a vertical storyboard")
    return {
        "poster": {
            "path": POSTER.name,
            "bytes": POSTER.stat().st_size,
            "sha256": _sha256(POSTER),
        },
        "animation": {
            "path": ANIMATION.name,
            "bytes": ANIMATION.stat().st_size,
            "sha256": _sha256(ANIMATION),
        },
        "contact_sheet": {
            "path": CONTACT_SHEET.name,
            "bytes": CONTACT_SHEET.stat().st_size,
            "sha256": _sha256(CONTACT_SHEET),
        },
        "documents": [path.name for path in REQUIRED_DOCS],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=HERE / "verification.json",
        help="write a machine-readable verification report",
    )
    args = parser.parse_args(argv)
    deep, frame_stats = _verify_deep_sea()
    vector = _verify_vector_demo()
    media = _verify_media()
    report = {
        "ok": True,
        "network_required": False,
        "artifacts": {
            "deep_sea": {
                "path": DEEP_SEA.name,
                "bytes": DEEP_SEA.stat().st_size,
                "sha256": _sha256(DEEP_SEA),
                "frames": len(deep["frames"]),
                "cast": len(deep["cast"]),
                "frames_detail": frame_stats,
            },
            "vector_demo": {
                "path": VECTOR_DEMO.name,
                "bytes": VECTOR_DEMO.stat().st_size,
                "sha256": _sha256(VECTOR_DEMO),
                "frames": len(vector["frames"]),
                "entities": len(vector["geometry"]["entities"]),
            },
            "media": media,
        },
        "checks": [
            "deterministic regeneration",
            "submitted files match current exporters",
            "all required ASCAI sections and dimensions",
            "all 20 species represented",
            "each deep-sea frame has a near-field subject",
            "every cast member is explicitly active or inactive in every frame",
            "full color/alpha/depth runs present",
            "vector geometry and motion sections present",
            "vector projection, bone, skinning, tie-break and interpolation contracts present",
            "no screenshot or OCR payload embedded in ASCAI",
            "offline poster, animation and contact sheet present",
            "submission runbook, disclosure and judging docs present",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "ok": True,
        "report": str(args.output.resolve()),
        "deep_sea_sha256": report["artifacts"]["deep_sea"]["sha256"],
        "vector_sha256": report["artifacts"]["vector_demo"]["sha256"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
