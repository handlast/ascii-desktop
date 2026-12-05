# Text-Only ASCAI Review Proof

Input scope: `Ascll-DeepSea.ascai.md` only. SHA-256:
`2bb96a8f77fe44df1a6be656ace9ee15fdf2c2cdf4867ccb2bad6e0f570f1e2b`.

This is a reproducible reading example, not a claim that a particular model was run
with image input. The cited facts come from Markdown tables and text inside the
artifact.

## Question 1: Which species are in the near field?

Read the Cast table:

- `e20-blue_whale`: blue whale, near, scale `0.6` (line 52).
- `e21-pig`: pink pig easter egg, near, hero, scale `0.983`, spawned at `24.0s`
  (line 53).
- `e01-smalljelly`: small jellyfish, near, scale `1.697` (line 54).
- `e19-whale`: humpback whale, near, scale `0.573` (line 55).

Therefore the scene has four near-field organisms. The pig is a scheduled hero and
is not physically present before its spawn time.

## Question 2: Why is the pig absent from frames 0-2?

- Cast says pig spawn is `24.0s` (line 53).
- Frames 0, 1 and 2 explicitly list `e21-pig` under `Inactive cast`
  (lines 86, 1679 and 3363).
- Frame 3 at `t=24.000s` lists pig in the active Entity state table at
  center `57.5%, 27.8%`, size `59 x 22`, facing right (line 5053).
- Frame 3 says `Inactive cast: none` (line 5055).

The absence is lifecycle data, not a missing row or screenshot-recognition failure.

## Question 3: What did the two large whales do between frame 0 and frame 3?

Humpback whale `e19-whale`:

- Frame 0: center `43.1%, 25.0%`, facing left (line 83).
- Frame 1: center `18.0%, 31.2%`, facing right (line 1676).
- Frame 2: center `42.6%, 26.5%`, facing right (line 3360).
- Frame 3: center `68.6%, 32.2%`, facing right (line 5051).

Blue whale `e20-blue_whale`:

- Frame 0: center `74.7%, 82.3%`, facing right (line 84).
- Frame 1: center `79.9%, 78.1%`, facing left (line 1677).
- Frame 2: center `41.7%, 83.3%`, facing left (line 3361).
- Frame 3: center `20.1%, 78.4%`, facing right (line 5052).

The file therefore proves direction reversals and horizontal travel. It does not
claim pixel smoothing between these key samples.

## Question 4: Can color, alpha and depth be attributed to character rows?

Yes, for this full-style artifact:

- `Style runs` use inclusive x spans, color, alpha and depth.
- The Reading contract defines the canvas coordinate system, depth direction,
  style-run mapping, and key-frame semantics (lines 6605-6614).
- A run such as a given `y`, `x=begin-end` applies its color/alpha/depth to the exact
  glyph positions in the corresponding character-canvas row.

This is the information a screenshot/OCR step can lose.

## Question 5: What can the text-only reader verify across frames?

`verification.json` checks the current artifact against a deterministic regeneration
and reports:

- four frames;
- 21 cast entities covering all 20 species;
- every deep-sea frame has near, middle and far organisms on canvas;
- no active entity is off canvas in the submitted frames;
- non-empty character canvases and full style runs;
- pig explicitly inactive in frames 0-2 and active in frame 3.

The artifact supports exact species, position, direction, lifecycle, color/depth runs
and sampled motion changes without requiring a screenshot.

