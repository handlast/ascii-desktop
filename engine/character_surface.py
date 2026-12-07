"""Rasterize cached character glyphs into a shared Windows bitmap."""
import ctypes
import re
from ctypes import wintypes as wt

import numpy as np
from PIL import Image

try:
    from numba import njit, prange
except ImportError:
    njit = None
    prange = None


def _composite_cells(
    canvas,
    uniform_rgb,
    bg_colors,
    bg_alphas,
    layer_chars,
    layer_colors,
    layer_alphas,
    atlas,
    cell_width,
    cell_height,
    columns,
    rows,
):
    """Composite the complete character-cell frame directly into the RGBX DIB."""
    for cell in prange(columns * rows):
        cell_y = cell // columns
        cell_x = cell % columns
        bg_alpha = bg_alphas[cell]
        layer_char_0 = layer_chars[0, cell]
        layer_char_1 = layer_chars[1, cell]
        layer_char_2 = layer_chars[2, cell]
        if (
            bg_alpha == 0
            and layer_char_0 < 0
            and layer_char_1 < 0
            and layer_char_2 < 0
        ):
            continue
        bg_color = bg_colors[cell]
        red = uniform_rgb[0]
        green = uniform_rgb[1]
        blue = uniform_rgb[2]
        if bg_alpha > 0:
            inverse = 255 - bg_alpha
            red = (red * inverse + (bg_color & 255) * bg_alpha + 127) // 255
            green = (
                green * inverse
                + ((bg_color >> 8) & 255) * bg_alpha
                + 127
            ) // 255
            blue = (
                blue * inverse
                + ((bg_color >> 16) & 255) * bg_alpha
                + 127
            ) // 255
        layer_color_0 = layer_colors[0, cell]
        layer_color_1 = layer_colors[1, cell]
        layer_color_2 = layer_colors[2, cell]
        layer_alpha_0 = layer_alphas[0, cell]
        layer_alpha_1 = layer_alphas[1, cell]
        layer_alpha_2 = layer_alphas[2, cell]
        for pixel_y in range(cell_height):
            pixel_row = cell_y * cell_height + pixel_y
            for pixel_x in range(cell_width):
                pixel_red = red
                pixel_green = green
                pixel_blue = blue
                if layer_char_0 >= 0:
                    alpha = (atlas[layer_char_0, pixel_y, pixel_x] * layer_alpha_0 + 127) // 255
                    if alpha:
                        inverse = 255 - alpha
                        pixel_red = (
                            pixel_red * inverse
                            + (layer_color_0 & 255) * alpha
                            + 127
                        ) // 255
                        pixel_green = (
                            pixel_green * inverse
                            + ((layer_color_0 >> 8) & 255) * alpha
                            + 127
                        ) // 255
                        pixel_blue = (
                            pixel_blue * inverse
                            + ((layer_color_0 >> 16) & 255) * alpha
                            + 127
                        ) // 255
                if layer_char_1 >= 0:
                    alpha = (atlas[layer_char_1, pixel_y, pixel_x] * layer_alpha_1 + 127) // 255
                    if alpha:
                        inverse = 255 - alpha
                        pixel_red = (
                            pixel_red * inverse
                            + (layer_color_1 & 255) * alpha
                            + 127
                        ) // 255
                        pixel_green = (
                            pixel_green * inverse
                            + ((layer_color_1 >> 8) & 255) * alpha
                            + 127
                        ) // 255
                        pixel_blue = (
                            pixel_blue * inverse
                            + ((layer_color_1 >> 16) & 255) * alpha
                            + 127
                        ) // 255
                if layer_char_2 >= 0:
                    alpha = (atlas[layer_char_2, pixel_y, pixel_x] * layer_alpha_2 + 127) // 255
                    if alpha:
                        inverse = 255 - alpha
                        pixel_red = (
                            pixel_red * inverse
                            + (layer_color_2 & 255) * alpha
                            + 127
                        ) // 255
                        pixel_green = (
                            pixel_green * inverse
                            + ((layer_color_2 >> 8) & 255) * alpha
                            + 127
                        ) // 255
                        pixel_blue = (
                            pixel_blue * inverse
                            + ((layer_color_2 >> 16) & 255) * alpha
                            + 127
                        ) // 255
                pixel_column = cell_x * cell_width + pixel_x
                canvas[pixel_row, pixel_column] = (
                    pixel_blue
                    | (pixel_green << 8)
                    | (pixel_red << 16)
                    | 0xFF000000
                )


def _composite_single_layer(
    canvas,
    uniform_rgb,
    bg_colors,
    bg_alphas,
    layer_chars,
    layer_colors,
    layer_alphas,
    atlas,
    cell_width,
    cell_height,
    columns,
    rows,
):
    """Fast path for a color-block frame with one character-detail layer."""
    for cell in prange(columns * rows):
        cell_y = cell // columns
        cell_x = cell % columns
        char_id = layer_chars[cell]
        bg_alpha = bg_alphas[cell]
        if bg_alpha == 0 and char_id < 0:
            continue
        bg_color = bg_colors[cell]
        red = uniform_rgb[0]
        green = uniform_rgb[1]
        blue = uniform_rgb[2]
        if bg_alpha > 0:
            inverse = 255 - bg_alpha
            red = (red * inverse + (bg_color & 255) * bg_alpha + 127) // 255
            green = (
                green * inverse
                + ((bg_color >> 8) & 255) * bg_alpha
                + 127
            ) // 255
            blue = (
                blue * inverse
                + ((bg_color >> 16) & 255) * bg_alpha
                + 127
            ) // 255
        layer_color = layer_colors[cell]
        layer_alpha = layer_alphas[cell]
        for pixel_y in range(cell_height):
            pixel_row = cell_y * cell_height + pixel_y
            for pixel_x in range(cell_width):
                pixel_red = red
                pixel_green = green
                pixel_blue = blue
                if char_id >= 0:
                    alpha = (atlas[char_id, pixel_y, pixel_x] * layer_alpha + 127) // 255
                    if alpha:
                        inverse = 255 - alpha
                        pixel_red = (
                            pixel_red * inverse
                            + (layer_color & 255) * alpha
                            + 127
                        ) // 255
                        pixel_green = (
                            pixel_green * inverse
                            + ((layer_color >> 8) & 255) * alpha
                            + 127
                        ) // 255
                        pixel_blue = (
                            pixel_blue * inverse
                            + ((layer_color >> 16) & 255) * alpha
                            + 127
                        ) // 255
                pixel_column = cell_x * cell_width + pixel_x
                canvas[pixel_row, pixel_column] = (
                    pixel_blue
                    | (pixel_green << 8)
                    | (pixel_red << 16)
                    | 0xFF000000
                )


if njit is not None:
    _composite_cells = njit(cache=True, parallel=True, nogil=True)(
        _composite_cells
    )
    _composite_single_layer = njit(cache=True, parallel=True, nogil=True)(
        _composite_single_layer
    )


class BitmapInfoHeader(ctypes.Structure):
    _fields_ = [
        ("size", wt.DWORD), ("width", ctypes.c_long), ("height", ctypes.c_long),
        ("planes", wt.WORD), ("bits", wt.WORD), ("compression", wt.DWORD),
        ("image_size", wt.DWORD), ("xppm", ctypes.c_long), ("yppm", ctypes.c_long),
        ("used", wt.DWORD), ("important", wt.DWORD),
    ]


class BitmapInfo(ctypes.Structure):
    _fields_ = [("header", BitmapInfoHeader), ("colors", wt.DWORD * 3)]


gdi = ctypes.WinDLL("gdi32", use_last_error=True)
gdi.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi.DeleteObject.restype = wt.BOOL
create_dib = gdi.CreateDIBSection
create_dib.argtypes = [
    wt.HDC, ctypes.POINTER(BitmapInfo), wt.UINT, ctypes.POINTER(ctypes.c_void_p),
    wt.HANDLE, wt.DWORD,
]
create_dib.restype = wt.HBITMAP


def _bitmap(dc, width, height):
    info = BitmapInfo()
    info.header.size = ctypes.sizeof(BitmapInfoHeader)
    info.header.width, info.header.height = width, -height
    info.header.planes, info.header.bits = 1, 32
    pointer = ctypes.c_void_p()
    bitmap = create_dib(dc, ctypes.byref(info), 0, ctypes.byref(pointer), None, 0)
    if not bitmap or not pointer.value:
        raise OSError("CreateDIBSection failed")
    buffer = (ctypes.c_ubyte * (width * height * 4)).from_address(pointer.value)
    try:
        image = Image.frombuffer("RGBX", (width, height), buffer, "raw", "RGBX", 0, 1)
        image.readonly = 0
    except Exception:
        gdi.DeleteObject(bitmap)
        raise
    return bitmap, buffer, image


_NONSPACE = re.compile(r"[^ ]")


class CharacterSurface:
    def __init__(self, desktop, dc, width, height):
        self.d = desktop
        self.width, self.height = width, height
        self.bitmap, self.buffer, self.canvas = _bitmap(dc, width, height)
        self.scratchdc = None
        self.masks = {}
        self.opacity_masks = {}
        self.core_masks = {}
        self.rgb_colors = {}

    def configure(self, dc, font, cw, ch, ox, oy):
        d = self.d
        self.cw, self.ch, self.ox, self.oy = cw, ch, ox, oy
        self.scratchdc = d.CreateCompatibleDC(dc)
        try:
            self.scratch_bmp, self.scratch_buf, self.scratch = _bitmap(dc, cw, ch)
        except Exception:
            d.DeleteDC(self.scratchdc)
            self.scratchdc = None
            raise
        self.old_scratch_bmp = d.SelectObject(self.scratchdc, self.scratch_bmp)
        self.old_scratch_font = d.SelectObject(self.scratchdc, font)
        d.SetBkMode(self.scratchdc, d.TRANSPARENT)
        d.SetTextColor(self.scratchdc, 0xFFFFFF)

    def _mask(self, char, opacity):
        mask = self.masks.get(char)
        if mask is None:
            ctypes.memset(ctypes.addressof(self.scratch_buf), 0, self.cw * self.ch * 4)
            self.d.TextOutW(self.scratchdc, 0, 0, char, 1)
            self.d.GdiFlush()
            mask = self.scratch.getchannel("G")
            self.masks[char] = mask
        opacity = ((opacity + 8) // 16) * 16
        if opacity > 255:
            opacity = 255
        if opacity == 255:
            return mask.im
        key = (char, opacity)
        adjusted = self.opacity_masks.get(key)
        if adjusted is None:
            adjusted = mask.point([round(i * opacity / 255) for i in range(256)])
            adjusted = self.opacity_masks[key] = adjusted.im
        return adjusted

    def _draw_grid_fast(self, grid, bg_hex):
        if (
            _composite_cells is None
            or not any(grid._bg_alpha)
            or grid._multi
            or any(grid._base_offset)
            or any(grid._under_offset)
            or any(grid._offset)
        ):
            return False
        layers = (
            (grid._base_chars, grid._base_colors, grid._base_alpha),
            (grid._under_chars, grid._under_colors, grid._under_alpha),
            (grid._chars, grid._colors, grid._alpha),
        )
        texts = tuple(chars.tounicode() for chars, _colors, _alphas in layers)
        value = bg_hex.lstrip("#")
        uniform_rgb = np.asarray((
            int(value[0:2], 16),
            int(value[2:4], 16),
            int(value[4:6], 16),
        ), dtype=np.uint8)
        canvas = np.frombuffer(
            self.buffer,
            dtype=np.uint32,
        ).reshape(self.height, self.width)
        canvas.fill(
            int(uniform_rgb[2])
            | (int(uniform_rgb[1]) << 8)
            | (int(uniform_rgb[0]) << 16)
            | 0xFF000000
        )
        if not texts[0].strip() and not texts[1].strip():
            characters = {
                char for char in texts[2] if char != " "
            }
            atlas_ids = {
                char: index for index, char in enumerate(sorted(characters))
            }
            if atlas_ids:
                atlas = np.zeros(
                    (len(atlas_ids), self.ch, self.cw),
                    dtype=np.uint8,
                )
                for char, index in atlas_ids.items():
                    self._mask(char, 255)
                    atlas[index] = np.asarray(
                        self.masks[char],
                        dtype=np.uint8,
                    )
            else:
                atlas = np.zeros((1, self.ch, self.cw), dtype=np.uint8)
            layer_chars = np.full(grid.size, -1, dtype=np.int16)
            for index, char in enumerate(texts[2]):
                atlas_index = atlas_ids.get(char)
                if atlas_index is not None:
                    layer_chars[index] = atlas_index
            _composite_single_layer(
                canvas,
                uniform_rgb,
                np.asarray(grid._bg_colors, dtype=np.uint32),
                np.asarray(grid._bg_alpha, dtype=np.uint8),
                layer_chars,
                np.asarray(grid._colors, dtype=np.uint32),
                np.asarray(grid._alpha, dtype=np.uint8),
                atlas,
                self.cw,
                self.ch,
                grid.cols,
                grid.rows,
            )
            return True
        characters = {
            char for text in texts for char in text if char != " "
        }
        atlas_ids = {
            char: index for index, char in enumerate(sorted(characters))
        }
        if atlas_ids:
            atlas = np.zeros(
                (len(atlas_ids), self.ch, self.cw),
                dtype=np.uint8,
            )
            for char, index in atlas_ids.items():
                self._mask(char, 255)
                atlas[index] = np.asarray(self.masks[char], dtype=np.uint8)
        else:
            atlas = np.zeros((1, self.ch, self.cw), dtype=np.uint8)
        layer_chars = np.full(
            (3, grid.size),
            -1,
            dtype=np.int16,
        )
        for layer, text in enumerate(texts):
            for index, char in enumerate(text):
                atlas_index = atlas_ids.get(char)
                if atlas_index is not None:
                    layer_chars[layer, index] = atlas_index
        layer_colors = np.stack([
            np.asarray(colors, dtype=np.uint32)
            for _chars, colors, _alphas in layers
        ])
        layer_alphas = np.stack([
            np.asarray(alphas, dtype=np.uint8)
            for _chars, _colors, alphas in layers
        ])
        _composite_cells(
            canvas,
            uniform_rgb,
            np.asarray(grid._bg_colors, dtype=np.uint32),
            np.asarray(grid._bg_alpha, dtype=np.uint8),
            layer_chars,
            layer_colors,
            layer_alphas,
            atlas,
            self.cw,
            self.ch,
            grid.cols,
            grid.rows,
        )
        return True

    def draw(self, grid, bg_hex):
        if self._draw_grid_fast(grid, bg_hex):
            return
        value = bg_hex.lstrip("#")
        background = (int(value[4:6], 16), int(value[2:4], 16), int(value[0:2], 16), 255)
        self.canvas.paste(background, (0, 0, self.width, self.height))
        self._draw_cell_backgrounds(grid)
        cw, ch, ox, oy = self.cw, self.ch, self.ox, self.oy
        columns = grid.cols
        x_positions = tuple(ox + x * cw for x in range(columns))
        y_positions = tuple(oy + y * ch for y in range(grid.rows))
        x_offsets = tuple(part * cw // 16 for part in range(16))
        y_offsets = tuple(part * ch // 16 for part in range(16))
        paste = self.canvas.im.paste
        masks, colors_cache = self.core_masks, self.rgb_colors
        if len(masks) > 1024:
            masks.clear()
        if len(colors_cache) > 8192:
            colors_cache.clear()
        multi = grid._multi
        for chars, colors, alphas, offsets in (
            (grid._base_chars, grid._base_colors, grid._base_alpha, grid._base_offset),
            (grid._under_chars, grid._under_colors, grid._under_alpha, grid._under_offset),
            (grid._chars, grid._colors, grid._alpha, grid._offset),
        ):
            text = chars.tounicode()
            for match in _NONSPACE.finditer(text):
                index = match.start()
                if multi and index in multi:
                    continue
                alpha = alphas[index]
                if alpha <= 0:
                    continue
                char = text[index]
                color = colors[index]
                y, x = divmod(index, columns)
                x = x_positions[x]
                y = y_positions[y]
                offset = offsets[index]
                if offset:
                    x += x_offsets[offset >> 4]
                    y += y_offsets[offset & 15]
                bgr = colors_cache.get(color)
                if bgr is None:
                    bgr = colors_cache[color] = (
                        (color >> 16) & 255, (color >> 8) & 255, color & 255, 255)
                key = (char, alpha)
                mask = masks.get(key)
                if mask is None:
                    mask = masks[key] = self._mask(char, alpha)
                # The mask and destination already have the correct modes and sizes.
                paste(bgr, (x, y, x + cw, y + ch), mask)
        if multi:
            self._draw_sparse_glyphs(
                (index % grid.cols, index // grid.cols, char, color, alpha, offset)
                for index, stack in multi.items() for char, color, alpha, offset in stack
            )

    def _draw_cell_backgrounds(self, grid):
        if not any(grid._bg_alpha):
            return
        colors = np.frombuffer(grid._bg_colors, dtype=np.uint32).reshape(
            grid.rows,
            grid.cols,
        )
        alphas = np.frombuffer(grid._bg_alpha, dtype=np.uint8).reshape(
            grid.rows,
            grid.cols,
        )
        rgb = np.empty((grid.rows, grid.cols, 3), dtype=np.uint8)
        rgb[..., 0] = colors & 255
        rgb[..., 1] = (colors >> 8) & 255
        rgb[..., 2] = (colors >> 16) & 255
        size = (grid.cols * self.cw, grid.rows * self.ch)
        image = Image.fromarray(rgb, "RGB").resize(size, Image.Resampling.NEAREST)
        mask = Image.fromarray(alphas, "L").resize(size, Image.Resampling.NEAREST)
        self.canvas.paste(image, (self.ox, self.oy), mask)

    def draw_sparse(self, glyphs, bg_hex="#000000"):
        """Compose any number of sparse character layers in their given order."""
        value = bg_hex.lstrip("#")
        self.canvas.paste((int(value[4:6], 16), int(value[2:4], 16),
                           int(value[0:2], 16), 255), (0, 0, self.width, self.height))
        if len(self.core_masks) > 1024:
            self.core_masks.clear()
        if len(self.rgb_colors) > 8192:
            self.rgb_colors.clear()
        self._draw_sparse_glyphs(glyphs)

    def _draw_sparse_glyphs(self, glyphs):
        for x, y, char, color, alpha, offset in glyphs:
            if alpha <= 0 or char == " ":
                continue
            x = self.ox + x * self.cw + ((offset >> 4) * self.cw // 16)
            y = self.oy + y * self.ch + ((offset & 15) * self.ch // 16)
            if x >= self.width or y >= self.height or x + self.cw <= 0 or y + self.ch <= 0:
                continue
            bgr = self.rgb_colors.get(color)
            if bgr is None:
                bgr = self.rgb_colors[color] = (
                    (color >> 16) & 255, (color >> 8) & 255, color & 255, 255)
            key = (char, alpha)
            mask = self.core_masks.get(key)
            if mask is None:
                mask = self.core_masks[key] = self._mask(char, alpha)
            self.canvas.im.paste(bgr, (x, y, x + self.cw, y + self.ch), mask)

    def close(self):
        if self.scratchdc:
            d = self.d
            d.SelectObject(self.scratchdc, self.old_scratch_font)
            d.SelectObject(self.scratchdc, self.old_scratch_bmp)
            self.scratch = None
            self.scratch_buf = None
            d.DeleteObject(self.scratch_bmp)
            d.DeleteDC(self.scratchdc)
            self.scratchdc = None
        self.canvas = None
        self.buffer = None
