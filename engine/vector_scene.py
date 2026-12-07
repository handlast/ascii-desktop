"""Pseudo-3D colossal-squid scene built from character vectors."""

from __future__ import annotations

import json
import logging
import math
import random
import sys
import time
from collections import deque
from functools import cache, lru_cache
from pathlib import Path
from statistics import median

import aquarium_scene
import ascii_model
import camera3d
import glyph_vectors
import interaction_rules
import model_fidelity
import representative_models
import semantic_composition
import semantic_plan
import semantic_volume
import world_rules
from scenes import Scene

try:
    import doctor_doom
except ImportError:
    doctor_doom = None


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
    USE_ANATOMICAL_SQUID = False
    SQUID_SCALE = 1.0
    SQUID_PATROL_X = 0.32
    SQUID_YAW = 0.56

    def _setup_geometry(self):
        if self.USE_ANATOMICAL_SQUID or not aquarium_scene.RELEASE_BASELINE:
            def build():
                return build_anatomical_colossal_entity(candidate=self.MODEL_V1)
        else:
            build = build_colossal_entity
        self.entity, self.source_width, self.source_height = build()
        self.motion = _anatomical_motion(candidate=self.MODEL_V1) if self.entity.bones else None

    def _pose(self, timestamp):
        pulse = max(0.0, 1.0 - (timestamp - self.clicked_at) / 2.2)
        base_scale = min(1.25, self.cols * 0.70 / self.source_width) * self.SQUID_SCALE
        if self.MODEL_V1:
            base_scale *= 1.08
        breathe = 1.0 + 0.025 * math.sin(timestamp * 1.1) + 0.08 * pulse
        swim_phase = timestamp * 0.20
        if self.MODEL_V1:
            # Keep a readable lateral silhouette through the whole patrol. A
            # full yaw turn made the squid collapse into a few columns twice a lap.
            yaw = self.SQUID_YAW * math.sin(timestamp * 0.31 + 0.4)
        else:
            direction = math.tanh(4.0 * math.cos(swim_phase))
            yaw = math.pi * (1.0 - direction) / 2.0
        return {
            "anchor": [
                self.cols * (
                    0.50 + self.SQUID_PATROL_X * math.sin(swim_phase)
                ),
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


class VectorFishAquarium(ColossalAquarium):
    """Run the approved deep-sea scene with the rebuilt volumetric fish."""

    USE_VECTOR_MODELS = True
    USE_ANATOMICAL_SQUID = True


class SemanticPilotAquarium(ColossalAquarium):
    """Compare semantic fish directly against the accepted colossal squid."""

    SQUID_SCALE = 0.82
    SQUID_PATROL_X = 0.08
    SQUID_YAW = 0.42
    PLACEMENT = (
        ("shark", "near"),
        ("octopus", "near"),
        ("anglerfish", "mid"),
        ("lionfish", "mid"),
        ("puffer", "mid"),
        ("oarfish", "far"),
    )
    POSITIONS = (
        (.24, .30, .82),
        (.72, .66, .82),
        (.43, .16, .94),
        (.78, .72, .94),
        (.20, .20, 1.18),
        (.52, .82, 1.18),
    )
    ACTION_IDS = {
        "lionfish": ("limb-wave",),
        "octopus": ("limb-wave",),
        "jellyfish": ("limb-wave", "breathe"),
        "ray": ("limb-wave", "breathe"),
        "puffer": ("breathe",),
    }
    ACTION_PARAMETERS = {
        "shark": {
            "swim": {"amplitude": 0.13, "frequency": 0.82},
        },
        "anglerfish": {
            "swim": {"amplitude": 0.10, "frequency": 0.58},
        },
        "lionfish": {
            "limb-wave": {"amplitude": 0.18, "frequency": 0.55},
        },
        "octopus": {
            "limb-wave": {"amplitude": 0.32, "frequency": 0.72},
        },
        "jellyfish": {
            "limb-wave": {"amplitude": 0.24, "frequency": 0.38},
            "breathe": {"amplitude": 0.035, "frequency": 0.20},
        },
        "ray": {
            "limb-wave": {"amplitude": 0.20, "frequency": 0.30},
            "breathe": {"amplitude": 0.025, "frequency": 0.18},
        },
        "tuna": {
            "swim": {"amplitude": 0.11, "frequency": 1.00},
        },
        "grouper": {
            "swim": {"amplitude": 0.09, "frequency": 0.38},
        },
        "angel": {
            "swim": {"amplitude": 0.10, "frequency": 0.48},
        },
        "mandarin": {
            "swim": {"amplitude": 0.12, "frequency": 0.62},
        },
        "minnow": {
            "swim": {"amplitude": 0.13, "frequency": 1.20},
        },
        "sardine": {
            "swim": {"amplitude": 0.15, "frequency": 1.45},
        },
        "glassfish": {
            "swim": {"amplitude": 0.10, "frequency": 1.05},
        },
        "puffer": {
            "breathe": {"amplitude": 0.04, "frequency": 0.22},
        },
        "oarfish": {
            "swim": {
                "amplitude": 0.24,
                "frequency": 0.42,
                "phase_step": 1.05,
            },
        },
    }

    def setup(self):
        super().setup()
        self.squid_semantic_graph = semantic_composition.describe(
            self.entity,
            category="animal",
            behavior="swim",
            collision="ellipse",
        )
        self.semantic_models = semantic_volume.build_pilot_models()
        self.vector_models = {
            lod: {
                species: asset.entity
                for species, asset in models.items()
            }
            for lod, models in self.semantic_models.items()
        }
        self.fish = [
            self._spawn(name, depth, index)
            for index, (name, depth) in enumerate(self.PLACEMENT)
        ]
        for index, fish in enumerate(self.fish):
            asset = self.semantic_models[fish["depth"]][fish["kind"]]
            fish["vector_coverage"] = "detail"
            fish["semantic_graph"] = asset.document["semantic_graph"]
            fish["semantic_actions"] = list(
                self.ACTION_IDS.get(fish["kind"], ("swim",))
            )
            fish["semantic_parameters"] = self.ACTION_PARAMETERS[fish["kind"]]
            fish["x"], fish["y"], scale = self.POSITIONS[index]
            fish["scale"] *= scale
            fish["phase"] = index * 0.9
        for fish in self.fish:
            for tick in range(24):
                pose = semantic_composition.sample_actions(
                    fish["vector"],
                    fish["semantic_graph"],
                    fish["semantic_actions"],
                    tick / 12.0,
                    fish.get("semantic_parameters"),
                )
                self._get_sprite_mask(
                    fish,
                    fish["pattern"],
                    fish["levels"],
                    fish["dir"],
                    0.0,
                    fish["scale"],
                    fish["detail"],
                    fish.get("halo_level", "1"),
                    fish["colors"],
                    self.aspect,
                    fish["kind"],
                    semantic_pose=pose,
                )
        self.large = []
        self._enabled = []
        self._next_hero_at = float("inf")


class SemanticDiversityAquarium(SemanticPilotAquarium):
    """Two independently modeled whales plus other semantic animal families."""

    PLACEMENT = (
        ("whale", "near"),
        ("blue_whale", "near"),
        ("octopus", "mid"),
        ("oarfish", "mid"),
        ("shark", "far"),
        ("lionfish", "far"),
        ("jellyfish", "mid"),
        ("ray", "mid"),
        ("tuna", "far"),
        ("grouper", "far"),
        ("angel", "far"),
        ("mandarin", "far"),
    )
    POSITIONS = (
        (.30, .34, .90),
        (.72, .46, .90),
        (.76, .74, .78),
        (.28, .74, .96),
        (.22, .18, 1.20),
        (.78, .16, 1.20),
        (.12, .52, 1.05),
        (.50, .58, 1.05),
        (.34, .16, 1.08),
        (.66, .84, 1.08),
        (.84, .28, 1.05),
        (.16, .84, 1.05),
    )
    ACTION_PARAMETERS = {
        **SemanticPilotAquarium.ACTION_PARAMETERS,
        "whale": {
            "swim": {
                "amplitude": 0.10,
                "frequency": 0.24,
                "phase_step": 0.70,
            },
        },
        "blue_whale": {
            "swim": {
                "amplitude": 0.08,
                "frequency": 0.19,
                "phase_step": 0.62,
            },
        },
    }


class SemanticSchoolAquarium(SemanticPilotAquarium):
    """A compact school built from independently modeled small species."""

    PLACEMENT = (
        ("shark", "near"),
        ("tuna", "mid"),
        ("grouper", "mid"),
        ("minnow", "mid"),
        ("minnow", "mid"),
        ("minnow", "mid"),
        ("sardine", "mid"),
        ("sardine", "mid"),
        ("sardine", "mid"),
        ("glassfish", "far"),
        ("glassfish", "far"),
        ("glassfish", "far"),
        ("glassfish", "far"),
    )
    POSITIONS = (
        (.24, .34, .86),
        (.78, .25, 1.00),
        (.22, .78, 1.00),
        (.48, .30, .92),
        (.56, .38, .92),
        (.64, .32, .92),
        (.34, .62, .96),
        (.43, .68, .96),
        (.52, .60, .96),
        (.70, .55, 1.10),
        (.78, .62, 1.10),
        (.62, .72, 1.10),
        (.84, .48, 1.10),
    )


class SemanticConstructsAquarium(aquarium_scene.SharkAquarium):
    """Render two high-recognition objects selected by semantic assembly."""

    def setup(self):
        super().setup()
        self.fish = []
        self.large = []
        self._enabled = []
        self._next_hero_at = float("inf")
        self.crab = representative_models.build_crab()
        self.steam_engine = representative_models.build_steam_engine()
        self.constructs = (self.crab, self.steam_engine)
        self.construct_documents = {
            asset.entity.identifier: asset.document
            for asset in self.constructs
        }
        self.construct_last_cells = set()
        self.construct_bounds = {}

    @staticmethod
    def _fit_scale(entity, target_width, target_height, rotation, aspect):
        matrix = glyph_vectors.rotation_matrix(rotation)
        projected = [
            glyph_vectors._matrix_vector(matrix, glyph.position)
            for glyph in entity.glyphs
        ]
        xs = [point[0] for point in projected]
        ys = [point[1] for point in projected]
        width = max(1e-9, max(xs) - min(xs))
        height = max(1e-9, max(ys) - min(ys))
        return min(
            target_width / width,
            target_height * aspect / height,
        )

    def _paint_construct(self, g, asset, pose, depth_low, depth_high):
        render = glyph_vectors.render_frame(
            (asset.entity,),
            {asset.entity.identifier: pose},
            self.cols,
            self.rows,
            cell_aspect=self.aspect,
            ambient=0.72,
            diffuse=0.28,
            cells_only=True,
        )
        trace = render["trace"]
        if not trace:
            return
        self.construct_bounds[asset.entity.identifier] = (
            min(cell[0] for cell in trace),
            min(cell[1] for cell in trace),
            max(cell[0] for cell in trace),
            max(cell[1] for cell in trace),
        )
        depths = [cell[2] for cell in trace]
        low, high = min(depths), max(depths)
        span = max(1e-6, high - low)
        for x, y, z, char, color, alpha in trace:
            depth = depth_low + round((high - z) / span * (depth_high - depth_low))
            g.put_authored(x, y, char, ascii_model.colorref(color), depth, alpha, 0)
            self.construct_last_cells.add((x, y))

    def frame(self, g, timestamp, dt):
        super().frame(g, timestamp, dt)
        self.construct_last_cells = set()
        self.construct_bounds = {}
        crab_rotation = (0.54, 0.30, 0.04)
        engine_rotation = (0.12, 0.26, 0)
        crab_scale = self._fit_scale(
            self.crab.entity,
            self.cols * 0.27,
            self.rows * 0.44,
            crab_rotation,
            self.aspect,
        )
        engine_scale = self._fit_scale(
            self.steam_engine.entity,
            self.cols * 0.36,
            self.rows * 0.42,
            engine_rotation,
            self.aspect,
        )
        crab_pose = semantic_composition.sample_actions(
            self.crab.entity,
            self.construct_documents[self.crab.entity.identifier],
            ["limb-wave", "breathe"],
            timestamp,
            {
                "limb-wave": {"amplitude": 0.22, "frequency": 0.85},
                "breathe": {"amplitude": 0.018, "frequency": 0.22},
            },
        )
        crab_pose.update({
            "anchor": (self.cols * 0.29, self.rows * 0.47, 0),
            "rotation": crab_rotation,
            "scale": tuple(
                crab_scale * value
                for value in crab_pose.get("scale", (1, 1, 1))
            ),
        })
        engine_pose = semantic_composition.sample_actions(
            self.steam_engine.entity,
            self.construct_documents[self.steam_engine.entity.identifier],
            ["rotate"],
            timestamp,
            {"rotate": {"rate": 2.1}},
        )
        engine_pose.update({
            "anchor": (
                self.cols * 0.72,
                self.rows * 0.42 + math.sin(timestamp * 0.8) * 0.35,
                0,
            ),
            "rotation": engine_rotation,
            "scale": (engine_scale, engine_scale, engine_scale),
        })
        self._paint_construct(g, self.steam_engine, engine_pose, 90, 145)
        self._paint_construct(g, self.crab, crab_pose, 150, 205)
        if not getattr(self, "_construct_layout_logged", False):
            logging.info(
                "constructs layout grid=%dx%d aspect=%.3f crab=%.3f engine=%.3f",
                self.cols,
                self.rows,
                self.aspect,
                crab_scale,
                engine_scale,
            )
            logging.info("constructs bounds=%r", self.construct_bounds)
            self._construct_layout_logged = True


class MagicSealAquarium(SemanticConstructsAquarium):
    """Focused preview for the counter-rotating ancient seal."""

    def setup(self):
        aquarium_scene.SharkAquarium.setup(self)
        self.fish = []
        self.large = []
        self._enabled = []
        self._next_hero_at = float("inf")
        self.seal = world_rules.build_seal_array()
        self.seal_document = self.seal.semantic_document()
        self.construct_last_cells = set()
        self.construct_bounds = {}

    def frame(self, g, timestamp, dt):
        aquarium_scene.SharkAquarium.frame(self, g, timestamp, dt)
        self.construct_last_cells = set()
        self.construct_bounds = {}
        rotation = (0.20, 0.12, 0)
        scale = self._fit_scale(
            self.seal.entity,
            self.cols * 0.44,
            self.rows * 0.80,
            rotation,
            self.aspect,
        )
        pose = semantic_composition.sample_actions(
            self.seal.entity,
            self.seal_document,
            ["counter-rotate", "breathe"],
            timestamp,
            {
                "counter-rotate": {"rate": 0.24},
                "breathe": {"amplitude": 0.018, "frequency": 0.20},
            },
        )
        pose.update({
            "anchor": (self.cols * 0.50, self.rows * 0.50, 0),
            "rotation": rotation,
            "scale": tuple(
                scale * value
                for value in pose.get("scale", (1, 1, 1))
            ),
            "bones": {
                **pose.get("bones", {}),
                "core": (0, 0, math.sin(timestamp * 0.9) * 0.14),
            },
        })
        self._paint_construct(g, self.seal, pose, 180, 225)


class AbyssMachineAquarium(Scene):
    """Doctor Doom as a sorcerous machine in a black abyss."""

    def setup(self):
        if doctor_doom is None:
            raise RuntimeError("optional local doctor_doom module is unavailable")
        self.doom = doctor_doom.build_doctor_doom()
        self.machine = self.doom.asset
        self.shock_source = self.doom.emitter
        self.shock_glyph = self.doom.emitter_glyph
        self.machine_fidelity = model_fidelity.audit_model(
            self.machine.entity,
            self.machine.document,
            tier="fine",
            importance=1.0,
        )
        if not self.machine_fidelity["passed"]:
            failed = [
                check["name"]
                for check in self.machine_fidelity["checks"]
                if not check["pass"]
            ]
            raise ValueError(f"深渊机械未通过精模门禁: {failed}")
        self.machine_rotation = (0.02, 0.10, -0.045)
        self.camera = camera3d.OrbitCamera(
            target=(0, 8, 0),
            yaw=-0.40,
            pitch=0.08,
            distance=180,
            fov_y=math.radians(38),
            min_distance=80,
            max_distance=360,
        )
        ys = [glyph.position[1] for glyph in self.machine.entity.glyphs]
        focal = (
            self.rows * self.aspect
            / (2.0 * math.tan(self.camera.fov_y * 0.5))
        )
        self.machine_scale = (
            self.rows * 0.80 * self.aspect * self.camera.distance
            / (focal * (max(ys) - min(ys)))
        )
        self.machine_bounds = None
        self.last_cells = set()
        self.lightning_cells = set()
        self._gpu_engine = None
        self._gpu_chars = ()
        self.render_backend = "cpu-detail"
        self._colorref = lru_cache(maxsize=4096)(ascii_model.colorref)
        self.dust = [
            (
                self.rng.randrange(self.cols),
                self.rng.randrange(self.rows),
                self.rng.uniform(0, math.tau),
                self.rng.choice((1, 2, 3)),
            )
            for _ in range(max(90, self.cols * self.rows // 420))
        ]
        self.floor = [
            (
                x,
                min(self.rows - 2, int(self.rows * 0.84 + self.rng.uniform(-5, 8))),
                "~" if self.rng.random() < 0.22 else (
                    "_" if self.rng.random() < 0.6 else "-"
                ),
            )
            for x in range(0, self.cols, max(2, self.cols // 150))
        ]

    def attach_surface(self, surface):
        """Attach the GPU detail backend once the real character cell is known."""
        site_packages = (
            Path(__file__).resolve().parents[1]
            / "tmp"
            / "vector-engine-research"
            / "venv"
            / "Lib"
            / "site-packages"
        )
        if site_packages.exists() and str(site_packages) not in sys.path:
            sys.path.insert(0, str(site_packages))
        try:
            import gpu_vector_engine
        except ImportError as error:
            logging.warning("abyss-machine keeps CPU detail: %s", error)
            return
        available, reason = gpu_vector_engine.availability()
        if not available:
            logging.warning("abyss-machine keeps CPU detail: %s", reason)
            return
        engine = gpu_vector_engine.GpuVectorEngine(
            self.cols,
            self.rows,
            cell_size=(surface.cw, surface.ch),
            coverage="detail",
            temporal_smoothing=0.88,
            glyph_hold_frames=2,
            component_hold_frames=2,
        )
        try:
            engine.prepare((self.machine.entity,))
        except Exception:
            engine.close()
            raise
        self._gpu_engine = engine
        self._gpu_chars = engine.glyph_chars
        self.render_backend = "gpu-detail"
        logging.info(
            "abyss-machine backend=gpu-detail grid=%dx%d cell=%dx%d glyphs=%d",
            self.cols,
            self.rows,
            surface.cw,
            surface.ch,
            len(self.machine.entity.glyphs),
        )

    def close(self):
        if self._gpu_engine is not None:
            self._gpu_engine.close()
            self._gpu_engine = None

    def _pose(self, timestamp):
        pose = semantic_composition.sample_actions(
            self.machine.entity,
            self.machine.document,
            ["limb-wave", "breathe"],
            timestamp,
            {
                "limb-wave": {"amplitude": 0.035, "frequency": 0.22},
                "breathe": {"amplitude": 0.006, "frequency": 0.18},
            },
        )
        pose.setdefault("bones", {}).update({
            "arm-right": (0, 0, 2.18),
            "forearm-right": (0, 0, 0.08),
        })
        pulse = 1.0 + math.sin(timestamp * 1.35) * 0.008
        pose.update({
            "anchor": (
                0,
                math.sin(timestamp * 0.42) * 0.24,
                0,
            ),
            "rotation": (
                self.machine_rotation[0],
                self.machine_rotation[1] + math.sin(timestamp * 0.27) * 0.012,
                self.machine_rotation[2] + math.sin(timestamp * 0.36) * 0.008,
            ),
            "scale": tuple(self.machine_scale * pulse * value
                           for value in pose.get("scale", (1, 1, 1))),
        })
        return pose

    def _local_to_cell(self, pose, point):
        rotation = glyph_vectors.rotation_matrix(pose["rotation"])
        scale = pose["scale"]
        world = glyph_vectors._matrix_vector(
            rotation,
            tuple(value * factor for value, factor in zip(point, scale)),
        )
        anchor = pose["anchor"]
        projected = self.camera.project(
            tuple(anchor[index] + world[index] for index in range(3)),
            self.cols,
            self.rows,
            self.aspect,
        )
        if projected is None:
            return (0, 0)
        return (round(projected[0]), round(projected[1]))

    def _emitter_cell(self, pose):
        bone_poses, rest_joints = glyph_vectors._prepare_bones(
            self.machine.entity.bones,
            pose.get("bones", {}),
        )
        position, _normal = glyph_vectors._skin_glyph(
            self.shock_glyph,
            bone_poses,
            rest_joints,
        )
        return self._local_to_cell(pose, position)

    def _draw_abyss(self, g, timestamp):
        deep = self._colorref("#07151c")
        rust = self._colorref("#21100c")
        ember = self._colorref("#5a2417")
        for x, y, phase, layer in self.dust:
            pulse = math.sin(timestamp * (0.22 + layer * 0.09) + phase)
            if pulse < -0.55:
                continue
            char = "·" if layer > 1 else "."
            color = ember if layer == 3 and pulse > 0.72 else (
                rust if layer == 2 and pulse > 0.4 else deep
            )
            g.put_authored(x, y, char, color, 8 + layer * 4, 95 + layer * 22, 0)
        for side in (0.055, 0.945):
            base = int(self.cols * side)
            for y in range(0, self.rows, 2):
                sway = int(math.sin(y * 0.073 + side * 31) * 3)
                x = base + sway
                char = "/" if y % 4 else "\\"
                g.put_authored(x, y, char, rust if y % 6 == 0 else deep,
                               6 + (y % 12), 105, 0)
        floor_color = self._colorref("#1b1110")
        floor_lit = self._colorref("#274a50")
        for x, y, char in self.floor:
            g.put_authored(x, y, char, floor_lit if (x // 7) % 9 == 0 else floor_color,
                           30, 125, 0)

    def _paint_machine(self, g, pose):
        if self._gpu_engine is not None:
            batch = self._gpu_engine.render(
                {self.machine.entity.identifier: pose},
                camera=self.camera,
                cell_batch=True,
            ).cell_batch
            xs = batch.xs.tolist()
            ys = batch.ys.tolist()
            self.last_cells = set(zip(xs, ys))
            if not xs:
                return
            depths = batch.zs
            low = float(depths.min())
            high = float(depths.max())
            span = max(1e-6, high - low)
            depth_values = (
                88 + (high - depths) / span * 126
            ).round().astype("u1").tolist()
            colors = batch.colors.tolist()
            glyph_indexes = batch.glyph_indexes.tolist()
            alphas = batch.alphas.tolist()
            for index, x in enumerate(xs):
                g.put_authored(
                    x,
                    ys[index],
                    self._gpu_chars[glyph_indexes[index]],
                    colors[index],
                    depth_values[index],
                    alphas[index],
                    0,
                )
            self.machine_bounds = (min(xs), min(ys), max(xs), max(ys))
            return
        render = glyph_vectors.render_frame(
            (self.machine.entity,),
            {self.machine.entity.identifier: pose},
            self.cols,
            self.rows,
            cell_aspect=self.aspect,
            ambient=0.68,
            diffuse=0.36,
            cells_only=True,
            coverage="detail",
            camera=self.camera,
        )
        trace = render["trace"]
        xs = [cell[0] for cell in trace]
        ys = [cell[1] for cell in trace]
        self.last_cells = set(zip(xs, ys))
        if not xs:
            return
        depths = [cell[2] for cell in trace]
        low = min(depths)
        high = max(depths)
        span = max(1e-6, high - low)
        for index, (x, y, z, char, color, alpha) in enumerate(trace):
            depth = 88 + round((high - z) / span * 126)
            g.put_authored(
                x,
                y,
                char,
                ascii_model.colorref(color),
                depth,
                alpha,
                0,
            )
        self.machine_bounds = (
            min(xs),
            min(ys),
            max(xs),
            max(ys),
        )

    def _stroke(self, g, start, end, color, depth, alpha=255):
        x0, y0 = start
        x1, y1 = end
        steps = max(1, max(abs(x1 - x0), abs(y1 - y0)))
        for step in range(steps + 1):
            amount = step / steps
            x = round(x0 + (x1 - x0) * amount)
            y = round(y0 + (y1 - y0) * amount)
            dx, dy = x1 - x0, y1 - y0
            if abs(dx) > abs(dy) * 1.4:
                char = "-"
            elif abs(dy) > abs(dx) * 1.4:
                char = "|"
            else:
                char = "\\" if dx * dy >= 0 else "/"
            g.put_authored(x, y, char, color, depth, alpha, 0)
            self.last_cells.add((x, y))
            self.lightning_cells.add((x, y))

    def _draw_lightning(self, g, timestamp, pose):
        source = self._emitter_cell(pose)
        rng = random.Random(int(timestamp * 8.0) + 917)
        hot = self._colorref("#efffe8")
        cyan = self._colorref("#68ff9a")
        blue = self._colorref("#22b780")
        gold = self._colorref("#e9d06e")
        glow = self._colorref("#0b3828")
        surge = max(0.0, math.sin(timestamp * 2.25 - 0.7)) ** 7
        bolt_count = 4 if surge > 0.16 else 3
        for bolt in range(bolt_count):
            end = (
                source[0] + int(self.cols * (0.12 + rng.random() * 0.23)),
                source[1] - int(self.rows * (0.08 + rng.random() * 0.38)),
            )
            points = [(source[0] + rng.randint(-1, 2),
                       source[1] + rng.randint(-2, 2))]
            steps = rng.randint(7, 11)
            for step in range(1, steps + 1):
                amount = step / steps
                jitter = math.sin(math.pi * amount) * (3.0 + 6.0 * rng.random())
                sign = -1 if rng.random() < 0.5 else 1
                x = round(source[0] + (end[0] - source[0]) * amount + sign * jitter)
                y = round(
                    source[1]
                    + (end[1] - source[1]) * amount
                    + rng.uniform(-2.2, 2.2) * math.sin(math.pi * amount)
                )
                points.append((x, y))
            color = (hot, cyan, blue, gold)[bolt % 4]
            for start, finish in zip(points, points[1:]):
                self._stroke(g, start, finish, glow, 214, 82)
                self._stroke(g, start, finish, color, 238, 255)
            branch_origin = points[rng.randint(2, max(2, len(points) - 3))]
            branch_end = (
                branch_origin[0] + rng.randint(-18, 20),
                branch_origin[1] - rng.randint(5, 23),
            )
            self._stroke(g, branch_origin, branch_end, cyan if bolt % 2 else gold,
                         244, 235)
            for _ in range(5):
                x = end[0] + rng.randint(-12, 12)
                y = end[1] + rng.randint(-10, 10)
                g.put_authored(x, y, rng.choice(("+", "·", "'", "`")),
                               gold if rng.random() < 0.32 else cyan,
                               246, rng.choice((145, 210, 255)), 0)
                self.last_cells.add((x, y))
                self.lightning_cells.add((x, y))
        for index in range(28):
            angle = math.tau * index / 28 + timestamp * 0.4
            radius = 5.5 + 2.4 * (0.5 + 0.5 * math.sin(timestamp * 7.0 + index))
            x = round(source[0] + math.cos(angle) * radius * 1.2)
            y = round(source[1] + math.sin(angle) * radius / self.aspect)
            g.put_authored(x, y, "+" if index % 5 == 0 else "·",
                           hot if index % 7 == 0 else cyan,
                           234, 140 + round(95 * surge), 0)
            self.last_cells.add((x, y))
            self.lightning_cells.add((x, y))
        sigil = [
            (
                round(source[0] + math.cos(math.tau * index / 6 + timestamp * 0.24)
                      * 13.0),
                round(source[1] + math.sin(math.tau * index / 6 + timestamp * 0.24)
                      * 6.2),
            )
            for index in range(6)
        ]
        for index, point in enumerate(sigil):
            self._stroke(g, point, sigil[(index + 1) % len(sigil)],
                         cyan if index % 2 else gold, 230, 178)
            g.put_authored(*point, "✦", hot, 240, 225, 0)
            self.last_cells.add(point)
            self.lightning_cells.add(point)
        for ring_radius, count in ((8.0, 18), (12.0, 24)):
            for index in range(count):
                angle = math.tau * index / count - timestamp * 0.31
                x = round(source[0] + math.cos(angle) * ring_radius)
                y = round(source[1] + math.sin(angle) * ring_radius * 0.48)
                g.put_authored(
                    x, y, "·" if index % 3 else "✧",
                    cyan if (index + ring_radius) % 2 else gold,
                    229, 168 if index % 3 else 230, 0,
                )
                self.last_cells.add((x, y))
                self.lightning_cells.add((x, y))
        for radius in (2, 4, 7):
            for angle in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
                x = round(source[0] + math.cos(angle) * radius * 1.15)
                y = round(source[1] + math.sin(angle) * radius / self.aspect)
                self._stroke(g, source, (x, y), hot, 250, 255)

    def frame(self, g, timestamp, dt):
        self.lightning_cells = set()
        self.camera.yaw = -0.40 + math.sin(timestamp * 0.12) * 0.045
        self.camera.pitch = 0.08 + math.sin(timestamp * 0.17) * 0.012
        self._draw_abyss(g, timestamp)
        pose = self._pose(timestamp)
        self._paint_machine(g, pose)
        self._draw_lightning(g, timestamp, pose)
class SemanticMagicCasterAquarium(SemanticConstructsAquarium):
    """Live preview of a semantic humanoid caster over a giant command circle."""

    def setup(self):
        aquarium_scene.SharkAquarium.setup(self)
        self.fish = []
        self.large = []
        self._enabled = []
        self._next_hero_at = float("inf")
        plan_dir = Path(__file__).with_name("examples") / "semantic-plan"
        self.caster = semantic_plan.compile_plan(json.loads(
            (plan_dir / "elf-caster.json").read_text(encoding="utf-8")
        ))
        self.circle = semantic_plan.compile_plan(json.loads(
            (plan_dir / "grand-command-circle.json").read_text(encoding="utf-8")
        ))
        self.semantic_entities = (self.circle.entity, self.caster.entity)
        self.circle_rotation = (math.pi * 0.5, 0, 0.03)
        self.camera = camera3d.OrbitCamera(
            target=(0, -4, 0),
            yaw=0.16,
            pitch=0.22,
            distance=210,
            min_distance=70,
            max_distance=420,
        )
        focal = (
            self.rows
            * self.aspect
            / (2.0 * math.tan(self.camera.fov_y * 0.5))
        )
        self.circle_scale = (
            self.cols * 0.42
            * self.camera.distance
            / (focal * 72.0)
        )
        self.caster_scale = (
            self.rows * 0.36 * self.aspect * self.camera.distance
            / (focal * 43.0)
        )
        self._colorref = lru_cache(maxsize=4096)(ascii_model.colorref)
        self.camera_drag = False
        self.camera_last_cell = None
        self.last_cells = set()
        self.semantic_visible_glyphs = {}
        logging.info(
            "magic-caster layout grid=%dx%d aspect=%.3f circle=%.3f caster=%.3f",
            self.cols,
            self.rows,
            self.aspect,
            self.circle_scale,
            self.caster_scale,
        )

    def _semantic_poses(self, timestamp):
        caster_pose = semantic_composition.sample_actions(
            self.caster.entity,
            self.caster.document,
            ["float", "limb-wave", "breathe"],
            timestamp,
            {
                "float": {"amplitude": 0.48, "frequency": 0.18},
                "limb-wave": {"amplitude": 0.13, "frequency": 0.34},
                "breathe": {"amplitude": 0.009, "frequency": 0.18},
            },
        )
        scale = tuple(
            self.caster_scale * value
            for value in caster_pose.get("scale", (1, 1, 1))
        )
        caster_pose.update({
            "anchor": (
                0,
                -11 + caster_pose["anchor"][1],
                10,
            ),
            "rotation": (0, 0, -0.015 + math.sin(timestamp * 0.19) * 0.012),
            "scale": scale,
        })
        circle_pose = semantic_composition.sample_actions(
            self.circle.entity,
            self.circle.document,
            ["counter-rotate", "rotate", "breathe"],
            timestamp,
            {
                "counter-rotate": {"rate": 0.18},
                "rotate": {"rate": 0.16},
                "breathe": {"amplitude": 0.006, "frequency": 0.22},
            },
        )
        circle_pose.update({
            "anchor": (0, -27, 0),
            "rotation": (
                self.circle_rotation[0],
                math.sin(timestamp * 0.17) * 0.018,
                self.circle_rotation[2],
            ),
            "scale": tuple(
                self.circle_scale * value
                for value in circle_pose.get("scale", (1, 1, 1))
            ),
        })
        return {
            self.caster.entity.identifier: caster_pose,
            self.circle.entity.identifier: circle_pose,
        }

    def frame(self, g, timestamp, dt):
        aquarium_scene.SharkAquarium.frame(self, g, timestamp, dt)
        render = glyph_vectors.render_frame(
            self.semantic_entities,
            self._semantic_poses(timestamp),
            self.cols,
            self.rows,
            cell_aspect=self.aspect,
            ambient=0.76,
            diffuse=0.34,
            camera=self.camera,
            cells_only=True,
            compact=True,
        )
        cells = render["cells"]
        self.semantic_visible_glyphs = render["visible_glyphs"]
        xs = cells.xs.tolist()
        ys = cells.ys.tolist()
        self.last_cells = set(zip(xs, ys))
        if not xs:
            return
        depths = cells.zs
        low = float(depths.min())
        high = float(depths.max())
        span = max(1e-6, high - low)
        depth_values = (
            72 + (high - depths) / span * 150
        ).round().astype("u1").tolist()
        red = cells.colors[:, 0].astype("u4")
        green = cells.colors[:, 1].astype("u4") << 8
        blue = cells.colors[:, 2].astype("u4") << 16
        colors = (red | green | blue).tolist()
        char_indexes = cells.char_indexes.tolist()
        alphas = cells.alphas.tolist()
        for index, x in enumerate(xs):
            g.put_authored(
                x,
                ys[index],
                cells.glyph_chars[char_indexes[index]],
                colors[index],
                depth_values[index],
                alphas[index],
                0,
            )
        g.text(3, 2, "ORBIT CAMERA", "6")
        g.text(3, 4, "LEFT DRAG: ROTATE | WHEEL: ZOOM", "7")
        snapshot = self.camera.snapshot()
        g.text(
            3,
            6,
            (
                f"YAW {snapshot['yaw_degrees']:+.1f}  "
                f"PITCH {snapshot['pitch_degrees']:+.1f}  "
                f"DIST {snapshot['distance']:.1f}"
            ),
            "5",
        )

    def handle_pointer(self, action, column, row, now):
        if action == "down" and column is not None:
            self.camera_drag = True
            self.camera_last_cell = (column, row)
            return True
        if (
            action == "move"
            and self.camera_drag
            and column is not None
            and self.camera_last_cell is not None
        ):
            dx = column - self.camera_last_cell[0]
            dy = row - self.camera_last_cell[1]
            self.camera.orbit(-dx * 0.018, dy * 0.014)
            self.camera_last_cell = (column, row)
            return True
        if action == "up":
            was_dragging = self.camera_drag
            self.camera_drag = False
            self.camera_last_cell = None
            return was_dragging
        if action in {"zoom_in", "zoom_out"}:
            self.camera.zoom(1 if action == "zoom_in" else -1)
            return True
        return False


class InteractiveGardenAquarium(SemanticConstructsAquarium):
    """Small live proof of click, holding, feeding, collision and rule state."""

    CARROT_ID = "interactive-carrot"
    RABBIT_ID = "interactive-rabbit"

    def setup(self):
        aquarium_scene.SharkAquarium.setup(self)
        self.fish = []
        self.large = []
        self._enabled = []
        self._next_hero_at = float("inf")
        plan_dir = Path(__file__).with_name("examples") / "semantic-plan"
        self.carrot = semantic_plan.compile_plan(json.loads(
            (plan_dir / "interactive-carrot.json").read_text(encoding="utf-8")
        ))
        rabbit_base = semantic_plan.compile_plan(json.loads(
            (plan_dir / "interactive-rabbit.json").read_text(encoding="utf-8")
        ))
        rabbit_edit = json.loads((
            Path(__file__).with_name("examples")
            / "component-edits"
            / "rabbit-ears-volume.json"
        ).read_text(encoding="utf-8"))
        self.rabbit_edit = model_fidelity.apply_component_edit(
            rabbit_base.entity,
            rabbit_base.document,
            rabbit_edit,
        )
        self.rabbit_fidelity = model_fidelity.audit_model(
            self.rabbit_edit.entity,
            self.rabbit_edit.semantic,
            tier="coarse",
            importance=0.5,
        )
        self.carrot_fidelity = model_fidelity.audit_model(
            self.carrot.entity,
            self.carrot.document,
            tier="coarse",
            importance=0.3,
        )
        rules = interaction_rules.load_rule_set(
            Path(__file__).with_name("examples")
            / "interaction-rules"
            / "carrot-rabbit.json"
        )
        self.interactions = interaction_rules.InteractionWorld(rules)
        carrot_scale = self._fit_scale(
            self.carrot.entity,
            self.cols * 0.16,
            self.rows * 0.42,
            (0, 0, 0),
            self.aspect,
        )
        rabbit_scale = self._fit_scale(
            self.rabbit_edit.entity,
            self.cols * 0.25,
            self.rows * 0.42,
            (0, 0, 0),
            self.aspect,
        )
        self.interactions.register(
            self.carrot.entity,
            self.carrot.document,
            tags=("carrot", "edible", "plant", "pullable"),
            traits={"food_class": "plant"},
            state={"grounded": True, "pulled": False, "consumed": False},
            pose={
                "anchor": [self.cols * 0.28, self.rows * 0.70, 40],
                "rotation": [0, 0, 0],
                "scale": [carrot_scale, carrot_scale, carrot_scale],
            },
        )
        self.interactions.register(
                self.rabbit_edit.entity,
                self.rabbit_edit.semantic,
            tags=("rabbit", "animal", "herbivore"),
            traits={"diet": ["plant"]},
            state={"fed": False},
            pose={
                "anchor": [self.cols * 0.70, self.rows * 0.68, 20],
                "rotation": [0, 0, 0],
                "scale": [rabbit_scale, rabbit_scale, rabbit_scale],
            },
        )
        self._colorref = lru_cache(maxsize=4096)(ascii_model.colorref)
        self.last_cells = set()
        self.last_interaction = ()
        self.contacts = ()
        self.dragging_carrot = False
        self.drag_offset = (0.0, 0.0)
        logging.info(
            "interaction-lab layout grid=%dx%d carrot=%.3f rabbit=%.3f",
            self.cols,
            self.rows,
            carrot_scale,
            rabbit_scale,
        )
        logging.info(
            "interaction-lab fidelity carrot=%s rabbit=%s edit=%r",
            self.carrot_fidelity["passed"],
            self.rabbit_fidelity["passed"],
            self.rabbit_edit.report,
        )

    def _poses(self, timestamp):
        rabbit = self.interactions.get(self.RABBIT_ID)
        carrot_pose = self.interactions.pose_for(self.CARROT_ID)
        if self.interactions.held_id == self.CARROT_ID:
            carrot_pose["anchor"][1] += math.sin(timestamp * 2.4) * 0.2
        rabbit_pose = semantic_composition.sample_actions(
            rabbit.entity,
            rabbit.semantic,
            ["float", "limb-wave", "breathe"],
            timestamp,
            {
                "float": {"amplitude": 0.32, "frequency": 0.38},
                "limb-wave": {
                    "amplitude": 0.28 if rabbit.state.get("fed") else 0.18,
                    "frequency": 1.15 if rabbit.state.get("fed") else 0.62,
                    "phase_step": 0.8,
                },
                "breathe": {"amplitude": 0.012, "frequency": 0.25},
            },
        )
        rabbit_base = self.interactions.pose_for(self.RABBIT_ID)
        rabbit_pose["anchor"] = [
            rabbit_base["anchor"][0],
            rabbit_base["anchor"][1] + rabbit_pose["anchor"][1],
            rabbit_base["anchor"][2],
        ]
        rabbit_pose["rotation"] = rabbit_base["rotation"]
        rabbit_pose["scale"] = [
            base * animated
            for base, animated in zip(
                rabbit_base["scale"],
                rabbit_pose.get("scale", (1, 1, 1)),
            )
        ]
        if rabbit.state.get("fed"):
            rabbit_pose["anchor"][1] -= 0.35 + abs(
                math.sin(timestamp * 3.0)
            ) * 1.1
            rabbit_pose["anchor"][0] += math.sin(timestamp * 4.0) * 0.35
            rabbit_pose["rotation"][2] += math.sin(timestamp * 2.4) * 0.04
        else:
            rabbit_pose["anchor"][1] -= (
                max(0.0, math.sin(timestamp * 1.1)) ** 8
            ) * 1.25
            rabbit_pose["anchor"][0] += math.sin(timestamp * 0.42) * 0.35
        return {
            self.CARROT_ID: carrot_pose,
            self.RABBIT_ID: rabbit_pose,
        }

    def frame(self, g, timestamp, dt):
        aquarium_scene.SharkAquarium.frame(self, g, timestamp, dt)
        timed = self.interactions.update(timestamp)
        if timed:
            self.last_interaction = timed
            logging.info(
                "interaction timed rules=%s",
                [trace.rule_id for trace in timed],
            )
        visible = [
            actor
            for actor in self.interactions.actors.values()
            if actor.visible
        ]
        entities = tuple(actor.entity for actor in visible)
        poses = self._poses(timestamp)
        render = glyph_vectors.render_frame(
            entities,
            {entity.identifier: poses[entity.identifier] for entity in entities},
            self.cols,
            self.rows,
            cell_aspect=self.aspect,
            ambient=0.78,
            diffuse=0.32,
        )
        self.interactions.observe(render)
        self.contacts = self.interactions.contact_pairs()
        if not getattr(self, "_interaction_bounds_logged", False):
            logging.info(
                "interaction-lab hit bounds carrot=%r rabbit=%r",
                self.interactions.get(self.CARROT_ID).screen_bounds,
                self.interactions.get(self.RABBIT_ID).screen_bounds,
            )
            self._interaction_bounds_logged = True
        self.last_cells = {
            (cell["x"], cell["y"])
            for cell in render["trace"]
        }
        trace = render["trace"]
        if trace:
            depths = [cell["z"] for cell in trace]
            low, high = min(depths), max(depths)
            span = max(1e-6, high - low)
            for cell in trace:
                depth = round(64 + (high - cell["z"]) / span * 150)
                g.put_authored(
                    cell["x"],
                    cell["y"],
                    cell["char"],
                    self._colorref(cell["color"]),
                    depth,
                    cell["alpha"],
                    0,
                )
        carrot = self.interactions.get(self.CARROT_ID)
        rabbit = self.interactions.get(self.RABBIT_ID)
        g.text(3, 2, "NATIVE INTERACTION LAB", "6")
        g.text(
            3,
            8,
            (
                f"RABBIT {self.rabbit_fidelity['tier'].upper()} "
                f"{self.rabbit_fidelity['counts']['glyphs']}G | EAR EDIT: VOLUME"
            ),
            "5",
        )
        if rabbit.state.get("fed"):
            instruction = "BIOLOGICAL RULE: RABBIT FED; CARROT CONSUMED"
        elif self.interactions.held_id == self.CARROT_ID:
            instruction = "DRAG CARROT ONTO RABBIT OR CLICK RABBIT"
        elif carrot.state.get("grounded"):
            instruction = "CLICK OR DRAG CARROT TO PULL IT OUT"
        else:
            instruction = "CLICK RABBIT TO FEED IT"
        g.text(3, 4, instruction, "7")
        if self.last_interaction:
            trace_text = " / ".join(
                f"{trace.domain}:{trace.rule_id}"
                for trace in self.last_interaction
            )
            g.text(3, 6, trace_text, "5")

    def handle_click(self, column, row, now):
        self.last_interaction = self.interactions.click(column, row, now)
        if self.last_interaction:
            logging.info(
                "interaction rules=%s held=%s",
                [trace.rule_id for trace in self.last_interaction],
                self.interactions.held_id,
            )
        if self.interactions.held_id == self.CARROT_ID:
            pose = self.interactions.pose_for(self.CARROT_ID)
            self.dragging_carrot = True
            self.drag_offset = (
                pose["anchor"][0] - column,
                pose["anchor"][1] - row,
            )
        return bool(self.last_interaction)

    def handle_pointer(self, action, column, row, now):
        if action == "tap":
            return (
                self.handle_click(column, row, now)
                if column is not None
                else False
            )
        if action == "down":
            if column is None:
                return False
            hit = self.interactions.hit_test(column, row)
            if hit is None:
                return False
            if hit.entity_id == self.CARROT_ID:
                if self.interactions.held_id != self.CARROT_ID:
                    self.handle_click(column, row, now)
                if self.interactions.held_id == self.CARROT_ID:
                    pose = self.interactions.pose_for(self.CARROT_ID)
                    self.dragging_carrot = True
                    self.drag_offset = (
                        pose["anchor"][0] - column,
                        pose["anchor"][1] - row,
                    )
                    return True
                return False
            if hit.entity_id == self.RABBIT_ID:
                return self.handle_click(column, row, now)
            return False
        if (
            action == "move"
            and column is not None
            and self.dragging_carrot
            and self.interactions.held_id == self.CARROT_ID
        ):
            self.interactions.set_display_anchor(
                self.CARROT_ID,
                column + self.drag_offset[0],
                row + self.drag_offset[1],
            )
            return True
        if action == "up":
            was_dragging = self.dragging_carrot
            self.dragging_carrot = False
            if (
                was_dragging
                and column is not None
                and self.interactions.held_id == self.CARROT_ID
            ):
                rabbit = self.interactions.get(self.RABBIT_ID)
                bounds = rabbit.screen_bounds
                over_rabbit = (
                    bounds is not None
                    and bounds[0] <= column <= bounds[2]
                    and bounds[1] <= row <= bounds[3]
                )
                if over_rabbit:
                    self.last_interaction = self.interactions.dispatch_click(
                        self.RABBIT_ID,
                        now,
                    )
                    if self.last_interaction:
                        logging.info(
                            "interaction drop rules=%s held=%s",
                            [
                                trace.rule_id
                                for trace in self.last_interaction
                            ],
                            self.interactions.held_id,
                        )
                    return bool(self.last_interaction)
            return was_dragging
        return False


class MythicReefAquarium(VectorFishAquarium):
    """Compose wildlife, ruins, machines and magic through one entity contract."""

    WORLD_DEPTH = {
        "sunken-reef-ruin": (24, 42),
        "ancient-demon-seal": (104, 124),
        "abyssal-submersible": (164, 184),
        "escaping-gear-imp": (188, 202),
        "luminous-reef-coral": (12, 30),
        "tide-compass-relic": (74, 92),
    }
    SQUID_SCALE = 0.48

    def setup(self):
        super().setup()
        limits = {"near": 2, "mid": 3, "far": 3}
        kept, counts = [], {depth: 0 for depth in limits}
        for fish in self.fish:
            depth = fish["depth"]
            if counts[depth] < limits[depth]:
                kept.append(fish)
                counts[depth] += 1
        self.fish = kept
        self.large = []
        self.world_objects = world_rules.build_world_objects()
        self.world_by_id = {
            item.entity.identifier: item for item in self.world_objects
        }
        self.world_semantic = {
            item.entity.identifier: item.semantic_document()
            for item in self.world_objects
        }
        self.world_entities = tuple(item.entity for item in self.world_objects)
        self.world_last_cells = set()

    def _world_poses(self, timestamp):
        scale = max(0.58, min(1.18, self.cols / 380))
        ruin_x = self.cols * 0.20
        seal_x = self.cols * 0.73
        seal_y = self.rows - 5
        cruise = timestamp * 0.075
        sub_x = self.cols * (0.55 + 0.34 * math.sin(cruise))
        sub_y = self.rows * (0.38 + 0.055 * math.sin(timestamp * 0.17 + 1.3))
        struggle = math.sin(timestamp * 2.1)
        sub_pose = semantic_composition.sample_actions(
            self.world_by_id["abyssal-submersible"].entity,
            self.world_semantic["abyssal-submersible"],
            ["rotate"],
            timestamp,
            {"rotate": {"rate": 5.4}},
        )
        seal_pose = semantic_composition.sample_actions(
            self.world_by_id["ancient-demon-seal"].entity,
            self.world_semantic["ancient-demon-seal"],
            ["counter-rotate"],
            timestamp,
        )
        imp_pose = semantic_composition.sample_actions(
            self.world_by_id["escaping-gear-imp"].entity,
            self.world_semantic["escaping-gear-imp"],
            ["limb-wave"],
            timestamp,
            {"limb-wave": {"amplitude": 0.55, "frequency": 1.1}},
        )
        coral_pose = semantic_composition.sample_actions(
            self.world_by_id["luminous-reef-coral"].entity,
            self.world_semantic["luminous-reef-coral"],
            ["limb-wave"],
            timestamp,
            {"limb-wave": {"amplitude": 0.16, "frequency": 0.28}},
        )
        compass_pose = semantic_composition.sample_actions(
            self.world_by_id["tide-compass-relic"].entity,
            self.world_semantic["tide-compass-relic"],
            ["rotate"],
            timestamp,
            {"rotate": {"rate": 0.22}},
        )
        return {
            "sunken-reef-ruin": {
                "anchor": (ruin_x, self.rows - 3, 0),
                "rotation": (0, 0, 0),
                "scale": (scale, scale, scale),
            },
            "abyssal-submersible": {
                "anchor": (sub_x, sub_y, 12),
                "rotation": (0.03 * struggle, 0.16 * math.sin(cruise * 1.7), 0),
                "scale": (scale, scale, scale),
                "bones": sub_pose["bones"],
            },
            "ancient-demon-seal": {
                "anchor": (seal_x, seal_y, 0),
                "rotation": (0.20, 0.10, 0),
                "scale": (scale, scale, scale),
                "bones": {
                    **seal_pose["bones"],
                    "core": (0, 0, math.sin(timestamp * 0.9) * 0.14),
                },
            },
            "escaping-gear-imp": {
                "anchor": (seal_x, seal_y - 13 + struggle * 1.4, 18),
                "rotation": (0.03, 0.18 * math.sin(timestamp * 0.43), -0.08 * struggle),
                "scale": (scale * 1.25, scale * 1.25, scale * 1.25),
                "bones": imp_pose["bones"],
            },
            "luminous-reef-coral": {
                "anchor": (self.cols * 0.08, self.rows - 4, 4),
                "rotation": (0.05, -0.12, 0),
                "scale": (scale * 1.15, scale * 1.15, scale * 1.15),
                "bones": coral_pose["bones"],
            },
            "tide-compass-relic": {
                "anchor": (
                    self.cols * 0.39,
                    self.rows * (0.31 + 0.035 * math.sin(timestamp * 0.31)),
                    9,
                ),
                "rotation": (
                    0.32,
                    -0.18 + 0.06 * math.sin(timestamp * 0.2),
                    0.05,
                ),
                "scale": (scale * 0.72, scale * 0.72, scale * 0.72),
                "bones": compass_pose["bones"],
            },
        }

    def frame(self, g, timestamp, dt):
        super().frame(g, timestamp, dt)
        render = glyph_vectors.render_frame(
            self.world_entities,
            self._world_poses(timestamp),
            self.cols,
            self.rows,
            cell_aspect=self.aspect,
            ambient=0.72,
            diffuse=0.28,
        )
        self.world_last_cells = set()
        for cell in render["trace"]:
            identifier = cell["entity"]
            low, high = self.WORLD_DEPTH[identifier]
            local_z = min(1.0, max(0.0, (cell["z"] + 4.0) / 8.0))
            depth = round(low + local_z * (high - low))
            g.put_authored(
                cell["x"],
                cell["y"],
                cell["char"],
                ascii_model.colorref(cell["color"]),
                depth,
                cell["alpha"],
                0,
            )
            self.world_last_cells.add((cell["x"], cell["y"]))
