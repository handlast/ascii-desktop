# Generated scene quality contract

This contract applies to game scenes produced by agents on top of the glyph
vector engine. Scene-specific art may add detail, but it must not bypass these
shared defaults.

## 1. Use semantic material names

Every glyph must have a stable, non-empty `part`. Use names that describe role
rather than a particular instance:

- `stone-floor`, `forest-canopy`, `harbor-water`
- `dragon-armor-left`, `boss-upper-arm-right`
- `tower-window`, `bridge-rail`, `magic-portal`

`visual_director.classify_material()` resolves these names into terrain, water,
architecture, structure, vegetation, creature, boss body/limb, armor, effect,
accent or unknown. Unknown names retain safe opaque defaults, but a production
scene should keep the unknown ratio at zero.

```python
import visual_director

report = visual_director.audit_entities(entities)
assert report["unknown"] == 0
```

`audit_entities()` also uses each entity's `kind`, `material`, `name` and
`description` as context. This resolves agent-authored anatomy such as `torso`,
`face`, `leg-left` or `boot-right` on a character entity, unnamed geometry on a
`magic/*` entity, and descriptive metadata for otherwise generic parts. Common
Chinese semantic names are recognized too, including `森林树冠`, `石质地面`,
`魔法法阵` and `护甲`. After explicit armor, effect, structure, environment and
accent rules have run, remaining character parts safely inherit creature
material instead of falling back to unknown.

Character context is further split into `creature-body` and `creature-limb`
when anatomy tokens are present. Torsos and heads use a darker body profile;
arms, legs, wings, hands and similar parts use a lighter limb profile with a
stronger rim, so agent-authored characters keep readable internal hierarchy
without scene-specific overrides.

`semantic_plan.validate_plan()` applies the same context rules before model
compilation and rejects any primitive whose `part` remains unknown. The error
lists the offending part names and semantic naming examples, so an agent cannot
silently publish a flat material fallback through the declarative model path.

## 2. Inherit shared visual rules

`visual_director.material_profile()` supplies:

- base luminance and glyph-detail density;
- whether the material contributes an opaque silhouette;
- an edge/rim multiplier for characters, vegetation, architecture and armor.

Do not give glowing effects, cables, grass blades or windows an opaque base
block. Do not flatten armor, creature limbs and terrain to the same brightness.
Finite glyphs retain at least one visible cell even when their projected center
falls between four cells; effects must not disappear because their material
coverage is sparse.

Scalar `glyph_vectors.render_frame`, compact NumPy/Numba projection and
`GpuVectorEngine` all apply the same known-material shade. Empty or unknown
legacy parts retain their authored colour for compatibility; new published
scenes should still prefer semantic names. The generic-model tint is compressed
around a `0.65` material reference because authored scenes already contain
lighting and a uniform downward tint would reduce contrast. The stronger
absolute material separation is reserved for scenes using the coverage
rasterizer.

## 3. Apply the shared frame pass

The final packed frame should use the same bloom, horizon haze and vignette path:

```python
visual_director.apply_postprocess(
    background,
    glyphs,
    alpha,
    chars,
    haze,
    vignette,
    columns,
    rows,
)
```

Numba is used when available; the NumPy implementation is the fallback. This
keeps generated scenes consistent across Numba and GPU-only installations. The
fallback is regression-tested against the compiled kernel, including frame-edge
bloom and the top-sky token mask.

## 4. Required visual hierarchy

Every generated scene must contain, where applicable:

1. A background field with more than one luminance level.
2. Opaque base masses so objects survive at low character density.
3. A readable silhouette or rim for interactive characters and foreground props.
4. Sparse detail glyphs instead of uniform high-frequency texture.
5. A brighter accent for eyes, cores, projectiles and interactive targets.

The current defaults intentionally reduce terrain and canopy detail density.
Agents should add local landmarks and silhouette changes instead of raising
detail everywhere.

## 5. Acceptance

Before a scene is published:

```powershell
python engine\world_game.py --preview-dir tmp\scene-review --backend raster
python engine\world_game.py --benchmark-frames 300 --backend raster
python -m pytest -q engine\test_visual_director.py
python -m pytest -q engine\test_vector_scene.py -k representative_scene_entities
GPU-venv\Scripts\python.exe engine\test_gpu_coverage.py
```

Inspect at least one wide frame, one close character frame and one active-effect
frame. Record the unknown-material count, render median/P95, whole-frame
median/P95 and whether the frame was physically visible. Headless or hidden
window timings must not be described as monitor-presented FPS.

`visual_director.frame_metrics()` reports visible coverage, luminance mean,
standard deviation, range, tonal bands, high-frequency density and bright-accent
ratio. ASCAI exports include those signals for every deterministic key frame.
They are objective review evidence, not an aesthetic pass/fail score.

New generic rules belong in `visual_director.py`. Scene-specific palette
overrides may remain beside the scene, but they must preserve the material
categories, occlusion behavior and silhouette defaults.
