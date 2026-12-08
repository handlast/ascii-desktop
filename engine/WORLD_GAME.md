# Sunfall Vale

## Runtime

`world_game.py` owns the playable loop and carries all environment, characters,
effects and HUD text through one glyph-vector scene:

1. `build_world()` emits procedural terrain, the eastern stone ring, the colossus
   and roster creatures as `GlyphVector` samples.
2. `CoverageRasterizer` projects every source glyph through one shared z-buffer;
   the optional `gpu_coverage.py` backend consumes the same mutable offsets and
   active masks through one instanced OpenGL pass.
3. `SkillEffectEngine` resolves renderer-independent `SkillCommand` objects.
4. `MonsterRoster` reconciles live actors with `world-roster/1`.
5. `scene_destruction.py` moves or erases bounded authored environment cells
   through the same mutable rasterizer offsets and active mask.
6. `save_preview()` provides deterministic headless PNG acceptance frames.

Environment destruction uses the slash system's spatial hash, caps each cast
and the retained debris chunks, preserves terrain/water and character cells,
and restores every touched cell on reset. Black holes uproot nearby authored
props; spatial slash retains its more precise planar-cut path.

The Numba raster path remains the default at the current 25k-glyph scene. In
`auto` mode a scene that grows to at least 50,000 source glyphs lazily promotes
the same mutable coverage arrays to OpenGL instead of rebuilding or replacing
the rasterizer. If context creation fails, the existing Numba path completes the
frame and records `raster-fallback`. A GPU-only environment selects OpenGL
immediately instead of dropping into the slower scalar CPU path. GPU readback
still exists for the Windows character surface and is not presented as a 100×
production claim.

The colossus is 2,500-3,000 glyphs, stands 16-18 world units tall, has three
permanently fracturable armor regions, a core exposed in phase two, 750 HP and
300 poise. Arena attacks are long-arm sweep, jump quake and marked falling stone.
At low health the core charges; the golden chain can interrupt it. The boss
actively wakes when the player reaches the outer stone ring and launches its
first warning 0.35 seconds after combat begins. Spatial cuts resolve against the
actual crossed boss parts: armor plates break, while non-armor body parts receive
their own localized vector fracture and poise reaction.

## Skill contract

`skill_effects.py` defines `skill-spec/1`. Every skill explicitly declares one or
more of these channels:

- `hp_damage`
- `poise_damage`
- `control`
- `buff`
- `terrain`
- `movement`
- `summon`

Skills that reshape the authored environment also declare a bounded
`DestructionSpec`. The `skill_runtime.py` bridge applies its declared
`erase`, `blast`, `uproot`, or `shred` response through `scene_destruction.py`,
so adding a future environmental skill does not require another branch in the
game loop. Terrain, water and character cells remain protected, and every
declared effect inherits the shared per-cast and debris-chunk caps.

Current mappings:

| Skill | Channels |
|---|---|
| Spatial slash | `hp_damage`, `poise_damage`, `terrain` |
| Golden chain | `control`, `poise_damage` |

The renderer-independent command layer prevents skills from mutating rasterizer
arrays directly, except through the bounded `scene_destruction` API. Commands
are resolved once per target and cast. Multiplicative
buffs are combined before damage and poise resolution, so registration order does
not change the result. Every skill also declares a `VectorControlSpec`, so damage
numbers cannot exist without a concrete behavior for the affected glyph vectors.
The left and right mouse slots store one or two cores in `skill-loadout/1`.
`skill_composition.py` merges their declared actions without depending on slot
order:

| Components | Composite | Vector behavior |
|---|---|---|
| Slash | Spatial slash | Cut crossed parts; animate a moving blade head along the pointer curve |
| Chain | Golden chain | Pull every vector toward the target core while frozen |
| Black hole | Black hole | Attract every vector only when total vector mass is within capacity |
| Slash + chain | Time slash | Lock crossed vectors first, then apply damage, poise and displacement after 2.2 seconds |
| Slash + black hole | Gravity cut | Attract and cut simultaneously |
| Chain + black hole | Gravity bind | Attract qualifying vectors and freeze the target |

Unregistered future pairs fall back to deterministic channel/action merging.
Register a special pair only when two cores need a distinct interaction.

## Persistent documents

Runtime files live under `tmp/world-game/` by default and are ignored by Git.

### `skill-loadout/1`

```json
{
  "format": "skill-loadout/1",
  "revision": 4,
  "left": ["spatial_slash", "golden_chain"],
  "right": ["golden_chain", "black_hole"]
}
```

The game polls revisions while running. Updating a slot does not reset the
player, world cuts or the boss.

### `world-roster/1`

```json
{
  "format": "world-roster/1",
  "revision": 3,
  "spawns": [
    {
      "id": "mist-thrall-123",
      "preset": "thrall",
      "anchor": [45.0, -30.0],
      "hp": 24,
      "speed": 1.25,
      "size": 1.0,
      "builtin": false
    }
  ]
}
```

The game compares revisions every 0.5 seconds. Adding or removing a spawn updates
only actor presentation and roster state; it does not reset the player, permanent
world cuts, or an already defeated actor. A dead actor remains dead unless the
player performs an explicit reset or rechallenge.

Custom entries use `"preset": "custom"` and embed a validated
`semantic-model-plan/1` object in `plan`. Compilation happens locally through
`semantic_plan.py`; no network model is called.

### `world-save/1`

The save records:

- `first_heart_collected`
- `boss_defeated`
- `heart_pending`
- `challenges_started`
- `fastest_time_seconds`

Village progress, cut state and transient combat are not part of this save.

## Monster console

Launch `启动怪物控制台.cmd`, or press `M` in the game. The basic tab edits preset,
count, HP, speed, size and coordinates or the current crosshair point. The skill
tab composes and equips both mouse buttons. The advanced tab validates and compiles
a semantic model plan before adding it.

## Verification

`test_world_game.py` preserves the original world, collision and cut tests.
`test_world_boss.py` covers the skill channels, curve range, boss armor and phase,
poise stagger, chain interruption, player iframes/death, save fields, hot reload,
custom model validation and shared glyph depth data.

Preview scenarios:

```powershell
python engine/world_game.py --preview-dir tmp/world-boss-previews
```

Performance:

```powershell
python engine/world_game.py --benchmark-frames 120
python engine/benchmark_backends.py --backend cpu --scope full --frames 30
python engine/benchmark_backends.py --backend gpu --scope full --frames 30
```

The second and third commands must run in the same environment with both Numba
and `moderngl` installed. They report matched whole-frame medians and P95 at the
default source counts.
