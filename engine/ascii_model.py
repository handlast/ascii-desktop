"""Editable character models: sparse, ordered layers for three viewing distances."""

import json
import math
import os
import random
import re
import tempfile
from copy import deepcopy
from pathlib import Path

from PIL import Image, ImageOps

import glyph_coverage


DISTANCES = ("near", "mid", "far")
DEFAULT_LAYERS = ("色层", "轮廓", "光影")
RAMP = ".,:;irsXA253hMHGS#9B&@"
MAX_SIZE = 240


def layer(name):
    return {"name": name, "visible": True, "opacity": 255, "cells": {}}


def blank_model(width, height):
    if not (1 <= width <= MAX_SIZE and 1 <= height <= MAX_SIZE):
        raise ValueError(f"模型宽高必须在 1–{MAX_SIZE} 之间")
    return {"width": width, "height": height,
            "layers": [layer(name) for name in DEFAULT_LAYERS]}


def new_document(name="未命名"):
    return {"version": 1, "name": name, "models": {
        "near": blank_model(120, 48), "mid": blank_model(60, 24),
        "far": blank_model(30, 12),
    }}


def colorref(color):
    value = color.lstrip("#")
    return int(value[0:2], 16) | (int(value[2:4], 16) << 8) | (int(value[4:6], 16) << 16)


def colorhex(value):
    return f"#{value & 255:02x}{(value >> 8) & 255:02x}{(value >> 16) & 255:02x}"


def _valid_cell(cell):
    if len(cell) != 5:
        raise ValueError("字符数据必须包含字符、颜色、透明度及水平、垂直偏移")
    char, color, alpha, ox, oy = cell
    if (not isinstance(char, str) or len(char) != 1 or char.isspace()
            or not 32 <= ord(char) <= 0xffff or 0xd800 <= ord(char) <= 0xdfff):
        raise ValueError("每个位置必须是一个非空的基本平面字符")
    if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise ValueError("颜色必须是 #RRGGBB")
    if any(type(value) is not int for value in (alpha, ox, oy)):
        raise ValueError("透明度和偏移必须为整数")
    if not (1 <= alpha <= 255 and 0 <= ox <= 15 and 0 <= oy <= 15):
        raise ValueError("透明度范围为 1–255，偏移范围为 0–15")
    return char, color.lower(), alpha, ox, oy


def iter_glyphs(model):
    """Yield visible glyphs in bottom-to-top order, retaining every layer."""
    for item in model["layers"]:
        if item["visible"] and item["opacity"]:
            for (x, y), (char, color, alpha, ox, oy) in item["cells"].items():
                effective = round(alpha * item["opacity"] / 255)
                if effective:
                    yield x, y, char, colorref(color), effective, (ox << 4) | oy


def from_image(path, width=120, remove_background=True, tolerance=10, crop=True,
               glyph_mode="natural"):
    if not 12 <= width <= MAX_SIZE or not 0 <= tolerance <= 255:
        raise ValueError("导入宽度须为 12–240，背景容差须为 0–255")
    if glyph_mode not in glyph_coverage.MODES:
        raise ValueError(f"未知字符模式：{glyph_mode}")
    with Image.open(path) as source:
        picture = ImageOps.exif_transpose(source).convert("RGBA")
    background = picture.getpixel((0, 0))
    if remove_background and background[3] >= 16:
        # Remove the sampled background before resizing so edge colors remain natural.
        pixels = picture.load()
        for y in range(picture.height):
            for x in range(picture.width):
                r, g, b, a = pixels[x, y]
                if max(abs(r - background[0]), abs(g - background[1]),
                       abs(b - background[2])) <= tolerance:
                    pixels[x, y] = (r, g, b, 0)
    if crop:
        alpha = picture.getchannel("A")
        probe = alpha.resize((min(512, picture.width), min(512, picture.height)), Image.Resampling.BOX)
        columns, rows = [0] * probe.width, [0] * probe.height
        for y in range(probe.height):
            for x in range(probe.width):
                value = probe.getpixel((x, y))
                columns[x] += value
                rows[y] += value

        def bounds(values, length):
            threshold = sum(values) * 0.005
            left, right, count = 0, len(values) - 1, 0
            while left < right and count + values[left] <= threshold:
                count += values[left]
                left += 1
            count = 0
            while right > left and count + values[right] <= threshold:
                count += values[right]
                right -= 1
            padding = max(1, round(len(values) * 0.02))
            return (max(0, (left - padding) * length // len(values)),
                    min(length, math.ceil((right + padding + 1) * length / len(values))))

        if sum(columns):
            left, right = bounds(columns, picture.width)
            top, bottom = bounds(rows, picture.height)
            picture = picture.crop((left, top, right, bottom))
    result = {"version": 1, "name": Path(path).stem, "models": {}}
    for distance, target_width in zip(DISTANCES, (width, max(6, width // 2), max(3, width // 4))):
        target_height = max(1, round(picture.height / max(1, picture.width) * target_width * 0.5))
        if target_height > MAX_SIZE:
            target_width = max(1, round(target_width * MAX_SIZE / target_height))
            target_height = MAX_SIZE
        model = blank_model(target_width, target_height)
        sampled = picture.resize((target_width, target_height), Image.Resampling.BOX)
        flattened = getattr(sampled, "get_flattened_data", sampled.getdata)()
        luminances = sorted((r * 299 + g * 587 + b * 114) // 1000
                            for r, g, b, a in flattened if a >= 24)
        white = max(48, luminances[round((len(luminances) - 1) * 0.95)]) if luminances else 255
        coverage = None
        if glyph_mode != "ramp":
            coverage = picture.resize(
                (target_width * 4, target_height * 4), Image.Resampling.BOX
            )
            coverage_pixels = getattr(
                coverage, "get_flattened_data", coverage.getdata
            )()
        for y in range(target_height):
            for x in range(target_width):
                r, g, b, alpha = sampled.getpixel((x, y))
                if alpha < 24:
                    continue
                brightness = min(
                    255,
                    (r * 299 + g * 587 + b * 114) * 255 // (1000 * white),
                )
                if glyph_mode == "ramp":
                    char = RAMP[min(len(RAMP) - 1, brightness * len(RAMP) // 256)]
                else:
                    bits = 0
                    for row in range(4):
                        for column in range(4):
                            index = (y * 4 + row) * target_width * 4 + x * 4 + column
                            red, green, blue, opacity = coverage_pixels[index]
                            ink = (red * 299 + green * 587 + blue * 114) // 1000
                            bits = (bits << 1) | (
                                opacity >= 24 and ink * 4 >= white
                            )
                    char = glyph_coverage.best_glyph(bits, glyph_mode)
                peak = max(r, g, b)
                if peak < 8:
                    r = g = b = 125
                else:
                    factor = min(4.0, 220 / peak)
                    r, g, b = (min(255, round(value * factor)) for value in (r, g, b))
                model["layers"][0]["cells"][(x, y)] = (
                    char, f"#{r:02x}{g:02x}{b:02x}", alpha, 0, 0)
        result["models"][distance] = model
    return result


def from_species(name, baseline=True):
    import aquarium_scene

    if name not in aquarium_scene.ALL_SPECIES:
        raise ValueError("未知鱼种")
    result = {"version": 1, "name": aquarium_scene.SPECIES_LABELS[name], "models": {}}
    scene = aquarium_scene.SharkAquarium(512, 152, random.Random(0), 2.1)
    if name in scene.approved_models:
        return deepcopy(scene.approved_models[name])
    for distance in DISTANCES:
        fish = scene._spawn(name, distance, 0, baseline=baseline)
        mask = scene._get_sprite_mask(
            fish, fish["pattern"], fish["levels"], 1, 0, fish["scale"],
            fish["detail"], "1", fish["colors"], scene.aspect, name)
        model = blank_model(mask.width, mask.height)
        model["layers"] = [layer(name) for name in ("色层", "仿光影", "字符纹理", "轮廓")]
        for x, y, char, color, level, feature in zip(
            mask.xs, mask.ys, mask.chars, mask.colors, mask.layers, mask.features
        ):
            point = (x, y)
            if feature & 1:
                model["layers"][0]["cells"][point] = ("░", colorhex(color), 185, 0, 0)
            if feature & 2:
                inner = "─" if feature & 8 else ("/" if feature & 4 else "\\")
                highlight = aquarium_scene._mix_color(color, aquarium_scene._colorref("#b9edf0"), 0.28)
                model["layers"][1]["cells"][point] = (inner, colorhex(highlight), 180, 3, 0)
            target = 3 if level > 1 else 2
            alpha = 255 if char in aquarium_scene.EYE_CHARS else 235
            model["layers"][target]["cells"][point] = (char, colorhex(color), alpha, 0, 0)
        result["models"][distance] = model
    return result


def serialize(document):
    result = {"version": 1, "name": str(document["name"]), "models": {}}
    for distance in DISTANCES:
        model = document["models"][distance]
        width, height = model["width"], model["height"]
        blank_model(width, height)
        layers = []
        for item in model["layers"]:
            opacity = item["opacity"]
            if type(opacity) is not int or not 0 <= opacity <= 255:
                raise ValueError("图层透明度范围为 0–255")
            cells = []
            for (x, y), cell in sorted(item["cells"].items(), key=lambda p: (p[0][1], p[0][0])):
                if type(x) is not int or type(y) is not int or not (0 <= x < width and 0 <= y < height):
                    raise ValueError("字符位置超出画布")
                cells.append([x, y, *_valid_cell(cell)])
            layers.append({"name": str(item["name"]), "visible": bool(item["visible"]),
                           "opacity": opacity, "cells": cells})
        if not layers:
            raise ValueError("每个景别至少保留一个图层")
        result["models"][distance] = {"width": width, "height": height, "layers": layers}
    return result


def deserialize(data):
    if data.get("version") != 1 or not isinstance(data.get("models"), dict):
        raise ValueError("不支持的字符模型格式")
    result = {"version": 1, "name": str(data.get("name", "未命名")), "models": {}}
    try:
        for distance in DISTANCES:
            source = data["models"][distance]
            width, height = source["width"], source["height"]
            if type(width) is not int or type(height) is not int:
                raise ValueError("模型宽高必须是整数")
            model = blank_model(width, height)
            model["layers"] = []
            for raw in source["layers"]:
                item = layer(str(raw["name"]))
                item["visible"], item["opacity"] = raw["visible"], raw["opacity"]
                if type(item["visible"]) is not bool:
                    raise ValueError("图层可见性必须为布尔值")
                for record in raw["cells"]:
                    if len(record) != 7:
                        raise ValueError("字符记录字段数错误")
                    x, y, *cell = record
                    if (type(x) is not int or type(y) is not int
                            or not 0 <= x < width or not 0 <= y < height or (x, y) in item["cells"]):
                        raise ValueError("字符位置无效或重复")
                    item["cells"][(x, y)] = _valid_cell(cell)
                model["layers"].append(item)
            result["models"][distance] = model
        serialize(result)
    except (KeyError, TypeError, IndexError) as error:
        raise ValueError("字符模型数据不完整") from error
    return result


def save(document, path):
    content = json.dumps(serialize(document), ensure_ascii=False, indent=2) + "\n"
    target = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=target.parent,
                                         prefix=target.name + ".", suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(content)
        os.replace(temporary, target)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def load(path):
    return deserialize(json.loads(Path(path).read_text(encoding="utf-8")))
