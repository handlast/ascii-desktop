# Sunfall Vale core reform

Branch: `codex/sunfall-core-v1`

Baseline: `26b2ef0`

This pass keeps the playable renderer and all local entry points intact while
separating optional authoring, desktop and legacy scene code from the game's
default import path.

## Changes

- Moved `CompactGrid` into `engine/compact_grid.py`. `world_game.py` imports it
  directly, so the game no longer imports the aquarium, fish artwork or desktop
  wallpaper modules merely to allocate a frame.
- Deferred the desktop binding, semantic model compiler and optional GPU module
  until their feature is used.
- Removed the unused `aquarium_scene._setup_legacy` branch and the complete
  straight-wave slash path. The live game now has one curve-slash implementation
  instead of a curved path plus an unreachable test-only planar path.
- Removed other zero-reference helpers and restored the missing `F` key binding
  for the existing data-fracture feature.
- Reused the writable `CompactGrid` buffers directly instead of copying and
  rebuilding full-frame arrays.
- Vectorized per-actor cut offsets and cached resolved palette colours.
- Reduced high-frequency material glyph density, added smooth area lighting,
  brighter boss limb separation and green canopy rims.
- Added P95 timing to both the offscreen benchmark and hidden-window report.

## Cleanup accounting

The complete `engine/` source at the parent commit was 34,857 lines. The current
tree is 34,550 lines: 307 fewer lines overall. Production files account for a net
310-line reduction; test lines increased by three.

At least 322 lines came from named definitions proven to have no callers:

- `aquarium_scene._setup_legacy`: 188 lines.
- Obsolete slash definitions and helpers: 89 lines.
- `Roster.target_map`, `Roster.damage_actor`, boss armour helper, unused cross
  product and derived effect total: 45 lines.

Additional wave-loop, wave-draw and reset branches were removed with the
straight-wave path. `CompactGrid`'s 183-line extraction is a move, not counted as
deletion.

The default `import world_game` closure dropped from 18 files / 17,711 source
lines to 7 files / 9,437 lines, a 46.7% reduction in eagerly imported source.
This is a dependency/startup result, not a claim that the whole repository shrank
by half.

## Performance

All runs used the same machine, `254x70` cells, 24,777 source glyphs and 15
characters. Offscreen values are medians of three separate 300-frame processes.

| Measurement | Baseline `26b2ef0` | Core candidate | Change |
|---|---:|---:|---:|
| Offscreen whole frame median | 6.660 ms | 4.116 ms | 1.62x faster |
| Offscreen whole frame P95 | 8.939 ms | 6.317 ms | 1.42x faster |
| Reported offscreen FPS | 150.15 | 242.96 | 1.62x |
| Raster core median | 1.407 ms | 1.742 ms | +19% visual cost |
| Raster core P95 | 1.616 ms | 1.982 ms | +23% visual cost |

The raster core is slower because this pass adds gradient lighting, bloom,
postprocess and the revised material passes. The complete frame is still faster
because the surrounding presentation path no longer pays the unfused hot-path
cost.

Hidden window, `259x64`, uncapped, two independent 10-second runs:

| Stage | Baseline | Core candidate | Change |
|---|---:|---:|---:|
| `game.render` median | 6.200 ms | 4.989 ms | 1.24x faster |
| `game.render` P95 | 6.677 ms | 5.323 ms | 1.25x faster |
| `surface.draw` median | 4.766 ms | 2.395 ms | 1.99x faster |
| `surface.draw` P95 | 5.272 ms | 3.095 ms | 1.70x faster |
| Whole loop median | 11.739 ms | 8.123 ms | 1.45x faster |
| Whole loop P95 | 13.473 ms | 9.484 ms | 1.42x faster |
| FPS | 83.8 | 122.3 | 1.46x |

With both versions capped at 60 FPS, the loop remains approximately 58.8 FPS.
The cap is therefore reported separately from throughput. At that cap, render
dropped from 6.31 ms to 5.06 ms and paint from 4.98 ms to 2.42 ms.

The optional GPU-only environment selected `backend=gpu` through `auto` and
completed 120 benchmark frames at 6.867 ms median / 8.426 ms P95. It is a working
fallback, but remains slower than the Numba raster on this machine because each
frame still reads the coverage grid back for the Windows character surface.

## Visual comparison

Same scene and resolution, no temporal interpolation:

- [Baseline boss](D:/CLAUDE工作区/ascll桌面-core-v1/tmp/engine-core-final/baseline-previews/boss-front.png)
- [Candidate boss](D:/CLAUDE工作区/ascll桌面-core-v1/tmp/engine-core-final/previews/boss-front.png)
- [Baseline slash](D:/CLAUDE工作区/ascll桌面-core-v1/tmp/engine-core-final/baseline-previews/slash-flight.png)
- [Candidate slash](D:/CLAUDE工作区/ascll桌面-core-v1/tmp/engine-core-final/previews/slash-flight.png)

Objective proxies over the matching frames:

| Scene | Unique RGB | Luminance standard deviation |
|---|---:|---:|
| Arena wide | 10,749 -> 15,396 | 15.21 -> 20.19 |
| Boss front | 13,094 -> 19,825 | 16.27 -> 22.11 |
| Slash flight | 14,328 -> 21,098 | 16.62 -> 22.69 |

High-frequency edge density fell at the same time, consistent with replacing
uniform glyph noise with larger material forms and selected detail. These
numbers measure contrast and colour diversity, not aesthetic quality.

## Verification

```powershell
python -m pytest -q .\engine
python -m ruff check <changed Python files>
python .\engine\world_game.py --benchmark-frames 300 --size 254 70 --backend raster
python .\engine\world_game.py --backend raster --hidden --seconds 10
python .\engine\world_game.py --backend raster --hidden --seconds 10 --fps-limit 60
GPU-venv\Scripts\python.exe .\engine\test_gpu_coverage.py
GPU-venv\Scripts\python.exe .\engine\world_game.py --benchmark-frames 120 --backend auto
```

Results: `198 passed, 17 skipped, 20 subtests passed`; GPU coverage 2/2; Ruff
passed; both auto/GPU smoke paths completed without Numba.

## Remaining limits

- The literal request for 100x frame rate is impossible behind a 60 Hz display
  and Windows GDI presentation. The measured hidden-window throughput is 1.46x,
  not 100x.
- A safe whole-repository 50% deletion was not proven. Remaining files back
  wallpaper, model authoring, local scenes, exports, tests and optional fallback
  backends. Removing them would break live entry points.
- Hidden-window painting is not a physical-display capture. Visual acceptance of
  the revised material palette still belongs to the operator.
