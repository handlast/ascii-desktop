"""Rasterize cached character glyphs into a shared Windows bitmap."""
import ctypes
import re
from ctypes import wintypes as wt

from PIL import Image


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

    def draw(self, grid, bg_hex):
        value = bg_hex.lstrip("#")
        background = (int(value[4:6], 16), int(value[2:4], 16), int(value[0:2], 16), 255)
        self.canvas.paste(background, (0, 0, self.width, self.height))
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
