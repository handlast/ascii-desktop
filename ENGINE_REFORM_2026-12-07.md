# Sunfall Vale engine reform

Branch: `codex/engine-100x-20261207`
Baseline: `26b2ef0`

## Implemented

- Vectorized the sky, horizon haze, stars and sun halo.
- Added a low-frequency bloom, vignette and HUD contrast plate. The bloom is
  Numba-compiled when available and has a NumPy fallback.
- Reworked the character-surface hot path to use compact glyph codes and cached
  atlas mappings instead of rebuilding Python strings and per-cell indexes.
- Added a dynamic OpenGL coverage backend that consumes the game's live offsets
  and active masks, including alpha and material revision handling.
- Added an automatic GPU fallback when Numba is unavailable, while keeping the
  faster Numba raster path as the default on this machine.
- Removed unreferenced slash scaffolding, unused effect protocols, and
  unreferenced helper functions.
- Kept the local optional character scene as an optional dependency; clean
  checkouts import and collect tests without its untracked asset.
- Removed the fixed 60 FPS sleep by default. `--fps-limit` restores a fixed cap.

## Measured on the existing machine

Headless world benchmark, 254×70 cells, 24,777 source glyphs, 15 characters,
300 frames:

| State | Frame median | Reported FPS |
|---|---:|---:|
| Baseline | 7.877 ms | 126.95 |
| Candidate | 5.43–5.46 ms | 183.10–184.26 |

Final stage medians in that headless path: update 0.62 ms, sky 0.56 ms,
raster 1.64 ms, cinematic postprocess 0.47 ms, HUD 0.52 ms.

Hidden preview window, 259×64 cells:

| State | Render | Paint | FPS |
|---|---:|---:|---:|
| Baseline, 60 cap | 6.49 ms | 5.33 ms | 58.29 |
| Candidate, 60 cap | 5.16 ms | 2.96 ms | 58.45 |
| Candidate, uncapped | 5.10 ms | 2.43 ms | 119.71 |

The stationary screenshot's unique RGB count increased from 10,894 to 15,097,
with sky standard deviation increasing from 20.31 to 27.74. These are visual
quality proxies, not a claim of a literal 100× improvement.

The optional live GPU coverage backend produced 116.92 FPS end-to-end in the
same benchmark because cell readback remains in the frame. It is retained as a
correctness/fallback path, not advertised as the faster primary backend.

## Verification

```powershell
python -m pytest -q .\engine
python -m ruff check <changed Python files>
python .\engine\world_game.py --backend raster --hidden --seconds 10
python .\engine\world_game.py --benchmark-frames 300
tmp\vector-engine-research\venv\Scripts\python.exe .\engine\test_gpu_coverage.py
```

Final results: `198 passed, 17 skipped, 20 subtests passed`; GPU coverage
`2 passed`; changed-file Ruff `All checks passed`; `git diff --check` clean.

## Remaining limits

- A literal end-to-end 100× FPS jump is impossible behind the monitor refresh
  and Windows character-surface presentation; the measured uncapped result is a
  real 119 FPS, not a synthetic GPU-only number.
- The explicit GPU coverage path is a correctness and fallback backend at the
  current small cell grid. PCIe readback makes it slower than Numba here. The
  full-scene visible-cell count was 12,961 versus 12,956 for the CPU path; equal
  depth ties can choose a different source glyph, so this is not pixel-exact.
- A safe whole-repository 50% source deletion was not proven. Removing another
  ~15k lines would delete active wallpaper, authoring, export or fallback
  features. The current branch removes confirmed dead paths instead.
- Human visual acceptance and a physical-display capture are still required for
  the final art direction.
