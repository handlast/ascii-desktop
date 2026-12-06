"""Compare fresh JSON decoding per frame versus prepared CPU replay."""

import argparse
import json
import math
from pathlib import Path
from statistics import median
from time import perf_counter

import glyph_scene_io as io


def benchmark(source, frames=120):
    started = perf_counter()
    ready = io.prepare_source(source)
    prepare_ms = (perf_counter() - started) * 1000
    raw, prepared = [], []

    def once(t):
        return io.render_source(source, t)

    for t in (0, 1/60, 2/60):
        once(t)
        ready.render(t)

    for i in range(frames):
        t = i / 60
        runs = [(once, raw), (ready.render, prepared)]
        if i % 2:
            runs.reverse()
        for render, values in runs:
            started = perf_counter()
            render(t)
            values.append((perf_counter() - started) * 1000)

    def stats(values):
        values.sort()
        return {
            "median_ms": round(median(values), 3),
            "p95_ms": round(values[math.ceil(len(values) * 0.95) - 1], 3),
        }

    return {
        "scope": "CPU offscreen glyph scene; no desktop painting, GPU, or collision",
        "frames_per_path": frames,
        "entities": len(source["entities"]),
        "glyphs": sum(len(e["glyphs"]) for e in source["entities"]),
        "one_time_prepare_ms": round(prepare_ms, 3),
        "decode_each_frame": stats(raw),
        "prepare_once": stats(prepared),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("--frames", type=int, default=120)
    args = parser.parse_args()
    if not 1 <= args.frames <= 2000:
        parser.error("--frames must be 1–2000")
    source = json.loads(args.scene.read_text(encoding="utf-8"))
    print(json.dumps(benchmark(source, args.frames), indent=2))


if __name__ == "__main__":
    main()
