# ASCAI · Universal 100-Rule Vector Physics & Combat Engine (Hackathon Edition)

> **Why this engine wins**: Instead of heavy rigid-body fracture meshes and hardcoded `N × N` skill-interaction spaghetti, **everything** — 116m skyscrapers, shockwaves, 8D magic-vs-physical clashes, character counterplay, and domain expansions — is encoded as compact **spatial & attribute vectors** solved in vectorized NumPy SIMD and streamed via binary `VEC1` deltas to a single-draw-call WebGL2 cel-shaded renderer.

### Core Technical Breakthroughs
- **100-Rule Universal Vector Engine (`engine/vector_rules_100.py` & [docs/VECTOR_ENGINE_100_RULES.md](docs/VECTOR_ENGINE_100_RULES.md))**:
  - **R01–R20 (Skill Clash & 8D Attribute Matrix)**: Opposing equal shockwaves cancel mid-air (`F1 + F2 -> 0`); cross-attribute clashes (Magic vs. Physical, Spatial vs. Slash, Thermal × Dust) resolve in `O(1)` via an 8×8 attribute interaction matrix; opposing Spatial Pull + Push (`Blue + Red`) fuse into a singularity (`Hollow Purple`).
  - **R21–R40 (Zero-Overhead Vector Destruction)**: 43,000+ skyscraper/street vectors displaced in `<0.5 ms` via NumPy SIMD; universal gravity-support flood-fill detaches and topples unsupported upper skyscrapers with secondary ground craters.
  - **R41–R60 (Tactical Counterplay & Power-Scale Arbitration)**: Peer-tier combatants read incoming threat vectors and execute perpendicular flash-step evades, parries, and punish windows; overwhelming power-scale gaps (`>= 3.2x`) bypass counterplay for instant obliteration.
  - **R81–R100 (Hackathon Performance & LLM-Native Vector API)**: `VEC1` binary delta stream cuts bandwidth by >95%, renders 43,000+ vectors in 1 GPU draw call, and exposes a JSON-to-Vector compiler so LLMs can author skills and direct building collapses natively.

---

# ASCAI · Sunfall Vale

Sunfall Vale is a playable first-person action prototype built on the existing
ASCAI character-vector engine. Explore a procedural valley, wake five solar
fires, enter the eastern stone ring, break the three armor plates of the original
Sunfall Colossus, and claim its Stone Heart.

## Play the Three.js hackathon game

On Windows, install the dependencies with `python -m pip install -r requirements.txt`,
then double-click **`启动黑客松-日漫3D版.cmd`**. This is the single supported
double-click launcher for the Three.js Shibuya duel with manga-style cast captions.
It opens the browser at `http://127.0.0.1:8765/` after the server starts.
For the same entry point and setup details, see [ANIME_ARENA.md](ANIME_ARENA.md).

## Legacy native previews: Sunfall Vale and Shibuya Crossing

On Windows, install 64-bit Python 3.12 with tkinter and add it to PATH.
From the repository root, install the game dependencies once:

```powershell
python -m pip install -r requirements.txt
```

For native rendering and engine comparisons only: `启动日光谷.cmd` opens the
original valley, `启动大涩谷.cmd` opens Shibuya, and
`启动大涩谷-五条悟VS宿傩.cmd` opens its native duel preset.
`启动大涩谷-真彩3D版.cmd` uses the native pixel renderer. None of these
loads the Three.js page or its manga captions.

```powershell
.\启动日光谷.cmd
```

- `WASD` move, mouse turns the camera, `Space` jumps, `Shift` runs.
- `F` fractures the nearby cyan data stone.
- Hold and drag the left mouse button to draw a spatial slash. Its world length
  grows from 10 to 32 units, and a bright curved wave travels down that path.
- The left and right buttons use the loadout configured in the game console.
  Each slot accepts up to five skill cores; keys `1` through `5` cast the
  additional configured slots. For example, spatial slash + golden chain means
  a delayed Time Slash.
- Twenty-six skills include spatial cutting, gravity, arcane elements, three
  domain expansions, Noita-style wand modifiers, time rewind, and regeneration.
- `M` opens the monster and skill console, `E` calls the colossus from the arena monument,
  and `R` resets the run.
- The roster console can spawn six built-in bosses: the Sunfall Colossus,
  Mahoraga, Sukuna's vessel, the mirror phantom, the abyss seraph, and Merlin.
  JSON files under `engine/data/bosses/` can register additional bosses.

For headless verification:

```powershell
python .\engine\world_game.py --headless --backend raster
python -m pytest -q .\engine
python .\engine\world_game.py --preview-dir .\tmp\world-boss-previews
python .\engine\world_game.py --benchmark-frames 240
```

The playable game, boss, skills and roster runtime are new work. The pre-existing
ASCAI glyph-vector renderer, desktop surface and semantic model compiler are reused
as the rendering and character-authoring engine. Architecture and file formats are
documented in [engine/WORLD_GAME.md](engine/WORLD_GAME.md).

The live window runs uncapped by default. Use `--fps-limit 60` when a fixed cadence
is preferable for power or temperature. `--backend gpu` selects the optional
OpenGL coverage rasterizer after installing `requirements-gpu.txt`; automatic
startup keeps the faster Numba raster path for the current scene and promotes
large scenes of at least 50,000 source glyphs to OpenGL. GPU-only installations
select OpenGL immediately.

## Run the hackathon demo

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\比赛交付\START-DEMO.ps1 -NoLaunch
.\比赛交付\START-DEMO.cmd
```

The first command runs deterministic artifact verification. The second launches a
native deep-sea wallpaper preview without installing a startup task or changing
the wallpaper. This is a separate submission artifact, not the Three.js duel.

For the native glyph-vector player, double-click
`启动字符向量实时预览.cmd`. It opens a separate live ASCII window; every frame is
projected from source glyph vectors and painted by the character surface. The GPU
environment in `tmp/vector-engine-research/venv` enables batched OpenGL rendering;
without it the same window falls back to the CPU renderer.

## Submission package

- Overview: [比赛交付/README.md](比赛交付/README.md)
- 120-second runbook: [比赛交付/RUNBOOK.md](比赛交付/RUNBOOK.md)
- Primary AI-readable scene: [比赛交付/Ascll-DeepSea.ascai.md](比赛交付/Ascll-DeepSea.ascai.md)
- Vector, normals and bone demo: [比赛交付/Ascll-Vector-Demo.ascai.md](比赛交付/Ascll-Vector-Demo.ascai.md)
- Text-only review proof: [比赛交付/AI_REVIEW_PROOF.md](比赛交付/AI_REVIEW_PROOF.md)
- Offline runnable zip: [比赛交付/Ascll-DeepSea-Hackathon.zip](比赛交付/Ascll-DeepSea-Hackathon.zip)
- Package checksum and smoke-test record: [比赛交付/package-info.json](比赛交付/package-info.json)

## Core features

- 20 species with separate near, middle and far character models.
- Procedural deep-sea lighting, particles, bubbles, kelp, coral and depth compositing.
- Desktop click-to-feed behavior for nearby fish.
- Editable per-glyph color, alpha, offsets, layers and scene controls.
- Optional `glyph-field/1` vectors with normals, depth, bone weights, occlusion and
  source-glyph traces.
- Native live ASCII preview with `source` coverage for exact model splats and
  `detail` coverage for dense source samples plus multi-round engine-level
  interior-hole closure and sparse-glyph ink normalization.
- Anatomical component IDs keep limbs separate during coverage repair; sparse
  tentacle surfaces remain editable glyphs instead of being flattened.
- Released colossal-squid v1: weighted mantle, rounded terminal fins, two eyes,
  eight arms, two hooked tentacles, and a bounded side-on patrol that avoids
  front-on silhouette collapse. Preview: [squid](预览-大王酸浆鱿-v1.png),
  [integrated desktop](预览-大王酸浆鱿-v1-整屏.png); release record:
  [大王酸浆鱿-v1.release.json](大王酸浆鱿-v1.release.json).
- ASCAI/1 direct export from the renderer's scene and grid, never from a screenshot.

## Requirements

- Windows 10 or 11 for desktop placement and the production GDI character surface.
- 64-bit Python 3.12 with tkinter is recommended for the game.
- Install Pillow, NumPy, Numba and SciPy with `python -m pip install -r requirements.txt`.
- pytest for the full development suite; the standalone submission verifier does not
  require it.

## Verification

```powershell
python .\比赛交付\verify_submission.py
python -m pytest -q .\engine
```

Agent-generated scenes must follow [engine/SCENE_QUALITY.md](engine/SCENE_QUALITY.md).
The shared material/quality pipeline, scene-destruction API, benchmark boundaries
and remaining physical-display acceptance limits are recorded in
[ENGINE_CORE_REFORM_2026-12-07.md](ENGINE_CORE_REFORM_2026-12-07.md).

See [比赛交付/verification.json](比赛交付/verification.json) for artifact hashes,
frame health and the current verification result.

## License and disclosure

The local engine is MIT licensed. See [比赛交付/THIRD_PARTY.md](比赛交付/THIRD_PARTY.md)
and [比赛交付/AI_DISCLOSURE.md](比赛交付/AI_DISCLOSURE.md) for research-input,
prior-work and AI-use boundaries.
