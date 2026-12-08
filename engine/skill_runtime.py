"""Decoupled runtime for vector fields, domains, blueprint dispatch, and environment destruction."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

import skill_composition


_PROTECTED_ENV_PARTS = frozenset({"ground", "water", "river", "road", "path", "arena-floor"})
MAX_ACTIVE_DEBRIS_CHUNKS = 6
MAX_DEBRIS_PER_CAST = 260
MAX_CELL_SCAN_SPAN = 3


@dataclass
class VectorImpulseField:
    kind: str
    skill_id: str
    center: tuple[float, float, float]
    direction: tuple[float, float, float] = (0.0, 0.0, -1.0)
    remaining: float = 1.4
    duration: float = 1.4
    radius: float = 12.0
    strength: float = 1.0
    power_multiplier: float = 1.0
    homing: bool = False
    affected: set[str] = field(default_factory=set)


@dataclass
class DomainExpansionField:
    kind: str
    center: tuple[float, float, float]
    remaining: float = 6.0
    duration: float = 6.0
    radius: float = 22.0
    power_multiplier: float = 1.35
    tick_timer: float = 0.0
    clashed_actors: set[str] = field(default_factory=set)


@dataclass
class DebrisChunk:
    indices: np.ndarray
    velocities: np.ndarray
    remaining: float
    mode: str  # blast | uproot | shred
    anchor: tuple[float, float, float]


@dataclass
class RestoreWave:
    indices: np.ndarray
    remaining: float
    duration: float
    mode: str  # rewind | heal
    center: tuple[float, float, float]


def _ensure_destruction_state(game):
    if not hasattr(game, "debris_chunks"):
        game.debris_chunks = []
    if not hasattr(game, "erased_env_indexes"):
        game.erased_env_indexes = set()
    if not hasattr(game, "displaced_env_indexes"):
        game.displaced_env_indexes = set()
    if not hasattr(game, "restore_waves"):
        game.restore_waves = []
    if getattr(game, "_destructible_env_mask", None) is None and game.rasterizer is not None:
        base_n = len(game.world.entity.glyphs)
        mask = np.ones(base_n, dtype=np.bool_)
        for i, glyph in enumerate(game.world.entity.glyphs):
            if glyph.part in _PROTECTED_ENV_PARTS:
                mask[i] = False
        for actor in game.roster.base_actors.values():
            for gi in actor.glyph_indexes:
                if gi < base_n:
                    mask[gi] = False
        game._destructible_env_mask = mask


def _query_destructible_env(game, center, radius, *, max_count=MAX_DEBRIS_PER_CAST):
    _ensure_destruction_state(game)
    if game.rasterizer is None or not game.slash_system.environment_cells:
        return np.empty(0, dtype=np.intp)
    cell = game.slash_system.environment_cell_size
    cx, cy, cz = game.slash_system._environment_cell(center)
    span = min(MAX_CELL_SCAN_SPAN, max(1, int(math.ceil(radius / cell))))
    cands = []
    for dx in range(-span, span + 1):
        for dy in range(-span, span + 1):
            for dz in range(-span, span + 1):
                cands.extend(game.slash_system.environment_cells.get((cx + dx, cy + dy, cz + dz), ()))
    if not cands:
        return np.empty(0, dtype=np.intp)
    arr = np.unique(np.asarray(cands, dtype=np.intp))
    mask = game._destructible_env_mask
    arr = arr[(arr < len(mask))]
    arr = arr[mask[arr] & game.rasterizer.active[arr]]
    if not len(arr):
        return arr
    pts = game.rasterizer.positions[arr] + game.rasterizer.offsets[arr]
    dist = np.linalg.norm(pts - np.asarray(center, dtype=np.float32), axis=1)
    arr = arr[dist <= float(radius)]
    return arr[:max_count] if len(arr) > max_count else arr


def _push_debris(game, chunk):
    if len(game.debris_chunks) >= MAX_ACTIVE_DEBRIS_CHUNKS:
        game.debris_chunks.pop(0)
    game.debris_chunks.append(chunk)
    game.displaced_env_indexes.update(int(i) for i in chunk.indices)


def destruct_environment(game, mode, center, radius, *, strength=1.0):
    """Apply environment destruction (erase | blast | uproot | shred) using existing spatial hash."""
    hits = _query_destructible_env(game, center, radius)
    if not len(hits):
        return 0
    pts = game.rasterizer.positions[hits] + game.rasterizer.offsets[hits]
    c = np.asarray(center, dtype=np.float32)
    diff = pts - c[None, :]
    dist = np.maximum(0.25, np.linalg.norm(diff, axis=1, keepdims=True))
    r_hat = diff / dist

    if mode == "erase":
        inner = dist[:, 0] <= float(radius) * 0.72
        erased = hits[inner]
        if len(erased):
            game.rasterizer.active[erased] = False
            game.erased_env_indexes.update(int(i) for i in erased)
        rim = hits[~inner]
        if len(rim):
            vel = r_hat[~inner] * (9.0 * strength)
            vel[:, 1] += 4.5
            _push_debris(game, DebrisChunk(rim, vel.astype(np.float32), 1.6, "blast", tuple(map(float, center))))
        return int(len(hits))

    if mode == "blast":
        vel = r_hat * (11.0 * strength)
        vel[:, 1] += 6.5 * strength
        _push_debris(game, DebrisChunk(hits, vel.astype(np.float32), 1.8, "blast", tuple(map(float, center))))
        return int(len(hits))

    if mode == "uproot":
        tan = np.stack((-r_hat[:, 2], np.zeros_like(r_hat[:, 1]), r_hat[:, 0]), axis=1)
        vel = (-r_hat * 3.5 + tan * 8.5) * strength
        vel[:, 1] += 5.5
        _push_debris(game, DebrisChunk(hits, vel.astype(np.float32), 2.0, "uproot", tuple(map(float, center))))
        return int(len(hits))

    if mode == "shred":
        # Angled plane slice + partial vaporization for Malevolent Shrine
        normal = np.asarray((0.6, 0.7, 0.38), dtype=np.float32)
        side = np.where((diff @ normal) >= 0.0, 1.0, -1.0)[:, None].astype(np.float32)
        vel = side * normal[None, :] * (5.5 * strength)
        vel[:, 1] -= 2.5
        _push_debris(game, DebrisChunk(hits, vel.astype(np.float32), 1.3, "shred", tuple(map(float, center))))
        return int(len(hits))
    return 0


def restore_environment(game, mode, center, radius, *, duration=1.6, power_multiplier=1.0):
    """Restore damaged/erased environment via Time Magic rewind or Healing Magic regeneration."""
    _ensure_destruction_state(game)
    if mode == "heal":
        max_hp = getattr(game, "player_max_hp", 100.0)
        game.player_hp = min(max_hp, game.player_hp + 35.0 * float(power_multiplier))
    if game.rasterizer is None:
        return 0
    c = np.asarray(center, dtype=np.float32)
    r = float(radius)

    # Also rewind nearby PlanarSlashSystem cuts when using time_rewind
    if mode == "rewind" and getattr(game, "slash_system", None) is not None:
        kept_cuts = []
        for cut in game.slash_system.cuts:
            if float(np.linalg.norm(cut.pivot - c)) <= r:
                game.displaced_env_indexes.update(int(i) for i in cut.indices)
                game.slash_system.claimed[cut.indices] = False
            else:
                kept_cuts.append(cut)
        game.slash_system.cuts = kept_cuts

    pool = game.erased_env_indexes | game.displaced_env_indexes
    if not pool:
        return 0
    arr = np.asarray(sorted(pool), dtype=np.intp)
    dist = np.linalg.norm(game.rasterizer.positions[arr] - c[None, :], axis=1)
    targets = arr[dist <= r]
    if not len(targets):
        return 0
    # Re-enable erased glyphs with slight initial offset so rewind/regrow animates smoothly
    erased_in = np.asarray([int(i) for i in targets if int(i) in game.erased_env_indexes], dtype=np.intp)
    if len(erased_in):
        game.rasterizer.active[erased_in] = True
        game.rasterizer.offsets[erased_in, 1] = -2.2 if mode == "heal" else 2.8
        for i in erased_in:
            game.erased_env_indexes.discard(int(i))
    # Stop active debris chunks on restored indices
    target_set = set(int(i) for i in targets)
    game.debris_chunks = [
        ch for ch in game.debris_chunks if not any(int(i) in target_set for i in ch.indices)
    ]
    game.restore_waves.append(RestoreWave(targets, float(duration), float(duration), mode, tuple(map(float, center))))
    return int(len(targets))


def reset_destruction(game):
    _ensure_destruction_state(game)
    if game.rasterizer is not None:
        if game.erased_env_indexes:
            idx = np.asarray(sorted(game.erased_env_indexes), dtype=np.intp)
            game.rasterizer.active[idx] = True
        if game.displaced_env_indexes:
            d_idx = np.asarray(sorted(game.displaced_env_indexes), dtype=np.intp)
            game.rasterizer.offsets[d_idx] = 0.0
    game.erased_env_indexes.clear()
    game.displaced_env_indexes.clear()
    game.debris_chunks.clear()
    game.restore_waves.clear()


_SKILL_DESTRUCT_MODE = {
    "hollow_purple": "erase",
    "world_cutting_slash": "erase",
    "reversal_red": "blast",
    "arcane_impact": "blast",
    "fuga_flame": "blast",
    "starfall_meteor": "blast",
    "gravity_crush": "blast",
    "black_hole": "uproot",
    "lapse_blue": "uproot",
    "vortex_lift": "uproot",
}


def cast_vector_field(game, kind, skill_id, *, center=None, radius=13.0, duration=1.4, power_multiplier=1.0, homing=False):
    if game.mode in ("won", "dead"):
        return
    _eye, fwd, _r, _u = game.camera.basis()
    if center is None:
        ch = game.crosshair_world()
        center = (ch[0], ch[1] + 1.2, ch[2])
    spec = skill_composition.COMPONENTS[skill_id]
    fx = VectorImpulseField(
        kind, skill_id, tuple(map(float, center)), tuple(map(float, fwd)),
        float(duration), float(duration), float(radius),
        spec.vector_control.strength, float(power_multiplier), bool(homing),
    )
    game.vector_fields.append(fx)
    if skill_id in ("time_rewind", "restore_heal"):
        restore_environment(game, "rewind" if skill_id == "time_rewind" else "heal", fx.center, fx.radius, duration=fx.duration, power_multiplier=fx.power_multiplier)
    elif (dmode := _SKILL_DESTRUCT_MODE.get(skill_id)) is not None:
        destruct_environment(game, dmode, fx.center, min(fx.radius * 0.75, 11.0), strength=fx.power_multiplier)
    grp = skill_composition.skill_group(skill_id)
    fp = (65.0 if grp == "force_gravity" or skill_id in ("starfall_meteor", "arcane_impact") else 25.0) * fx.power_multiplier
    bp = skill_composition.SKILL_BLUEPRINTS.get(skill_id)
    ign = bool(bp and bp.ignore_armor)
    for actor in game.roster.actors.values():
        if not actor.roster_visible or not actor.alive or math.hypot(actor.anchor[0] - fx.center[0], actor.anchor[1] - fx.center[2]) > fx.radius:
            continue
        inter = actor.resolve_skill_interaction(skill_id, grp, spec.hp_damage * fx.power_multiplier, force_pressure=fp, ignore_armor=ign)
        if inter["effective_damage"] > 0.0:
            actor.apply_hp_damage(inter["effective_damage"])
        if inter["absorbed"] <= 0.0:
            if spec.poise_damage > 0.0:
                actor.apply_poise_damage(spec.poise_damage * fx.power_multiplier)
            if spec.control_seconds > 0.0:
                actor.freeze_remaining = max(actor.freeze_remaining, spec.control_seconds * (0.5 if actor.preset in ("colossus", "mahoraga", "abyss_seraph") else 1.0))
        actor.vector_mode, actor.vector_strength, actor.vector_anchor = spec.vector_control.mode, spec.vector_control.strength * fx.power_multiplier, fx.center
        actor.vector_control_remaining = max(actor.vector_control_remaining, min(fx.duration, 1.2))
        fx.affected.add(actor.identifier)
    game._set_message(f"{skill_composition.COMPONENT_LABELS.get(skill_id, skill_id)} unleashed!")


def cast_domain_expansion(game, domain_key, *, radius=22.0, power_multiplier=1.35):
    if game.mode in ("won", "dead"):
        return
    dur = skill_composition.COMPONENTS[domain_key].control_seconds or 6.0
    dom = DomainExpansionField(domain_key, (game.player_x, game.player_y + 1.2, game.player_z), dur, dur, float(radius), float(power_multiplier))
    game.active_domains.append(dom)
    tick_domain(game, dom, initial=True)
    game._set_message(f"DOMAIN EXPANSION: {skill_composition.COMPONENT_LABELS.get(domain_key, domain_key)}!")


def tick_domain(game, dom, *, initial=False):
    spec = skill_composition.COMPONENTS[dom.kind]
    if dom.kind == "malevolent_shrine":
        destruct_environment(game, "shred", dom.center, min(dom.radius * 0.65, 14.0), strength=dom.power_multiplier)
    for actor in game.roster.actors.values():
        if not actor.roster_visible or not actor.alive or math.hypot(actor.anchor[0] - dom.center[0], actor.anchor[1] - dom.center[2]) > dom.radius:
            continue
        inter = actor.resolve_skill_interaction(
            dom.kind, "domain_expansion",
            spec.hp_damage * dom.power_multiplier if dom.kind == "malevolent_shrine" else 0.0,
            force_pressure=45.0 if initial else 10.0,
            ignore_armor=(dom.kind == "malevolent_shrine"), is_domain=True,
        )
        if dom.kind == "unlimited_void":
            actor.time_lock_remaining, actor.freeze_remaining, actor.vector_mode = max(actor.time_lock_remaining, 2.2), max(actor.freeze_remaining, 2.5), "domain_void"
        elif dom.kind == "malevolent_shrine":
            if inter["effective_damage"] > 0.0:
                actor.apply_hp_damage(inter["effective_damage"])
            actor.apply_poise_damage(spec.poise_damage * dom.power_multiplier)
            actor.vector_mode = "domain_shrine"
        else:
            actor.vector_mode = "domain_amplify"
        actor.vector_control_remaining = max(actor.vector_control_remaining, 0.7)
        if "domain-clash" in inter["events"]:
            dom.clashed_actors.add(actor.identifier)


def update_fields_and_domains(game, dt):
    _ensure_destruction_state(game)
    game.player_mana = min(game.player_max_mana, game.player_mana + game.player_mana_regen * dt)
    for k in list(game.slot_cooldowns):
        game.slot_cooldowns[k] = max(0.0, game.slot_cooldowns[k] - dt)
    if game.player_power_buff_remaining > 0.0:
        game.player_power_buff_remaining = max(0.0, game.player_power_buff_remaining - dt)
        if game.player_power_buff_remaining <= 0.0:
            game.player_power_multiplier = 1.0
    game.player_infinity_remaining = max(0.0, game.player_infinity_remaining - dt)
    for fx in game.vector_fields:
        fx.remaining = max(0.0, fx.remaining - dt)
        if fx.homing and fx.remaining > 0.0 and (t := game.roster.find_best_target(game.camera)) is not None:
            tc, b = t.center(), min(1.0, dt * 4.0)
            fx.center = tuple(fx.center[i] + (tc[i] - fx.center[i]) * b for i in range(3))
    game.vector_fields = [fx for fx in game.vector_fields if fx.remaining > 0.0]
    for dom in game.active_domains:
        dom.remaining, dom.tick_timer = max(0.0, dom.remaining - dt), dom.tick_timer + dt
        if dom.tick_timer >= 0.45 and dom.remaining > 0.0:
            dom.tick_timer = 0.0
            tick_domain(game, dom, initial=False)
    game.active_domains = [d for d in game.active_domains if d.remaining > 0.0]

    # Advance detached environment debris physics
    if game.rasterizer is not None and game.debris_chunks:
        kept = []
        for ch in game.debris_chunks:
            ch.remaining = max(0.0, ch.remaining - dt)
            if ch.mode == "uproot" and ch.remaining > 0.4:
                pts = game.rasterizer.positions[ch.indices] + game.rasterizer.offsets[ch.indices]
                diff = np.asarray(ch.anchor, dtype=np.float32)[None, :] - pts
                tan = np.stack((-diff[:, 2], np.zeros_like(diff[:, 1]), diff[:, 0]), axis=1)
                ch.velocities += (diff * 1.4 + tan * 2.2) * dt
            else:
                ch.velocities[:, 1] -= 15.0 * dt
            game.rasterizer.offsets[ch.indices] += ch.velocities * dt
            ch.velocities *= float(math.exp(-1.2 * dt))
            if ch.remaining > 0.0:
                kept.append(ch)
        game.debris_chunks = kept
    if game.rasterizer is not None and game.restore_waves:
        kept_w = []
        for w in game.restore_waves:
            w.remaining = max(0.0, w.remaining - dt)
            if w.remaining <= 0.0:
                game.rasterizer.offsets[w.indices] = 0.0
                for i in w.indices:
                    game.displaced_env_indexes.discard(int(i))
            else:
                decay = float(math.exp((-6.5 if w.mode == "rewind" else -4.2) * dt))
                game.rasterizer.offsets[w.indices] *= decay
                kept_w.append(w)
        game.restore_waves = kept_w


def execute_composite(game, composite, pointer_distance, gesture, camera_snapshot):
    acts = set(composite.actions)
    bps = [skill_composition.SKILL_BLUEPRINTS[c] for c in composite.components if c in skill_composition.SKILL_BLUEPRINTS]
    if "hollow_purple" in acts and not any(b.skill_id == "hollow_purple" for b in bps):
        bps.append(skill_composition.SKILL_BLUEPRINTS["hollow_purple"])
    p_mult, r_mult = composite.power_multiplier * game.player_power_multiplier, composite.radius_multiplier
    if "power_buff" in acts:
        game.player_power_buff_remaining, game.player_power_multiplier = max(game.player_power_buff_remaining, 6.0), max(game.player_power_multiplier, 1.6)
        p_mult = composite.power_multiplier * game.player_power_multiplier
    if "infinity_barrier" in acts:
        game.player_infinity_remaining = max(game.player_infinity_remaining, 4.5)
        bp_inf = skill_composition.SKILL_BLUEPRINTS["limitless_infinity"]
        cast_vector_field(game, bp_inf.action, bp_inf.skill_id, center=game.camera.position, radius=bp_inf.radius * r_mult, duration=bp_inf.duration, power_multiplier=p_mult)
    for bp in bps:
        if bp.cast_kind == "domain":
            cast_domain_expansion(game, bp.skill_id, radius=bp.radius * r_mult, power_multiplier=p_mult)
    trig_center = None
    yaws = (-0.28, 0.0, 0.28) if "wand_multicast" in acts else (0.0,)
    for bp in bps:
        if bp.cast_kind != "slash":
            continue
        for yo in yaws:
            curve = game._make_slash_curve(pointer_distance, [(float(y) + yo, float(p)) for y, p in (gesture or [(0.0, 0.0)])], camera_snapshot)
            game.slash_system.fire_curve(curve)
            hits = tuple(game.roster.hit_curve(curve))
            trig_center = trig_center or (hits[0].actor.center() if hits else (curve.points[-1] if curve.points else None))
            game._apply_slash_hits(curve, hits, power_multiplier=p_mult, skill_key=bp.skill_id, freeze_seconds=bp.freeze_seconds, ignore_armor=bp.ignore_armor, split_gap=bp.split_gap)
    ch = game.crosshair_world()
    center = trig_center if ("wand_trigger" in acts and trig_center is not None) else (ch[0], ch[1] + 1.2, ch[2])
    if "wand_homing" in acts and (t := game.roster.find_best_target(game.camera)) is not None:
        center = t.center()
    for bp in bps:
        if bp.cast_kind == "black_hole":
            game.cast_black_hole(center, freeze="freeze" in acts)
            destruct_environment(game, "uproot", center, 9.0 * r_mult, strength=p_mult)
        elif bp.cast_kind == "field":
            cast_vector_field(game, bp.action, bp.skill_id, center=center, radius=bp.radius * r_mult, duration=bp.duration, power_multiplier=p_mult, homing="wand_homing" in acts)
    if "freeze" in acts and "attract" not in acts:
        game.cast_golden_chain()


def draw_fields_and_domains(game):
    for fx in game.vector_fields:
        col = game.grid._resolve_color(skill_composition.COMPONENT_ACCENTS.get(fx.skill_id, "#75e8ff"))
        rr = max(1.0, fx.radius * (0.25 + 0.75 * (1.0 - fx.remaining / max(fx.duration, 1e-3))))
        gl = skill_composition.COMPONENT_SIGILS.get(fx.skill_id, "*")[0]
        for i in range(32):
            a = math.tau * i / 32.0 + game.elapsed * 3.0
            game._put_world((fx.center[0] + rr * math.cos(a), fx.center[1] + 0.8 * math.sin(a * 2), fx.center[2] + rr * math.sin(a)), gl, col)
    for dom in game.active_domains:
        col = game.grid._resolve_color(skill_composition.COMPONENT_ACCENTS.get(dom.kind, "#70d6ff"))
        ch = "*" if dom.kind == "unlimited_void" else ("/" if dom.kind == "malevolent_shrine" else "+")
        for i in range(48):
            a = math.tau * i / 48.0 + game.elapsed * 1.4
            game._put_world((dom.center[0] + dom.radius * math.cos(a), dom.center[1] + 1.8 + 1.2 * math.sin(a * 3 + game.elapsed), dom.center[2] + dom.radius * math.sin(a)), ch, col)