import sys
import unittest
import ctypes

try:
    import desktop
except (ImportError, OSError, AttributeError):
    desktop = None


@unittest.skipUnless(sys.platform == "win32" and desktop and desktop.CharacterSurface,
                     "requires Windows and Pillow")
class CharacterSurfaceTest(unittest.TestCase):
    def test_glyph_alpha_blends_three_character_layers(self):
        import aquarium_scene

        desktop.register_classes()
        hwnd = desktop.CreateWindowExW(
            0, desktop.SURFACE_CLASS, "hidden alpha test", desktop.WS_OVERLAPPEDWINDOW,
            0, 0, 80, 60, None, None, desktop.GetModuleHandleW(None), None,
        )
        self.assertTrue(hwnd)
        dc = desktop.GetDC(hwnd)
        surface = desktop.CharacterSurface(desktop, dc, 20, 20)
        font = desktop.CreateFontW(-18, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 4, 0x31, "Consolas")
        bitmap = surface.bitmap
        try:
            surface.configure(dc, font, 10, 20, 0, 0)
            grid = aquarium_scene.CompactGrid(1, 1)
            grid.put_color(0, 0, "█", 0xFF0000)
            grid.put_layered(0, 0, "█", 0x00FF00, 1, alpha=128)
            grid.put_layered(0, 0, "█", 0x0000FF, 2, alpha=128)
            surface.draw(grid, "#000000")
            mask = surface.masks["█"]
            point = max(((x, y) for x in range(10) for y in range(20)),
                        key=lambda xy: mask.getpixel(xy))
            self.assertGreater(mask.getpixel(point), 64)
            blue, green, red, _ = surface.canvas.getpixel(point)
            self.assertGreater(blue, 20)
            self.assertGreater(green, 20)
            self.assertGreater(red, 20)
            surface.draw_sparse((
                (0, 0, "█", color, 128, 0)
                for color in (0xFF0000, 0x00FF00, 0x0000FF, 0x0000FF)
            ))
            blue, green, red, _ = surface.canvas.getpixel(point)
            self.assertGreater(red, 60)
            self.assertGreater(green, 10)
            self.assertGreater(blue, 5)
            grid = aquarium_scene.CompactGrid(1, 1)
            grid.put_color(0, 0, "█", 0xFF0000)
            colors = [0x0000FF, 0x00FF00, 0xFF0000] * 100
            for color in colors:
                grid.put_authored(0, 0, "█", color, 4, 32, 0)
            self.assertEqual(len(grid._multi[0]), 301)
            grid.put_authored(0, 0, "█", 0xFFFFFF, 3, 255, 0)
            self.assertEqual(len(grid._multi[0]), 301)
            aquarium_scene.SharkAquarium._put_overlay(grid, 0, 0, "█", 0x0000FF, 8, 128, 0)
            self.assertEqual(len(grid._multi[0]), 302)
            surface.draw(grid, "#000000")
            actual = surface.canvas.getpixel(point)
            surface.draw_sparse([(0, 0, "█", 0xFF0000, 255, 0)] +
                                [(0, 0, "█", color, 32, 0) for color in colors] +
                                [(0, 0, "█", 0x0000FF, 128, 0)])
            self.assertEqual(surface.canvas.getpixel(point), actual)
            surface.draw_sparse([(0, 0, "█", 0x0000FF, 255, 0)])
            bright = surface.canvas.getpixel(point)[2]
            surface.draw_sparse([(0, 0, "█", 0x0000FF, 255, 0),
                                 (0, 0, "█", 0x000000, 128, 0)])
            self.assertLess(surface.canvas.getpixel(point)[2], bright * 0.8)

            fast_grid = aquarium_scene.CompactGrid(1, 1)
            fast_grid._bg_colors[0] = 0x0000FF
            fast_grid._bg_alpha[0] = 255
            surface.draw(fast_grid, "#000000")
            blue, green, red, _ = surface.canvas.getpixel((0, 0))
            self.assertGreater(red, 240)
            self.assertLess(green, 16)
            self.assertLess(blue, 16)
        finally:
            surface.close()
            desktop.DeleteObject(bitmap)
            desktop.DeleteObject(font)
            desktop.ReleaseDC(hwnd, dc)
            desktop.DestroyWindow(hwnd)

    def test_detail_vector_fills_body_without_flattening_limbs(self):
        import numpy as np

        import aquarium_scene
        import vector_live_preview

        source = vector_live_preview.ColossalSquidLive(128, 40, "cpu", v1=False)
        cells = source.cells(1.0)
        grid = aquarium_scene.CompactGrid(source.columns, source.rows)
        vector_live_preview.compose_cells(grid, cells)

        desktop.register_classes()
        hwnd = desktop.CreateWindowExW(
            0,
            desktop.SURFACE_CLASS,
            "hidden vector ink test",
            0,
            0,
            0,
            100,
            100,
            None,
            None,
            desktop.GetModuleHandleW(None),
            None,
        )
        self.assertTrue(hwnd)
        dc = desktop.GetDC(hwnd)
        font = desktop.CreateFontW(
            -16, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 4, 0x31, "Consolas"
        )
        desktop.SelectObject(dc, font)
        size = desktop.wt.SIZE()
        desktop.GetTextExtentPoint32W(
            dc, "M" * 10, 10, ctypes.byref(size)
        )
        cell_width, cell_height = max(1, size.cx // 10), max(1, size.cy)
        surface = desktop.CharacterSurface(
            desktop,
            dc,
            source.columns * cell_width,
            source.rows * cell_height,
        )
        bitmap = surface.bitmap
        try:
            surface.configure(
                dc,
                font,
                cell_width,
                cell_height,
                0,
                0,
            )
            surface.draw(grid, vector_live_preview.BACKGROUND)
            pixels = np.asarray(surface.canvas)[..., :3]
            background = pixels[0, 0].copy()
            total = 0
            ink = 0
            for x, y in {(cell[0], cell[1]) for cell in cells}:
                tile = pixels[
                    y * cell_height:(y + 1) * cell_height,
                    x * cell_width:(x + 1) * cell_width,
                ]
                total += tile.shape[0] * tile.shape[1]
                ink += int(np.any(tile != background, axis=2).sum())
            self.assertGreater(ink / max(1, total), 0.75)
            self.assertTrue(set(grid._chars.tounicode()) & set("/\\o()"))
        finally:
            surface.close()
            desktop.DeleteObject(bitmap)
            desktop.DeleteObject(font)
            desktop.ReleaseDC(hwnd, dc)
            desktop.DestroyWindow(hwnd)
