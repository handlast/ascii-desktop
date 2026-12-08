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
- Added `engine/visual_director.py` as the scene-agnostic visual layer. Arbitrary
  agent-authored part names such as `forest-canopy`, `dragon-armor-left` and
  `magic-portal` now resolve to stable material classes, shared shading/detail
  defaults, opacity policy, rims, bloom, haze and vignette.
- Added `engine/SCENE_QUALITY.md` and an executable contract check. Unknown
  material names keep safe opaque defaults and are reported by
  `audit_materials()` for publication review.
- Applied semantic material shading to all three generic agent paths: scalar
  `render_frame`, NumPy/Numba compact projection, and `GpuVectorEngine`. Empty or
  unknown legacy parts keep their old colours, so existing scenes remain
  compatible while named agent materials gain stable luminance separation.
- Quantized the generic material tint once into the static source colour before
  dynamic lighting. This keeps scalar and compact cells bit-identical while
  removing the per-cell shade multiply from the frame loop.
- Added entity-context classification. A `character/*` entity resolves generic
  anatomy (`torso`, `face`, `leg-left`, `boot-right`) as creature material, and
  a `magic/*` entity resolves unnamed geometry as effect material. The existing
  semantic magic-caster scene now audits at 7,282 glyphs with zero unknown
  materials instead of relying on scene-specific names.
- Split contextual creature anatomy into `creature-body` and `creature-limb`
  profiles. Torsos and heads now use darker body values, while arms, legs, wings,
  gloves and bracers use lighter limb values with stronger rims.
- Added a regression audit over eight representative semantic scenes. Across
  37,745 glyphs, fish, crab/machine, seal, caster, interaction garden, reef,
  animal and artifact contexts all resolve with `unknown=0`.
- Re-centered generic material tint around a `0.65` reference instead of
  darkening every authored model. In the Semantic Magic Caster comparison,
  luminance standard deviation rises from 30.56 to 34.42 (+12.6%) while
  high-frequency density stays effectively flat.
- Fixed sub-cell projection so a small effect cannot disappear between four
  cells. CPU and GPU raster backends now share the same minimum visible splat
  radius.
- Replaced the NumPy bloom fallback's wrapping `roll` pass with a bounded 3x3
  maximum and matched compiled-kernel rounding. Numba-free installations now
  produce the same postprocessed frame.
- Replaced the prepared-glyph `lru_cache`'s recursive entity-tree hash with a
  bounded identity-keyed cache. Static geometry is prepared once while poses,
  skeletal animation and camera transforms remain per-frame.
- Reused immutable rest-joint locations for entities whose poses contain no bone
  rotations. Animated or partially posed skeletons still rebuild the complete
  chain, while static skeletons no longer allocate and recompute it every frame.
- Passed an entity-level skinning flag into the compiled renderer. Entities with
  no posed bones now skip every per-glyph weight loop while animated entities
  retain the complete skinning path and parity tests.
- Added identity-rotation and uniform-scale fast paths inside the compiled
  transform. These skip unneeded matrix terms and normal renormalization while
  nonuniform and rotated entities retain the full transform.
- Cached pure XYZ Euler rotation matrices by float angle tuple. Static or slowly
  changing entity and bone rotations reuse immutable matrices; continuously new
  angles still take the bounded-cache miss path.
- Added an ordered batch write path for authored glyph layers. It preserves the
  depth/alpha/multi-layer stack contract with one Python dispatch per visible
  batch instead of one call per cell.
- Extended material context to include entity name and description, and added
  common Chinese semantic names across terrain, water, architecture,
  vegetation, creature, armor, effect, structure and accent classes.
- Added bounded scene destruction through `WorldGame.destruct_environment()`.
  Black holes uproot eligible authored props through the existing spatial hash;
  erasure, blast and shred modes share capped debris physics and reset restored
  active masks and offsets. Terrain, water and character vectors are excluded.
- Moved skill-driven environment response out of game-specific branches.
  `skill_runtime.py` now owns vector fields, domains, bounded destruction,
  rewind/regeneration and reset, so agent-authored field and domain skills use
  one runtime path without direct rasterizer access.
- Added deterministic frame composition signals to `visual_director` and ASCAI
  exports: visible ratio, luminance mean/std/range, tonal bands, high-frequency
  density and bright-accent ratio. They are review evidence rather than an
  aesthetic score.
- Added a rendered-frame quality-floor regression across eight representative
  agent scenes. Every sampled frame has 15-16 luminance bands, nonzero bright
  accents, and no empty, flat, low-band, high-noise or missing-accent warning.
- Added the semantic-plan publication gate. Every primitive `part` must resolve
  through the same entity-context classifier before compilation; all example
  agent plans pass, while unknown parts fail with actionable naming guidance.
- Added P95 timing to both the offscreen benchmark and hidden-window report.
- Added a measured adaptive backend crossover. `auto` keeps the Numba path for
  the current 25k-glyph world and lazily enables OpenGL when a scene reaches
  50,000 source glyphs, reusing the existing mutable coverage arrays and falling
  back to Numba if context creation or rendering fails.
- Restored the full supplied skill and boss catalog without replacing the local
  rendering stack. The game now registers 24 table-driven skills plus
  `time_rewind` and `restore_heal`, exposes seven loadout slots, hot-loads skill
  and boss JSON blueprints, and supports six built-in bosses.
- Added Mahoraga's adaptation wheel, Sukuna's domain clash, the mirror
  phantom's refraction/echo counter, the abyss seraph's absorb-and-break phases,
  and Merlin's spell deflection, spatial blink, breakable sigil/staff, and
  Thirds phase.
- Connected `skill_runtime` destruction and restoration directly to the game:
  four bounded destruction modes, 260 affected cells per cast, six debris
  chunks, three-cell spatial scan limits, rewindable planar cuts, player healing,
  and animated environment recovery.
- Added `blueprint_loader.py` plus validated example skill and boss JSON files,
  so future agent-authored content can be registered without editing the game
  loop.

## Cleanup accounting

The baseline audit inspected named definitions that had no callers at
`26b2ef0`; the raw definition bodies total 382 lines. Conservative deletion
accounting credits 322 lines: 302 named-definition lines plus at least 20 inline
wave/reset branches. The remaining audited lines were replaced by the retained
curve-slash implementation and are not counted as raw deletion.

This is more than half of the audited invalid-definition denominator. It is not
a 50% deletion of the entire engine: the generic scene-quality pipeline and its
tests are new functionality, not dead-code cleanup.

Counting every `engine/**/*.py` and `*.pyw` file, including tests, the baseline
is 81 files / 36,823 lines and the current tree is 86 files / 37,907 lines. The
net increase is intentional shared visual functionality and regression tests.

The default `import world_game` closure dropped from 18 files / 17,711 source
lines to 8 files / 9,726 lines, a 45.1% reduction in eagerly imported source.
This is a dependency/startup result, not a claim that the repository shrank by
half.

## Performance

All runs used the same machine and `254x70` cells. The baseline scene contains
24,777 source glyphs; the visually richer candidate contains 26,985. Both run 15
characters. Candidate values below are from three separate 300-frame processes.

| Measurement | Baseline `26b2ef0` | Core candidate | Change |
|---|---:|---:|---:|
| Offscreen whole frame median | 6.596-6.816 ms | 3.762-3.840 ms | about 1.77x faster |
| Offscreen whole frame P95 | 8.822-9.568 ms | 5.545-5.653 ms | about 1.63x faster |
| Reported offscreen FPS | 146.59-151.62 | 260.42-265.85 | about 1.75x |
| Raster core median | about 1.41 ms | 1.646-1.664 ms | about 17% visual cost |
| Raster core P95 | about 1.62 ms | 1.786-1.928 ms | about 14% visual cost |

The raster core is slower because this pass adds gradient lighting, bloom,
postprocess and the revised material passes. The complete frame is still faster
because the surrounding presentation path no longer pays the unfused hot-path
cost.

The adaptive threshold was measured in one environment containing the same
Numba and OpenGL versions, with identical synthetic scenes, camera and `254x70`
canvas. Values are medians of three independent 30-frame runs:

| Source glyphs | Numba median / P95 | OpenGL median / P95 | Median change |
|---:|---:|---:|---:|
| 25,705 | 3.378 / 3.879 ms | 3.917 / 5.040 ms | OpenGL 16% slower |
| 35,000 | 3.973 / 4.879 ms | 3.649 / 4.492 ms | OpenGL 8% faster |
| 45,000 | 4.491 / 5.185 ms | 3.502 / 4.772 ms | OpenGL 22% faster |
| 50,000 | 4.693 / 5.745 ms | 3.620 / 4.710 ms | OpenGL 23% faster |
| 100,000 | 7.342 / 8.207 ms | 5.341 / 6.646 ms | OpenGL 27% faster |
| 250,000 | 15.231 / 16.462 ms | 9.495 / 11.622 ms | OpenGL 38% faster |
| 500,000 | 28.186 / 29.855 ms | 15.773 / 17.483 ms | OpenGL 44% faster |

The 50,000 threshold is deliberately above the first median crossover because
the current scene remains CPU-favoured and GPU P95 jitter is less stable around
30k-40k glyphs. These are whole `game.render` measurements, including raster,
composition and overlays; they exclude Windows surface paint and physical
display limitations.

Hidden window, `259x64`, uncapped, two independent 10-second runs:

| Stage | Baseline | Core candidate | Change |
|---|---:|---:|---:|
| `game.render` median | 6.194-6.206 ms | 4.869-4.893 ms | about 1.27x faster |
| `game.render` P95 | 6.676-6.678 ms | 5.151-5.190 ms | about 1.29x faster |
| `surface.draw` median | 4.755-4.776 ms | 2.294-2.325 ms | about 2.06x faster |
| `surface.draw` P95 | 5.253-5.290 ms | 2.891-2.896 ms | about 1.82x faster |
| Whole loop median | 11.712-11.766 ms | 7.873-7.932 ms | about 1.49x faster |
| Whole loop P95 | 13.440-13.505 ms | 9.037-9.097 ms | about 1.49x faster |
| FPS | 83.67-83.94 | 126.25-126.83 | about 1.51x |

With both versions capped at 60 FPS, the loop remains approximately 58.8 FPS.
At that cap, candidate render is 4.993 ms and paint is 2.470 ms.

A separate matched-workload run fixes the comparison at exactly 24,777 glyphs,
15 entities, `254x70`, and the same compact projection path in both worktrees.
Three alternating 120-frame runs are effectively at parity:
baseline median 8.217 ms / P95 9.131 ms; candidate median 8.175 ms / P95
8.872 ms. The integrated material path is 0.5% faster at the median and 2.8%
faster at P95 in this fixed workload after moving the tint out of the frame
loop.

The generic Semantic Magic Caster scene was also measured at `254x70` across
four alternating 120-frame runs. Against `86d6c4a`, whole-scene median fell
from 8.773 ms to 6.247 ms and P95 from 10.356 ms to 7.518 ms, improvements of
28.8% and 27.4%. This path includes environment painting, posed entities,
Numba projection, authored layer composition and scene-specific overlays.

Static multi-entity projection was measured at the same `254x70` canvas with
poses and source geometry held constant. Scaling remained approximately linear
as source glyphs doubled from 7,282 to 116,512. Three alternating 80-frame runs
at 32 entities produced:

| Measurement | Before | Candidate | Change |
|---|---:|---:|---:|
| 116,512 glyph compact projection median | 11.601 ms | 4.795 ms | 58.7% faster |
| 116,512 glyph compact projection P95 | 12.613 ms | 5.518 ms | 56.3% lower |

This workload measures compact projection only, not the final Windows paint.
The compiled-vs-scalar parity test also covers a pose with no bone entries, so
the rest-joint fast path cannot silently remove requested animation.

The same fixed `254x70` canvas was then stressed through doubling source counts:

| Entities | Source glyphs | Median | P95 | Offscreen projection FPS |
|---:|---:|---:|---:|---:|
| 8 | 29,128 | 1.784-1.844 ms | 2.322-2.449 ms | 542-561 |
| 32 | 116,512 | 5.561-5.581 ms | 6.364-6.398 ms | about 180 |
| 64 | 233,024 | 8.955-9.141 ms | 9.984-10.290 ms | 110-112 |
| 128 | 466,048 | 15.058-15.375 ms | 16.273-16.980 ms | 65-66 |

These are compact Numba projection timings with fixed poses, camera and canvas,
not end-to-end paint or hardware capacity claims. They show the current
low-resolution scene remains above 60 median projection FPS through roughly 466k
source glyphs on this machine, though P95 at that load falls below 60 FPS. Final
presentation and animation work still need separate budgets.

The optional GPU-only environment selected `backend=gpu` through `auto` and
completed 60 benchmark frames at 7.079 ms median / 8.493 ms P95. It is a working
fallback, but remains slower than the Numba raster on this machine because each
frame still reads the coverage grid back for the Windows character surface.

### Compiled coverage composition

The shared `compose_coverage` pass now dispatches to a cached Numba kernel while
keeping the original public signature and a vectorized fallback. A real-scene
buffer comparison verifies that every background, alpha, character, color and
material buffer is byte-identical to the previous NumPy composer.

Three alternating 240-frame runs used the same `254x70` canvas, 15 characters,
26,985 source glyphs and raster backend:

| Measurement | `667ae7d` | Compiled composer | Change |
|---|---:|---:|---:|
| Render median / P95 | 1.660 / 1.843 ms | 1.193 / 1.312 ms | 28.1% / 28.8% lower |
| Whole frame median / P95 | 3.957 / 5.858 ms | 3.512 / 5.436 ms | 11.2% / 7.2% lower |
| Offscreen FPS | 252.72 | 284.77 | 12.7% higher |

Two hidden-window rounds at `259x64` and five seconds showed render median
falling from 4.847-4.864 ms to 4.201-4.215 ms, while uncapped throughput rose
from 125.31-125.49 to 134.75-134.83 FPS. These are hidden-window loop
measurements, not physical-display captures.

## Visual comparison

Same scene and resolution, no temporal interpolation:

- [Baseline boss](D:/CLAUDE工作区/ascll桌面-core-v1/tmp/engine-core-final/baseline-previews/boss-front.png)
- [Candidate boss](D:/CLAUDE工作区/ascll桌面-core-v1/tmp/engine-core-final/previews/boss-front.png)
- [Baseline slash](D:/CLAUDE工作区/ascll桌面-core-v1/tmp/engine-core-final/baseline-previews/slash-flight.png)
- [Candidate slash](D:/CLAUDE工作区/ascll桌面-core-v1/tmp/engine-core-final/previews/slash-flight.png)
- [Black-hole destruction preview](D:/CLAUDE工作区/ascll桌面-core-v1/tmp/engine-core-final/previews-blackhole/black-hole.png)
- [Skill-runtime destruction preview](D:/CLAUDE工作区/ascll桌面-core-v1/tmp/engine-core-final/previews-skill-runtime/black-hole.png)
- [Skill-runtime GPU destruction preview](D:/CLAUDE工作区/ascll桌面-core-v1/tmp/engine-core-final/previews-skill-runtime-gpu/black-hole.png)
- [Six-boss render catalog](D:/CLAUDE工作区/ascll桌面-core-v1/tmp/engine-core-final/boss-catalog/catalog.png)
- [Side-by-side baseline and candidate](D:/CLAUDE工作区/ascll桌面-core-v1/tmp/engine-core-final/comparison.png)
- [Generic agent scene: baseline](D:/CLAUDE工作区/ascll桌面-core-v1/tmp/engine-core-final/semantic-baseline.png)
- [Generic agent scene: candidate](D:/CLAUDE工作区/ascll桌面-core-v1/tmp/engine-core-final/semantic-candidate.png)
- [Character hierarchy: baseline](D:/CLAUDE工作区/ascll桌面-core-v1/tmp/engine-core-final/semantic-character-hierarchy-baseline.png)
- [Character hierarchy: split body/limb](D:/CLAUDE工作区/ascll桌面-core-v1/tmp/engine-core-final/semantic-character-hierarchy.png)
- [Shared limb hierarchy: baseline / enhanced](D:/CLAUDE工作区/ascll桌面-core-v1/tmp/limb-comparison.png)

Objective proxies over the matching frames:

| Scene | Luminance standard deviation | High-frequency density |
|---|---:|---:|
| Arena wide | 15.21 -> 20.45 (+34%) | 0.0242 -> 0.0167 (-31%) |
| Boss front | 16.27 -> 20.60 (+27%) | 0.0442 -> 0.0253 (-43%) |
| Slash flight | 16.62 -> 21.34 (+28%) | 0.0441 -> 0.0271 (-39%) |

The lower high-frequency density is consistent with replacing uniform glyph
noise with larger material forms and selected detail. These numbers measure
contrast and edge density, not aesthetic quality.

The generic agent scene uses a different renderer and is reported separately:
luminance standard deviation rises from 30.56 to 34.42 (+12.6%), while
high-frequency density moves from 0.1228 to 0.1238. Its material audit reports
`unknown=0`.

The later body/limb hierarchy split changes 33,099 pixels in the same semantic
caster frame. Whole-frame luminance standard deviation remains effectively flat
(34.42 to 34.45) and high-frequency density moves from 0.1238 to 0.1233; the
visible change is localized to material separation rather than a global
brightness or noise increase.

The shared creature and boss limb profiles were then separated further:
`creature-limb` shade rose from 0.66 to 0.70 and `boss-limb` from 0.68 to 0.74,
with stronger material-specific rim light on both. Same-frame luminance standard
deviation rose from 20.80 to 21.54 on the boss front and from 22.54 to 23.26 on
slash flight; high-frequency density changed only from 0.0262 to 0.0267 and
0.0291 to 0.0295. The generic agent character frame changed 9,097 localized
pixels while whole-frame luminance standard deviation stayed effectively flat
(34.447 to 34.481). No geometry or per-frame algorithm changed.

## Verification

```powershell
python -m pytest -q .\engine
python -m unittest engine.test_skill_vectors_and_bosses engine.test_merlin_boss
python -m ruff check <changed Python files>
python .\engine\world_game.py --benchmark-frames 300 --size 254 70 --backend raster
python .\engine\world_game.py --backend raster --hidden --seconds 10
python .\engine\world_game.py --backend raster --hidden --seconds 10 --fps-limit 60
python .\engine\benchmark_backends.py --backend cpu --scope full --frames 30
python .\engine\benchmark_backends.py --backend gpu --scope full --frames 30
python -m pytest -q .\engine\test_vector_scene.py -k representative_scene_entities
GPU-venv\Scripts\python.exe .\engine\test_gpu_coverage.py
GPU-venv\Scripts\python.exe .\engine\world_game.py --benchmark-frames 120 --backend auto
```

Results: `248 passed, 19 skipped, 81 subtests passed`; GPU vector 10/10; GPU
coverage 3/3; Ruff passed. Both the Numba-free GPU environment and the combined
Numba+OpenGL environment passed the GPU suites; the live adaptive 50,000-glyph
path promoted and rendered without a GPU error.

## Remaining limits

- The literal request for 100x frame rate is impossible behind a 60 Hz display
  and Windows GDI presentation. The measured hidden-window throughput is 1.51x,
  not 100x.
- More than half of the audited zero-caller definition denominator was removed,
  but a safe whole-repository 50% deletion was not proven. Remaining files back
  wallpaper, model authoring, local scenes, exports, tests and optional fallback
  backends. Removing them would break live entry points.
- Hidden-window painting is not a physical-display capture. Visual acceptance of
  the revised material palette still belongs to the operator.
- The material audit and shared presentation contract are automatic when a scene
  uses the coverage rasterizer. Other historical renderers remain available,
  but scene authors should route new agent-generated scenes through the contract.
