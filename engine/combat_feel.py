"""Universal Combat Feel (Hitstop, Distance-Attenuated Camera Shake, 3D Floating Text)
and Physical 3D Projectiles (Building-Piercing Flight & Mid-Air Beam Clashes).

Completely scene- and franchise-agnostic: works identically for Gojo, Sukuna, Mahoraga,
Merlin, custom BossBlueprints, external .obj/.glb Bosses, and player skills on any map.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

import scene_destruction
from skill_runtime import _CONTRAST_ACCENTS, _CONTRAST_BACKINGS, _paint_backing
import sound_fx


@dataclass
class FloatingText:
    position: list[float]        # [x, y, z] in 3D world space
    text: str
    color: str
    remaining: float
    duration: float
    rise_speed: float = 3.2


@dataclass
class Afterimage:
    position: list[float]
    height: float
    color: str
    remaining: float = 0.24
    duration: float = 0.24


@dataclass
class CombatProjectile:
    identifier: str
    owner_id: str
    faction: str
    skill_name: str
    position: list[float]        # [x, y, z]
    velocity: list[float]        # [vx, vy, vz]
    radius: float
    power: float                 # Used to resolve mid-air Beam Clashes
    dest_mode: str               # "erase" | "blast" | "shred" | "uproot"
    dest_radius: float
    strength: float
    color: str
    glyph: str
    remaining: float
    pierce_buildings: bool = True
    pierce_budget: int = 3       # How many buildings it can bore through before detonating
    trail: list[tuple[float, float, float]] = field(default_factory=list)
    _last_pierce_pos: tuple[float, float] | None = None


PROJECTILE_VISUALS = {
    "hollow_purple":       ("#d68cff", "@", 2.4, 58.0, True,  5),
    "unlimited_purple":    ("#e8a8ff", "@", 3.2, 52.0, True,  6),
    "reversal_red":        ("#ff5252", "O", 1.8, 64.0, True,  3),
    "lapse_blue":          ("#48c6ff", "O", 2.0, 48.0, True,  2),
    "dismantle":           ("#ff7888", "/", 1.5, 76.0, True,  2),
    "world_cutting_slash": ("#ffffff", "=", 2.6, 86.0, True,  6),
    "fuga_flame":          ("#ff9b38", "*", 2.4, 56.0, False, 1),
    "starfall_meteor":     ("#ffaa44", "@", 2.5, 50.0, False, 1),
    "agito_nue_lightning": ("#72eeff", "Z", 1.7, 72.0, True,  2),
    "black_hole":          ("#9b6bff", "@", 2.3, 40.0, True,  3),
}


class CombatFeelEngine:
    """Universal hitstop, screen shake, 3D floating combat callouts, and physical projectiles."""

    def __init__(self):
        self.hitstop_remaining: float = 0.0
        self.shake_intensity: float = 0.0
        self.shake_remaining: float = 0.0
        self.shake_phase: float = 0.0
        self.floating_texts: list[FloatingText] = []
        self.afterimages: list[Afterimage] = []
        self.projectiles: list[CombatProjectile] = []
        self._seq: int = 0
        self.clash_events: list[str] = []

    def reset(self):
        self.hitstop_remaining = 0.0
        self.shake_intensity = 0.0
        self.shake_remaining = 0.0
        self.floating_texts.clear()
        self.afterimages.clear()
        self.projectiles.clear()
        self.clash_events.clear()

    # ------------------------------------------------------------------
    # 1. Hitstop, Screen Shake & 3D Floating Text
    # ------------------------------------------------------------------

    def trigger_hitstop(self, duration: float):
        self.hitstop_remaining = max(self.hitstop_remaining, min(0.16, float(duration)))

    def trigger_shake(self, intensity: float, duration: float = 0.28, *, origin=None, cam_pos=None):
        scale = 1.0
        if origin is not None and cam_pos is not None:
            dist = math.hypot(float(origin[0]) - float(cam_pos[0]), float(origin[2]) - float(cam_pos[2]))
            scale = max(0.18, min(1.0, 1.0 - dist / 95.0))
        eff = float(intensity) * scale
        if eff > self.shake_intensity or self.shake_remaining <= 0.02:
            self.shake_intensity = min(1.6, max(self.shake_intensity, eff))
            self.shake_remaining = max(self.shake_remaining, float(duration))

    def spawn_text(self, position, text: str, color: str = "#ffe896", duration: float = 1.15, rise_speed: float = 3.2):
        if len(self.floating_texts) >= 36:
            self.floating_texts.pop(0)
        self.floating_texts.append(
            FloatingText(
                position=[float(position[0]), float(position[1]), float(position[2])],
                text=str(text),
                color=str(color),
                remaining=float(duration),
                duration=float(duration),
                rise_speed=float(rise_speed),
            )
        )

    def spawn_afterimage(self, position, *, height: float = 12.0, color: str = "#75e8ff", duration: float = 0.24):
        if len(self.afterimages) >= 18:
            self.afterimages.pop(0)
        self.afterimages.append(
            Afterimage(
                position=[float(position[0]), float(position[1]), float(position[2])],
                height=max(1.0, float(height)),
                color=str(color),
                remaining=float(duration),
                duration=float(duration),
            )
        )

    def current_camera_shake_offset(self) -> tuple[float, float, float]:
        if self.shake_remaining <= 0.0 or self.shake_intensity <= 1e-4:
            return (0.0, 0.0, 0.0)
        amp = self.shake_intensity * min(1.0, self.shake_remaining / 0.25)
        ox = math.sin(self.shake_phase * 53.0) * amp * 0.45
        oy = math.cos(self.shake_phase * 67.0) * amp * 0.55
        oz = math.sin(self.shake_phase * 41.0 + 1.2) * amp * 0.30
        return (ox, oy, oz)

    # ------------------------------------------------------------------
    # 2. Physical 3D Projectiles (Building-Piercing & Beam Clashes)
    # ------------------------------------------------------------------

    def spawn_projectile(
        self,
        owner_id: str,
        faction: str,
        skill_name: str,
        origin: tuple[float, float, float],
        target_pos: tuple[float, float, float],
        *,
        power: float,
        dest_mode: str,
        dest_radius: float,
        strength: float,
    ) -> CombatProjectile:
        color, glyph, radius, speed, pierce, budget = PROJECTILE_VISUALS.get(
            skill_name, ("#ffdd77", "*", 1.6, 58.0, True, 2)
        )
        dx = float(target_pos[0]) - float(origin[0])
        dy = float(target_pos[1]) - float(origin[1])
        dz = float(target_pos[2]) - float(origin[2])
        dist = max(0.25, math.sqrt(dx * dx + dy * dy + dz * dz))
        vx, vy, vz = dx / dist * speed, dy / dist * speed, dz / dist * speed
        self._seq += 1
        proj = CombatProjectile(
            identifier=f"proj-{self._seq}",
            owner_id=owner_id,
            faction=faction,
            skill_name=skill_name,
            position=[float(origin[0]), float(origin[1]), float(origin[2])],
            velocity=[vx, vy, vz],
            radius=radius,
            power=float(power),
            dest_mode=dest_mode,
            dest_radius=float(dest_radius),
            strength=float(strength),
            color=color,
            glyph=glyph,
            remaining=max(1.2, min(3.2, (dist + 28.0) / max(10.0, speed))),
            pierce_buildings=pierce,
            pierce_budget=budget,
        )
        if len(self.projectiles) >= 24:
            self.projectiles.pop(0)
        self.projectiles.append(proj)
        return proj

    def step_feel_timers(self, dt: float) -> bool:
        """Advance hitstop, shake, and floating text. Returns True if combat simulation is in hitstop freeze."""
        self.shake_phase += dt
        if self.shake_remaining > 0.0:
            self.shake_remaining = max(0.0, self.shake_remaining - dt)
            if self.shake_remaining <= 0.0:
                self.shake_intensity = 0.0

        kept_txt = []
        for ft in self.floating_texts:
            ft.remaining -= dt
            ft.position[1] += ft.rise_speed * dt
            if ft.remaining > 0.0:
                kept_txt.append(ft)
        self.floating_texts = kept_txt

        kept_ghosts = []
        for ghost in self.afterimages:
            ghost.remaining -= dt
            if ghost.remaining > 0.0:
                kept_ghosts.append(ghost)
        self.afterimages = kept_ghosts

        if self.hitstop_remaining > 0.0:
            self.hitstop_remaining = max(0.0, self.hitstop_remaining - dt)
            return self.hitstop_remaining > 0.0
        return False

    def step_projectiles(self, game, dt: float) -> list[str]:
        """Advance all 3D projectiles: mid-air beam clashes, building piercing, and actor impacts."""
        if not self.projectiles or dt <= 0.0:
            return []
        import boss_ai

        events: list[str] = []
        actors = list(game.roster.actors.values()) if (game is not None and hasattr(game, "roster")) else []
        by_id = {a.identifier: a for a in actors}
        cam_pos = getattr(getattr(game, "camera", None), "position", None)
        collision = getattr(game, "collision", None)

        # 1) Advance flight & record trail + building piercing!
        dead_ids: set[str] = set()
        for proj in self.projectiles:
            proj.remaining -= dt
            if proj.remaining <= 0.0:
                dead_ids.add(proj.identifier)
                continue
            proj.trail.append((proj.position[0], proj.position[1], proj.position[2]))
            if len(proj.trail) > 6:
                proj.trail.pop(0)
            proj.position[0] += proj.velocity[0] * dt
            proj.position[1] += proj.velocity[1] * dt
            proj.position[2] += proj.velocity[2] * dt

            # Check building/skyscraper piercing along flight path!
            if collision is not None and collision.blocked(proj.position[0], proj.position[2]):
                lp = proj._last_pierce_pos
                if lp is None or math.hypot(proj.position[0] - lp[0], proj.position[2] - lp[1]) >= 3.2:
                    proj._last_pierce_pos = (proj.position[0], proj.position[2])
                    pierce_r = max(3.6, proj.dest_radius * 0.72)
                    scene_destruction.destroy(
                        game, proj.dest_mode, tuple(proj.position), pierce_r, strength=proj.strength
                    )
                    self.trigger_shake(0.55, 0.22, origin=proj.position, cam_pos=cam_pos)
                    events.append(f"pierce:{proj.skill_name}")
                    proj.pierce_budget -= 1
                    if not proj.pierce_buildings or proj.pierce_budget <= 0:
                        self.spawn_text(proj.position, "IMPACT!", proj.color, duration=0.8)
                        dead_ids.add(proj.identifier)

        # 2) Mid-air Projectile-vs-Projectile Beam Clashes!
        n_p = len(self.projectiles)
        for i in range(n_p):
            p1 = self.projectiles[i]
            if p1.identifier in dead_ids:
                continue
            for j in range(i + 1, n_p):
                p2 = self.projectiles[j]
                if p2.identifier in dead_ids:
                    continue
                if not boss_ai.are_factions_hostile(p1.faction, p2.faction):
                    continue
                dist = math.sqrt(
                    (p1.position[0] - p2.position[0]) ** 2
                    + (p1.position[1] - p2.position[1]) ** 2
                    + (p1.position[2] - p2.position[2]) ** 2
                )
                if dist <= (p1.radius + p2.radius + 1.8):
                    mid = (
                        (p1.position[0] + p2.position[0]) * 0.5,
                        (p1.position[1] + p2.position[1]) * 0.5,
                        (p1.position[2] + p2.position[2]) * 0.5,
                    )
                    ratio = p1.power / max(1.0, p2.power)
                    scene_destruction.destroy(game, "blast", mid, max(p1.dest_radius, p2.dest_radius) * 1.15, strength=1.55)
                    self.trigger_hitstop(0.09)
                    sound_fx.play("black_flash")
                    self.trigger_shake(1.15, 0.40, origin=mid, cam_pos=cam_pos)
                    if 0.65 <= ratio <= 1.55:
                        dead_ids.add(p1.identifier)
                        dead_ids.add(p2.identifier)
                        self.spawn_text(mid, "BEAM CLASH!!", "#ffffff", duration=1.35)
                        msg = f"BEAM CLASH! {p1.skill_name} 与 {p2.skill_name} 半空对波引爆！"
                    elif ratio > 1.55:
                        dead_ids.add(p2.identifier)
                        p1.power *= 0.72
                        self.spawn_text(mid, f"{p1.skill_name.upper()} OVERWHELMS!", p1.color, duration=1.25)
                        msg = f"{p1.skill_name} 碾压击溃了 {p2.skill_name}！"
                    else:
                        dead_ids.add(p1.identifier)
                        p2.power *= 0.72
                        self.spawn_text(mid, f"{p2.skill_name.upper()} OVERWHELMS!", p2.color, duration=1.25)
                        msg = f"{p2.skill_name} 碾压击溃了 {p1.skill_name}！"
                    self.clash_events.append(msg)
                    events.append(f"beam_clash:{p1.skill_name}:{p2.skill_name}")
                    if hasattr(game, "_set_message"):
                        game._set_message(msg)

        # 3) Actor Direct Hit Detection
        for proj in self.projectiles:
            if proj.identifier in dead_ids:
                continue
            attacker = by_id.get(proj.owner_id)
            for target in actors:
                if target.identifier == proj.owner_id or not target.alive:
                    continue
                if not boss_ai.are_factions_hostile(proj.faction, getattr(target, "faction", "hostile")):
                    continue
                tx, ty, tz = boss_ai._actor_pos(target)
                hit_r = proj.radius + 3.2 * float(getattr(target, "size", 1.0))
                if math.hypot(proj.position[0] - tx, proj.position[2] - tz) <= hit_r:
                    if attacker is not None:
                        prof = boss_ai.resolve_profile(attacker)
                        boss_ai._resolve_skill_hit(game, attacker, target, proj.skill_name, prof)
                    dead_ids.add(proj.identifier)
                    events.append(f"proj_hit:{proj.skill_name}:{target.identifier}")
                    break

        self.projectiles = [p for p in self.projectiles if p.identifier not in dead_ids]
        return events

    def draw(self, game):
        """Composite crisp blade arcs, projectile cores and legible hit callouts."""
        grid = getattr(game, "grid", None)
        proj_fn = getattr(game, "_project_world", None)
        if grid is None or proj_fn is None:
            return
        cols, rows = int(game.columns), int(game.rows)

        _finish_slash_arcs(game)
        # One pass per projectile keeps its white core on top of its own trail.
        for p in self.projectiles:
            _draw_projectile(grid, proj_fn, p)

        # Sparse vertical ghost strokes make Wave2 dodges readable without flooding the grid.
        for ghost in self.afterimages:
            x, y, z = ghost.position
            base = proj_fn((x, y, z))
            top = proj_fn((x, y + ghost.height, z))
            if base is None or top is None:
                continue
            bx, by, _ = base
            tx, ty, _ = top
            steps = max(3, min(18, int(abs(ty - by))))
            for index, ratio in enumerate(np.linspace(0.0, 1.0, steps)):
                gx = int(round(bx + (tx - bx) * ratio))
                gy = int(round(by + (ty - by) * ratio))
                if not (0 <= gx < cols and 0 <= gy < rows):
                    continue
                for offset, glyph in ((-1, ":"), (0, "|"), (1, ":")):
                    hx = gx + offset
                    if 0 <= hx < cols:
                        grid.put(hx, gy, glyph if index % 2 == 0 else ":", ghost.color)

        # Draw 3D floating combat texts
        for ft in self.floating_texts:
            sc = proj_fn(tuple(ft.position))
            if sc is not None:
                cx, cy = int(sc[0]) - len(ft.text) // 2, int(sc[1])
                if 1 <= cy < rows - 2:
                    cx = max(1, min(cols - len(ft.text) - 1, cx))
                    label = ft.text[: max(0, cols - 2)]
                    _label_backing(grid, cx, cy, len(label))
                    grid.text(cx, cy, label, ft.color)


def _label_backing(grid, x, y, width):
    if width > 0:
        start = y * grid.cols + x
        _paint_backing(grid, np.arange(start, start + width), grid._resolve_color("#080d18"))


def _draw_projectile(grid, project, projectile):
    head = project(tuple(projectile.position))
    if head is None:
        return
    px, py, _ = head
    # Use one directional streak even when the simulation stores many samples.
    previous = next((point for point in (project(pos) for pos in projectile.trail[-7:])
                     if point is not None), None)
    if previous is None or math.hypot(px - previous[0], py - previous[1]) < 0.5:
        previous = project(tuple(p - v * 0.08 for p, v in zip(projectile.position, projectile.velocity)))
    dx, dy = (px - previous[0], py - previous[1]) if previous is not None else (0.0, 0.0)
    length = math.hypot(dx, dy)
    ux, uy = (dx / length, dy / length) if length >= 0.5 else (0.96, -0.28)
    sid = projectile.skill_name
    accent = _CONTRAST_ACCENTS.get(sid, projectile.color)
    cells = {}

    def add(x, y, glyph, color):
        ix, iy = round(x), round(y)
        if 0 <= ix < grid.cols and 0 <= iy < grid.rows:
            cells[iy * grid.cols + ix] = (glyph, color)

    streak = min(24, math.ceil(length))
    trail_char = "-" if abs(ux) > abs(uy) * 2 else ("\\" if ux * uy >= 0 else "/")
    for step in range(streak, 0, -1):
        add(px - ux * step, py - uy * step, trail_char, accent)
    if sid in ("world_cutting_slash", "dismantle", "cleave"):
        # Draw a tapered crescent perpendicular to the direction of travel.
        span = 6 if sid == "world_cutting_slash" else 3
        for lateral in np.linspace(-span, span, 4 * span + 1):
            bow = 2.0 * (1.0 - (lateral / span) ** 2)
            x = px - uy * lateral + ux * bow
            y = py + ux * lateral + uy * bow
            hot = abs(lateral) < span * 0.6
            add(x, y, "%" if hot else "/", "#ffffff" if hot else accent)
        add(px, py, "*", "#ffffff")
    else:
        radius = 2 if projectile.radius >= 2.2 else 1
        for ox in range(-radius, radius + 1):
            for oy in (-1, 0, 1):
                if abs(ox) + abs(oy) <= radius:
                    add(px + ox, py + oy, "#", accent)
        add(px, py, "@", "#ffffff")
    if cells:
        backing = grid._resolve_color(_CONTRAST_BACKINGS.get(sid, "#080d18"))
        _paint_backing(grid, np.fromiter(cells, dtype=np.intp), backing)
        for cell, (glyph, color) in cells.items():
            grid.put(cell % grid.cols, cell // grid.cols, glyph, color)


def _finish_slash_arcs(game):
    """Keep the authored blade path and replace its faint duplicate strokes."""
    slash = getattr(game, "slash_system", None)
    if not getattr(slash, "curves", ()) and not getattr(game, "pending_time_slashes", ()):
        return
    grid = game.grid
    if not hasattr(grid, "_bg_colors"):
        return
    colors = np.frombuffer(grid._colors, dtype="<u4")
    chars = np.frombuffer(grid._chars, dtype=f"<u{grid._chars.itemsize}")
    alpha = np.frombuffer(grid._alpha, dtype=np.uint8)
    resolve = grid._resolve_color
    palettes = (
        (("#684225", "#b66a31"), ("#ffc35c", "#fffdf2", "#fff0a8"), "#ffe066"),
        (("#163f48", "#247d88"), ("#55dfe4", "#d0ffff", "#87fbff"), "#00f5ff"),
    )
    for faint, bright, accent in palettes:
        dim = (alpha > 0) & np.isin(colors, [resolve(color) for color in faint])
        alpha[dim] = 0
        core = np.flatnonzero((alpha > 0) & np.isin(colors, [resolve(color) for color in bright]))
        if not len(core):
            continue
        stroke = chars[core]
        white = colors[core] == resolve(bright[1])
        _paint_backing(grid, core, resolve("#080d18"))
        chars[core] = np.where(white & (stroke == ord("=")), ord("#"), stroke)
        colors[core] = np.where(white, resolve("#ffffff"), resolve(accent))
        alpha[core] = 255


# ---------------------------------------------------------------------------
# 3. Universal Procedural Limb & Body Combat Animation (Zero Extra Voxels!)
# ---------------------------------------------------------------------------

def _classify_anim_zone(part_name: str) -> str:
    low = str(part_name or "").lower()
    if any(k in low for k in ("wheel", "halo", "aura", "orb", "ring")):
        return "aura"
    if any(k in low for k in ("wing", "feather")):
        return "wing"
    if any(k in low for k in ("arm", "hand", "blade", "sword", "claw", "staff", "weapon")):
        return "arm"
    if any(k in low for k in ("head", "hair", "crown", "antler", "horn", "face")):
        return "head"
    if any(k in low for k in ("leg", "shin", "foot", "pants", "hakama", "tail")):
        return "leg"
    return "torso"


def step_actor_animations(game, dt: float, elapsed: float):
    """Apply crisp, reversible per-part procedural combat poses (breathe, wind-up, strike lunge, hit recoil, stride)."""
    rasterizer = getattr(game, "rasterizer", None)
    roster = getattr(game, "roster", None)
    if rasterizer is None or roster is None or dt <= 0.0:
        return

    n_off = len(rasterizer.offsets)
    actors = list(roster.actors.values())
    by_id = {a.identifier: a for a in actors}

    for actor in actors:
        if not actor.part_glyphs:
            continue
        # Decay short pose timers
        actor._strike_timer = max(0.0, float(getattr(actor, "_strike_timer", 0.0)) - dt)
        actor._recoil_timer = max(0.0, float(getattr(actor, "_recoil_timer", 0.0)) - dt)

        # Undo previous frame's animation delta so anchor movement & cut_offsets NEVER drift!
        prev_deltas: dict[str, tuple[float, float, float]] = getattr(actor, "_anim_prev_deltas", None) or {}
        if prev_deltas:
            for pname, (pdx, pdy, pdz) in prev_deltas.items():
                idxs = actor.part_glyphs.get(pname)
                if idxs and (abs(pdx) > 1e-5 or abs(pdy) > 1e-5 or abs(pdz) > 1e-5):
                    arr = np.asarray(idxs, dtype=np.intp)
                    arr = arr[arr < n_off]
                    if len(arr):
                        rasterizer.offsets[arr, 0] -= pdx
                        rasterizer.offsets[arr, 1] -= pdy
                        rasterizer.offsets[arr, 2] -= pdz
        actor._anim_prev_deltas = {}

        if not actor.alive or not getattr(actor, "roster_visible", True):
            continue

        # Determine facing vector toward current target (defaults to +Z)
        fx, fz = 0.0, 1.0
        tid = getattr(actor, "ai_target_id", "")
        if tid and tid in by_id:
            tx, tz = by_id[tid].anchor
            ax, az = actor.anchor
            d = math.hypot(tx - ax, tz - az)
            if d > 0.1:
                fx, fz = (tx - ax) / d, (tz - az) / d

        tele = float(getattr(actor, "ai_telegraph", 0.0))
        strike = float(getattr(actor, "_strike_timer", 0.0))
        recoil = float(getattr(actor, "_recoil_timer", 0.0))
        h_scale = max(1.15, float(getattr(actor, "center_height", 6.5)) / 4.2)
        phase = elapsed * 3.8 + (hash(actor.identifier) % 13) * 0.45
        breathe = math.sin(phase) * 0.48 * h_scale
        arm_sway = math.sin(phase * 1.35) * 0.62 * h_scale
        stride = math.sin(elapsed * 10.5 + (hash(actor.identifier) % 7)) * 0.58 * h_scale

        new_deltas: dict[str, tuple[float, float, float]] = {}
        for pname, idxs in actor.part_glyphs.items():
            if not idxs or pname in getattr(actor, "severed_parts", ()):
                continue
            zone = _classify_anim_zone(pname)
            dx = dy = dz = 0.0
            side_sign = 1.0 if ("left" in pname.lower() or (hash(pname) & 1)) else -1.0

            # 1) Bold rhythmic battle stance breathing, arm guard sway & aura hover
            if zone in ("torso", "head"):
                dy += breathe
            elif zone == "arm":
                dy += breathe * 0.8 + arm_sway * side_sign * 0.55
                dx += fx * arm_sway * side_sign * 0.45
                dz += fz * arm_sway * side_sign * 0.45
            elif zone == "aura":
                dy += math.sin(phase * 2.0) * 0.72 * h_scale
            elif zone == "wing":
                dy += math.sin(phase * 2.4) * 0.95 * h_scale
            elif zone == "leg":
                dy += max(0.0, stride * side_sign)
                dx += fx * stride * side_sign * 0.45
                dz += fz * stride * side_sign * 0.45

            # 2) Telegraph Wind-Up: arms shoot up high overhead & pull back!
            if tele > 0.0:
                w = min(1.0, tele / 0.35)
                if zone == "arm":
                    dy += 2.15 * h_scale * w
                    dx -= fx * 1.15 * h_scale * w
                    dz -= fz * 1.15 * h_scale * w
                elif zone in ("torso", "head"):
                    dx -= fx * 0.70 * h_scale * w
                    dz -= fz * 0.70 * h_scale * w
                elif zone == "aura":
                    dy += 1.10 * h_scale * w

            # 3) Strike Follow-Through Lunge: body & arms snap forward aggressively!
            if strike > 0.0:
                s = min(1.0, strike / 0.28)
                if zone == "arm":
                    dx += fx * 2.80 * h_scale * s
                    dz += fz * 2.80 * h_scale * s
                    dy -= 0.95 * h_scale * s
                elif zone in ("torso", "head"):
                    dx += fx * 1.45 * h_scale * s
                    dz += fz * 1.45 * h_scale * s

            # 4) Hit Recoil Flinch: head & torso snap back with crisp impact jitter!
            if recoil > 0.0:
                r = min(1.0, recoil / 0.22)
                jitter = math.sin(elapsed * 65.0) * 0.42 * h_scale * r
                if zone in ("head", "torso", "arm"):
                    dx += (-fx * 1.55 * h_scale + jitter) * r
                    dz += (-fz * 1.55 * h_scale - jitter) * r
                    dy += 0.35 * h_scale * r

            if abs(dx) > 1e-4 or abs(dy) > 1e-4 or abs(dz) > 1e-4:
                arr = np.asarray(idxs, dtype=np.intp)
                arr = arr[arr < n_off]
                if len(arr):
                    rasterizer.offsets[arr, 0] += dx
                    rasterizer.offsets[arr, 1] += dy
                    rasterizer.offsets[arr, 2] += dz
                    new_deltas[pname] = (dx, dy, dz)

        actor._anim_prev_deltas = new_deltas


# ---------------------------------------------------------------------------
# 4. Fighting-Game Top VS Health Bars (with Delayed Damage Trail) + 3D Overhead Bars
# ---------------------------------------------------------------------------

def _actor_status_tag(actor) -> str:
    tags = []
    if actor.preset == "gojo_satoru":
        tags.append("INFINITY")
    if float(getattr(actor, "domain_burnout", 0.0)) > 0.0:
        tags.append("BURNOUT")
    if actor.preset == "mahoraga":
        if actor.adaptation_immune:
            tags.append(f"IMMUNE:{len(actor.adaptation_immune)}")
        elif actor.adaptation_stacks:
            top = max(actor.adaptation_stacks.values())
            tags.append(f"WHEEL {top}/4")
    if actor.preset == "merged_beast_agito":
        tags.append("RCT")
    if float(getattr(actor, "time_lock_remaining", 0.0)) > 0.0:
        tags.append("STUN")
    return f" [{' '.join(tags)}]" if tags else ""


def _build_bar_segments(hp: float, trail_hp: float, max_hp: float, width: int) -> tuple[str, str, str]:
    m = max(1.0, float(max_hp))
    fill_n = max(0, min(width, int(round((max(0.0, hp) / m) * width))))
    trail_n = max(fill_n, min(width, int(round((max(hp, trail_hp) / m) * width))))
    return ("█" * fill_n, "▒" * (trail_n - fill_n), "░" * (width - trail_n))


def draw_boss_health_bars(game, dt: float = 0.033):
    """Draw polished fighting-game VS health bars (with damage trail & status badges) + 3D overhead bars."""
    grid = getattr(game, "grid", None)
    roster = getattr(game, "roster", None)
    if grid is None or roster is None:
        return
    cols, rows = int(game.columns), int(game.rows)
    if cols < 48 or rows < 18:
        return

    alive_bosses = [
        a for a in roster.actors.values()
        if a.alive and getattr(a, "roster_visible", True) and a.max_hp >= 300.0
    ]
    if not alive_bosses:
        return

    # Smoothly drain delayed damage trail (`_display_hp`) toward actual `hp`
    for a in alive_bosses:
        dhp = float(getattr(a, "_display_hp", a.hp))
        if dhp < a.hp:
            dhp = a.hp
        elif dhp > a.hp:
            dhp = max(a.hp, dhp - max(60.0, a.max_hp * 0.35) * dt)
        a._display_hp = dhp

    import boss_ai
    duel = boss_ai.active_duel_pair(game)

    # 1) Top Fighting-Game Split VS Health Bars when two opposing Bosses are fighting!
    if duel is not None:
        left_a, right_a = duel
        bar_w = max(12, min(32, (cols - 30) // 2))
        mid_x = cols // 2
        lx = max(2, mid_x - 4 - bar_w)
        rx = min(cols - bar_w - 2, mid_x + 3)
        for y in (2, 3):
            _label_backing(grid, lx, y, rx + bar_w - lx)

        # Left fighter (Team A - Cyan/Ice)
        l_name = f"{left_a.preset.upper()}{_actor_status_tag(left_a)} {left_a.hp:.0f}/{left_a.max_hp:.0f}"
        l_fill, l_trail, l_empty = _build_bar_segments(left_a.hp, getattr(left_a, "_display_hp", left_a.hp), left_a.max_hp, bar_w)
        grid.text(lx, 2, l_name[: mid_x - lx - 3], "#e7faff")
        grid.text(lx, 3, l_fill, "#00f5ff")
        grid.text(lx + len(l_fill), 3, l_trail, "#ffe066")
        grid.text(lx + len(l_fill) + len(l_trail), 3, l_empty, "#263448")

        # Center VS badge
        grid.text(mid_x - 2, 3, " VS ", "#ffffff")

        # Right fighter (Team B - Crimson/Gold)
        r_name = f"{right_a.preset.upper()}{_actor_status_tag(right_a)} {right_a.hp:.0f}/{right_a.max_hp:.0f}"
        r_fill, r_trail, r_empty = _build_bar_segments(right_a.hp, getattr(right_a, "_display_hp", right_a.hp), right_a.max_hp, bar_w)
        grid.text(rx, 2, r_name[: bar_w], "#fff0f5")
        grid.text(rx, 3, r_fill, "#ff2a6d")
        grid.text(rx + len(r_fill), 3, r_trail, "#ffd24d")
        grid.text(rx + len(r_fill) + len(r_trail), 3, r_empty, "#3a222c")

    # 2) Compact 3D Overhead Mini-Bars above every visible Boss / Summon (Mahoraga, Agito, etc.)
    proj_fn = getattr(game, "_project_world", None)
    if proj_fn is None:
        return
    mini_w = 12
    for actor in alive_bosses:
        if duel is not None and (actor is left_a or actor is right_a):
            continue
        ax, az = actor.anchor
        head_y = float(getattr(actor, "base_y", 0.0)) + float(getattr(actor, "center_height", 6.0)) * 2.15 + 1.5
        sc = proj_fn((ax, head_y, az))
        if sc is None:
            continue
        cx, cy = int(sc[0]), int(sc[1])
        if not (6 <= cy < rows - 5 and 8 <= cx < cols - 8):
            continue
        title = f"{actor.preset.split('_')[-1].upper()}{_actor_status_tag(actor)}"
        fill, trail, empty = _build_bar_segments(actor.hp, getattr(actor, "_display_hp", actor.hp), actor.max_hp, mini_w)
        x0 = max(2, min(cols - mini_w - 2, cx - mini_w // 2))
        tx0 = max(2, min(cols - len(title) - 2, cx - len(title) // 2))
        col_main = "#00f5ff" if getattr(actor, "faction", "") == "team_a" else "#ff2a6d"
        title = title[: cols - tx0 - 1]
        _label_backing(grid, tx0, cy - 1, len(title))
        _label_backing(grid, x0, cy, mini_w)
        grid.text(tx0, cy - 1, title, "#ffffff")
        grid.text(x0, cy, fill, col_main)
        grid.text(x0 + len(fill), cy, trail, "#ffe066")
        grid.text(x0 + len(fill) + len(trail), cy, empty, "#2a3040")
