"""Check the aquarium and render model previews with the desktop character renderer."""

import argparse
import ctypes
import math
import random
import unittest
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import aquarium_scene as aquarium
import desktop

PREVIEW_BG = "#071820"


def render_previews(names, output, project=None):
    desktop.set_dpi_aware()
    monitor = desktop.list_monitors()[0]
    left, top, right, bottom = monitor["rect"]
    work_left, work_top, work_right, work_bottom = monitor["work"]
    width, height = right - left, bottom - top
    desktop.register_classes()
    hwnd = desktop.CreateWindowExW(
        0, desktop.SURFACE_CLASS, "model validation", desktop.WS_OVERLAPPEDWINDOW,
        0, 0, width, height, None, None, desktop.GetModuleHandleW(None), None,
    )
    if not hwnd:
        raise OSError("Unable to create the offscreen preview surface")
    dc = desktop.GetDC(hwnd)
    memdc = desktop.CreateCompatibleDC(dc)
    surface = desktop.CharacterSurface(desktop, dc, width, height)
    old_bitmap = desktop.SelectObject(memdc, surface.bitmap)
    px = max(6, round(6 * (desktop.GetDpiForWindow(hwnd) or 96) / 96))
    font = desktop.CreateFontW(-px, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 4, 0x31, "Consolas")
    old_font = desktop.SelectObject(memdc, font)
    size = desktop.wt.SIZE()
    desktop.GetTextExtentPoint32W(memdc, "M" * 10, 10, ctypes.byref(size))
    cw, ch = max(1, size.cx // 10), max(1, size.cy)
    cols, rows = (work_right - work_left) // cw, (work_bottom - work_top) // ch
    surface.configure(dc, font, cw, ch, 0, 0)
    desktop.ReleaseDC(hwnd, dc)

    row_height = 430
    sheet = Image.new("RGB", (1280, row_height * len(names) * 2), "#080d10")
    painter = ImageDraw.Draw(sheet)
    label = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 18)
    try:
        scene = aquarium.SharkAquarium(cols, rows, random.Random(37), ch / cw)
        for species_index, name in enumerate(names):
            for direction_index, facing in enumerate((1, -1)):
                row = species_index * 2 + direction_index
                for column, (depth, left_edge, available) in enumerate((
                    ("near", 8, 865), ("mid", 880, 265), ("far", 1150, 125),
                )):
                    fish = scene._spawn(name, depth, 0)
                    if project is not None:
                        scene.use_authored(fish, project["models"][depth])
                    upright = name in {"octopus", "jellyfish", "smalljelly"}
                    actual_facing = 1 if upright else facing
                    timestamp = 0.6 if upright and direction_index else 0.0
                    fish.update(vx=actual_facing * 0.000001, vy=0, dir=actual_facing,
                                phase=0.2, wave=0)
                    mask = scene._get_sprite_mask(
                        fish, fish["pattern"], fish["levels"], actual_facing, 0, fish["scale"],
                        fish["detail"], "1", fish["colors"], scene.aspect, name,
                    )
                    fish["x"] = ((cols - mask.width) / 2 + mask.width + 8
                                 - math.sin(0.2) * 1.5) / (cols + mask.width + 16)
                    fish["y"] = ((rows - mask.height) / 2 + mask.height + 8
                                 - math.cos(0.2) * 1.5) / (rows + mask.height + 16)
                    grid = aquarium.CompactGrid(cols, rows)
                    scene._draw_moving(grid, fish["pattern"], fish, timestamp, 8, 1)
                    occupied = [index for index, char in enumerate(grid._chars) if char != " "]
                    if not occupied:
                        raise ValueError(f"Empty rendered model: {name} {depth} {facing}")
                    x0 = max(0, min(index % cols for index in occupied) * cw - cw)
                    y0 = max(0, min(index // cols for index in occupied) * ch - ch)
                    x1 = min(width, (max(index % cols for index in occupied) + 2) * cw)
                    y1 = min(height, (max(index // cols for index in occupied) + 2) * ch)
                    surface.draw(grid, PREVIEW_BG)
                    blue, green, red, _ = surface.canvas.crop((x0, y0, x1, y1)).split()
                    picture = Image.merge("RGB", (red, green, blue))
                    picture.thumbnail((available, row_height - 45), Image.Resampling.LANCZOS)
                    direction = f"upright t={timestamp}" if upright else ("right" if facing > 0 else "left")
                    caption = f"{name}  {depth}  {direction}" if column == 0 else (
                        f"{depth} {'t0' if timestamp == 0 else 't1'}" if upright else
                        f"{depth} {'R' if facing > 0 else 'L'}")
                    painter.text((left_edge, row * row_height + 8),
                                 caption,
                                 font=label, fill="#b9d8dd")
                    sheet.paste(picture, (left_edge, row * row_height + 38))
        output.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(output)
    finally:
        bitmap = surface.bitmap
        surface.close()
        desktop.SelectObject(memdc, old_font)
        desktop.SelectObject(memdc, old_bitmap)
        desktop.DeleteObject(font)
        desktop.DeleteObject(bitmap)
        desktop.DeleteDC(memdc)
        desktop.DestroyWindow(hwnd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--species", nargs="+", choices=sorted(aquarium.ALL_SPECIES),
                        default=["whale", "blue_whale"])
    parser.add_argument("--output", type=Path, default=Path("model-preview.png"))
    parser.add_argument("--project", type=Path, help="editable model JSON to preview")
    args = parser.parse_args()
    if args.project and len(args.species) != 1:
        parser.error("--project requires exactly one --species")
    project = None
    if args.project:
        import ascii_model
        project = ascii_model.load(args.project)
    tests = unittest.defaultTestLoader.discover(str(Path(__file__).parent), pattern="test_*.py")
    if not unittest.TextTestRunner(verbosity=1).run(tests).wasSuccessful():
        raise SystemExit("Validation failed; preview and release are blocked")
    render_previews(args.species, args.output, project)
    print(f"Rendered preview: {args.output.resolve()}")


if __name__ == "__main__":
    main()
