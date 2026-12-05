"""Convert approved character models into compact native draw commands."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "engine" / "approved_models"
OUTPUT = Path(__file__).with_name("fish_models.h")
SPECIES = (
    "shark", "whale", "blue_whale", "oarfish", "grouper", "ray", "tuna",
    "angel", "puffer", "jellyfish", "minnow", "sardine", "glassfish",
    "smalljelly", "lionfish", "mandarin", "octopus", "squid", "pig",
    "anglerfish",
)
DEPTHS = ("near", "mid", "far")


def colorref(value):
    value = value.lstrip("#")
    red, green, blue = (int(value[index:index + 2], 16) for index in (0, 2, 4))
    return red | (green << 8) | (blue << 16)


def main():
    glyphs = []
    tables = []
    for species in SPECIES:
        document = json.loads(
            (MODELS / f"{species}.json").read_text(encoding="utf-8")
        )
        for depth in DEPTHS:
            model = document["models"][depth]
            offset = len(glyphs)
            for layer_index, layer in enumerate(model["layers"]):
                if not layer["visible"] or not layer["opacity"]:
                    continue
                for x, y, char, color, alpha, ox, oy in layer["cells"]:
                    effective = round(alpha * layer["opacity"] / 255)
                    if effective:
                        glyphs.append((
                            x, y, ord(char), colorref(color), effective,
                            (ox << 4) | oy, layer_index,
                        ))
            tables.append((model["width"], model["height"], offset,
                           len(glyphs) - offset))

    lines = [
        "/* Generated from engine/approved_models. Do not edit by hand. */",
        "#pragma once",
        "#include <stdint.h>",
        "",
        "typedef struct {",
        "    uint16_t x, y, glyph, layer;",
        "    uint32_t color;",
        "    uint8_t alpha, offset, reserved[2];",
        "} NativeGlyph;",
        "",
        "typedef struct {",
        "    uint16_t width, height;",
        "    uint32_t offset, count;",
        "} NativeModel;",
        "",
        "static const wchar_t *native_species_names[20] = {",
        "    " + ", ".join(f'L"{name}"' for name in SPECIES),
        "};",
        "",
        f"static const NativeModel native_models[{len(tables)}] = {{",
    ]
    lines.extend(
        f"    {{{width}, {height}, {offset}, {count}}},"
        for width, height, offset, count in tables
    )
    lines.extend([
        "};",
        "",
        f"static const NativeGlyph native_glyphs[{len(glyphs)}] = {{",
    ])
    for x, y, glyph, color, alpha, offset, layer_index in glyphs:
        lines.append(
            f"    {{{x}, {y}, {glyph}, {layer_index}, 0x{color:06x}U, "
            f"{alpha}, {offset}, 0, 0}},"
        )
    lines.extend(["};", ""])
    OUTPUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUTPUT}: {len(tables)} models, {len(glyphs)} glyphs")


if __name__ == "__main__":
    main()
