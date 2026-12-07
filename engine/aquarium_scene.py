"""A hazy deep-blue aquarium with sharks and several fish species."""
import hashlib
import json
import logging
import math
import time
from array import array
from functools import lru_cache
from pathlib import Path

import glyph_vectors
import semantic_composition
from scenes import Scene
from fish_art import MODELS, PATTERNS
from fish_art_baseline import MODELS as BASELINE_MODELS

# The editor works on drafts; the wallpaper opts into the last running models.
RELEASE_BASELINE = False

EYE_CHARS = frozenset("◉•●○◌◎⊙◦O")

_CHAR_PRIORITY = {"≡": 6, "*": 5, "/": 4, "\\": 4, "|": 4,
                  "°": 2, "░": 2, "·": 1}
_CHAR_PRIORITY.update({eye: 7 for eye in EYE_CHARS})


def _colorref(value):
    value = value.lstrip("#")
    red, green, blue = (int(value[index:index + 2], 16) for index in (0, 2, 4))
    return red | (green << 8) | (blue << 16)


def _scale_color(color, factor):
    red, green, blue = color & 255, (color >> 8) & 255, (color >> 16) & 255
    return (
        max(0, min(255, round(red * factor)))
        | (max(0, min(255, round(green * factor))) << 8)
        | (max(0, min(255, round(blue * factor))) << 16)
    )


def _mix_color(first, second, amount):
    amount = max(0.0, min(1.0, amount))
    keep = 1.0 - amount
    return (
        round((first & 255) * keep + (second & 255) * amount)
        | (round(((first >> 8) & 255) * keep + ((second >> 8) & 255) * amount) << 8)
        | (round(((first >> 16) & 255) * keep + ((second >> 16) & 255) * amount) << 16)
    )


def _sprite_colors(body, belly, outline, accent, eye, detail=None):
    detail = detail or accent
    colors = {
        "█": body, "▓": belly, "▒": detail, "░": detail,
        "▄": outline, "▀": outline, "<": body, ">": body,
        "(": body, ")": body, "/": outline, "\\": outline, "|": outline,
        "·": detail, "*": accent, "≡": detail, "≈": belly,
        "^": accent, "=": belly, "~": accent,
        "╰": outline, "╮": outline, "╭": outline, "╯": outline, "─": detail,
        "_": outline, "-": outline, ".": detail, "o": detail, "v": accent,
    }
    colors.update({char: eye for char in EYE_CHARS})
    return {char: _colorref(color) for char, color in colors.items()}


def _depth_colors(colors, depth):
    factor, haze = {
        "near": (1.00, (0, 0, 0)),
        "mid": (0.82, (2, 10, 16)),
        "far": (0.62, (2, 9, 15)),
    }[depth]
    if factor >= 1:
        return colors
    adjusted = {}
    for char, color in colors.items():
        red, green, blue = color & 255, (color >> 8) & 255, (color >> 16) & 255
        red = round(red * factor + haze[0] * (1 - factor))
        green = round(green * factor + haze[1] * (1 - factor))
        blue = round(blue * factor + haze[2] * (1 - factor))
        adjusted[char] = red | (green << 8) | (blue << 16)
    return adjusted


def _shade_color(color, nx, ny, translucent=False, rim=0.0):
    """Cell-like shading: soft transmitted light inside, bright Fresnel rim."""
    nx = max(0.0, min(1.0, nx))
    ny = max(0.0, min(1.0, ny))
    crown = max(0.0, 1.0 - ((nx - 0.36) / 0.52) ** 2 - ((ny - 0.24) / 0.68) ** 2)
    form = 0.74 + 0.34 * (1.0 - ny) + 0.10 * (1.0 - abs(nx - 0.52) * 2.0)
    form += 0.16 * crown + 0.045 * math.sin(nx * 17.0 + ny * 9.0)
    form *= 0.72 if translucent else 1.0
    shaded = _scale_color(color, form)
    if rim > 0.0:
        shaded = _scale_color(shaded, 1.0 + rim * 0.72)
        shaded = _mix_color(shaded, _colorref("#e8fbff"), rim * 0.13)
    return shaded


SPECIES_COLORS = {
    "shark": _sprite_colors("#718896", "#b8c7cc", "#2d4652", "#7fe5df", "#f7cf52"),
    "whale": _sprite_colors("#747d84", "#c6cacc", "#394248", "#9fb4bb", "#f2d15d"),
    "blue_whale": _sprite_colors("#526e86", "#adc4d0", "#30495e", "#8ab6c8", "#e6f2f4"),
    "grouper": _sprite_colors("#71804e", "#bfb58a", "#3a432a", "#d0a545", "#f7db67"),
    "ray": _sprite_colors("#8b9295", "#d5d8d7", "#4c5559", "#c3a66f", "#f2d06a"),
    "tuna": _sprite_colors("#315e7c", "#c1cbd1", "#17364d", "#e5c45b", "#ffe36a"),
    "angel": _sprite_colors("#d9b046", "#f2e6bd", "#241f19", "#f8f5e9", "#f8f8f0"),
    "puffer": _sprite_colors("#8b7a50", "#e0d5b2", "#4b402e", "#d08d62", "#ffe36a"),
    "jellyfish": _sprite_colors(
        "#6f8590", "#b2d6dc", "#243743", "#d997bd", "#eafbff", "#9dcbd4"
    ),
    "minnow": _sprite_colors("#aebcc2", "#d9e0e2", "#61737a", "#76d6e1", "#f3d258"),
    "sardine": _sprite_colors("#8ea5b2", "#d4dde1", "#526773", "#7ed5e3", "#f3d258"),
    "glassfish": _sprite_colors("#b8dadd", "#e3f3f2", "#7ba0a5", "#a7e7e8", "#f4f6f2"),
    "smalljelly": _sprite_colors(
        "#9fc8d1", "#cce6e8", "#54717a", "#d7a0c2", "#edfafa"
    ),
    "lionfish": _sprite_colors("#d56750", "#f0dfb8", "#432820", "#f2b74e", "#f8f4e8"),
    "mandarin": _sprite_colors("#d8a63d", "#2f809f", "#2d3029", "#74ced1", "#f7f4e9"),
    "octopus": _sprite_colors("#d65f78", "#f0c79b", "#722f3f", "#f0ae49", "#fff0df"),
    "squid": _sprite_colors("#dba1b9", "#f2dfd8", "#6b3e50", "#eec173", "#fff7eb"),
    "pig": _sprite_colors("#e88bb0", "#ffd7e6", "#8a415f", "#ff9b7d", "#fff9f3"),
    "anglerfish": _sprite_colors(
        "#4d5961", "#88949a", "#273139", "#f5cf62", "#f8f4e9"
    ),
    "oarfish": _sprite_colors("#d2d9dc", "#f3efe2", "#868e91", "#e36f5a", "#dff9f6"),
}
for _spine_char in "/\\|":
    SPECIES_COLORS["lionfish"][_spine_char] = _colorref("#edaa82")
SPECIES_COLORS["pig"]["O"] = _colorref("#513340")
SPECIES_COLORS["pig"]["o"] = _colorref("#8c4a61")


SPECIES_PATTERNS = PATTERNS
SHARK = PATTERNS["shark"]
WHALE = PATTERNS["whale"]
OARFISH = PATTERNS["oarfish"]
OCTOPUS = PATTERNS["octopus"]
SQUID = PATTERNS["squid"]
PIG = PATTERNS["pig"]
ANGLERFISH = PATTERNS["anglerfish"]
LIONFISH = PATTERNS["lionfish"]
MANDARIN = PATTERNS["mandarin"]
NEAR_FISH = {name: PATTERNS[name] for name in ("grouper", "ray")}
MID_FISH = {name: PATTERNS[name] for name in ("tuna", "angel", "puffer", "jellyfish", "squid")}
FAR_FISH = {name: PATTERNS[name] for name in ("minnow", "sardine", "glassfish", "smalljelly")}

SPECIES_SCALE = {
    "shark": 1.00,
    "whale": 1.08,
    "blue_whale": 1.16,
    "oarfish": 0.82,
    "octopus": 0.92,
    "grouper": 1.20,
    "ray": 1.25,
    "tuna": 1.30,
    "angel": 1.65,
    "puffer": 1.65,
    "jellyfish": 1.55,
    "minnow": 2.25,
    "sardine": 2.25,
    "glassfish": 2.35,
    "smalljelly": 2.10,
    "lionfish": 1.55,
    "mandarin": 1.65,
    "squid": 1.70,
    "pig": 1.80,
    "anglerfish": 1.50,
}

DEPTH_BASE_SCALE = {"near": 3.5, "mid": 1.6, "far": 0.9}

DEPTH_LEVELS = {
    "near": {
        "█": "4", "▓": "5", "▒": "2", "░": "2", "▄": "2", "▀": "2",
        "◉": "7", "•": "9", "●": "7", "○": "9", "◌": "7", "◎": "9",
        "⊙": "9", "◦": "8", "O": "9", "^": "6",
        "<": "4", ">": "4", "(": "4", ")": "4", "°": "5",
        "/": "2", "\\": "2", "|": "2", "·": "8", "*": "6", "≡": "8", "≈": "5",
    },
    "mid": {
        "█": "4", "▓": "5", "▒": "2", "░": "1", "▄": "2", "▀": "2",
        "◉": "7", "•": "9", "●": "7", "○": "9", "◌": "7", "◎": "9",
        "⊙": "9", "◦": "8", "O": "9", "^": "6",
        "<": "4", ">": "4", "(": "4", ")": "4", "°": "5",
        "/": "2", "\\": "2", "|": "2", "·": "8", "*": "6", "≡": "8", "≈": "5",
    },
    "far": {
        "█": "1", "▓": "2", "▒": "1", "░": "1", "▄": "1", "▀": "1",
        "◉": "7", "•": "9", "●": "7", "○": "9", "◌": "7", "◎": "9",
        "⊙": "9", "◦": "8", "O": "9", "^": "6",
        "<": "2", ">": "2", "(": "2", ")": "2", "°": "5",
        "/": "1", "\\": "1", "|": "1", "·": "8", "*": "6", "≡": "8", "≈": "2",
    },
}

SPECIAL_LEVELS = {
    "oarfish": {
        "█": "5", "▓": "6", "░": "8", "▄": "7", "▀": "4", "◦": "8",
        "<": "5", ">": "9", "/": "2", "\\": "2", "|": "2", "·": "8",
        "*": "7", "≡": "6", "≈": "8", "^": "6", "=": "5",
    },
    "lionfish": {
        "█": "6", "▓": "9", "░": "2", "▄": "6", "▀": "2", "◉": "5",
        "<": "6", ">": "6", "/": "7", "\\": "7", "|": "7", "·": "8",
        "*": "5", "≡": "9", "≈": "6",
    },
    "mandarin": {
        "█": "7", "▓": "4", "░": "2", "▄": "6", "▀": "2", "◉": "9",
        "<": "7", ">": "9", "/": "4", "\\": "4", "|": "2", "·": "8",
        "*": "6", "≡": "4", "≈": "8",
    },
    "octopus": {
        "█": "6", "▓": "6", "░": "6", "▄": "7", "▀": "6", "◎": "9",
        "<": "6", ">": "7", "/": "7", "\\": "7", "|": "7", "·": "9",
        "*": "9", "≡": "6", "≈": "9", "╰": "7", "╮": "7", "╭": "7",
        "╯": "7", "─": "6",
    },
    "squid": {
        "█": "6", "▓": "6", "░": "6", "▄": "7", "▀": "7", "•": "9",
        "<": "6", ">": "9", "/": "7", "\\": "7", "|": "6", "·": "9",
        "*": "9", "≡": "6", "≈": "9",
    },
    "pig": {
        "█": "6", "▓": "9", "░": "6", "▄": "6", "▀": "6", "O": "9",
        "<": "6", ">": "7", "~": "7", "/": "6", "\\": "6", "|": "6",
        "·": "9", "*": "9", "≡": "6", "≈": "9",
    },
    "anglerfish": {
        "█": "4", "▓": "2", "░": "2", "▄": "2", "▀": "2", "◎": "9",
        "<": "4", ">": "8", "/": "2", "\\": "2", "|": "2", "·": "8",
        "*": "9", "°": "8", "≡": "8", "≈": "6",
    },
}

SPECIES_LEVELS = {
    "shark": {
        **DEPTH_LEVELS["near"], "█": "4", "▓": "2", "≡": "8", "≈": "5",
    },
    "whale": {
        **DEPTH_LEVELS["near"], "█": "5", "▓": "4", "≡": "4", "≈": "9",
        "·": "8", "◉": "9", ">": "9",
    },
    "blue_whale": {
        **DEPTH_LEVELS["near"], "█": "5", "▓": "4", "≡": "4", "●": "9",
    },
    "grouper": {
        **DEPTH_LEVELS["near"], "█": "3", "▓": "2", "*": "7", "◉": "9",
    },
    "ray": {
        **DEPTH_LEVELS["near"], "█": "5", "▓": "2", "*": "7", "≡": "6",
        "◉": "9",
    },
    "tuna": {
        **DEPTH_LEVELS["mid"], "█": "4", "≡": "5", "◉": "7",
    },
    "angel": {
        **DEPTH_LEVELS["mid"], "█": "7", "▓": "9", "◉": "6",
    },
    "puffer": {
        **DEPTH_LEVELS["mid"], "█": "3", "▓": "5", "◉": "7", "/": "6",
        "\\": "6", "|": "6",
    },
    "jellyfish": {
        **DEPTH_LEVELS["mid"], "░": "1", "·": "8", "≈": "2", "≡": "8",
        "◉": "1", "|": "2", ")": "1", "(": "1",
    },
    "smalljelly": {
        **DEPTH_LEVELS["far"], "░": "1", "·": "8", "|": "2",
    },
    "minnow": {
        **DEPTH_LEVELS["far"], "O": "9", "<": "5", ">": "5",
        "(": "5", ")": "5",
    },
    "sardine": {
        **DEPTH_LEVELS["far"], "=": "5", "O": "9", "<": "5", ">": "8",
    },
    "glassfish": {
        **DEPTH_LEVELS["far"], "░": "1", "·": "8", "≡": "5", "<": "8", ">": "5",
    },
    "lionfish": SPECIAL_LEVELS["lionfish"],
    "mandarin": SPECIAL_LEVELS["mandarin"],
    "squid": SPECIAL_LEVELS["squid"],
    "pig": SPECIAL_LEVELS["pig"],
    "anglerfish": SPECIAL_LEVELS["anglerfish"],
}

SPECIES_LABELS = {
    "shark": "鲨鱼",
    "whale": "座头鲸",
    "blue_whale": "蓝鲸",
    "oarfish": "皇带鱼",
    "grouper": "石斑鱼",
    "ray": "鳐鱼",
    "tuna": "金枪鱼",
    "angel": "神仙鱼",
    "puffer": "河豚",
    "jellyfish": "水母",
    "minnow": "小鱼群",
    "sardine": "沙丁鱼",
    "glassfish": "玻璃鱼",
    "smalljelly": "细小水母",
    "lionfish": "狮子鱼",
    "mandarin": "花斑鱼",
    "octopus": "章鱼",
    "squid": "小鱿鱼",
    "pig": "粉色小猪彩蛋",
    "anglerfish": "发光鮟鱇",
}

ALL_SPECIES = tuple(SPECIES_LABELS)


def load_approved_models():
    """Load only models explicitly approved after a matching rendered preview."""
    from ascii_model import deserialize

    directory = Path(__file__).with_name("approved_models")
    approved = {}
    for name in ALL_SPECIES:
        path = directory / f"{name}.json"
        signature = directory / f"{name}.sha256"
        if not path.exists() and not signature.exists():
            continue
        try:
            content = path.read_bytes()
            if hashlib.sha256(content).hexdigest() != signature.read_text(encoding="ascii").strip():
                raise ValueError("模型内容与验收指纹不一致")
            approved[name] = deserialize(json.loads(content))
        except (OSError, ValueError, TypeError) as error:
            logging.warning("跳过未通过验收的字符模型 %s: %s", name, error)
    return approved


@lru_cache(maxsize=1)
def load_vector_models():
    """Build the released fish sprites as volumetric glyph surfaces once."""
    from fish_vector_rebuild import build_approved_batch

    return build_approved_batch()


SETTINGS = {
    "species": set(ALL_SPECIES),
    "density": 1.0,
    "near": 1.0,
    "mid": 1.0,
    "far": 1.0,
    "activity": 1.0,
}


def configure(config):
    """Apply the live settings written by control_panel.pyw."""
    requested = config.get("fish_species", ALL_SPECIES)
    SETTINGS["species"] = {name for name in requested if name in SPECIES_LABELS}
    SETTINGS["density"] = max(0.15, min(2.5, float(config.get("fish_density", 1.0))))
    SETTINGS["near"] = max(0.0, min(2.0, float(config.get("fish_near", 1.0))))
    SETTINGS["mid"] = max(0.0, min(2.0, float(config.get("fish_mid", 1.0))))
    SETTINGS["far"] = max(0.0, min(2.0, float(config.get("fish_far", 1.0))))
    SETTINGS["activity"] = max(0.25, min(2.5, float(config.get("fish_activity", 1.0))))


class CompactGrid:
    """Packed truecolor grid with per-cell depth for stable compositing."""
    __slots__ = (
        "cols", "rows", "size", "_chars", "_colors", "_depth",
        "_base_chars", "_base_colors", "_base_alpha", "_base_offset",
        "_under_chars", "_under_colors", "_alpha", "_under_alpha",
        "_offset", "_under_offset", "_blank", "_blank_colors", "_blank_depth",
        "_multi", "_bg_colors", "_bg_alpha", "palette",
    )

    def __init__(self, cols, rows, palette=None):
        self.cols, self.rows = cols, rows
        self.size = cols * rows
        self._blank = array("u", " " * self.size)
        self._chars = array("u", self._blank)
        self._colors = array("I", [0]) * self.size
        self._depth = bytearray(self.size)
        self._base_chars = array("u", self._blank)
        self._base_colors = array("I", [0]) * self.size
        self._base_alpha = bytearray(self.size)
        self._base_offset = bytearray(self.size)
        self._under_chars = array("u", self._blank)
        self._under_colors = array("I", [0]) * self.size
        self._alpha = bytearray(self.size)
        self._under_alpha = bytearray(self.size)
        self._offset = bytearray(self.size)
        self._under_offset = bytearray(self.size)
        self._blank_colors = array("I", [0]) * self.size
        self._blank_depth = bytearray(self.size)
        self._bg_colors = array("I", [0]) * self.size
        self._bg_alpha = bytearray(self.size)
        self._multi = {}
        self.palette = palette or {}

    def clear(self):
        self._chars[:] = self._blank
        self._colors[:] = self._blank_colors
        self._depth[:] = self._blank_depth
        self._base_chars[:] = self._blank
        self._base_colors[:] = self._blank_colors
        self._base_alpha[:] = self._blank_depth
        self._base_offset[:] = self._blank_depth
        self._under_chars[:] = self._blank
        self._under_colors[:] = self._blank_colors
        self._alpha[:] = self._blank_depth
        self._under_alpha[:] = self._blank_depth
        self._offset[:] = self._blank_depth
        self._under_offset[:] = self._blank_depth
        self._bg_colors[:] = self._blank_colors
        self._bg_alpha[:] = self._blank_depth
        self._multi.clear()

    def get(self, x, y):
        return self._chars[y * self.cols + x]

    def get_color(self, x, y):
        return self._colors[y * self.cols + x]

    def get_depth(self, x, y):
        return self._depth[y * self.cols + x]

    def _resolve_color(self, level):
        if isinstance(level, int):
            return level
        if isinstance(level, str) and level.startswith("#"):
            value = level.lstrip("#")
            r, g, b = int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
            return r | (g << 8) | (b << 16)
        try:
            return self.palette.get(str(level), 0x00FFFFFF)
        except AttributeError:
            return 0x00FFFFFF

    def put(self, x, y, char, level):
        if 0 <= x < self.cols and 0 <= y < self.rows:
            index = y * self.cols + x
            self._multi.pop(index, None)
            self._chars[index] = char
            self._colors[index] = self._resolve_color(level)
            self._under_chars[index] = " "
            self._base_chars[index] = " "
            self._alpha[index] = 255
            self._offset[index] = 0
            self._depth[index] = 0

    def put_color(self, x, y, char, color):
        if 0 <= x < self.cols and 0 <= y < self.rows:
            index = y * self.cols + x
            self._multi.pop(index, None)
            self._chars[index] = char
            self._colors[index] = int(color)
            self._under_chars[index] = " "
            self._base_chars[index] = " "
            self._alpha[index] = 255
            self._offset[index] = 0
            self._depth[index] = 0

    def put_layered(self, x, y, char, color, depth, alpha=255, offset=0):
        if 0 <= x < self.cols and 0 <= y < self.rows:
            index = y * self.cols + x
            if depth < self._depth[index]:
                return
            if index in self._multi:
                self._multi[index].append((char, int(color), alpha, offset))
            if alpha < 255 and self._chars[index] != " ":
                self._base_chars[index] = self._under_chars[index]
                self._base_colors[index] = self._under_colors[index]
                self._base_alpha[index] = self._under_alpha[index]
                self._base_offset[index] = self._under_offset[index]
                self._under_chars[index] = self._chars[index]
                self._under_colors[index] = self._colors[index]
                self._under_alpha[index] = self._alpha[index]
                self._under_offset[index] = self._offset[index]
            else:
                self._under_chars[index] = " "
                self._base_chars[index] = " "
            self._chars[index] = char
            self._colors[index] = int(color)
            self._depth[index] = min(255, depth)
            self._alpha[index] = max(0, min(255, alpha))
            self._offset[index] = offset

    def put_authored(self, x, y, char, color, depth, alpha, offset):
        if not (0 <= x < self.cols and 0 <= y < self.rows) or alpha <= 0:
            return
        index = y * self.cols + x
        if depth < self._depth[index]:
            return
        color = int(color)
        stack = self._multi.get(index)
        if stack is not None:
            stack.append((char, color, alpha, offset))
        elif self._base_chars[index] != " ":
            self._multi[index] = [
                (self._base_chars[index], self._base_colors[index], self._base_alpha[index], self._base_offset[index]),
                (self._under_chars[index], self._under_colors[index], self._under_alpha[index], self._under_offset[index]),
                (self._chars[index], self._colors[index], self._alpha[index], self._offset[index]),
                (char, color, alpha, offset),
            ]
        else:
            self._base_chars[index] = self._under_chars[index]
            self._base_colors[index] = self._under_colors[index]
            self._base_alpha[index] = self._under_alpha[index]
            self._base_offset[index] = self._under_offset[index]
            self._under_chars[index] = self._chars[index]
            self._under_colors[index] = self._colors[index]
            self._under_alpha[index] = self._alpha[index]
            self._under_offset[index] = self._offset[index]
        self._chars[index] = char
        self._colors[index] = color
        self._depth[index] = 255 if depth > 255 else depth
        self._alpha[index] = 255 if alpha > 255 else alpha
        self._offset[index] = offset

    def text(self, x, y, text, level):
        for offset, char in enumerate(text):
            if char != " ":
                self.put(x + offset, y, char, level)

    def erase(self, x0, y0, x1, y1):
        for y in range(max(0, y0), min(self.rows, y1)):
            start = y * self.cols
            for x in range(max(0, x0), min(self.cols, x1)):
                self._multi.pop(start + x, None)
                self._chars[start + x] = " "
                self._colors[start + x] = 0
                self._depth[start + x] = 0
                self._under_chars[start + x] = " "
                self._base_chars[start + x] = " "
                self._alpha[start + x] = 0
                self._offset[start + x] = 0
                self._bg_colors[start + x] = 0
                self._bg_alpha[start + x] = 0

    def out(self):
        chars, colors = [], []
        for y in range(self.rows):
            start, end = y * self.cols, (y + 1) * self.cols
            chars.append("".join(self._chars[start:end]))
            colors.append(self._colors[start:end])
        return chars, colors


class SpriteMask:
    """Compact cached sprite, including a local depth for every character."""
    __slots__ = (
        "width", "height", "xs", "ys", "chars", "colors", "tails", "layers",
        "flex", "features", "alphas", "offsets",
    )

    def __init__(self, width, height):
        self.width, self.height = width, height
        self.xs = array("h")
        self.ys = array("h")
        self.chars = array("u")
        self.colors = array("I")
        self.tails = bytearray()
        self.layers = bytearray()
        self.flex = bytearray()
        self.features = bytearray()
        self.alphas = bytearray()
        self.offsets = bytearray()

    def add(self, x, y, char, color, tail=False, layer=0, flex=0, alpha=255, offset=0):
        self.xs.append(x)
        self.ys.append(y)
        self.chars.append(char)
        self.colors.append(int(color))
        self.tails.append(1 if tail else 0)
        self.layers.append(max(0, min(3, layer)))
        self.flex.append(max(0, min(255, flex)))
        self.features.append(0)
        self.alphas.append(max(0, min(255, alpha)))
        self.offsets.append(offset)


@lru_cache(maxsize=32)
def _beam_stencil(rows, strength):
    deep, key = _colorref("#071c23"), _colorref("#286673")
    colors = tuple(_mix_color(deep, key, index / 4) for index in range(5))
    stencil = []
    for y in range(0, max(2, int(rows * 0.90)), 3):
        radius = int(12 + y * 0.12)
        samples = []
        for offset in range(-radius, radius + 1, 3):
            if (offset * 3 + y * 5) % 7 == 0:
                continue
            intensity = min(4, int((1 - abs(offset) / radius) ** 2 * 4 * strength))
            char = ":" if intensity >= 2 and (y + offset) % 5 == 0 else "·"
            samples.append((offset, char, colors[intensity]))
        stencil.append((y, tuple(samples)))
    return tuple(stencil)


class SharkAquarium(Scene):
    USE_VECTOR_MODELS = False

    def setup(self):
        self.approved_models = load_approved_models()
        self.vector_models = load_vector_models() if self.USE_VECTOR_MODELS else None
        self.vector_semantics = None
        if self.vector_models is not None:
            self.vector_semantics = {
                lod: {
                    species: semantic_composition.describe(
                        entity,
                        category="animal",
                        behavior="swim",
                        collision="ellipse",
                    )
                    for species, entity in models.items()
                }
                for lod, models in self.vector_models.items()
            }
        self.large = []
        self.fish = []
        enabled = [
            name for name in SPECIES_PATTERNS if name in SETTINGS["species"]
        ]
        self.rng.shuffle(enabled)
        if enabled:
            hero = next((name for name in enabled if name not in {"whale", "blue_whale"}), enabled[0])
            enabled.remove(hero)
            enabled.insert(0, hero)
        near_extra = min(4, round(SETTINGS["near"] * 2 * SETTINGS["density"])) if enabled else 0
        priority = [name for name in ("whale", "blue_whale") if name in enabled[1:]][:near_extra]
        self._enabled = [name for name in enabled if name not in priority] or enabled
        self._hero_cursor = 1
        self._next_hero_at = self.rng.uniform(18.0, 25.0)
        if enabled:
            self.fish.append(self._spawn(enabled[0], "near", 0, hero=True))
        remaining = [name for name in enabled[1:] if name not in priority]
        for index, name in enumerate(remaining, 1):
            depth = self.rng.choices(
                ("mid", "far"),
                weights=[max(0.1, SETTINGS["mid"]), max(0.1, SETTINGS["far"])],
                k=1,
            )[0]
            self.fish.append(self._spawn(name, depth, index))

        for offset in range(near_extra):
            name = priority[offset] if offset < len(priority) else self.rng.choice(enabled)
            fish = self._spawn(name, "near", len(self.fish) + offset)
            if name in priority:
                fish.update(x=0.45 if name == "whale" else 0.67,
                            y=0.35 if name == "whale" else 0.70)
            self.fish.append(fish)

        self.bubbles = [
            (
                self.rng.uniform(0, 1),
                self.rng.uniform(0, 1),
                self.rng.uniform(0.025, 0.075),
            )
            for _ in range(max(18, min(55, self.cols // 3)))
        ]
        self.plankton = [
            (
                self.rng.random(),
                self.rng.random(),
                self.rng.uniform(0, math.tau),
                self.rng.uniform(0.002, 0.009),
            )
            for _ in range(max(80, min(420, self.cols * self.rows // 260)))
        ]
        self.light_columns = [
            (
                self.rng.uniform(0.06, 0.94),
                self.rng.uniform(-0.12, 0.12),
                self.rng.uniform(0, math.tau),
                self.rng.uniform(0.75, 1.35),
            )
            for _ in range(max(3, min(9, self.cols // 150)))
        ]
        self.kelp = [
            (
                self.rng.uniform(0.04, 0.96),
                self.rng.randint(5, max(7, min(22, self.rows // 7))),
                self.rng.uniform(0, math.tau),
                self.rng.uniform(0.7, 1.4),
            )
            for _ in range(max(4, min(13, self.cols // 100)))
        ]
        self.coral = [
            (self.rng.uniform(0.02, 0.98), self.rng.randint(2, 5),
             self.rng.uniform(0, math.tau), self.rng.randrange(2))
            for _ in range(max(6, min(14, self.cols // 40)))
        ]
        self.foreground_coral = [
            (max(0.03, min(0.97, anchor + self.rng.uniform(-0.025, 0.025))),
             self.rng.randrange(3), self.rng.uniform(0, math.tau),
             self.rng.uniform(0.0, 0.035))
            for anchor in (0.04, 0.17, 0.51, 0.79, 0.96)
        ]

    def _spawn(self, name, depth, index, hero=False, *, baseline=None):
        baseline = RELEASE_BASELINE if baseline is None else baseline
        pattern = (BASELINE_MODELS if baseline else MODELS)[depth][name]
        if name in {"whale", "blue_whale"}:
            heading = self.rng.choice((0.0, math.pi)) + math.radians(
                self.rng.uniform(-3, 3)
            )
        elif name in {"jellyfish", "smalljelly"}:
            heading = self.rng.choice((math.pi / 2, -math.pi / 2)) + math.radians(
                self.rng.uniform(-8, 8)
            )
        elif name == "octopus":
            heading = self.rng.choice((0.0, math.pi)) + math.radians(
                self.rng.uniform(-2, 2)
            )
        else:
            spread = 9 if hero else 18
            heading = self.rng.choice((0.0, math.pi)) + math.radians(
                self.rng.uniform(-spread, spread)
            )
        speed = {
            "near": self.rng.uniform(0.040, 0.070),
            "mid": self.rng.uniform(0.024, 0.044),
            "far": self.rng.uniform(0.012, 0.022),
        }[depth]
        if name in {"whale", "blue_whale"}:
            speed *= 0.72
        target = {
            "near": min(160, max(50, self.cols * 0.27)),
            "mid": min(46, max(20, self.cols * 0.09)),
            "far": min(23, max(10, self.cols * 0.045)),
        }[depth]
        if name in {"whale", "blue_whale"}:
            target *= 1.32 if name == "blue_whale" else 1.16
        elif name == "oarfish":
            target *= 1.65
        if name in {"jellyfish", "smalljelly"} and name in self.approved_models:
            model = self.approved_models[name]["models"][depth]
            target = min(
                target,
                self.rows * 0.80
                * model["width"] / max(1, model["height"]),
            )
        scale = target / max(map(len, pattern))
        if hero:
            scale *= 1.10
        group = math.floor(index / 5) * 0.23
        if hero:
            start = self.rng.uniform(0.42, 0.58)
        elif depth == "near":
            start = self.rng.uniform(0.28, 0.72)
        elif depth == "far":
            start = (group + (index % 5) * 0.035) % 1.0
        else:
            start = self.rng.random()
        if hero:
            y = self.rng.uniform(0.34, 0.62)
        elif name == "octopus":
            y = self.rng.uniform(0.26, 0.74)
        elif depth == "near":
            y = self.rng.uniform(0.20, 0.80)
        else:
            y = self.rng.uniform(0.05, 0.92)
        item = {
            "kind": name,
            "pattern": pattern,
            "colors": _depth_colors(SPECIES_COLORS[name], depth),
            "levels": {**DEPTH_LEVELS[depth], **SPECIAL_LEVELS.get(name, {}),
                       **SPECIES_LEVELS.get(name, {}),
                       "_": "3", "-": "3", ".": "2", "o": "5", "v": "6", "~": "5"},
            "depth": depth,
            "x": start,
            "y": y,
            "vx": math.cos(heading) * speed,
            "vy": math.sin(heading) * speed,
            "dir": 1 if math.cos(heading) >= 0 else -1,
            "phase": self.rng.uniform(0, math.tau),
            "scale": scale,
            "detail": {"near": 1, "mid": 2, "far": 3}[depth],
            "wave": {"near": 1.5, "mid": 1.0, "far": 0.55}[depth],
            "hero": hero,
            "_baseline": baseline,
        }
        if self.vector_models is not None:
            self.use_vector(item, self.vector_models[depth][name])
            if self.vector_semantics is not None:
                item["semantic_graph"] = self.vector_semantics[depth][name]
        elif name in self.approved_models:
            self.use_authored(item, self.approved_models[name]["models"][depth])
        return item

    def _setup_legacy(self):
        self.large = [
            {
                "pattern": SHARK,
                "species": "shark",
                "colors": _depth_colors(SPECIES_COLORS["shark"], "near"),
                "levels": SPECIES_LEVELS["shark"],
                "depth": "near",
                "y": self.rng.uniform(0.20, 0.54),
                "vx": self.rng.uniform(0.055, 0.085),
                "vy": self.rng.uniform(-0.004, 0.004),
                "phase": self.rng.uniform(0, 1),
                "dir": 1,
                "scale": 4.0,
                "detail": 1,
                "wave": 0.9,
            },
            {
                "pattern": SHARK,
                "species": "shark",
                "colors": _depth_colors(SPECIES_COLORS["shark"], "mid"),
                "levels": {
                    **SPECIES_LEVELS["shark"], "█": "3", "≡": "2", "≈": "1",
                },
                "depth": "mid",
                "y": self.rng.uniform(0.58, 0.80),
                "vx": self.rng.uniform(-0.050, -0.032),
                "vy": self.rng.uniform(-0.004, 0.004),
                "phase": self.rng.uniform(0, 1),
                "dir": -1,
                "scale": 1.55,
                "detail": 2,
                "wave": 1.2,
            },
            {
                "pattern": WHALE,
                "species": "whale",
                "colors": _depth_colors(SPECIES_COLORS["whale"], "near"),
                "levels": SPECIES_LEVELS["whale"],
                "depth": "near",
                "y": self.rng.uniform(0.66, 0.84),
                "vx": self.rng.uniform(-0.032, -0.018),
                "vy": self.rng.uniform(-0.003, 0.003),
                "phase": self.rng.uniform(0, 1),
                "dir": -1,
                "scale": 4.35,
                "detail": 1,
                "wave": 0.45,
            },
            {
                "pattern": OARFISH,
                "species": "oarfish",
                "colors": _depth_colors(SPECIES_COLORS["oarfish"], "mid"),
                "levels": SPECIAL_LEVELS["oarfish"],
                "depth": "mid",
                "y": self.rng.uniform(0.36, 0.58),
                "vx": self.rng.uniform(0.020, 0.034),
                "vy": self.rng.uniform(-0.002, 0.002),
                "phase": self.rng.uniform(0, 1),
                "dir": 1,
                "wave": 2.0,
                "scale": 2.35,
                "detail": 1,
            },
            {
                "pattern": OCTOPUS,
                "species": "octopus",
                "colors": _depth_colors(SPECIES_COLORS["octopus"], "near"),
                "levels": SPECIAL_LEVELS["octopus"],
                "depth": "near",
                "y": self.rng.uniform(0.28, 0.76),
                "vx": self.rng.uniform(0.015, 0.025),
                "vy": self.rng.uniform(-0.006, 0.006),
                "phase": self.rng.uniform(0, 1),
                "dir": 1,
                "scale": 2.8,
                "halo_level": "6",
                "detail": 1,
                "wave": 1.2,
            },
            {
                "pattern": PIG,
                "species": "pig",
                "colors": _depth_colors(SPECIES_COLORS["pig"], "mid"),
                "levels": SPECIAL_LEVELS["pig"],
                "depth": "mid",
                "y": self.rng.uniform(0.58, 0.82),
                "vx": self.rng.uniform(0.020, 0.034),
                "vy": self.rng.uniform(-0.003, 0.003),
                "phase": self.rng.uniform(0, 1),
                "dir": 1,
                "scale": 1.55,
                "detail": 1,
                "wave": 0.3,
            },
            {
                "pattern": ANGLERFISH,
                "species": "anglerfish",
                "colors": _depth_colors(SPECIES_COLORS["anglerfish"], "mid"),
                "levels": SPECIAL_LEVELS["anglerfish"],
                "depth": "mid",
                "y": self.rng.uniform(0.30, 0.76),
                "vx": self.rng.uniform(0.018, 0.030),
                "vy": self.rng.uniform(-0.004, 0.004),
                "phase": self.rng.uniform(0, 1),
                "dir": 1,
                "wave": 0.7,
                "scale": 1.5,
                "detail": 2,
            },
        ]
        self.large = [
            item for item in self.large if item["species"] in SETTINGS["species"]
        ]
        self.fish = []
        layers = (
            ("near", max(2, min(4, self.cols // 55)), (0.18, 0.78)),
            ("mid", max(5, min(14, self.cols // 14)), (0.10, 0.85)),
            ("far", max(6, min(16, self.cols // 12)), (0.05, 0.92)),
        )
        for depth, count, y_range in layers:
            names = [
                name for name in SPECIES_PATTERNS if name in SETTINGS["species"]
            ]
            count = round(count * SETTINGS["density"] * SETTINGS[depth])
            if not names or count <= 0:
                continue
            self.rng.shuffle(names)
            group_started = 0.0
            for index in range(count):
                if depth == "far" and index % 5 == 0:
                    group_started = self.rng.random()
                kind = names[index % len(names)]
                speed = SETTINGS["activity"] * {
                    "near": self.rng.uniform(0.040, 0.070),
                    "mid": self.rng.uniform(0.024, 0.044),
                    "far": self.rng.uniform(0.012, 0.022),
                }[depth]
                headings = (
                    math.pi / 2,
                    -math.pi / 2,
                    math.pi,
                    math.pi / 4,
                    -math.pi / 4,
                    3 * math.pi / 4,
                    -3 * math.pi / 4,
                    0,
                    0,
                )
                heading = self.rng.choice(headings) + math.radians(
                    self.rng.uniform(-8, 8)
                )
                start = (
                    (group_started + (index % 5) * 0.024) % 1.0
                    if depth == "far"
                    else self.rng.random()
                )
                self.fish.append(
                    {
                        "kind": kind,
                        "pattern": SPECIES_PATTERNS[kind],
                        "colors": _depth_colors(SPECIES_COLORS[kind], depth),
                        "levels": SPECIES_LEVELS.get(kind, DEPTH_LEVELS[depth]),
                        "depth": depth,
                        "x": start,
                        "y": self.rng.uniform(*y_range),
                        "vx": math.cos(heading) * speed,
                        "vy": math.sin(heading) * speed,
                        "dir": 1 if math.cos(heading) >= 0 else -1,
                        "phase": self.rng.random(),
                        "scale": DEPTH_BASE_SCALE[depth] * SPECIES_SCALE[kind],
                        "detail": {"near": 1, "mid": 2, "far": 3}[depth],
                        "wave": {"near": 0.9, "mid": 0.7, "far": 0.35}[depth],
                    }
                )
        self.bubbles = [
            (
                self.rng.uniform(0, 1),
                self.rng.uniform(0, 1),
                self.rng.uniform(0.025, 0.075),
            )
            for _ in range(max(18, min(55, self.cols // 3)))
        ]
        self.plankton = [
            (self.rng.randrange(self.cols), self.rng.randrange(self.rows),
             self.rng.uniform(0, math.tau))
            for _ in range(max(10, min(45, self.cols * self.rows // 260)))
        ]

    def frame(self, g, t, dt):
        self._update_food(t)
        self.fish[:] = [item for item in self.fish
                        if t < item.get("fade_end", float("inf"))]
        if t >= self._next_hero_at and self._enabled:
            hero_name = self._enabled[self._hero_cursor % len(self._enabled)]
            self._hero_cursor += 1
            for old in self.fish:
                if old.get("hero"):
                    old["hero"] = False
                    old["fade_end"] = t + 2.5
            hero = self._spawn(hero_name, "near", self._hero_cursor, hero=True)
            hero["born_at"] = t
            hero["x"] = self.rng.uniform(0.42, 0.58)
            hero["y"] = self.rng.uniform(0.18, 0.72)
            self.fish.append(hero)
            self._next_hero_at = t + self.rng.uniform(20.0, 28.0)
        self._draw_water(g, t)
        self._draw_seabed(g, t)
        self._draw_bubbles(g, t)
        depth_order = {"far": 0, "mid": 1, "near": 2}
        animals = sorted(
            self.large + self.fish, key=lambda item: depth_order[item["depth"]]
        )
        foreground_drawn = False
        for layer, animal in enumerate(animals, 1):
            if animal["depth"] == "near" and not foreground_drawn:
                self._draw_foreground_coral(g, t, min(248, layer * 3 - 1))
                foreground_drawn = True
            self._draw_moving(g, animal["pattern"], animal, t, wrap_pad=8, depth=layer)
        if not foreground_drawn:
            self._draw_foreground_coral(g, t, min(248, len(animals) * 3 + 3))

    def _draw_water(self, g, t):
        put_color = g.put_color
        columns = g.cols
        for start, drift, phase, strength in self.light_columns:
            for y, samples in _beam_stencil(g.rows, strength):
                sway = math.sin(t * 0.16 + phase + y * 0.025) * (2.0 + y * 0.018)
                x = int((start + drift * y / max(1, g.rows)) * columns + sway)
                for offset, char, color in samples:
                    put_color((x + offset) % columns, y, char, color)

        caustic_color = _colorref("#103640")
        caustic_key = _colorref("#1c5964")
        for y in range(1, max(2, g.rows // 3)):
            for anchor in range((y * 13) % 19, g.cols, 19):
                x = anchor + int(math.sin(t * 0.34 + y * 0.21 + anchor * 0.07) * 5)
                if (x * 7 + y * 11) % 7 == 0:
                    g.put_color(
                        x % g.cols, y, "~" if (x + y) % 3 else "-",
                        caustic_key if (x + y) % 8 == 0 else caustic_color,
                    )

        for start_x, start_y, phase, speed in self.plankton:
            pulse = math.sin(t * 0.75 + phase)
            if pulse > 0.18:
                x = int(
                    (start_x + t * speed + math.sin(t * 0.19 + phase) * 0.008)
                    * g.cols
                ) % g.cols
                y = int(
                    (start_y - t * speed * 0.55 + math.cos(t * 0.16 + phase) * 0.006)
                    * g.rows
                ) % g.rows
                color = _colorref("#1a4a55") if pulse > 0.82 else _colorref("#0b2932")
                g.put_color(x, y, "·" if pulse > 0.82 else ".", color)
        self._draw_food(g, t)

    def handle_click(self, column, row, now):
        self.feed(column, row, now)
        return True

    def feed(self, column, row, now=None):
        """Drop a short-lived handful of food at a character cell."""
        now = time.monotonic() if now is None else now
        column = max(0, min(self.cols - 1, int(column)))
        row = max(2, min(self.rows - 3, int(row)))
        self.food = [
            {
                "x": column + offset_x * 0.55,
                "y": row + offset_y * 0.45,
                "born": now,
                "life": self.rng.uniform(5.8, 7.2),
                "sway": self.rng.uniform(0, math.tau),
                "eaten": False,
            }
            for offset_x, offset_y in ((0, 0), (-1, 0), (1, 0),
                                       (-1, 1), (1, 1), (0, 2))
        ][:6]
        for fish in self.fish:
            fish.pop("food_reach", None)
            fish.pop("food_turn", None)
            fish_x, fish_y = self._fish_center(fish, now)
            distance = math.hypot(
                fish_x - column,
                fish_y - row,
            )
            if distance < max(18.0, min(52.0, self.cols * 0.18)):
                fish["food_reach"] = now + 7.5
                fish["food_turn"] = now + self.rng.uniform(0.6, 1.4)

    def _update_food(self, t):
        food = getattr(self, "food", None)
        if not food:
            for fish in self.fish:
                fish.pop("food_reach", None)
                fish.pop("food_turn", None)
            return
        food[:] = [item for item in food if not item["eaten"] and t < item["born"] + item["life"]]
        for fish in self.fish:
            reach_end = fish.get("food_reach")
            if reach_end is None:
                continue
            if t > reach_end or fish.get("fade_end", float("inf")) <= t:
                fish.pop("food_reach", None)
                fish.pop("food_turn", None)
                continue
            if t < fish.get("food_turn", 0.0):
                continue
            motion = self._motion_geometry(fish["pattern"], fish, t, 8)
            mouth_x = motion["x"] + motion["width"] / 2
            mouth_y = motion["y"] + motion["height"] / 2
            target = min(
                food,
                key=lambda item: math.hypot(item["x"] - mouth_x, item["y"] - mouth_y),
                default=None,
            )
            if target is None:
                continue
            dx, dy = target["x"] - mouth_x, target["y"] - mouth_y
            distance = math.hypot(dx, dy)
            if distance < max(5.0, self.cols * 0.022):
                target["eaten"] = True
                fish.pop("food_reach", None)
                fish.pop("food_turn", None)
                continue
            # Rebase the travelling origin at the current position before
            # changing velocity, so chasing does not make the sprite jump.
            fish["x"] = (
                (motion["span_x_position"] - motion["sway_x"]) % motion["span_x"]
            ) / motion["span_x"]
            fish["y"] = (
                (motion["span_y_position"] - motion["sway_y"]) % motion["span_y"]
            ) / motion["span_y"]
            fish["move_started"] = t
            speed = {"near": 0.045, "mid": 0.032, "far": 0.020}[fish["depth"]]
            blend = min(0.22, 0.04 + distance / max(1.0, self.cols) * 0.25)
            vx, vy = fish["vx"], fish["vy"]
            fish["vx"] = (
                vx * (1.0 - blend)
                + dx / max(distance, 0.001) * speed * blend
            )
            fish["vy"] = (
                vy * (1.0 - blend)
                + dy / max(distance, 0.001) * speed
                * self.cols / max(1, self.rows) * blend
            )
            if abs(fish["vx"]) > 0.0001:
                fish["dir"] = 1 if fish["vx"] >= 0 else -1

    def _draw_food(self, g, t):
        food = getattr(self, "food", None)
        if not food:
            return
        gold = _colorref("#ffd178")
        glint = _colorref("#fff1bb")
        for item in food:
            if item["eaten"]:
                continue
            age = max(0.0, t - item["born"])
            x = int(round(item["x"] + math.sin(t * 3.0 + item["sway"]) * 0.7))
            y = int(round(item["y"] + math.sin(t * 2.2 + item["sway"]) * 0.35))
            if 0 <= x < g.cols and 0 <= y < g.rows:
                g.put_layered(
                    x, y, "·" if age < 0.8 else "+",
                    glint if (x + y + int(t * 4)) % 7 == 0 else gold,
                    249, 235 if age < 4.0 else 150,
                )

    def _motion_geometry(self, pattern, item, t, wrap_pad):
        scale = item.get("scale", 1.0)
        activity = SETTINGS["activity"]
        velocity_x = item["vx"] * activity * self.cols
        velocity_y = item["vy"] * activity * self.rows
        species = item.get("species", item.get("kind"))
        if species in {"jellyfish", "smalljelly"}:
            facing = 1
            angle = math.sin(t * 0.32 + item["phase"]) * math.radians(3.0)
        elif species == "octopus":
            facing, angle = 1, 0.0
        elif species in {"whale", "blue_whale"}:
            facing = item.get("dir", 1 if item["vx"] >= 0 else -1)
            angle = 0.0
        else:
            facing = item.get("dir", 1 if item["vx"] >= 0 else -1)
            angle = math.atan2(velocity_y * self.aspect, max(abs(velocity_x), 0.0001)) * facing
        angle = max(-1.52, min(1.52, angle))
        semantic_pose = None
        if item.get("semantic_graph") and item.get("semantic_actions"):
            action_time = (
                round(((t + item["phase"]) % 2.0) * 12.0) / 12.0
            )
            semantic_pose = semantic_composition.sample_actions(
                item["vector"],
                item["semantic_graph"],
                item["semantic_actions"],
                action_time,
                item.get("semantic_parameters"),
            )
        mask = self._get_sprite_mask(
            item, pattern, item["levels"], facing, angle, scale,
            item.get("detail", 1), item.get("halo_level", "1"), item["colors"],
            self.aspect, species, semantic_pose=semantic_pose,
        )
        width, height = mask.width, mask.height
        span_x = self.cols + width + wrap_pad * 2
        span_y = self.rows + height + wrap_pad * 2
        travel_t = max(0.0, t - item.get(
            "move_started", item.get("born_at", 0.0)
        ))
        sway_x = math.sin(t * 0.55 + item["phase"]) * 1.5
        sway_y = math.cos(t * 0.42 + item["phase"]) * 1.5
        span_x_position = (
            item.get("x", item.get("phase", 0.0)) * span_x
            + velocity_x * travel_t
            + sway_x
        ) % span_x
        span_y_position = (
            item["y"] * span_y + velocity_y * travel_t + sway_y
        ) % span_y
        return {
            "mask": mask,
            "species": species,
            "semantic_pose": semantic_pose is not None,
            "facing": facing,
            "angle": angle,
            "width": width,
            "height": height,
            "span_x": span_x,
            "span_y": span_y,
            "span_x_position": span_x_position,
            "span_y_position": span_y_position,
            "sway_x": sway_x,
            "sway_y": sway_y,
            "x": span_x_position - width - wrap_pad,
            "y": span_y_position - height - wrap_pad,
        }

    def _fish_center(self, item, t):
        motion = self._motion_geometry(item["pattern"], item, t, 8)
        return (
            motion["x"] + motion["width"] / 2,
            motion["y"] + motion["height"] / 2,
        )

    def _draw_moving(self, g, pattern, item, t, wrap_pad, depth):
        motion = self._motion_geometry(pattern, item, t, wrap_pad)
        margin = 4
        left = motion["x"] < margin
        right = motion["x"] + motion["width"] > self.cols - margin
        top = motion["y"] < margin
        bottom = motion["y"] + motion["height"] > self.rows - margin
        turn_left = left and (item["vx"] < 0 or motion["x"] < 0)
        turn_right = right and (item["vx"] > 0 or motion["x"] + motion["width"] > self.cols)
        turn_top = top and (item["vy"] < 0 or motion["y"] < 0)
        turn_bottom = bottom and (
            item["vy"] > 0 or motion["y"] + motion["height"] > self.rows
        )
        if turn_left or turn_right or turn_top or turn_bottom:
            target_x = motion["x"]
            target_y = motion["y"]
            if turn_left:
                target_x = margin
                item["vx"] = abs(item["vx"])
            elif turn_right:
                target_x = max(margin, self.cols - motion["width"] - margin)
                item["vx"] = -abs(item["vx"])
            if turn_top:
                target_y = margin
                item["vy"] = abs(item["vy"])
            elif turn_bottom:
                target_y = max(margin, self.rows - motion["height"] - margin)
                item["vy"] = -abs(item["vy"])
            item["x"] = (
                (target_x + motion["width"] + wrap_pad - motion["sway_x"])
                % motion["span_x"]
            ) / motion["span_x"]
            item["y"] = (
                (target_y + motion["height"] + wrap_pad - motion["sway_y"])
                % motion["span_y"]
            ) / motion["span_y"]
            item["move_started"] = t
            item["dir"] = 1 if item["vx"] >= 0 else -1
            motion = self._motion_geometry(pattern, item, t, wrap_pad)
        mask = motion["mask"]
        species = motion["species"]
        facing, angle = motion["facing"], motion["angle"]
        width, height = motion["width"], motion["height"]
        x, y = motion["x"], motion["y"]
        if x >= self.cols + 4 or y >= self.rows + 4 or x + width < -4 or y + height < -4:
            return
        phase = item["phase"]
        flex_values = set(mask.flex)
        semantic_pose = motion["semantic_pose"]
        bends = {} if semantic_pose else {
            value: item.get("wave", 0.0) * value / 255.0
            * math.sin(t * 1.8 - value / 255.0 * 3.2 + phase)
            for value in flex_values
        }
        tail_swing = {"near": 1.5, "mid": 1.0, "far": 0.6}[item["depth"]]
        tails = {} if semantic_pose else {
            value: tail_swing * math.sin(t * 3.0 - value / 255.0 * 1.2 + phase)
            for value in flex_values
        }
        perpendicular_x = -math.sin(angle) * facing
        perpendicular_y = math.cos(angle) * facing / self.aspect
        fade = 1.0
        if "born_at" in item:
            fade = min(fade, max(0.0, (t - item["born_at"]) / 2.5))
        if "fade_end" in item:
            fade = min(fade, max(0.0, (item["fade_end"] - t) / 2.5))
        if fade <= 0:
            return
        eye_alpha, fill_alpha, edge_alpha, base_alpha, inner_alpha, detail_alpha, tip_alpha = (
            round(value * fade) for value in (255, 235, 240, 185, 180, 150, 115)
        )

        center_y = y + height / 2
        beams = []
        for start, drift, light_phase, strength in self.light_columns:
            center = ((start + drift * center_y / max(1, self.rows)) * self.cols
                      + math.sin(t * 0.16 + light_phase + center_y * 0.025)
                      * (2.0 + center_y * 0.018)) % self.cols
            beams.append((center, strength))
        radius = 12.0 + max(0.0, center_y) * 0.12
        light_levels = []
        for local_x in range(width):
            screen_x = (x + local_x) % self.cols
            light = 1.15
            for center, strength in beams:
                distance = abs(screen_x - center)
                distance = min(distance, self.cols - distance)
                light += max(0.0, 1.0 - distance / radius) ** 2 * strength * 0.55
            light_levels.append(max(4, min(12, round(light * 8))))
        color_cache = item.setdefault("_light_cache", {})
        if len(color_cache) > 4096:
            color_cache.clear()
        base_depth = min(248, depth * 3)
        jelly_pulse = math.sin(t * 1.6 + phase)
        authored = "authored" in item
        put_authored = g.put_authored if authored else None
        jelly = species in {"jellyfish", "smalljelly"}
        octopus, ray, squid = species == "octopus", species == "ray", species == "squid"
        for index, local_x in enumerate(mask.xs):
            char = mask.chars[index]
            local_y = mask.ys[index]
            draw_x, draw_y = x + local_x, y + local_y
            if jelly:
                if local_y < height * 0.55:
                    draw_x += (local_x - width / 2) * jelly_pulse * 0.025
                    draw_y += (local_y - height * 0.25) * jelly_pulse * 0.04
                else:
                    draw_x += math.sin(t * 1.5 + local_y * 0.35 + phase) * 0.65
            elif octopus:
                if local_y > height * 0.52:
                    draw_x += math.sin(t * 1.8 + local_y * 0.35 + local_x * 0.12 + phase) * 0.9
                    draw_y += math.cos(t * 1.5 + local_x * 0.25 + phase) * 0.35
            else:
                bend = bends.get(mask.flex[index], 0.0)
                if mask.tails[index]:
                    bend += tails.get(mask.flex[index], 0.0)
                draw_x += perpendicular_x * bend
                draw_y += perpendicular_y * bend
                if ray:
                    draw_y += jelly_pulse * abs(local_y - height / 2) / max(1, height) * 0.8
                if squid and (
                    (facing > 0 and local_x > width * 0.60)
                    or (facing < 0 and local_x < width * 0.40)
                ):
                    draw_y += math.sin(t * 2 + local_x * 0.22 + phase) * 0.5

            if authored:
                model_offset = mask.offsets[index]
                draw_x += (model_offset >> 4) / 16
                draw_y += (model_offset & 15) / 16

            cell_x, cell_y = math.floor(draw_x), math.floor(draw_y)
            sub_x = int((draw_x - cell_x) * 16)
            sub_y = int((draw_y - cell_y) * 16)
            offset = (sub_x << 4) | sub_y
            color = mask.colors[index]
            light = light_levels[local_x]
            key = (color, light)
            shaded = color_cache.get(key)
            if shaded is None:
                shaded = _scale_color(color, light / 8.0)
                color_cache[key] = shaded
            if authored:
                alpha = mask.alphas[index]
                put_authored(cell_x, cell_y, char, shaded, base_depth + 1,
                             alpha if fade == 1.0 else round(alpha * fade), offset)
                continue
            opacity = eye_alpha if char in EYE_CHARS else (
                fill_alpha if char in {"░", "▒", "·", ".", ":"} else edge_alpha
            )
            cell_depth = base_depth + mask.layers[index]
            drawn = self._put_overlay(g, cell_x, cell_y, char, shaded, cell_depth, opacity, offset)
            feature = mask.features[index]
            if drawn and feature:
                pos = cell_y * g.cols + cell_x
                # Preserve farther fish and the seabed when the stack is occupied.
                free_layers = g._under_chars[pos] == " " and g._base_chars[pos] == " "
                if feature & 1 and free_layers:
                    g._base_chars[pos] = "░"
                    g._base_colors[pos] = color
                    g._base_alpha[pos] = base_alpha
                    g._base_offset[pos] = offset
                if feature & 2 and free_layers:
                    inner_key = (shaded, "inner")
                    inner_color = color_cache.get(inner_key)
                    if inner_color is None:
                        inner_color = _mix_color(shaded, _colorref("#b9edf0"), 0.28)
                        color_cache[inner_key] = inner_color
                    g._under_chars[pos] = "─" if feature & 8 else ("/" if feature & 4 else "\\")
                    g._under_colors[pos] = inner_color
                    g._under_alpha[pos] = inner_alpha
                    g._under_offset[pos] = (min(15, sub_x + 3) << 4) | sub_y
                if feature & 16 and g._base_chars[pos] == " ":
                    # Keep an existing distant character behind the offset fin stroke.
                    g._base_chars[pos] = g._under_chars[pos]
                    g._base_colors[pos] = g._under_colors[pos]
                    g._base_alpha[pos] = g._under_alpha[pos]
                    g._base_offset[pos] = g._under_offset[pos]
                    g._under_chars[pos] = char
                    g._under_colors[pos] = shaded
                    g._under_alpha[pos] = detail_alpha
                    g._under_offset[pos] = (min(15, sub_x + 4) << 4) | min(15, sub_y + 2)
                tip = feature >> 5
                if tip:
                    dx, dy = ((0, 0), (0, -1), (0, 1), (-1, 0), (1, 0))[tip]
                    self._put_overlay(g, cell_x + dx, cell_y + dy, char, shaded,
                                      cell_depth, tip_alpha, offset)
            if species == "anglerfish" and char == "*":
                self._put_glow(
                    g, cell_x, cell_y, t, phase, item["colors"],
                    min(255, cell_depth + 1),
                )

    @staticmethod
    def _rotated_size(pattern, scale, angle, cell_aspect):
        source_width = max(len(row) for row in pattern) * scale
        source_height = len(pattern) * scale * cell_aspect
        cosine, sine = abs(math.cos(angle)), abs(math.sin(angle))
        return (
            max(1, math.ceil(source_width * cosine + source_height * sine)),
            max(1, math.ceil(
                (source_width * sine + source_height * cosine) / cell_aspect
            )),
        )

    @staticmethod
    def _organic_mask_from_pattern(pattern, scale, facing, angle, aspect, colors, species):
        """Sample an authored silhouette into fine, shaded characters."""
        source_width, source_height = max(map(len, pattern)), len(pattern)
        width, height = SharkAquarium._rotated_size(pattern, scale, angle, aspect)
        mask = SpriteMask(width, height)
        solid = {"█", "▓", "▒", "░", "▄", "▀", "≡", "·", *EYE_CHARS}
        source = [row.ljust(source_width) for row in pattern]
        cosine, sine = math.cos(angle), math.sin(angle)

        def source_at(x, y):
            dx, dy = x + 0.5 - width / 2, y + 0.5 - height / 2
            sx = (cosine * dx + sine * dy * aspect) / scale + source_width / 2 - 0.5
            sy = (-sine * dx + cosine * dy * aspect) / (scale * aspect) + source_height / 2 - 0.5
            return (source_width - 1 - sx if facing < 0 else sx), sy

        def output_at(column, row):
            sx = column + 0.5 if facing > 0 else source_width - column - 0.5
            dx = (sx - source_width / 2) * scale
            dy = (row + 0.5 - source_height / 2) * scale * aspect
            return (math.floor(width / 2 + cosine * dx - sine * dy),
                    math.floor(height / 2 + (sine * dx + cosine * dy) / aspect))

        def sample(x, y):
            if 0 <= x < source_width and 0 <= y < source_height:
                return source[y][x]
            return " "

        occupancy = bytearray(width * height)
        for y in range(height):
            for x in range(width):
                sx, sy = source_at(x, y)
                ix, iy, fx, fy = math.floor(sx), math.floor(sy), sx % 1, sy % 1
                coverage = sum(weight for dx, dy, weight in (
                    (0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)),
                    (0, 1, (1 - fx) * fy), (1, 1, fx * fy),
                ) if sample(ix + dx, iy + dy) in solid)
                if coverage >= 0.46:
                    occupancy[y * width + x] = 1

        columns = [(next((y for y in range(height) if occupancy[y * width + x]), 0),
                    next((y for y in range(height - 1, -1, -1) if occupancy[y * width + x]), 0))
                   for x in range(width)]
        for y in range(height):
            for x in range(width):
                if not occupancy[y * width + x]:
                    continue
                edge = (x == 0 or y == 0 or x == width - 1 or y == height - 1
                        or not occupancy[y * width + x - 1] or not occupancy[y * width + x + 1]
                        or not occupancy[(y - 1) * width + x] or not occupancy[(y + 1) * width + x])
                sx, sy = source_at(x, y)
                source_x = min(source_width - 1, max(0, round(sx)))
                source_y = min(source_height - 1, max(0, round(sy)))
                original = sample(source_x, source_y)
                base_color = colors.get(original, colors["█"])
                low, high = columns[x]
                side = (2 * (y - low) / max(1, high - low)) - 1
                rear = 1.0 - x / max(1, width - 1) if facing > 0 else x / max(1, width - 1)
                if edge:
                    char = "-" if y in {low, high} else "|"
                    color = _mix_color(
                        _scale_color(base_color, 1.24), _colorref("#ffffff"), 0.38
                    )
                    if (x * 7 + y * 11) % 17 == 0:
                        color = _colorref("#ffffff")
                elif original == "≡" and (x + y) % 2 == 0:
                    char, color = "≡", colors["≡"]
                else:
                    normal = math.sqrt(max(0.0, 1 - side * side))
                    phase = (x + (y // 2)) % 6
                    if species in {"whale", "blue_whale", "shark", "tuna"}:
                        char = "░" if phase < 2 else ":" if phase < 5 else "·"
                    elif species in {"minnow", "sardine", "glassfish"}:
                        char = "░" if phase == 0 else ":" if phase < 4 else "·"
                    elif species in {"grouper", "ray", "angel", "puffer", "mandarin"}:
                        char = "░" if phase < 2 else ":" if phase < 5 else "·"
                    elif species == "lionfish":
                        char = "░" if (x // 3 + y // 2) % 2 else ":"
                    else:
                        char = "░" if phase == 0 else ":" if phase < 4 else "·"
                    color = _scale_color(base_color, 0.82 + 0.26 * normal - 0.06 * side)
                mask.add(x, y, char, color, rear > 0.80, 2 if edge else 1, round(rear * rear * 255))

        for row, line in enumerate(pattern):
            for column, char in enumerate(line):
                if char in EYE_CHARS or (char != " " and char not in solid):
                    strokes = {"/": (1, -1), "\\": (1, 1), "|": (0, 1),
                               "_": (1, 0), "-": (1, 0)}
                    count = max(1, math.ceil(scale)) if char in strokes else 1
                    for part in range(count):
                        shift = (part + 0.5) / count - 0.5
                        dx, dy = strokes.get(char, (0, 0))
                        x, y = output_at(column + dx * shift, row + dy * shift)
                        if not (0 <= x < width and 0 <= y < height):
                            continue
                        glyph = ({"<": ">", ">": "<", "/": "\\", "\\": "/",
                                  "(": ")", ")": "("}.get(char, char) if facing < 0 else char)
                        rear = 1.0 - column / max(1, source_width - 1)
                        mask.add(x, y, glyph, colors.get(glyph, colors["█"]),
                                 rear > 0.80, 2, round(rear * rear * 255))
                    if species == "pig" and char in EYE_CHARS:
                        x, y = output_at(column, row)
                        for dx, dy, glyph in ((-1, -1, "╭"), (0, -1, "─"), (1, -1, "╮"),
                                              (-1, 0, "|"), (1, 0, "|"),
                                              (-1, 1, "╰"), (0, 1, "─"), (1, 1, "╯")):
                            if 0 <= x + dx < width and 0 <= y + dy < height:
                                mask.add(x + dx, y + dy, glyph, colors[char], False, 2, 0)
        return mask

    @staticmethod
    def use_authored(item, model):
        """Replace one spawned model with a reviewed editable character model."""
        target = max(map(len, item["pattern"])) * item["scale"]
        item["pattern"] = (" " * model["width"],) * model["height"]
        item["scale"] = target / model["width"]
        item["authored"] = model
        item.pop("_sprite_mask", None)

    @staticmethod
    def use_vector(item, entity, *, coverage="source"):
        """Replace one spawn with the released volumetric fish model."""
        target = max(map(len, item["pattern"])) * item["scale"]
        xs = [glyph.position[0] for glyph in entity.glyphs]
        ys = [glyph.position[1] for glyph in entity.glyphs]
        width = max(1, math.ceil(max(xs) - min(xs) + 1))
        height = max(1, math.ceil((max(ys) - min(ys)) / 2.1 + 1))
        item["pattern"] = (" " * width,) * height
        item["scale"] = target / width
        item["vector"] = entity
        item["vector_coverage"] = coverage
        item.pop("authored", None)
        item.pop("_sprite_mask", None)
        item.pop("_semantic_masks", None)

    @staticmethod
    def _vector_mask(entity, pattern, scale, facing, angle, aspect, species,
                     coverage="source", semantic_pose=None):
        width, height = SharkAquarium._rotated_size(pattern, scale, angle, aspect)
        if semantic_pose and (
                semantic_pose.get("bones") or semantic_pose.get("scale")):
            width, height = width + 8, height + 8
        width, height = max(8, width), max(6, height)
        semantic_scale = (
            semantic_pose.get("scale", (1, 1, 1))
            if semantic_pose else (1, 1, 1)
        )
        render = glyph_vectors.render_frame(
            (entity,),
            {
                entity.identifier: {
                    "anchor": (width / 2, height / 2, 0.0),
                    "rotation": (
                        (0.10, 0.16 * facing, -angle)
                        if semantic_pose else (0.0, 0.0, -angle)
                    ),
                    "scale": tuple(
                        scale * value for value in semantic_scale
                    ),
                    "bones": (
                        semantic_pose.get("bones", {})
                        if semantic_pose else {}
                    ),
                }
            },
            width,
            height,
            cell_aspect=aspect,
            cells_only=True,
            coverage=coverage,
        )
        mask = SpriteMask(width, height)
        mirror = {"<": ">", ">": "<", "/": "\\", "\\": "/",
                  "(": ")", ")": "(", "╰": "╯", "╯": "╰",
                  "╭": "╮", "╮": "╭"}
        no_tail = species in {"jellyfish", "smalljelly", "octopus", "pig"}
        for source_x, y, _z, char, color, alpha in render["trace"]:
            rear = 1.0 - source_x / max(1, width - 1)
            x = source_x
            if facing < 0:
                x = width - 1 - x
                char = mirror.get(char, char)
            tail = not no_tail and rear > 0.80
            mask.add(
                x,
                y,
                char,
                _colorref(color),
                tail,
                1,
                round(rear * rear * 255),
                alpha,
            )
        return mask

    @staticmethod
    def _authored_mask(model, pattern, scale, facing, angle, aspect, species):
        from ascii_model import iter_glyphs

        width, height = SharkAquarium._rotated_size(pattern, scale, angle, aspect)
        mask = SpriteMask(width, height)
        source_width, source_height = model["width"], model["height"]
        cosine, sine = math.cos(angle), math.sin(angle)
        mirror = {"<": ">", ">": "<", "/": "\\", "\\": "/", "(": ")", ")": "("}
        for x, y, char, color, alpha, offset in iter_glyphs(model):
            px = x + 0.5 + (offset >> 4) / 16
            py = y + 0.5 + (offset & 15) / 16
            if facing < 0:
                px = source_width - px
                char = mirror.get(char, char)
            dx = (px - source_width / 2) * scale
            dy = (py - source_height / 2) * scale * aspect
            out_x = width / 2 + cosine * dx - sine * dy - 0.5
            out_y = height / 2 + (sine * dx + cosine * dy) / aspect - 0.5
            cell_x, cell_y = math.floor(out_x), math.floor(out_y)
            if not (0 <= cell_x < width and 0 <= cell_y < height):
                continue
            sub_x = min(15, max(0, int((out_x - cell_x) * 16)))
            sub_y = min(15, max(0, int((out_y - cell_y) * 16)))
            rear = 1 - x / max(1, source_width - 1)
            tail = species not in {"jellyfish", "smalljelly", "octopus", "pig"} and rear > 0.8
            mask.add(cell_x, cell_y, char, color, tail, 1, round(rear * rear * 255),
                     alpha, (sub_x << 4) | sub_y)
        return mask

    @staticmethod
    def _prepare_layers(mask, species, depth, baseline=False):
        center = mask.height * ((0.28 if baseline else 0.40) if species == "whale" else
                                (0.38 if baseline else 0.47) if species == "blue_whale" else 0.5)
        occupied = set(zip(mask.xs, mask.ys))
        for index, (x, y, layer) in enumerate(zip(mask.xs, mask.ys, mask.layers)):
            if layer != 1:
                char = mask.chars[index]
                tail = mask.tails[index]
                if (char in "/\\|^v<>-─" and (depth != "far" or (x + y) % 2 == 0)
                        and (tail or species == "lionfish" or y < mask.height * 0.3
                             or y > mask.height * 0.7)):
                    feature = 16
                    if depth != "far" and (x + y) % 3 == 0:
                        if species == "lionfish" and (y < mask.height * 0.38 or y > mask.height * 0.62):
                            tip = 1 if y < center else 2
                        elif tail:
                            tip = 3 if x < mask.width / 2 else 4
                        else:
                            tip = 0
                        dx, dy = ((0, 0), (0, -1), (0, 1), (-1, 0), (1, 0))[tip]
                        if tip and (x + dx, y + dy) not in occupied:
                            feature |= tip << 5
                    mask.features[index] = feature
                continue
            if depth == "far":
                continue
            feature = 0
            # Only species whose anatomy benefits from visible ribs get the
            # additional under-layer strokes. Applying them to every fish made
            # the whole school share one diagonal, mosaic-like texture.
            if species in {"whale", "blue_whale", "lionfish"}:
                mark = (x * 11 + y * 7) % 9 == 0
                if mark:
                    feature = 3
                bend = y - center
                rib = (x + int(bend * bend / max(1, mask.height))) % 14 == 0
                spine = abs(bend) < 1 and x % 5 == 0
                if rib or spine:
                    feature = 2 | (4 if bend < 0 else 0) | (8 if spine else 0)
            mask.features[index] = feature

    @classmethod
    def _get_sprite_mask(
        cls, item, pattern, levels, facing, angle, scale, detail, halo_level, colors,
        cell_aspect, species, semantic_pose=None,
    ):
        angle_bucket = (
            0 if semantic_pose and abs(angle) < 0.12
            else round(angle / (0.12 if semantic_pose else 0.055))
        )
        semantic_key = None
        if semantic_pose:
            semantic_key = (
                tuple(sorted(
                    (name, tuple(round(value / 0.05) for value in angles))
                    for name, angles in semantic_pose.get("bones", {}).items()
                )),
                tuple(
                    round(value / 0.01)
                    for value in semantic_pose.get("scale", (1, 1, 1))
                ),
            )
        key = (
            facing,
            angle_bucket,
            round(scale, 3),
            detail,
            round(cell_aspect, 3),
            semantic_key,
        )
        if semantic_pose:
            cached = item.get("_semantic_masks", {}).get(key)
        else:
            cached_pair = item.get("_sprite_mask")
            cached = (
                cached_pair[1]
                if cached_pair and cached_pair[0] == key else None
            )
        if cached is not None:
            return cached

        if "vector" in item:
            mask = cls._vector_mask(
                item["vector"], pattern, scale, facing, angle, cell_aspect, species,
                item.get("vector_coverage", "source"),
                semantic_pose=semantic_pose,
            )
            if semantic_pose:
                cache = item.setdefault("_semantic_masks", {})
                if len(cache) >= 96:
                    cache.clear()
                cache[key] = mask
            else:
                item["_sprite_mask"] = (key, mask)
            return mask
        if "authored" in item:
            mask = cls._authored_mask(item["authored"], pattern, scale, facing, angle,
                                      cell_aspect, species)
            item["_sprite_mask"] = (key, mask)
            return mask
        if item.get("_baseline") and species in {"whale", "blue_whale"} and item.get("depth") == "near":
            from legacy_whale import _whale_mask

            mask = _whale_mask(pattern, scale, facing, cell_aspect, species, colors)
            cls._prepare_layers(mask, species, item.get("depth"), baseline=True)
            item["_sprite_mask"] = (key, mask)
            return mask
        mask = cls._organic_mask_from_pattern(
            pattern, scale, facing, angle, cell_aspect, colors, species
        )
        cls._prepare_layers(mask, species, item.get("depth"), item.get("_baseline", False))
        item["_sprite_mask"] = (key, mask)
        return mask

        source_width = max(len(row) for row in pattern)
        source_height = len(pattern)
        eyes = [(column, row, char) for row, line in enumerate(pattern)
                for column, char in enumerate(line) if char in EYE_CHARS]
        if source_width * scale < 24:
            detail = 1
        width, height = cls._rotated_size(pattern, scale, angle, cell_aspect)
        mask = SpriteMask(width, height)
        cosine, sine = math.cos(angle), math.sin(angle)
        rounded = None
        if species in {"shark", "tuna", "minnow", "sardine", "glassfish", "grouper",
                       "lionfish", "mandarin", "anglerfish"}:
            body_rows = [
                [x for x, char in enumerate(row) if char in "█▓▒░▄▀"]
                for row in pattern
            ]
            widest = max(map(len, body_rows))
            core = [(y, row) for y, row in enumerate(body_rows) if len(row) >= widest * 0.60]
            if core:
                left = min(row[0] for _, row in core)
                right = max(row[-1] for _, row in core) + 1
                top, bottom = core[0][0], core[-1][0] + 1
                rounded = ((left + right) / 2, (top + bottom) / 2,
                           max(1, (right - left) * 0.57),
                           max(1, (bottom - top) * 0.67), left, right, top, bottom)

        def sample_char(source_x, source_y):
            column = int(math.floor(source_x))
            row = int(math.floor(source_y))
            if not (0 <= column < source_width and 0 <= row < source_height):
                return " "
            if facing < 0:
                column = source_width - 1 - column
            char = pattern[row][column] if column < len(pattern[row]) else " "
            if char in EYE_CHARS:
                char = "░" if species == "glassfish" else "█"
            if rounded:
                cx, cy, rx, ry, left, right, top, bottom = rounded
                original_x = source_width - source_x if facing < 0 else source_x
                if char in "█▓▒░▄▀" and top <= source_y < bottom:
                    if ((original_x - cx) / rx) ** 2 + ((source_y - cy) / ry) ** 2 > 1:
                        return " "
                if char == "_" and left <= original_x < right and top - 1 <= source_y <= bottom + 1:
                    return " "
            if facing < 0:
                char = {"<": ">", ">": "<", "/": "\\", "\\": "/",
                        "(": ")", ")": "(", "╰": "╯", "╯": "╰",
                        "╭": "╮", "╮": "╭"}.get(char, char)
            return char if char != " " and char in levels else " "

        def pooled_char(source_x, source_y):
            if detail <= 1:
                return sample_char(source_x, source_y)
            counts = {}
            for sample_y_index in range(detail):
                for sample_x_index in range(detail):
                    offset_x = (sample_x_index - (detail - 1) / 2) / detail
                    offset_y = (sample_y_index - (detail - 1) / 2) / detail
                    sampled = sample_char(source_x + offset_x, source_y + offset_y)
                    if sampled != " ":
                        weight = 1.5 if sampled in EYE_CHARS or sampled in {"≡", "*", "≈"} else 1.0
                        counts[sampled] = counts.get(sampled, 0.0) + weight
            if not counts:
                return " "
            center = sample_char(source_x, source_y)
            return max(counts, key=lambda item: (counts[item], item == center))

        for out_y in range(height):
            for out_x in range(width):
                dx = out_x + 0.5 - width / 2
                dy = out_y + 0.5 - height / 2
                source_x = (
                    cosine * dx + sine * dy * cell_aspect
                ) / scale + source_width / 2
                source_y = (
                    -sine * dx + cosine * dy * cell_aspect
                ) / (scale * cell_aspect) + source_height / 2
                char = pooled_char(source_x, source_y)
                if scale >= 1.4 and char != " ":
                    fx, fy = source_x % 1, source_y % 1
                    threshold = min(0.48, 0.8 / scale)
                    if char == "*":
                        if abs(fx - 0.5) > threshold or abs(fy - 0.5) > threshold:
                            char = " " if species == "anglerfish" and char == "*" else "█"
                    elif char in "<>^v()":
                        if abs(fx - 0.5) > threshold or abs(fy - 0.5) > threshold:
                            char = " "
                    elif char == "≡" and abs(fy - 0.5) > threshold:
                        char = " "
                    elif char in {"/", "\\", "|", "_", "-"}:
                        # Thin strokes prevent a scaled glyph from becoming a solid rectangle.
                        distance = {
                            "/": abs(fx + fy - 1), "\\": abs(fx - fy),
                            "|": abs(fx - 0.5), "_": abs(fy - 0.8),
                            "-": abs(fy - 0.5),
                        }[char]
                        if distance > threshold:
                            char = " "
                if char == " " or char not in levels:
                    continue
                source_nx = max(0.0, min(1.0, source_x / source_width))
                rear = 1.0 - source_nx if facing > 0 else source_nx
                tail = (
                    species not in {"jellyfish", "smalljelly", "octopus", "pig"}
                    and rear > 0.80
                )
                flex = round(rear * rear * 255)
                color = colors.get(char, colors["█"])
                if char in {"█", "▓", "▒", "░", "▄", "▀", "=", "≈"}:
                    color = _shade_color(
                        color,
                        source_width and source_x / source_width,
                        source_height and source_y / source_height,
                        species in {"jellyfish", "smalljelly", "glassfish"},
                    )
                    if char == "█" and (int(source_x) * 31 + int(source_y) * 17) % 41 == 0:
                        char = "▒"
                layer = 2 if char in EYE_CHARS or char in {"≡", "≈", "*", "^"} else 0
                mask.add(out_x, out_y, char, color, tail, layer, flex)

        for column, row, eye in eyes:
            source_x = column + 0.5 if facing > 0 else source_width - column - 0.5
            dx = (source_x - source_width / 2) * scale
            dy = (row + 0.5 - source_height / 2) * scale * cell_aspect
            out_x = math.floor(width / 2 + cosine * dx - sine * dy)
            out_y = math.floor(height / 2 + (sine * dx + cosine * dy) / cell_aspect)
            if 0 <= out_x < width and 0 <= out_y < height:
                rear = 1.0 - source_x / source_width if facing > 0 else source_x / source_width
                mask.add(out_x, out_y, eye, colors.get(eye, colors["█"]),
                         False, 2, round(rear * rear * 255))

        mask = cls._outline_mask(mask, colors, species)
        cls._prepare_layers(mask, species, item.get("depth"), item.get("_baseline", False))
        item["_sprite_mask"] = (key, mask)
        return mask

    @staticmethod
    def _outline_mask(mask, colors, species=None):
        occupied = {(x, y) for x, y in zip(mask.xs, mask.ys)}
        outlined = SpriteMask(mask.width, mask.height)
        body_chars = {"█", "▓", "▒", "░", "▄", "▀"}
        spans = {}
        for x, y, char in zip(mask.xs, mask.ys, mask.chars):
            if char in body_chars:
                low, high = spans.get(x, (y, y))
                spans[x] = (min(low, y), max(high, y))
        for index, (x, y) in enumerate(zip(mask.xs, mask.ys)):
            char = mask.chars[index]
            color = mask.colors[index]
            tail = bool(mask.tails[index])
            flex = mask.flex[index]
            if char not in body_chars:
                detail = (
                    _mix_color(color, _colorref("#f1ead7"), 0.14)
                    if char in {"≡", "≈", "*", "^"}
                    else color
                )
                outlined.add(
                    x, y, char, detail, tail,
                    layer=max(mask.layers[index], 2), flex=flex,
                )
                continue
            left = (x - 1, y) in occupied
            right = (x + 1, y) in occupied
            above = (x, y - 1) in occupied
            below = (x, y + 1) in occupied
            nx = x / max(1, mask.width - 1)
            ny = y / max(1, mask.height - 1)
            if left and right and above and below:
                if ((x * 13 + y * 37) ^ (x >> 2) ^ (y >> 1)) % 6 == 0:
                    continue
                low, high = spans[x]
                vertical = (2 * (y - low) / max(1, high - low)) - 1
                depth = math.sqrt(max(0.0, 1 - vertical * vertical))
                # ponytail: elliptical cross-section; use a mesh only if silhouettes need it.
                if species in {"whale", "blue_whale", "shark", "tuna"}:
                    # Smooth-bodied animals keep a soft horizontal light band.
                    fill = "░" if depth > 0.72 else ":" if depth > 0.36 else "·"
                elif species in {"minnow", "sardine", "glassfish"}:
                    # Small fish read as slim, translucent bodies at distance.
                    fill = ":" if (x + y) % 3 else "·"
                elif species in {"grouper", "ray", "angel", "puffer", "mandarin"}:
                    # Broad fish get an ordered scale rhythm rather than a
                    # single diagonal stroke repeated over the full body.
                    phase = (x + (y // 2) * 3) % 9
                    fill = "░" if phase == 0 else ":" if phase < 4 else "·"
                elif species == "lionfish":
                    fill = "░" if (x // 3 + y // 2) % 2 else ":"
                else:
                    fill = (":", "░", "·", "░")[(x * 7 + y * 3) % 4]
                transmitted = _scale_color(color, 0.66 + 0.34 * depth - 0.14 * vertical)
                outlined.add(x, y, fill, transmitted, tail, layer=1, flex=flex)
                continue
            if not above and not left:
                edge_char = "\\"
            elif not above and not right:
                edge_char = "/"
            elif not below and not left:
                edge_char = "/"
            elif not below and not right:
                edge_char = "\\"
            elif not above or not below:
                edge_char = "─" if (x + y) % 5 == 0 else "-"
            else:
                edge_char = "|"
            vertical_light = 0.55 + 0.45 * (1.0 - ny)
            edge_color = _shade_color(
                colors.get("█", color), nx, ny, rim=vertical_light,
            )
            outlined.add(x, y, edge_char, edge_color, tail, layer=2, flex=flex)

        return outlined

    @staticmethod
    def _put_glow(g, center_x, center_y, t, phase, colors, depth):
        pulse = 0.5 + 0.5 * math.sin(t * 2.1 + phase)
        for radius in range(1, 6):
            glow_char = "°" if radius <= 2 else "·"
            color = colors.get(glow_char, colors["*"])
            for offset_x, offset_y in (
                (-radius, 0), (radius, 0), (0, -radius), (0, radius),
                (-radius + 1, -radius + 1), (radius - 1, -radius + 1),
                (-radius + 1, radius - 1), (radius - 1, radius - 1),
            ):
                if radius > 3 and pulse < 0.25:
                    continue
                # Detail characters outrank this faint halo during overlaps.
                SharkAquarium._put_overlay(
                    g, center_x + offset_x, center_y + offset_y,
                    glow_char, color, depth,
                )

    @staticmethod
    def _put_overlay(g, x, y, char, color, depth, alpha=255, offset=0):
        if not (0 <= x < g.cols and 0 <= y < g.rows) or alpha <= 0:
            return
        index = y * g.cols + x
        previous_depth = g._depth[index]
        if depth < previous_depth:
            return
        previous = g._chars[index]
        if (depth == previous_depth and previous != " "
                and _CHAR_PRIORITY.get(char, 3) < _CHAR_PRIORITY.get(previous, 3)):
            return
        if index in g._multi:
            g._multi[index].append((char, color, alpha, offset))
        if alpha < 255 and previous != " ":
            g._base_chars[index] = g._under_chars[index]
            g._base_colors[index] = g._under_colors[index]
            g._base_alpha[index] = g._under_alpha[index]
            g._base_offset[index] = g._under_offset[index]
            g._under_chars[index] = previous
            g._under_colors[index] = g._colors[index]
            g._under_alpha[index] = g._alpha[index]
            g._under_offset[index] = g._offset[index]
        else:
            g._under_chars[index] = " "
            g._base_chars[index] = " "
        g._chars[index] = char
        g._colors[index] = color
        g._depth[index] = depth
        g._alpha[index] = alpha
        g._offset[index] = offset
        return True

    def _draw_bubbles(self, g, t):
        for start_x, start_y, speed in self.bubbles:
            y01 = (start_y - t * speed) % 1.0
            y = int(y01 * (g.rows - 1))
            x = int(start_x * (g.cols - 1) + math.sin(t * 0.8 + start_y * 9) * 2)
            g.put(x, y, "o" if y01 < 0.5 else ".", "1")

    def _draw_seabed(self, g, t):
        def ridge(x):
            nx = x / max(1, g.cols)
            hills = (math.exp(-((nx - 0.22) / 0.13) ** 2) * 0.10
                     + math.exp(-((nx - 0.70) / 0.18) ** 2) * 0.13)
            return max(0, min(g.rows - 2, round(g.rows * (0.92 - hills)
                                               + math.sin(x * 0.055) * 1.2)))

        ridge_dark = _colorref("#123c43")
        ridge_glow = _colorref("#388079")
        for x in range(0, g.cols, 2):
            y = ridge(x)
            sparkle = (x // 2 + int(t * 0.4)) % 19 == 0
            g.put_color(x, y, "·" if not sparkle else "*",
                        ridge_dark if not sparkle else ridge_glow)
        coral_colors = ((_colorref("#245864"), _colorref("#72c6c6")),
                        (_colorref("#673e58"), _colorref("#d789a3")))
        for start, height, phase, color_index in self.coral:
            x = int(start * (g.cols - 1))
            base_y = ridge(x)
            dark, bright = coral_colors[color_index]
            glow = _mix_color(dark, bright, 0.35 + 0.32 * (1 + math.sin(t * 0.9 + phase)))
            for step in range(height):
                y = base_y - step
                g.put_color(x, y, "|", dark)
                if step and step % 2:
                    g.put_color(x - 1, y, "/", dark)
                    g.put_color(x + 1, y, "\\", dark)
            g.put_color(x, base_y - height, "*", glow)
            g.put_color(x - 1, base_y - height + 1, "·", glow)
        stem_dark = _colorref("#09231d")
        stem_key = _colorref("#225e46")
        for start, height, phase, strength in self.kelp:
            base_x = int(start * (g.cols - 1))
            base_y = ridge(base_x)
            for step in range(height):
                sway = round(
                    math.sin(t * 0.24 + phase - step * 0.13)
                    * strength * (step / max(1, height)) ** 1.35 * 3.0
                )
                y = base_y - step
                char = "|" if step % 3 else ("/" if step % 2 else "\\")
                g.put_color(
                    base_x + sway, y, char,
                    stem_key if step % 4 == 0 else stem_dark,
                )
                if step % 5 == 1:
                    g.put_color(base_x + sway + 1, y, "·", stem_dark)

    def _draw_foreground_coral(self, g, t, depth):
        # Hand-drawn branch silhouettes: near corals are in front of mid-distance fish.
        shapes = (
            (r"      .  .        .", r"     \| /|    .  |/", r"  .   |/ |   \|/ |",
             r"   \  |  |    |  |  .", r"    \ |  |   /|  | /", r"  .--\|  |  / |  |/",
             r"      |  | /  | /|", r"      |  |/   |/ |", r"      \  |    |  |",
             r"       \ |   /  /", r"        \|  /  /", r"         | /  /",
             r"         |/  /", r"         || /", r"         ||/", r"         ||",
             r"         ||", r"       ._||_."),
            (r"   . .       .       .", r"  .\|/ .    \|/    .|.",
             r"    | /|.    |   .\|/", r"    |/ |     |     |", r" .  |  |    /|     |  .",
             r"  \ |  |   / |     | /", r"   \|  |  /  |    /|/", r"    |  | /   |   / |",
             r"    |  |/    |  /  |", r"     \ |     | /  /", r"      \|     |/  /",
             r"       |     |  /", r"       |     | /", r"       |\    |/", r"       | \   ||",
             r"        \ \  ||", r"         \_\_||", r"           ._||_."),
            (r"    .    .       .", r"   \|   .|.     \|/", r"    |  .\|/  .   |",
             r" .  |    |  \|/  |   .", r"  \ |    |   |   |  /", r"   \|    |  /|   | /",
             r"    |    | / |   |/", r"    |    |/  |  /|", r"    \    |   | / |",
             r"     \   |   |/  |", r"      \  |   |  /", r"       \ |   | /", r"        \|   |/",
             r"         |\  ||", r"         | \ ||", r"          \_\||", r"           ._||_."),
        )
        colors = ((_colorref("#468f92"), _colorref("#a6ecdc")),
                  (_colorref("#a65f78"), _colorref("#ffc0b5")),
                  (_colorref("#726a9d"), _colorref("#cdbbef")))
        for start, variant, phase, bottom_offset in self.foreground_coral:
            pattern = shapes[variant]
            left = int(start * (g.cols - 1)) - max(map(len, pattern)) // 2
            top = g.rows - len(pattern) + int(bottom_offset * g.rows)
            branch, glow = colors[variant]
            glow = _mix_color(branch, glow, 0.55 + 0.18 * math.sin(t * 0.8 + phase))
            for row, line in enumerate(pattern):
                for column, char in enumerate(line):
                    if char != " ":
                        self._put_overlay(g, left + column, top + row, char,
                                          glow if char in ".*" else branch, depth,
                                          230 if char in ".*" else 205)
