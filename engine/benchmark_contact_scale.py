"""Stress sparse 3D contacts with many glyph objects (offscreen CPU)."""

import argparse
import json
import math
from statistics import median
from time import perf_counter

import glyph_interaction
import glyph_scene_io as io
import glyph_vectors as gv
import motion_presets as presets


def build(count):
    motions, entities = {}, []
    vectors = tuple(gv.GlyphVector((x, y, z), (0, 0, 1), "▓", "#6688aa")
                    for x in (0, 1) for y in (0, 1) for z in (0, 1))
    for i in range(count):
        identifier = f"mover-{i:04d}"
        anchor = [5 + 6 * (i % 24), 5 + 4 * (i // 24), 0]
        if i == 1:
            anchor[0] = 7  # One pair whose volume touches or overlaps.
        entities.append(gv.VectorEntity(identifier, identifier, "benchmark", "test", vectors))
        motions[identifier] = presets.motion(
            {"anchor": anchor}, [presets.sine(("anchor", 0), 0.15, 0.4, (i % 5) / 5)]
        )
    # Serialize directly: no need to capture or benchmark a cached reference frame.
    return io.engine_source({
        "title": "sparse collision stress",
        "geometry": {"format": gv.GEOMETRY_FORMAT, "entities": [gv._serialize_entity(e) for e in entities]},
        "canvas": {"columns": 152, "rows": 8 + math.ceil(count / 24) * 4, "cell_aspect": 2.1},
        "motion": motions,
    })


def run(count, frames):
    source = build(count)
    sampler = glyph_interaction.PreparedContacts(source, include_cross_occlusions=False)
    elapsed = []
    max_candidates = 0
    max_contacts = 0
    theoretical = count * (count - 1) // 2
    for i in range(frames):
        started = perf_counter()
        report, _frame = sampler.sample(i / 60)
        elapsed.append((perf_counter() - started) * 1000)
        max_candidates = max(max_candidates, report["broad_phase"]["candidates"])
        max_contacts = max(max_contacts, len(report["contacts"]))
    return {
        "scope": "CPU offscreen raster and vector contact; sparse scene; no Windows/GPU window",
        "objects": count, "glyphs_per_object": 8, "frames": frames,
        "all_entity_pairs": theoretical, "max_candidate_pairs": max_candidates,
        "max_contact_pairs": max_contacts,
        "median_ms": round(median(elapsed), 3),
        "p95_ms": round(sorted(elapsed)[math.ceil(len(elapsed) * 0.95)-1], 3),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--objects", type=int, default=120)
    parser.add_argument("--frames", type=int, default=60)
    args = parser.parse_args()
    if not 2 <= args.objects <= 500 or not 1 <= args.frames <= 600:
        parser.error("expected 2–500 objects and 1–600 frames")
    print(json.dumps(run(args.objects, args.frames), indent=2))


if __name__ == "__main__":
    main()
