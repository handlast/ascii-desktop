"""Play a glyph-vector model directly as live ASCII characters.

This is deliberately not an image or video player: every frame projects the
engine's character vectors and writes the selected glyphs into a CompactGrid
before the normal Windows character surface paints them.
"""

from __future__ import annotations

import argparse
import logging
import math
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import aquarium_scene  # noqa: E402
import desktop  # noqa: E402
import glyph_vectors  # noqa: E402
import vector_scene  # noqa: E402

try:
    import gpu_vector_engine  # noqa: E402
except ImportError:
    gpu_vector_engine = None


BACKGROUND = "#071820"
FONT = "Consolas"
FONT_SIZE = 10
TARGET_FPS = 60


def _depth_byte(world_z: float) -> int:
    # ponytail: presentation only; the selected cell already won the z-buffer.
    return max(0, min(255, round(128 + world_z * 4)))


def compose_cells(grid, cells) -> int:
    """Replace the grid with one already-selected ASCII cell per position."""
    grid.clear()
    visible = 0
    for x, y, world_z, char, color, alpha in cells:
        grid.put_authored(
            x,
            y,
            char,
            grid._resolve_color(color),
            _depth_byte(world_z),
            alpha,
            0,
        )
        visible += 1
    return visible


def compose_batch(grid, batch, glyph_chars) -> int:
    """Fill a grid from compact GPU arrays without per-cell Python objects."""
    grid.clear()
    columns = grid.cols
    xs_array = batch.xs.astype("i8")
    ys_array = batch.ys.astype("i8")
    colors_array = batch.colors.copy()
    xs = xs_array.tolist()
    ys = ys_array.tolist()
    zs = batch.zs.tolist()
    glyph_indexes = batch.glyph_indexes.tolist()
    colors = colors_array.tolist()
    alphas = batch.alphas.tolist()
    chars = grid._chars
    grid_colors = grid._colors
    depths = grid._depth
    grid_alphas = grid._alpha
    for index, x in enumerate(xs):
        y = ys[index]
        char = glyph_chars[glyph_indexes[index]]
        cell_index = y * columns + x
        chars[cell_index] = char
        grid_colors[cell_index] = colors[index]
        depths[cell_index] = _depth_byte(zs[index])
        grid_alphas[cell_index] = alphas[index]
    return len(xs)


class ColossalSquidLive:
    """Evaluate the existing squid rig and return direct character cells."""

    def __init__(self, columns: int, rows: int, backend: str = "auto", *, v1=True):
        self.entity, self.source_width, self.source_height = (
            vector_scene.build_anatomical_colossal_entity(candidate=v1)
        )
        self.motion = vector_scene._anatomical_motion(candidate=v1)
        self.v1 = v1
        self.columns = columns
        self.rows = rows
        self.source_chars = tuple(glyph.char for glyph in self.entity.glyphs)
        self.glyph_chars = self.source_chars
        self.engine = None
        available = False
        reason = "GPU module unavailable"
        if gpu_vector_engine is not None:
            available, reason = gpu_vector_engine.availability()
        if backend == "gpu" and not available:
            raise RuntimeError(f"GPU 后端不可用: {reason}")
        coverage = "source" if v1 else "detail"
        if backend in ("auto", "gpu") and available:
            self.engine = gpu_vector_engine.GpuVectorEngine(
                columns,
                rows,
                coverage=coverage,
                temporal_smoothing=0.90,
                glyph_hold_frames=3,
                component_hold_frames=3,
            )
            self.engine.prepare((self.entity,))
            self.glyph_chars = self.engine.glyph_chars
        self.backend = "gpu" if self.engine is not None else "cpu"

    def pose(self, timestamp: float) -> dict:
        pulse = 0.0
        base_scale = min(
            1.25,
            self.columns * 0.75 / self.source_width,
            self.rows * 0.72 / self.source_height,
        )
        if self.v1:
            base_scale *= 1.08
        breathe = 1.0 + 0.025 * math.sin(timestamp * 1.1) + 0.08 * pulse
        swim_phase = timestamp * 0.20
        if self.v1:
            yaw = 0.56 * math.sin(timestamp * 0.31 + 0.4)
        else:
            direction = math.tanh(4.0 * math.cos(swim_phase))
            yaw = math.pi * (1.0 - direction) / 2.0
        base_pose = {
            "anchor": [
                self.columns * (0.50 + 0.32 * math.sin(swim_phase)),
                self.rows * 0.54 + math.sin(timestamp * 0.55) * 5.0,
                0.0,
            ],
            "rotation": [
                0.62 + 0.08 * math.sin(timestamp * 0.52),
                yaw + 0.18 + 0.10 * math.sin(timestamp * 0.75) + 0.18 * pulse,
                0.08 * math.sin(timestamp * 0.83),
            ],
            "scale": [
                base_scale * breathe,
                base_scale * (1.0 + 0.012 * math.sin(timestamp * 0.85 + 0.8)),
                base_scale,
            ],
        }
        return glyph_vectors.sample_motion(
            self.motion,
            timestamp,
            base_pose=base_pose,
        )

    def cells(self, timestamp: float):
        pose = self.pose(timestamp)
        if self.engine is not None:
            frame = self.engine.render(
                {self.entity.identifier: pose},
                cell_batch=True,
            )
            return frame.cell_batch
        frame = glyph_vectors.render_frame(
            (self.entity,),
            {self.entity.identifier: pose},
            self.columns,
            self.rows,
            cells_only=True,
            coverage="source" if self.v1 else "detail",
        )
        return frame["trace"]

    def close(self):
        if self.engine is not None:
            self.engine.close()
            self.engine = None


def run(surface, source, *, clock=time.perf_counter, sleep=time.sleep) -> dict:
    """Animate until the window closes; useful with an injected test surface."""
    grid = aquarium_scene.CompactGrid(surface.cols, surface.rows)
    started = clock()
    frames = 0
    rendered_cells = 0
    vector_ms = []
    compose_ms = []
    project_ms = []
    paint_ms = []
    while surface.alive:
        desktop.pump_messages()
        if not surface.alive:
            break
        now = clock()
        project_started = clock()
        vector_started = clock()
        cells = source.cells(now - started)
        vector_ms.append((clock() - vector_started) * 1000)
        compose_started = clock()
        if source.engine is not None:
            rendered_cells += compose_batch(grid, cells, source.glyph_chars)
        else:
            rendered_cells += compose_cells(grid, cells)
        compose_ms.append((clock() - compose_started) * 1000)
        project_ms.append((clock() - project_started) * 1000)
        paint_started = clock()
        surface.draw(None, None, {}, grid=grid)
        paint_ms.append((clock() - paint_started) * 1000)
        frames += 1
        sleep(max(0.0, 1.0 / TARGET_FPS - (clock() - now)))
    elapsed = max(1e-9, clock() - started)
    return {
        "frames": frames,
        "cells": rendered_cells,
        "fps": frames / elapsed,
        "vector_median_ms": statistics.median(vector_ms) if vector_ms else 0.0,
        "compose_median_ms": statistics.median(compose_ms) if compose_ms else 0.0,
        "project_median_ms": statistics.median(project_ms) if project_ms else 0.0,
        "paint_median_ms": statistics.median(paint_ms) if paint_ms else 0.0,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="实时播放原生字符向量")
    parser.add_argument(
        "--backend",
        choices=("auto", "gpu", "cpu"),
        default="auto",
    )
    parser.add_argument(
        "--legacy-squid",
        action="store_true",
        help="preview the previous squid silhouette instead of the released v1",
    )
    parser.add_argument("--seconds", type=float, help=argparse.SUPPRESS)
    args = parser.parse_args()

    logging.basicConfig(
        filename=HERE / "vector_live_preview.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    desktop.set_dpi_aware()
    monitors = desktop.list_monitors()
    monitor = next(
        (item for item in monitors if item.get("primary")),
        monitors[0] if monitors else {
            "hmon": None,
            "rect": (0, 0, 1280, 720),
            "work": (0, 0, 1280, 720),
        },
    )
    left, top, right, bottom = monitor["work"]
    preview_size = (
        max(800, min(2460, right - left - 60)),
        max(600, min(1480, bottom - top - 70)),
    )
    surface = desktop.Surface(
        monitor,
        None,
        FONT,
        FONT_SIZE,
        BACKGROUND,
        preview=True,
        preview_size=preview_size,
    )
    source = ColossalSquidLive(
        surface.cols, surface.rows, args.backend, v1=not args.legacy_squid,
    )
    logging.info(
        "live preview backend=%s glyphs=%d bones=%d grid=%dx%d",
        source.backend,
        len(source.entity.glyphs),
        len(source.entity.bones),
        surface.cols,
        surface.rows,
    )
    deadline = (
        time.perf_counter() + max(0.1, args.seconds)
        if args.seconds is not None
        else None
    )

    def stop():
        surface.alive = False

    surface.on_close = stop
    try:
        if deadline is None:
            stats = run(surface, source)
        else:
            def timed_clock():
                if time.perf_counter() >= deadline:
                    surface.alive = False
                return time.perf_counter()

            stats = run(surface, source, clock=timed_clock)
        logging.info("live preview stopped: %s", stats)
    finally:
        source.close()
        surface.destroy()


if __name__ == "__main__":
    main()
