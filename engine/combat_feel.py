"""Universal Combat Feel (Hitstop, Distance-Attenuated Camera Shake, 3D Floating Text)
and Physical 3D Projectiles (Building-Piercing Flight & Mid-Air Beam Clashes).

Completely scene- and franchise-agnostic: works identically for Gojo, Sukuna, Mahoraga,
Merlin, and custom bosses using the common AI path.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import scene_destruction


@dataclass
class FloatingText:
    position: list[float]        # [x, y, z] in 3D world space
    text: str
    color: str
    remaining: float
    duration: float
    rise_speed: float = 3.2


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


def _sphere_contact(start, end, center, radius):
    """First contact fraction along a swept sphere, or None."""
    rel = tuple(a - b for a, b in zip(start, center))
    delta = tuple(b - a for a, b in zip(start, end))
    c = sum(v * v for v in rel) - radius * radius
    if c <= 0:
        return 0.0
    a = sum(v * v for v in delta)
    b = sum(x * v for x, v in zip(rel, delta))
    disc = b * b - a * c
    if a < 1e-12 or b >= 0 or disc < 0:
        return None
    t = (-b - math.sqrt(disc)) / a
    return t if 0.0 <= t <= 1.0 else None


def _point_at(start, end, t):
    return tuple(a + (b - a) * t for a, b in zip(start, end))


class CombatFeelEngine:
    """Universal hitstop, screen shake, 3D floating combat callouts, and physical projectiles."""

    def __init__(self):
        self.hitstop_remaining: float = 0.0
        self.shake_intensity: float = 0.0
        self.shake_remaining: float = 0.0
        self.shake_phase: float = 0.0
        self.floating_texts: list[FloatingText] = []
        self.projectiles: list[CombatProjectile] = []
        self._seq: int = 0
        self.clash_events: list[str] = []

    def reset(self):
        self.hitstop_remaining = 0.0
        self.shake_intensity = 0.0
        self.shake_remaining = 0.0
        self.shake_phase = 0.0
        self.floating_texts.clear()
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
        impact = getattr(getattr(game, "collision", None), "projectile_impact", None)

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

            # Resolve against actual prop height, not the walking collision map.
            t = impact(proj.trail[-1], proj.position, proj.radius) if impact is not None else None
            if t is not None:
                contact = _point_at(proj.trail[-1], proj.position, t)
                lp = proj._last_pierce_pos
                if lp is None or math.hypot(contact[0] - lp[0], contact[2] - lp[1]) >= 3.2:
                    proj._last_pierce_pos = (contact[0], contact[2])
                    pierce_r = max(3.6, proj.dest_radius * 0.72)
                    scene_destruction.destroy(game, proj.dest_mode, contact, pierce_r, strength=proj.strength)
                    self.trigger_shake(0.55, 0.22, origin=contact, cam_pos=cam_pos)
                    events.append(f"pierce:{proj.skill_name}")
                    proj.pierce_budget -= 1
                    if not proj.pierce_buildings or proj.pierce_budget <= 0:
                        self.spawn_text(contact, "IMPACT!", proj.color, duration=0.8)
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
                relative_start = tuple(a - b for a, b in zip(p1.trail[-1], p2.trail[-1]))
                relative_end = tuple(a - b for a, b in zip(p1.position, p2.position))
                contact = _sphere_contact(relative_start, relative_end, (0.0, 0.0, 0.0), p1.radius + p2.radius + 1.8)
                if contact is not None:
                    x1 = _point_at(p1.trail[-1], p1.position, contact)
                    x2 = _point_at(p2.trail[-1], p2.position, contact)
                    mid = tuple((a + b) * 0.5 for a, b in zip(x1, x2))
                    ratio = p1.power / max(1e-9, p2.power)
                    scene_destruction.destroy(game, "blast", mid, max(p1.dest_radius, p2.dest_radius) * 1.15, strength=1.55)
                    self.trigger_hitstop(0.09)
                    self.trigger_shake(1.15, 0.40, origin=mid, cam_pos=cam_pos)
                    if 1.0 / 1.55 <= ratio <= 1.55:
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
                    if len(self.clash_events) >= 32:
                        self.clash_events.pop(0)
                    self.clash_events.append(msg)
                    events.append(f"beam_clash:{p1.skill_name}:{p2.skill_name}")
                    if hasattr(game, "_set_message"):
                        game._set_message(msg)
                    if p1.identifier in dead_ids:
                        break

        # 3) Actor Direct Hit Detection
        for proj in self.projectiles:
            if proj.identifier in dead_ids:
                continue
            attacker = by_id.get(proj.owner_id)
            first = None
            for target in actors:
                if target.identifier == proj.owner_id or not target.alive or not getattr(target, "roster_visible", True):
                    continue
                if not boss_ai.are_factions_hostile(proj.faction, getattr(target, "faction", "hostile")):
                    continue
                center = boss_ai._actor_pos(target)
                hit_r = proj.radius + 3.2 * float(getattr(target, "size", 1.0))
                contact = _sphere_contact(proj.trail[-1], proj.position, center, hit_r)
                if contact is not None and (first is None or (contact, target.identifier) < first[:2]):
                    first = (contact, target.identifier, target)
            if first is not None:
                contact, _, target = first
                if attacker is not None:
                    prof = boss_ai.resolve_profile(attacker)
                    boss_ai._apply_damage_to_actor(
                        game, attacker, target, proj.skill_name, prof, projectile_power=proj.power,
                    )
                else:
                    point = _point_at(proj.trail[-1], proj.position, contact)
                    scene_destruction.destroy(game, proj.dest_mode, point, proj.dest_radius, strength=proj.strength)
                dead_ids.add(proj.identifier)
                events.append(f"proj_hit:{proj.skill_name}:{target.identifier}")

        self.projectiles = [p for p in self.projectiles if p.identifier not in dead_ids]
        return events

    def draw(self, game):
        """Render active 3D projectiles + glowing trails and 3D floating combat callouts."""
        grid = getattr(game, "grid", None)
        proj_fn = getattr(game, "_project_world", None)
        if grid is None or proj_fn is None:
            return
        cols, rows = int(game.columns), int(game.rows)

        # Draw projectiles & trails
        for p in self.projectiles:
            for ti, tpos in enumerate(p.trail):
                sc = proj_fn(tpos)
                if sc is not None:
                    cx, cy = int(sc[0]), int(sc[1])
                    if 0 <= cx < cols and 0 <= cy < rows:
                        grid.put(cx, cy, "." if ti < 3 else "*", p.color)
            sc = proj_fn(tuple(p.position))
            if sc is not None:
                cx, cy = int(sc[0]), int(sc[1])
                rad_px = 2 if p.radius >= 2.2 else 1
                for dy in range(-rad_px, rad_px + 1):
                    for dx in range(-rad_px, rad_px + 1):
                        if dx * dx + dy * dy <= rad_px * rad_px + 1:
                            xx, yy = cx + dx, cy + dy
                            if 0 <= xx < cols and 0 <= yy < rows:
                                grid.put(xx, yy, p.glyph if (dx == 0 and dy == 0) else "#", p.color)

        # Draw 3D floating combat texts
        for ft in self.floating_texts:
            sc = proj_fn(tuple(ft.position))
            if sc is not None:
                cx, cy = int(sc[0]) - len(ft.text) // 2, int(sc[1])
                if 1 <= cy < rows - 2:
                    cx = max(1, min(cols - len(ft.text) - 1, cx))
                    grid.text(cx, cy, ft.text[: max(0, cols - 2)], ft.color)
