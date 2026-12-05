"""Render deterministic hackathon media with the production character surface."""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

from PIL import Image


HERE = Path(__file__).resolve().parent
ROOT = HERE if (HERE / "engine").is_dir() else HERE.parent
ENGINE = ROOT / "engine"
sys.path.insert(0, str(ENGINE))

import aquarium_scene  # noqa: E402
import desktop  # noqa: E402


def _surface(width, height, cell_width=6, cell_height=12, ox=0, oy=0):
    desktop.set_dpi_aware()
    desktop.register_classes()
    hwnd = desktop.CreateWindowExW(
        0,
        desktop.SURFACE_CLASS,
        "ASCAI offscreen renderer",
        desktop.WS_OVERLAPPEDWINDOW,
        0,
        0,
        width,
        height,
        None,
        None,
        desktop.GetModuleHandleW(None),
        None,
    )
    if not hwnd:
        raise OSError("Unable to create the offscreen character surface")
    dc = desktop.GetDC(hwnd)
    memdc = desktop.CreateCompatibleDC(dc)
    surface = desktop.CharacterSurface(desktop, dc, width, height)
    old_bitmap = desktop.SelectObject(memdc, surface.bitmap)
    px = max(9, round(9 * (desktop.GetDpiForWindow(hwnd) or 96) / 96))
    font = desktop.CreateFontW(
        -px, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 4, 0x31, "Consolas"
    )
    old_font = desktop.SelectObject(memdc, font)
    surface.configure(dc, font, cell_width, cell_height, ox, oy)
    desktop.ReleaseDC(hwnd, dc)
    return hwnd, dc, memdc, surface, font, old_font, old_bitmap


def _close_surface(state):
    hwnd, _, memdc, surface, font, old_font, old_bitmap = state
    bitmap = surface.bitmap
    surface.close()
    desktop.SelectObject(memdc, old_font)
    desktop.SelectObject(memdc, old_bitmap)
    desktop.DeleteObject(font)
    desktop.DeleteObject(bitmap)
    desktop.DeleteDC(memdc)
    desktop.DestroyWindow(hwnd)


def render(frames=18, step=0.5, seed=37):
    aquarium_scene.configure({
        "theme": "aquarium",
        "fish_species": list(aquarium_scene.ALL_SPECIES),
        "fish_density": 1.0,
        "fish_near": 1.0,
        "fish_mid": 1.0,
        "fish_far": 1.0,
        "fish_activity": 1.0,
    })
    columns, rows = 192, 54
    cell_width, cell_height = 6, 12
    margin_x, margin_y = 64, 36
    width = columns * cell_width + margin_x * 2
    height = rows * cell_height + margin_y * 2
    state = _surface(
        width, height, cell_width, cell_height, margin_x, margin_y
    )
    _, _, _, surface, _, _, _ = state
    images = []
    try:
        scene = aquarium_scene.SharkAquarium(
            columns,
            rows,
            random.Random(seed),
            cell_height / cell_width,
        )
        for index in range(frames):
            timestamp = index * step
            grid = aquarium_scene.CompactGrid(columns, rows)
            scene.frame(grid, timestamp, step)
            surface.draw(grid, "#071820")
            blue, green, red, _ = surface.canvas.split()
            images.append(Image.merge("RGB", (red, green, blue)))
    finally:
        _close_surface(state)

    poster = HERE / "demo-poster.png"
    images[0].save(poster, optimize=True)

    indices = sorted({0, frames // 4, frames // 2, 3 * frames // 4, frames - 1})
    scale = 640 / width
    tile_height = round(height * scale)
    sheet = Image.new("RGB", (640, tile_height * len(indices)), "#071820")
    for row, index in enumerate(indices):
        sheet.paste(
            images[index].resize((640, tile_height), Image.Resampling.LANCZOS),
            (0, row * tile_height),
        )
    sheet_path = HERE / "demo-contact-sheet.jpg"
    sheet.save(sheet_path, quality=94)

    gif_width, gif_height = 960, round(960 * height / width)
    converted = [
        image.resize((gif_width, gif_height), Image.Resampling.LANCZOS)
        .convert("P", palette=Image.Palette.ADAPTIVE, colors=128)
        for image in images
    ]
    gif_path = HERE / "demo-loop.gif"
    converted[0].save(
        gif_path,
        save_all=True,
        append_images=converted[1:],
        duration=round(step * 1000),
        loop=0,
        optimize=True,
    )
    return {
        "poster": poster,
        "contact_sheet": sheet_path,
        "animation": gif_path,
        "frames": frames,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=18)
    parser.add_argument("--step", type=float, default=0.5)
    parser.add_argument("--seed", type=int, default=37)
    args = parser.parse_args(argv)
    if args.frames < 1 or args.step <= 0:
        raise ValueError("frames must be positive and step must be greater than zero")
    outputs = render(args.frames, args.step, args.seed)
    import json

    print(json.dumps({
        key: str(value.resolve()) if isinstance(value, Path) else value
        for key, value in outputs.items()
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
