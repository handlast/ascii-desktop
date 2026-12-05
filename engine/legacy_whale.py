"""Whale renderer used by the current wallpaper before model review."""

import math

from aquarium_scene import SpriteMask, _scale_color


def _whale_mask(pattern, scale, facing, aspect, species, colors):
    width = max(12, round(max(map(len, pattern)) * scale))
    body_height = max(4, round(width / (aspect * (4.8 if species == "whale" else 5.5))))
    height = max(7, round(body_height * (2.05 if species == "whale" else 1.55)))
    center_y = body_height * 0.53 + 2
    mask = SpriteMask(width, height)
    humpback = species == "whale"
    for x in range(width):
        u = (x / width - 0.15) / 0.80
        bulge = max(0.0, math.sin(math.pi * max(0.0, min(1.0, u)))) ** 0.58
        radius = body_height * 0.48 * bulge
        fin_u = (0.65 - x / width) / (0.29 if humpback else 0.14)
        fin_y = center_y + body_height * (0.22 + fin_u * (0.75 if humpback else 0.35))
        fin_radius = max(0.65, body_height * 0.12 * (1.1 - fin_u))
        for y in range(height):
            side = abs(y - center_y) / max(radius, 0.01)
            body = 0 <= u <= 1 and side <= 1
            pectoral = 0 <= fin_u <= 1 and abs(y - fin_y) <= fin_radius
            tail_u = (0.17 - x / width) / 0.14
            tail_span = 0.6 + body_height * 0.29 * max(0, tail_u)
            fluke = 0 <= tail_u <= 1 and abs(y - center_y) <= tail_span
            fluke = fluke and (tail_u < 0.25 or abs(y - center_y) > tail_span * 0.45)
            dorsal = (0.32 <= x / width <= 0.38 and
                      center_y - radius - body_height * (0.19 if humpback else 0.10)
                      <= y < center_y - radius)
            if not (body or pectoral or fluke or dorsal):
                continue
            rear = 1.0 - x / width
            tail = x / width < 0.20
            flex = round(rear * rear * 255)
            layer = 1
            if abs(x / width - 0.855) < 0.5 / width and abs(y - center_y + 1) < 0.7:
                char, color, layer = "●", colors["●"], 2
            elif pectoral and not body:
                edge = abs(y - fin_y) > fin_radius - 0.8
                char = "·" if edge else ":"
                color = _scale_color(colors["▓"], 1.05 if edge else 0.72)
                layer = 2 if edge else 1
            elif fluke and not body:
                char = "." if (x + y) % 2 else ":"
                color = _scale_color(colors["█"], 0.78)
            elif dorsal and not body:
                char, color, layer = "·", colors["█"], 2
            elif side > 0.82:
                char = ":" if (x + y) % 2 else "-"
                color = _scale_color(colors["█"], 1.32 if y < center_y else 1.08)
                layer = 2
            elif x / width > 0.57 and y > center_y + radius * 0.45 and y % 2 == 0:
                char, color, layer = "_", _scale_color(colors["▓"], 0.9), 2
            else:
                if ((x * 13 + y * 37) ^ (x >> 2) ^ (y >> 1)) % 2:
                    continue
                normal_z = math.sqrt(max(0, 1 - side * side))
                factor = 0.57 + 0.42 * normal_z - 0.19 * (y - center_y) / max(radius, 1)
                char = (":", "░", "·", "░")[(x + y * 3) % 4]
                color = _scale_color(colors["█"], factor)
            draw_x = x if facing > 0 else width - 1 - x
            mask.add(draw_x, y, char, color, tail, layer, flex)
    return mask
