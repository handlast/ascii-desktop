"""Play the ascll.gif animation as a centered ASCII-art wallpaper scene."""
import json
import os

from scenes import Scene

HERE = os.path.dirname(os.path.abspath(__file__))
FRAME_PATH = os.path.join(HERE, "data", "ascll-frames.json")
_CACHE = None


def load_animation():
    global _CACHE
    if _CACHE is None:
        with open(FRAME_PATH, encoding="utf-8") as handle:
            data = json.load(handle)
        data["frames"] = [frame.splitlines() for frame in data["frames"]]
        _CACHE = data
    return _CACHE


class AscllAnimation(Scene):
    def frame(self, g, t, dt):
        data = load_animation()
        frames = data["frames"]
        source = frames[int(t * 1000 / data["frame_ms"]) % len(frames)]
        src_rows, src_h = source, len(source)
        src_w = max((len(row) for row in source), default=0)
        if not src_w or not src_h:
            return

        max_w = max(1, g.cols - 4)
        max_h = max(1, g.rows - 4)
        target_aspect = (src_w / src_h) * self.aspect
        width = min(max_w, max(1, round(max_h * target_aspect)))
        height = min(max_h, max(1, round(width / target_aspect)))
        x0 = (g.cols - width) // 2
        y0 = (g.rows - height) // 2

        levels = {"0": "5", "1": "4", ".": "2"}
        for y in range(height):
            row = src_rows[min(src_h - 1, int(y * src_h / height))]
            for x in range(width):
                char = row[min(src_w - 1, int(x * src_w / width))]
                level = levels.get(char)
                if level:
                    g.put(x0 + x, y0 + y, char, level)
