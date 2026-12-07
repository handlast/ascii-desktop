"""ASCII scenes. Each scene draws into a Grid every frame.

Levels (the second char per cell) pick a colour from the theme:
  '0' = empty, '1'..'5' = dim -> bright, '6' = accent, '7' = bright accent.
"""
import math
import time

TAU = math.tau


class Grid:
    def __init__(self, cols, rows):
        self.cols, self.rows = cols, rows
        self._bc = [" "] * cols
        self._bl = ["0"] * cols
        self.clear()

    def clear(self):
        self.ch = [self._bc[:] for _ in range(self.rows)]
        self.lv = [self._bl[:] for _ in range(self.rows)]

    def put(self, x, y, c, lv):
        if 0 <= x < self.cols and 0 <= y < self.rows:
            self.ch[y][x] = c
            self.lv[y][x] = lv

    def text(self, x, y, s, lv):
        for i, c in enumerate(s):
            if c != " ":
                self.put(x + i, y, c, lv)

    def erase(self, x0, y0, x1, y1):
        for y in range(max(0, y0), min(self.rows, y1)):
            rc, rl = self.ch[y], self.lv[y]
            for x in range(max(0, x0), min(self.cols, x1)):
                rc[x] = " "
                rl[x] = "0"

    def out(self):
        return ["".join(r) for r in self.ch], ["".join(r) for r in self.lv]


class Scene:
    def __init__(self, cols, rows, rng, aspect):
        self.cols, self.rows, self.rng, self.aspect = cols, rows, rng, aspect
        self.setup()

    def setup(self):
        pass

    def handle_click(self, column, row, now):
        """Handle one new desktop click; return True when the scene consumed it."""
        return False

    def handle_pointer(self, action, column, row, now):
        """Handle a preview or desktop pointer action."""
        if action in {"down", "tap"} and column is not None:
            return self.handle_click(column, row, now)
        return False

    def frame(self, g, t, dt):
        raise NotImplementedError


def make_stars(rng, cols, rows, per_cell):
    n = max(8, int(cols * rows * per_cell))
    return [(rng.randrange(cols), rng.randrange(max(1, rows)), rng.uniform(0, TAU),
             rng.uniform(0.4, 2.2)) for _ in range(n)]


def draw_stars(g, stars, t, below=None):
    for x, y, ph, sp in stars:
        if below is not None and y >= below[x] - 1:
            continue
        v = math.sin(ph + t * sp)
        if v > 0.92:
            g.put(x, y, "*", "5")
        elif v > 0.55:
            g.put(x, y, "+", "3")
        elif v > -0.2:
            g.put(x, y, ".", "2")
        else:
            g.put(x, y, ".", "1")


def draw_disc(g, cx, cy, r, aspect, fn):
    """Call fn(x, y, nx, ny) for each cell inside an ellipse-corrected circle."""
    for dy in range(-int(r), int(r) + 1):
        hw = math.sqrt(max(0.0, r * r - dy * dy)) * aspect
        for dx in range(-int(hw), int(hw) + 1):
            fn(int(cx + dx), int(cy + dy), dx / (r * aspect), dy / r)


SCENE_LABELS = {}
SCENES = {}


# --------------------------------------------------------------------------- clock

_DIGITS = {
    "0": ["###", "# #", "# #", "# #", "###"],
    "1": [" # ", "## ", " # ", " # ", "###"],
    "2": ["###", "  #", "###", "#  ", "###"],
    "3": ["###", "  #", " ##", "  #", "###"],
    "4": ["# #", "# #", "###", "  #", "  #"],
    "5": ["###", "#  ", "###", "  #", "###"],
    "6": ["###", "#  ", "###", "# #", "###"],
    "7": ["###", "  #", "  #", " # ", " # "],
    "8": ["###", "# #", "###", "# #", "###"],
    "9": ["###", "# #", "###", "  #", "###"],
    ":": [" ", "#", " ", "#", " "],
}


def draw_clock(g, position="bottom-right", hour24=True):
    now = time.localtime()
    hh = now.tm_hour if hour24 else (now.tm_hour % 12 or 12)
    s = "%02d:%02d" % (hh, now.tm_min)
    date = time.strftime("%a %d %b", now).lower()
    glyphs = [_DIGITS[ch] for ch in s]
    width = sum(len(gl[0]) * 2 + 2 for gl in glyphs) - 2
    height = 7
    if position == "center":
        x0, y0 = (g.cols - width) // 2, (g.rows - height) // 2
    elif position == "top-right":
        x0, y0 = g.cols - width - 4, 2
    elif position == "bottom-left":
        x0, y0 = 4, g.rows - height - 2
    else:
        x0, y0 = g.cols - width - 4, g.rows - height - 2
    g.erase(x0 - 2, y0 - 1, x0 + width + 2, y0 + height + 1)
    x = x0
    for gl in glyphs:
        for yy, line in enumerate(gl):
            for xx, px in enumerate(line):
                if px == "#":
                    g.put(x + xx * 2, y0 + yy, "█", "4")
                    g.put(x + xx * 2 + 1, y0 + yy, "█", "4")
        x += len(gl[0]) * 2 + 2
    g.text(x0 + width - len(date), y0 + 6, date, "3")
