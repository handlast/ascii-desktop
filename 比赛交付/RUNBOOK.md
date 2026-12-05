# 120-Second Demo Runbook

## Preflight

Run `START-DEMO.ps1 -NoLaunch` once. Confirm `verification.json` says `"ok": true`.
Keep `demo-poster.png` and `demo-loop.gif` open in separate windows as fallback.

## Live flow

| Time | Action | Line to say |
|---|---|---|
| 0-12s | Show the preview window or desktop wallpaper | "Every visible shape is generated from characters and colors, not a pre-rendered video." |
| 12-28s | Point to near, middle, and far organisms | "The same species has separate models for three viewing distances; foreground depth occludes the layers behind it." |
| 28-42s | Click an empty part of the scene | "The desktop is interactive. Food appears, fish turn toward it, and nearby fish consume it." |
| 42-58s | Open `Ascll-DeepSea.ascai.md` at `Record`, `Cast`, and one `Frame` | "This is the same scene as source data: exact glyph rows, entities, depth, color, alpha, and four motion states." |
| 58-76s | Open `Ascll-Vector-Demo.ascai.md` at `Glyph field` and `Render trace` | "A character can also carry position, normal, bone weights, and a source index; its motion is replayable, not just an image." |
| 76-96s | Show `verification.json` and rerun `START-DEMO.ps1 -NoLaunch` | "The submitted files deterministically regenerate from source, all three depth bands remain on canvas, and no network is used." |
| 96-112s | Return to the living scene | "This is the difference: generic ASCII converters stop at a text frame; our characters remain inspectable, editable, movable organisms." |
| 112-120s | Close on title and tagline | "ASCAI DeepSea: character life that AI can read without losing the source." |

## Failure modes

- If the wallpaper is not visible behind icons, use the standard-window preview.
- If the live window is unavailable, play `demo-loop.gif`.
- If the screen recording fails, the poster, contact sheet, ASCAI files, and verifier
  still explain and prove the product.
- Do not claim pixel-identical raster output across machines. ASCAI is authoritative
  for characters and semantics; font rasterization is a presentation layer.

## Judge questions

**Is this just another ASCII image converter?**  
No. The source object is a semantic character organism with species, depth, parts,
bones, motion, and interaction. ASCAI is only the interchange surface.

**Why not just show a screenshot to a multimodal model?**  
Screenshots lose exact glyph identity, color runs, alpha/depth, source indices, and
motion tracks. ASCAI exports those before rasterization.

**What is new beyond the wallpaper?**  
The AI-native source representation, direct exporter, vector/source trace, offline
verification, and the same-origin loop from editable models to living desktop scene.

**What is unfinished?**  
Native rendering is not yet the production entry point, and the visual candidate skin
research is not automatically installed. The submitted demo uses the reviewed baseline.

