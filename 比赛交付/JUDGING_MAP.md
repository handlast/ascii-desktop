# Judging Map

| Common judging question | Evidence in this package |
|---|---|
| Is the idea clear in one sentence? | README tagline: traceable character life that AI can read without screenshots. |
| Does it run? | Double-click `START-DEMO.cmd`; verify first with `-NoLaunch`. |
| Is the visual result distinctive? | Poster, GIF, desktop preview, three-distance marine species, interaction. |
| Is there technical depth? | Semantic glyphs, depth compositing, normals, bone weights, occlusion, direct ASCAI export. |
| Is it understandable? | Human-visible ASCII canvas plus tables in one portable Markdown artifact. |
| Can AI judge it without images? | Both ASCAI samples expose source layout, entity semantics, motion, depth/style runs, and traces. |
| Is it reproducible? | Deterministic seed, exact source regeneration, SHA-256 verification, automated tests. |
| Is there product potential? | Editable character scenes, AI-readable creative tools, accessibility, wallpaper and generative-art workflows. |
| Are limitations honest? | Windows dependency, Pillow requirement, sparse vector geometry, key-sample motion semantics. |
| Is prior work disclosed? | `AI_DISCLOSURE.md` separates baseline and submission contribution. |

## Strongest 15-second proof

Open either ASCAI file and ask a text-only model:

> Which species are in the near field, what happens between frame 0 and frame 3,
> and where is depth/color evidence for that answer?

The answer can cite exact rows, entity tables, style runs, and traces rather than
guessing from a compressed screenshot.

