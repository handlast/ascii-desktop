"""Compare whole-frame Numba and OpenGL coverage backends on matched workloads."""

import argparse
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

import numpy as np


def p95(values):
    return statistics.quantiles(values, n=20)[18]


def resized(values, count):
    copies = max(1, (count + len(values) - 1) // len(values))
    if values.ndim == 1:
        return np.tile(values, copies)[:count]
    return np.tile(values, (copies, 1))[:count]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", choices=("cpu", "gpu"), required=True)
    parser.add_argument("--scope", choices=("raster", "full"), default="raster")
    parser.add_argument("--frames", type=int, default=20)
    parser.add_argument(
        "--counts",
        default="24777,116512,233024,466048",
    )
    args = parser.parse_args()
    if args.frames < 2:
        parser.error("--frames must be at least 2 for P95")

    engine_dir = Path(__file__).resolve().parent
    if str(engine_dir) not in sys.path:
        sys.path.insert(0, str(engine_dir))
    import world_game

    if args.backend == "cpu" and world_game.njit is None:
        parser.error("--backend cpu requires numba")
    world = world_game.build_world()
    source = world_game.CoverageRasterizer(world.entity)
    counts = tuple(int(value) for value in args.counts.split(","))
    camera = world_game.FlyCamera(
        position=(
            world.start[0],
            world_game.ground_height(*world.start) + world_game.EYE_HEIGHT,
            world.start[1],
        ),
        yaw=0.0,
        pitch=-0.035,
    )
    results = []
    for count in counts:
        if args.scope == "full":
            directory = tempfile.TemporaryDirectory(
                prefix="coverage-backend-benchmark-"
            )
            game = world_game.WorldGame(
                254,
                70,
                backend="gpu" if args.backend == "gpu" else "raster",
                runtime_dir=Path(directory.name),
            )
            rasterizer = game.rasterizer
        else:
            game = None
            rasterizer = world_game.CoverageRasterizer(
                world.entity,
                gpu=args.backend == "gpu",
            )
        rasterizer.positions = resized(source.positions, count)
        rasterizer.offsets = resized(source.offsets, count)
        rasterizer.colors = resized(source.colors, count)
        rasterizer.alphas = resized(source.alphas, count)
        rasterizer.char_codes = resized(source.char_codes, count)
        rasterizer.coverage = resized(source.coverage, count)
        rasterizer.part_ids = resized(source.part_ids, count)
        rasterizer.active = resized(source.active, count)
        rasterizer.static_revision += 1
        try:
            for _ in range(3):
                if game is None:
                    frame = rasterizer.render(camera, 254, 70, 2.0)
                else:
                    frame = game.render()
            del frame
            times = []
            for _ in range(args.frames):
                started = time.perf_counter()
                if game is None:
                    frame = rasterizer.render(camera, 254, 70, 2.0)
                else:
                    frame = game.render()
                times.append((time.perf_counter() - started) * 1000.0)
            visible = (
                int(np.count_nonzero(frame[2]))
                if game is None
                else game.last_visible_cells
            )
        finally:
            if game is not None:
                game.close()
                directory.cleanup()
            else:
                rasterizer.close()
        results.append(
            {
                "backend": args.backend,
                "scope": args.scope,
                "requested_glyphs": count,
                "actual_glyphs": len(rasterizer.positions),
                "grid": [254, 70],
                "frames": args.frames,
                "visible_cells": visible,
                "frame_median_ms": round(statistics.median(times), 3),
                "frame_p95_ms": round(p95(times), 3),
            }
        )
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
