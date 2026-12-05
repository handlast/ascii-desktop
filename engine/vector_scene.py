"""Pseudo-3D colossal-squid scene built from character vectors."""

from __future__ import annotations

import logging
import math
import random
import time
from collections import deque
from functools import cache, lru_cache
from pathlib import Path
from statistics import median

import aquarium_scene
import ascii_model
import glyph_vectors
from scenes import Scene


MODEL_PATH = (
    Path(__file__).with_name("model_drafts")
    / "2026-12-04-colossal-squid"
    / "colossal_squid.json"
)


class AquariumPerformance:
    """Recent completed frames for one aquarium surface."""

    STAGES = ("aquarium_ms", "vector_render_ms", "vector_paint_ms", "scene_ms",
              "surface_draw_ms")

    def __init__(self):
        self.frames = deque(maxlen=120)
        self.next_report = None
        self.panel_lines = ()

    def record(self, now, scene_timings, visible_cells, surface_draw_ms=None,
               projection_reused=False):
        self.frames.append((now, *scene_timings, surface_draw_ms, visible_cells,
                            projection_reused))
        if self.next_report is None:
            self.next_report = now + 5.0
        if now < self.next_report:
            return None
        self.next_report = now + 5.0
        times, *stages, cells, reused = zip(*self.frames)
        elapsed = times[-1] - times[0]
        fps = (len(times) - 1) / elapsed if elapsed > 0 else 0.0
        timings = {}
        for name, stage in zip(self.STAGES, stages):
            values = sorted(value for value in stage if value is not None)
            timings[name] = (
                (median(values), values[math.ceil(0.95 * len(values)) - 1])
                if values else None
            )
        scene, p95 = timings["scene_ms"]
        aquarium = timings["aquarium_ms"][0]
        render = timings["vector_render_ms"][0]
        paint = timings["vector_paint_ms"][0]
        surface = timings["surface_draw_ms"]
        draw = f"{surface[0]:.1f}" if surface is not None else "null"
        visible = round(median(cells))
        self.panel_lines = (
            f"{fps:.1f} FPS   Scene {scene:.1f} / {p95:.1f} ms P95",
            f"Aquarium {aquarium:.1f}   Raster+blit {draw} ms",
            f"Vector {render:.1f} + paint {paint:.1f} ms   {visible} cells",
        )
        stage_summary = " ".join(
            f"{name} median={values[0]:.2f} p95={values[1]:.2f}"
            if values is not None else f"{name}=null"
            for name, values in timings.items()
        )
        return (f"fps={fps:.2f} {stage_summary} visible_cells={visible} "
                f"samples={len(times)} reused={sum(reused)}")


def _depth_map(occupied, width, height):
    distance = [[-1] * width for _ in range(height)]
    queue = deque()
    for x, y in occupied:
        if (
            x == 0 or y == 0 or x == width - 1 or y == height - 1
            or (x - 1, y) not in occupied or (x + 1, y) not in occupied
            or (x, y - 1) not in occupied or (x, y + 1) not in occupied
        ):
            distance[y][x] = 0
            queue.append((x, y))
    while queue:
        x, y = queue.popleft()
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < width and 0 <= ny < height and (nx, ny) in occupied:
                if distance[ny][nx] < 0:
                    distance[ny][nx] = distance[y][x] + 1
                    queue.append((nx, ny))
    return distance


def _layer_visible_cells(model):
    cells = {}
    for layer in model["layers"]:
        if not layer["visible"] or not layer["opacity"]:
            continue
        opacity = layer["opacity"]
        for (x, y), (char, color, alpha, ox, oy) in layer["cells"].items():
            effective = round(alpha * opacity / 255)
            if effective:
                cells[(x, y)] = (char, color, effective, ox, oy, layer["name"])
    return cells


LAYER_DEPTH = {
    "底色": 0.0,
    "色层": 0.15,
    "鳍膜": 0.25,
    "仿光影": 0.40,
    "字符纹理": 0.55,
    "识别特征": 0.90,
    "轮廓": 0.75,
}


def _lift_color(color):
    red = int(color[1:3], 16)
    green = int(color[3:5], 16)
    blue = int(color[5:7], 16)
    return "#" + "".join(
        f"{min(255, round(value * 1.35 + 18)):02x}"
        for value in (red, green, blue)
    )


def _darken_color(color, factor):
    red = int(color[1:3], 16)
    green = int(color[3:5], 16)
    blue = int(color[5:7], 16)
    return "#" + "".join(
        f"{max(0, round(value * factor)):02x}"
        for value in (red, green, blue)
    )


def _vector_cells(cells, step=2):
    groups = {}
    for (x, y), cell in cells.items():
        key = (x // step, y // step)
        groups.setdefault(key, []).append((x, y, cell))
    result = {}
    for (group_x, group_y), members in groups.items():
        _x, _y, cell = max(
            members,
            key=lambda item: LAYER_DEPTH.get(item[2][5], 0.0),
        )
        result[(group_x, group_y)] = (
            sum(x + 0.5 + item[3] / 16 for x, _y, item in members) / len(members),
            sum(y + 0.5 + item[4] / 16 for _x, y, item in members) / len(members),
            cell,
        )
    return result


def build_colossal_entity(path=MODEL_PATH, surface_step=2):
    document = ascii_model.load(path)
    model = document["models"]["near"]
    width, height = model["width"], model["height"]
    cells = _vector_cells(_layer_visible_cells(model), surface_step)
    occupied = set(cells)
    group_width = (width + surface_step - 1) // surface_step
    group_height = (height + surface_step - 1) // surface_step
    distance = _depth_map(occupied, group_width, group_height)
    aspect = 2.1
    glyphs = []
    for (grid_x, grid_y), (x, y, cell) in sorted(
        cells.items(), key=lambda item: (item[0][1], item[0][0])
    ):
        char, color, alpha, _ox, _oy, layer_name = cell
        left = distance[grid_y][grid_x - 1] if (
            grid_x > 0 and (grid_x - 1, grid_y) in occupied
        ) else 0
        right = distance[grid_y][grid_x + 1] if (
            grid_x + 1 < group_width and (grid_x + 1, grid_y) in occupied
        ) else 0
        top = distance[grid_y - 1][grid_x] if (
            grid_y > 0 and (grid_x, grid_y - 1) in occupied
        ) else 0
        bottom = distance[grid_y + 1][grid_x] if (
            grid_y + 1 < group_height and (grid_x, grid_y + 1) in occupied
        ) else 0
        gradient_x = (left - right) * 0.16
        gradient_y = (top - bottom) * 0.16
        thickness = min(26.0, 3.0 + distance[grid_y][grid_x] * 2.8)
        front_normal = glyph_vectors._normalize((gradient_x, gradient_y, 1.0))
        back_normal = glyph_vectors._normalize((-gradient_x, -gradient_y, -1.0))
        world_x = x - width / 2
        world_y = (height / 2 - y) * aspect
        layer_offset = LAYER_DEPTH.get(layer_name, 0.0)
        glyphs.append(glyph_vectors.GlyphVector(
            position=(world_x, world_y, thickness + layer_offset),
            normal=front_normal,
            char=char,
            color=_lift_color(color),
            alpha=alpha,
        ))
        glyphs.append(glyph_vectors.GlyphVector(
            position=(world_x, world_y, -thickness),
            normal=back_normal,
            char=char,
            color=_darken_color(_lift_color(color), 0.62),
            alpha=max(96, round(alpha * 0.72)),
        ))
        if not all((
            0 <= grid_x - 1 and (grid_x - 1, grid_y) in occupied,
            grid_x + 1 < group_width and (grid_x + 1, grid_y) in occupied,
            0 <= grid_y - 1 and (grid_x, grid_y - 1) in occupied,
            grid_y + 1 < group_height and (grid_x, grid_y + 1) in occupied,
        )):
            side_normal = glyph_vectors._normalize((
                left - right,
                top - bottom,
                max(0.15, 1.0 - thickness / 20),
            ))
            for ratio in (-1.0, 0.0, 1.0):
                glyphs.append(glyph_vectors.GlyphVector(
                    position=(world_x, world_y, thickness * ratio),
                    normal=side_normal,
                    char="|" if abs(gradient_y) < abs(gradient_x) else "─",
                    color=_darken_color(_lift_color(color), 0.74),
                    alpha=max(110, round(alpha * 0.82)),
                ))
    entity = glyph_vectors.VectorEntity(
        identifier="v03-colossal-squid",
        name="大王酸浆鱿",
        kind="soft-body-creature",
        material="deep-red muscular mantle",
        glyphs=tuple(glyphs),
        description="由已验收二维字符轮廓生成深度场和法线的伪三维近景模型。",
        splat_radius=1,
    )
    glyph_vectors._validate_entity(entity)
    return entity, width, height


def build_anatomical_colossal_entity(*, candidate=True):
    """Sample the released v1 collar, mantle, fins and independently moving arms."""
    glyphs = []
    bones = [glyph_vectors.Bone("body", None, (0, 0, 0))]

    def point(x, y, z, normal, char, color, alpha, weights=(), *, part):
        glyphs.append(glyph_vectors.GlyphVector(
            (x, y, z), glyph_vectors._normalize(normal), char, color, alpha, weights, part,
        ))

    # Elliptical cross-sections. The candidate is shorter and deeper so the
    # mantle reads as a muscular colossal-squid body rather than a narrow fish.
    mantle_rows = 50 if candidate else 54
    mantle_start = -84.0 if candidate else -89.0
    mantle_length = 110.0 if candidate else 116.0
    for i in range(mantle_rows):
        for j in range(24):
            # Stagger adjacent surface samples to avoid visible straight
            # seams between rings when the mantle is enlarged.
            t = min(1.0, (i + (j % 3) / 3) / (mantle_rows - 1))
            profile = math.sin(math.pi * 0.84 * t) ** (0.58 if candidate else 0.68)
            dy = (2.5 if candidate else 2.0) + (25.5 if candidate else 23.0) * profile
            dz = (2.1 if candidate else 1.7) + (23.0 if candidate else 21.0) * profile
            theta = math.tau * (j + 0.5 * (i % 2)) / 24
            c, s = math.cos(theta), math.sin(theta)
            if candidate:
                highlight = c > 0.72 and (i + j) % 9 == 0
                char = "▒" if highlight or c > -0.38 else "▓"
                color = (
                    "#f0b09a" if highlight else
                    "#c45f67" if c > -0.48 else
                    "#8d3d4b"
                )
            else:
                highlight = (i + j * 3) % 11 == 0
                char = "░" if highlight or j % 3 == 0 else "▒"
                color = "#ec9d87" if highlight else "#b95056" if c > -0.3 else "#d77266"
            point(mantle_start + mantle_length * t, dy * c, dz * s,
                  (-(1 - 1.4 * t) * 0.22, c / dy * 24, s / dz * 24),
                  char, color, 255, part="mantle")

    # Rounded head separates the mantle collar from the arm crown.
    head_start = 19.0 if candidate else 22.0
    head_length = 27.0 if candidate else 25.0
    head_radius = 18.0 if candidate else 16.0
    head_center = 31.5 if candidate else 32.0
    head_rows = 15 if candidate else 13
    for i in range(head_rows):
        x = head_start + i * head_length / (head_rows - 1)
        radius = head_radius * math.sqrt(1 - ((x - head_center) / 19) ** 2)
        for j in range(20):
            theta = math.tau * j / 20
            c, s = math.cos(theta), math.sin(theta)
            if candidate:
                char = "▓" if c < 0.2 else "▒"
                color = "#6d2b39" if i <= 1 else "#c56567"
            else:
                char = "▓" if i <= 2 else "▒"
                color = "#713640" if i <= 2 else "#bb5d5a"
            point(x, radius * c, radius * 0.93 * s,
                  ((x - head_center) / 19, c, s), char, color, 250, part="head")

    for side in (-1, 1):
        # Broad terminal fin membrane with a rounded free edge.
        fin = f"fin-{side}"
        bones.append(glyph_vectors.Bone(
            fin, "body", (-70, side * 5, 5),
        ))
        for i in range(15):
            along = i / 14
            for j in range(8):
                fin_profile = math.sin(math.pi * along) ** (0.65 if candidate else 1.0)
                out = (0.22 + 0.78 * fin_profile) * j / 7 if candidate else (
                    (1 - abs(2 * along - 1)) * j / 7
                )
                x = (-88 + 43 * along - 10 * out) if candidate else (-88 + 38 * along - 8 * out)
                y = side * ((4.5 + 32.5 * out) if candidate else (5 + 31 * out))
                y += (2.2 if candidate else 2.0) * math.sin(math.pi * out)
                z = (4.8 + 21 * out - 5.5 * out * out) if candidate else (
                    5 + 20 * out - 7 * out * out
                )
                edge = j == 7
                membrane = (
                    ("▒" if out < 0.72 else "░") if candidate else
                    ("·" if out > 0.62 and j % 2 else "░")
                )
                point(x, y, z, (0.08, -side * 0.5, 1),
                      ("/" if side > 0 else "\\") if edge else membrane,
                      "#e6a08d" if candidate and edge else
                      "#cf897a" if edge else
                      "#b86569" if candidate else "#a65f61",
                      248 if candidate and edge else
                      242 if edge else round(235 - 42 * out),
                      (("body", 1 - out), (fin, out)) if out else (), part=fin)

        # Two distinct lateral eyes sit just outside the head surface.
        for dx, dy, char, color in (
            (0, 0, "◉", "#ffeac7"), (-2, 0, "(", "#d68a79"),
            (2, 0, ")", "#d68a79"), (0, 2, "─", "#efb6a0"),
            (0, -2, "─", "#91605a"),
        ):
            point(
                (35 if candidate else 33) + dx,
                (3 if candidate else 4) + dy,
                side * (18.1 if candidate else 17.3),
                (0, 0.2, side), char, color, 255, part=f"eye-{side}",
            )

    for arm in range(10):
        long = arm >= 8
        angle = math.tau * arm / 8 + 0.18 if not long else (0.64 if arm == 8 else 3.75)
        steps = 32 if candidate and long else 30 if long else 18
        length = (
            (53 if candidate else 47) if long else
            (27 + (arm % 4) * 3) + (4 if candidate else 0)
        )

        def centerline(t):
            curl_strength = (0.58 if candidate else 0.42)
            curl = angle + (curl_strength if arm % 2 else -curl_strength) * t * t
            arm_spread = (39 if candidate else 35) if long else (
                (25 + arm % 3 * 3) if candidate else (23 + arm % 3 * 3)
            )
            spread = 8 + arm_spread * math.sin(1.75 * t)
            return (43 + length * t - 5 * t ** 4,
                    spread * math.cos(curl), spread * 0.85 * math.sin(curl), curl)

        base, tip = f"arm-{arm}", f"tip-{arm}"
        bones.append(glyph_vectors.Bone(base, "body", centerline(0)[:3]))
        bones.append(glyph_vectors.Bone(tip, base, centerline(0.52)[:3]))
        for i in range(steps):
            t = i / (steps - 1)
            x, y, z, curl = centerline(t)
            c, s = math.cos(curl), math.sin(curl)
            blend = max(0.0, min(1.0, (t - 0.36) / 0.32))
            weights = ((base, 1.0),)
            if blend == 1:
                weights = ((tip, 1.0),)
            elif blend > 0:
                weights = ((base, 1 - blend), (tip, blend))
            club = long and t > 0.70
            radius = ((2.7 if candidate else 2.4) if long else 3.9) * (1 - 0.94 * t)
            if club:
                radius += (3.2 if candidate else 2.6) * math.sin(
                    math.pi * (t - 0.70) / 0.30,
                )
            for j in range(5):
                theta = math.tau * j / 5
                ny, nz = math.cos(theta), math.sin(theta)
                inner = ny * c + nz * s < -0.5
                hook = inner and i % 3 == 1
                if candidate:
                    char = "o" if hook else "▓" if club else "▒"
                    color = (
                        "#f6d2aa" if hook else
                        "#e6a47f" if club else
                        "#d47772"
                    )
                else:
                    char = "o" if hook else "▒" if long or radius > 0.95 else "░"
                    color = "#efbe94" if hook else "#d58572" if long else "#ad5057"
                point(x, y + radius * ny, z + radius * nz,
                      (0.15, ny, nz), char, color, 250 if club else round(251 - 22 * t),
                      weights, part=f"tentacle-{arm}" if long else base)

    description = (
        "加粗的椭圆胴体、圆润端鳍、成对大眼和十根可动腕足；"
        "胴体与鳍由连续字符表面组织，触腕保留开放轮廓与钩棒。"
        if candidate else
        "椭圆截面胴体、成对三角鳍和独立卷曲腕足的字符表面。"
    )
    entity = glyph_vectors.VectorEntity(
        identifier="v03-colossal-squid", name="大王酸浆鱿", kind="soft-body-creature",
        material="deep-red muscular mantle", glyphs=tuple(glyphs),
        bones=tuple(bones), splat_radius=1,
        description=description,
    )
    glyph_vectors._validate_entity(entity)
    return entity, 184, 64


def _anatomical_motion(*, candidate=True):
    tracks = [
        {"target": ["bones", f"fin-{side}", 0], "mode": "sine",
         "amplitude": side * 0.29, "omega": 2.3, "phase": side * 0.28}
        for side in (-1, 1)
    ]
    for arm in range(10):
        omega = (1.38 if candidate else 1.55) if arm >= 8 else (1.92 if candidate else 2.15)
        phase = arm * 0.71
        tip_swing = (0.28 if candidate else 0.32) if arm >= 8 else (
            0.16 if candidate else 0.20
        )
        tracks.extend(
            {"target": ["bones", f"{part}-{arm}", axis], "mode": "sine",
             "amplitude": amplitude, "omega": omega, "phase": phase + offset}
            for part, axis, amplitude, offset in (
                ("arm", 1, 0.07, math.pi / 2), ("arm", 2, 0.09, 0),
                ("tip", 1, tip_swing, math.pi / 2 - 1.2), ("tip", 2, tip_swing, -1.2),
            )
        )
    return {"format": glyph_vectors.MOTION_FORMAT, "tracks": tracks}


class _ColossalSquidMotion:
    MODEL_V1 = True

    def _setup_geometry(self):
        build = (
            build_colossal_entity
            if aquarium_scene.RELEASE_BASELINE
            else lambda: build_anatomical_colossal_entity(candidate=self.MODEL_V1)
        )
        self.entity, self.source_width, self.source_height = build()
        self.motion = _anatomical_motion(candidate=self.MODEL_V1) if self.entity.bones else None

    def _pose(self, timestamp):
        pulse = max(0.0, 1.0 - (timestamp - self.clicked_at) / 2.2)
        base_scale = min(1.25, self.cols * 0.70 / self.source_width)
        if self.MODEL_V1:
            base_scale *= 1.08
        breathe = 1.0 + 0.025 * math.sin(timestamp * 1.1) + 0.08 * pulse
        swim_phase = timestamp * 0.20
        if self.MODEL_V1:
            # Keep a readable lateral silhouette through the whole patrol. A
            # full yaw turn made the squid collapse into a few columns twice a lap.
            yaw = 0.56 * math.sin(timestamp * 0.31 + 0.4)
        else:
            direction = math.tanh(4.0 * math.cos(swim_phase))
            yaw = math.pi * (1.0 - direction) / 2.0
        return {
            "anchor": [
                self.cols * (0.50 + 0.32 * math.sin(swim_phase)),
                self.rows * 0.54 + math.sin(timestamp * 0.55) * 5.0,
                0.0,
            ],
            "rotation": [
                0.12 + 0.14 * math.sin(timestamp * 0.52),
                yaw + 0.12 * math.sin(timestamp * 0.75) + 0.18 * pulse,
                0.08 * math.sin(timestamp * 0.83),
            ],
            "scale": [
                base_scale * breathe,
                base_scale * (1.0 + 0.012 * math.sin(timestamp * 0.85 + 0.8)),
                base_scale,
            ],
        }

    def _deformer(self, timestamp):
        direction = math.tanh(4.0 * math.cos(timestamp * 0.20))
        turning = max(0.0, 1.0 - abs(direction))
        if self.MODEL_V1:
            curve_slope = 0.05 + 0.19 * turning
            curve_amplitude = 1.5 + 6.5 * turning
        else:
            curve_slope = 0.06 + 0.30 * turning
            curve_amplitude = 2.0 + 10.0 * turning
        bend_phase = timestamp * 0.38
        if self.entity.bones:
            breath = 0.035 * math.sin(timestamp * 1.1)

            def bend_colossal(glyph, position, normal):
                x, y, z = position
                phase = x * 0.026 + bend_phase
                curve = x * curve_slope + curve_amplitude * math.sin(phase)
                gradient = curve_slope + 0.026 * curve_amplitude * math.cos(phase)
                if not glyph.weights and -85 < x < 28:
                    scale = 1 + breath * min(1, (x + 85) / 20, (28 - x) / 20)
                    y *= scale
                    z *= scale
                return (x, y, z + curve), (normal[0] - gradient * normal[2], normal[1], normal[2])

            return bend_colossal

        width = self.source_width
        arm_phase, tail_phase = timestamp * 2.4, timestamp * 1.8
        sway_phase = timestamp * 1.9

        @cache
        def motion_at(x, y):
            # The front, back and rim share these motion terms at each (x, y).
            normalized_x = (x + width / 2) / width
            arm = max(0.0, min(1.0, (normalized_x - 0.64) / 0.36))
            tail = max(0.0, min(1.0, (0.18 - normalized_x) / 0.18))
            arm_wave = math.sin(arm_phase + x * 0.16 + y * 0.10)
            tail_wave = math.sin(tail_phase + y * 0.18)
            sway = math.cos(sway_phase + y * 0.11)
            curve_phase = x * 0.026 + bend_phase
            curve = x * curve_slope + curve_amplitude * math.sin(curve_phase)
            curve_gradient = curve_slope + 0.026 * curve_amplitude * math.cos(curve_phase)
            return (
                x + arm * 0.8 * sway,
                y + arm * 2.2 * arm_wave + tail * 1.5 * tail_wave,
                arm * arm_wave,
                curve,
                curve_gradient,
                arm * 0.10 * sway,
                arm * 0.18 * arm_wave,
            )

        def deform(_glyph, position, normal):
            x, y, z = position
            px, py, wave, curve, gradient, nx, ny = motion_at(x, y)
            return (
                (px, py, z + wave + curve),
                # The renderer normalizes after the world transform.
                (normal[0] - gradient * normal[2] + nx, normal[1] + ny, normal[2]),
            )

        return deform

    def _sample_colossal_pose(self, timestamp, pose=None):
        if pose is None:
            pose = self._pose(timestamp)
        if self.motion is not None:
            pose = glyph_vectors.sample_motion(self.motion, timestamp, base_pose=pose)
        return pose

    def _render_colossal(self, timestamp, pose=None):
        pose = self._sample_colossal_pose(timestamp, pose)
        return self._project_colossal(timestamp, pose)

    def _project_colossal(self, timestamp, pose):
        return glyph_vectors.render_frame(
            (self.entity,),
            {self.entity.identifier: pose},
            self.cols,
            self.rows,
            cell_aspect=self.aspect,
            ambient=0.76,
            diffuse=0.24,
            deformer=self._deformer(timestamp),
            cells_only=True,
        )

    def _paint_colossal(self, g, trace, depth_low, depth_high):
        if not trace:
            return
        depths = [cell[2] for cell in trace]
        low, high = min(depths), max(depths)
        span = max(1e-6, high - low)
        colorref = self._colorref
        put = g.put_authored
        depth_range = depth_high - depth_low
        for x, y, z, char, color, alpha in trace:
            depth = depth_low + round((high - z) / span * depth_range)
            put(x, y, char, colorref(color), depth, alpha, 0)


class ColossalSquidScene(_ColossalSquidMotion, Scene):
    """A self-contained pseudo-3D scene for desktop integration tests."""

    def setup(self):
        self._setup_geometry()
        self._colorref = lru_cache(maxsize=4096)(ascii_model.colorref)
        local = random.Random(37)
        self.particles = [
            (
                local.randrange(self.cols),
                local.randrange(self.rows),
                local.uniform(0, math.tau),
                local.uniform(0.15, 0.55),
            )
            for _ in range(max(24, self.cols * self.rows // 240))
        ]
        self.light_columns = [
            (local.uniform(0.10, 0.90), local.uniform(0, math.tau))
            for _ in range(3)
        ]
        self.last_cells = set()
        self.clicked_at = -100.0

    def _draw_water(self, grid, timestamp):
        faint = ascii_model.colorref("#3a8f9d")
        dim = ascii_model.colorref("#1e4c58")
        for x, y, phase, speed in self.particles:
            pulse = math.sin(timestamp * speed + phase)
            if pulse > 0.72:
                draw_x = int(x + math.sin(timestamp * 0.19 + phase) * 2)
                draw_y = int(y + math.cos(timestamp * 0.17 + phase))
                if 0 <= draw_x < self.cols and 0 <= draw_y < self.rows:
                    grid.put_layered(
                        draw_x, draw_y, "·" if pulse > 0.93 else ".",
                        faint if pulse > 0.90 else dim, 1, alpha=150,
                    )
        for center, phase in self.light_columns:
            for y in range(0, self.rows - 3, 4):
                x = int(
                    center * self.cols
                    + math.sin(timestamp * 0.12 + phase + y * 0.04) * 3
                )
                grid.put_layered(x, y, ":", dim, 1, alpha=70)

    def frame(self, g, timestamp, dt):
        self._draw_water(g, timestamp)
        render = self._render_colossal(timestamp)
        trace = render["trace"]
        self._paint_colossal(g, trace, 16, 112)
        self.last_cells = {(cell[0], cell[1]) for cell in trace}

    def handle_click(self, column, row, now):
        if (column, row) in self.last_cells:
            self.clicked_at = now
            return True
        return False


class ColossalAquarium(_ColossalSquidMotion, aquarium_scene.SharkAquarium):
    """Run the accepted aquarium with one near-field vector squid."""

    def setup(self):
        super().setup()
        self._setup_geometry()
        self._colorref = lru_cache(maxsize=4096)(ascii_model.colorref)
        self.clicked_at = -100.0
        self.vector_last_cells = set()
        self.performance = AquariumPerformance()
        self._projection = None
        self._over_budget = False
        self._projection_reused = False
        self._displayed_sample = None

    def capture_squid_snapshot(self):
        """Freeze the last painted projection on demand, not in the frame loop."""
        if self._displayed_sample is None:
            raise RuntimeError("先绘制一帧，再导出鱿鱼快照")
        from squid_snapshot import capture

        projected_at, displayed_at, pose, dx, dy = self._displayed_sample
        return capture(self.entity, pose, self._deformer(projected_at),
                       columns=self.cols, rows=self.rows, cell_aspect=self.aspect,
                       projected_at=projected_at, displayed_at=displayed_at,
                       dx=dx, dy=dy)

    def _aquarium_trace(self, timestamp):
        pose = self._pose(timestamp)
        # At either end of the turn, yaw is nearly stationary. Reuse at most
        # one projection there while the anchor keeps moving each frame.
        straight = (
            self._over_budget
            and abs(math.cos(timestamp * 0.20)) > 0.4
            and timestamp - self.clicked_at >= 2.2
        )
        ax, ay, _ = pose["anchor"]
        previous, self._projection = self._projection, None
        self._projection_reused = False
        if straight and previous is not None:
            then, old_x, old_y, bounds, trace, sampled_pose = previous
            dx, dy = round(ax - old_x), round(ay - old_y)
            left, top, right, bottom = bounds
            if (
                0 < timestamp - then <= 0.08
                and 1 < left + dx <= right + dx < self.cols - 2
                and 1 < top + dy <= bottom + dy < self.rows - 2
            ):
                self._projection_reused = True
                self._displayed_sample = (then, timestamp, sampled_pose, dx, dy)
                return [(x + dx, y + dy, z, char, color, alpha)
                        for x, y, z, char, color, alpha in trace]
        sampled_pose = self._sample_colossal_pose(timestamp, pose)
        trace = self._project_colossal(timestamp, sampled_pose)["trace"]
        self._displayed_sample = (timestamp, timestamp, sampled_pose, 0, 0)
        if straight and trace:
            left = min(cell[0] for cell in trace)
            right = max(cell[0] for cell in trace)
            top, bottom = trace[0][1], trace[-1][1]
            if 1 < left <= right < self.cols - 2 and 1 < top <= bottom < self.rows - 2:
                self._projection = (
                    timestamp, ax, ay, (left, top, right, bottom), trace, sampled_pose,
                )
        return trace

    def frame(self, g, timestamp, dt):
        started = time.perf_counter()
        super().frame(g, timestamp, dt)
        aquarium_done = time.perf_counter()
        trace = self._aquarium_trace(timestamp)
        render_done = time.perf_counter()
        self._paint_colossal(g, trace, 210, 240)
        self.vector_last_cells = {(cell[0], cell[1]) for cell in trace}
        done = time.perf_counter()
        self.frame_timings = (
            (aquarium_done - started) * 1000,
            (render_done - aquarium_done) * 1000,
            (done - render_done) * 1000,
            (done - started) * 1000,
        )

    def record_surface_draw(self, started, done, screen, frame_budget_ms):
        surface_ms = (done - started) * 1000
        if not self._projection_reused:
            self._over_budget = self.frame_timings[3] + surface_ms > frame_budget_ms
        summary = self.performance.record(
            done, self.frame_timings, len(self.vector_last_cells), surface_ms,
            self._projection_reused,
        )
        if summary is not None:
            logging.info("PERF screen=%d grid=%dx%d %s", screen, self.cols, self.rows, summary)

    def handle_click(self, column, row, now):
        if (column, row) in self.vector_last_cells:
            self.clicked_at = now
        return super().handle_click(column, row, now)

