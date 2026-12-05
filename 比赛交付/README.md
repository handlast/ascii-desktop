# ASCAI DeepSea Hackathon Submission

> A traceable character life engine: ASCII organisms built from editable glyphs,
> animated with scene semantics, and exported as one file that AI can read without
> screenshots or OCR.

## What this is

ASCAI DeepSea is a Windows desktop-scale ASCII ecosystem and a source format for
AI-native review:

- 20 species, each with near, middle, and far character models.
- Per-glyph color, alpha, depth, part, and optional bone weights.
- Procedural light, caustics, bubbles, plankton, kelp, coral, and feeding interaction.
- A single-file ASCAI artifact containing exact character rows, entity semantics,
  multiple motion samples, palette counts, and full color/alpha/depth runs.
- Vector demonstrations with hard-surface normals, a five-bone soft-body chain,
  cross-object occlusion, and source-glyph traces.

The visual result is generated from character data. ASCAI is exported directly
from the same scene and grid; it is not reconstructed from a screenshot.

## Fast path

1. Install Python 3.9+ with tkinter and `pip install Pillow`.
2. Double-click `START-DEMO.cmd`.
3. The launcher verifies both ASCAI artifacts, then opens the normal-window preview.

For verification without opening a window:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\START-DEMO.ps1 -NoLaunch
```

The default preview does not install startup tasks, change the Windows wallpaper,
or require network access.

## What the judge can inspect without running Windows UI

- `Ascll-DeepSea.ascai.md`: a 192 x 54 sea scene with 21 entities, four sampled
  frames, full style runs, and all 20 species represented.
- `Ascll-Vector-Demo.ascai.md`: character-vector geometry, normal lighting,
  bone skinning, occlusion records, and per-cell winning-glyph traces.
- `demo-poster.png`: deterministic still of the running scene.
- `demo-loop.gif`: offline motion fallback.
- `verification.json`: hashes, frame health, and the machine-readable verification
  result produced from the current exporters.
- `AI_REVIEW_PROOF.md`: a text-only, line-cited review showing what can be answered
  directly from the artifact.

## Evidence

The submission verifier checks:

- Submitted ASCAI files exactly regenerate from the current source at deterministic
  seed 37.
- Every deep-sea frame has all three depth bands represented on canvas and at least
  one near-field subject.
- Canvas sizes, style runs, all 20 species, 21 cast entries, and non-empty frames.
- Vector geometry/motion sections, two entities, and four rendered frames.
- No network access is required.

The full automated project suite is the next layer of verification:

```powershell
python -m pytest -q engine
```

## Originality and prior work

This is not presented as a new project built entirely from zero. It includes a
pre-existing Windows ASCII wallpaper baseline, locally developed marine scenes,
and AI-assisted implementation. The distinctive submission contribution is:

- the ASCAI/1 source representation and exhaustive scene-to-text exporter;
- the semantic glyph-vector extension with bones, normals, occlusion, and traces;
- the three-distance natural-character marine ecosystem and desktop interaction;
- the offline verification and deterministic regeneration path.

See `AI_DISCLOSURE.md` before entering an event with different eligibility rules.

## Known limits

- The production launcher is Python and requires Pillow for full alpha/subcell
  composition; GDI fallback is less expressive.
- The native desktop renderer prototype is not yet the production entry point.
- The character-vector scene is a sparse glyph-field, not a triangle mesh or
  physical volumetric renderer.
- Frames in ASCAI are deterministic key samples, not a full recording. Motion
  tracks are authoritative for vector scenes; the desktop scene has no intermediate
  interpolation contract.
- Wallpaper placement behind desktop icons requires an interactive Windows session.
  The normal-window preview and static/animated media are the offline fallback.

## License

The local engine is MIT licensed. Third-party reference snapshots are not runtime
dependencies. See `THIRD_PARTY.md` for boundaries.

