# Third-Party and Licensing Boundary

The runtime submission is the local MIT-licensed project under `engine/` and
`native/`. Reference snapshots are research inputs, not required at runtime.

| Project | License boundary | Used as |
|---|---|---|
| Chafa | library LGPL-3.0; tool/package includes GPL terms | Algorithm research only; no C code linked or copied |
| ascii-image-converter | Apache-2.0 | Conversion-pattern research |
| ascii-3d-renderer.js | MIT | Projection reference |
| glyphcss | MIT | Explicit glyph-mode and cell-grid design reference |
| ajr-alves/ascii-wallpaper | MIT | Windows wallpaper baseline |

The local Python implementation in `engine/glyph_coverage.py` is an independent
4 x 4 coverage selector inspired by public algorithm descriptions. It does not embed
the upstream runtimes.

Before public distribution, keep the repository's license files and add any notices
required by the target event or by code copied after this package was prepared.

