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


BOSS_PRESETS = frozenset({
    "colossus", "mahoraga", "sukuna_vessel", "mirror_phantom", "abyss_seraph", "merlin_archmage",
})


def apply_boss_damage_and_counterplay(game, actor, skill_id, skill_group, raw_damage, *, force_pressure=0.0, ignore_armor=False, hit_parts=(), is_domain=False):
    """Apply skill interaction with boss burst-cap & ACTIVE counterplay so bosses fight back!"""
    inter = actor.resolve_skill_interaction(
        skill_id, skill_group, raw_damage,
        force_pressure=force_pressure, ignore_armor=ignore_armor, hit_parts=hit_parts, is_domain=is_domain,
    )
    eff = inter["effective_damage"]
    if actor.preset in BOSS_PRESETS and eff > 0.0:
        # Prevent trivial one-shots: cap single hit to 18% max HP (32% when staggered)
        cap_ratio = 0.32 if actor.stagger_remaining > 0.0 else 0.18
        eff = min(eff, actor.max_hp * cap_ratio)
        if actor.stagger_remaining <= 0.0 and not is_domain and not ignore_armor:
            eff *= 0.8
        inter["effective_damage"] = eff

    if eff > 0.0:
        actor.apply_hp_damage(eff)

    # --- Active Boss Counter-Mechanics & Player Punishment ---
    ev = set(inter["events"])
    can_hit_player = (game.invulnerable_remaining <= 0.0 and game.player_infinity_remaining <= 0.0)

    def _punish_player(dmg, msg, kb=6.0):
        if can_hit_player:
            game.player_hp = max(0.0, game.player_hp - float(dmg))
            game.invulnerable_remaining = 0.55
        dx = game.player_x - actor.anchor[0]
        dz = game.player_z - actor.anchor[1]
        d = max(0.1, math.hypot(dx, dz))
        game.knockback_x += (dx / d) * kb
        game.knockback_z += (dz / d) * kb
        game._set_message(msg)

    # 1) Mahoraga: 4th wheel turn triggers Extermination Blade counter-slash + permanent speed boost
    if actor.preset == "mahoraga":
        if any(e.startswith("mahoraga-adapted:") or e.startswith("mahoraga-immune:") for e in ev):
            actor.speed = min(2.4, actor.speed + 0.12)
            _punish_player(22.0, f"MAHORAGA ADAPTED ({skill_id})! Counter-slash hits you!", kb=9.0)
            game.vector_fields.append(VectorImpulseField("reversal_red", "reversal_red", actor.center(), remaining=0.6, duration=0.6, radius=9.0, strength=1.2))
        elif any(e.startswith("mahoraga-wheel:") for e in ev):
            game._set_message(f"Mahoraga Wheel turns: {next(e for e in ev if e.startswith('mahoraga-wheel:'))}")

    # 2) Abyss Seraph: Absorbing >= 180 magic triggers Astral Overcharge Nova!
    elif actor.preset == "abyss_seraph" and "magic-absorbed" in ev:
        if actor.magic_absorbed_total >= 180.0:
            actor.magic_absorbed_total = 0.0
            _punish_player(28.0, "ABYSS SERAPH OVERCHARGED! Absorbed magic detonates back!", kb=11.0)
            game.vector_fields.append(VectorImpulseField("arcane_impact", "arcane_impact", actor.center(), remaining=0.8, duration=0.8, radius=13.0, strength=1.4))
        else:
            game._set_message(f"Abyss Seraph ABSORBED magic! Shatter halo first ({actor.magic_absorbed_total:.0f}/180).")

    # 3) Mirror Phantom: Refracted magic reflects 30% damage straight back at the player!
    elif actor.preset == "mirror_phantom" and "mirror-refracted" in ev:
        reflected = max(8.0, raw_damage * 0.30)
        _punish_player(reflected, f"MIRROR PRISM REFLECTED your magic (-{reflected:.0f} HP)! Use Gravity/Force!", kb=7.0)

    # 4) Colossus: Heavy armor deflects normal slash with shockwave knockback
    elif actor.preset == "colossus" and "heavy-armor-resisted-slash" in ev:
        _punish_player(10.0, "Colossus HEAVY ARMOR deflected slash! Break armor with Gravity/Force!", kb=8.5)

    # 5) Sukuna Vessel: Below 70% HP counter-casts hostile Dismantle/Shrine unless Domain-Clashed!
    elif actor.preset == "sukuna_vessel":
        if "domain-clash" in ev:
            game._set_message("DOMAIN CLASH! Sukuna's Shrine shattered & staggered!")
        elif actor.hp <= actor.max_hp * 0.75 and not actor.domain_clashed and actor.stagger_remaining <= 0.0:
            _punish_player(20.0, "SUKUNA COUNTER-DISMANTLE! Open a Domain Expansion to clash!", kb=8.0)
            game.vector_fields.append(VectorImpulseField("malevolent_shrine", "dismantle", (game.player_x, game.player_y + 1.2, game.player_z), remaining=0.7, duration=0.7, radius=8.0, strength=1.2))

    # 6) Visible feedback on limb severing / armor break
    if inter["severed_parts"]:
        game._set_message(f"LIMB SEVERED: {', '.join(inter['severed_parts'])}!")
    elif inter["armor_broken"]:
        game._set_message(f"ARMOR SHATTERED: {', '.join(inter['armor_broken'])}!")

    return inter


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
        inter = apply_boss_damage_and_counterplay(
            game, actor, skill_id, grp, spec.hp_damage * fx.power_multiplier,
            force_pressure=fp, ignore_armor=ign,
        )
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
        inter = apply_boss_damage_and_counterplay(
            game, actor, dom.kind, "domain_expansion",
            spec.hp_damage * dom.power_multiplier if dom.kind == "malevolent_shrine" else 0.0,
            force_pressure=45.0 if initial else 10.0,
            ignore_armor=(dom.kind == "malevolent_shrine"), is_domain=True,
        )
        if dom.kind == "unlimited_void":
            actor.time_lock_remaining, actor.freeze_remaining, actor.vector_mode = max(actor.time_lock_remaining, 2.2), max(actor.freeze_remaining, 2.5), "domain_void"
        elif dom.kind == "malevolent_shrine":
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


def _put_line(game, p0, p1, steps, char, color):
    n = max(2, int(steps))
    for i in range(n):
        t = i / (n - 1)
        game._put_world(
            (p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t, p0[2] + (p1[2] - p0[2]) * t),
            char, color,
        )


def _draw_vector_field_vfx(game, fx):
    cx, cy, cz = fx.center
    t = game.elapsed
    prog = 1.0 - (fx.remaining / max(fx.duration, 1e-3))
    res = game.grid._resolve_color
    sid = fx.skill_id

    if sid == "lapse_blue":
        # 3 inward-collapsing logarithmic spiral arms + white-blue singularity core
        c_core, c_mid, c_out = res("#ffffff"), res("#5ce1ff"), res("#1b6cff")
        for arm in range(3):
            base_a = math.tau * arm / 3.0 - t * 6.5
            for s in range(18):
                frac = s / 17.0
                r = max(0.3, fx.radius * (1.0 - frac) * (1.0 - 0.35 * prog))
                a = base_a + frac * 4.2
                ch = "@" if frac > 0.8 else ("o" if frac > 0.4 else "~")
                col = c_core if frac > 0.8 else (c_mid if frac > 0.4 else c_out)
                game._put_world((cx + r * math.cos(a), cy + (1.0 - frac) * 1.4 * math.sin(a * 2), cz + r * math.sin(a)), ch, col)
        game._put_world((cx, cy, cz), "@", c_core)

    elif sid == "reversal_red":
        # Blazing white-crimson core + 12 high-speed radial shock rays + expanding red pressure shell
        c_hot, c_red, c_dark = res("#ffffff"), res("#ff3b3b"), res("#a3001b")
        rr = max(1.0, fx.radius * (0.2 + 0.95 * prog))
        for k in range(12):
            a = math.tau * k / 12.0 + prog * 0.4
            elev = 0.35 * math.sin(k * 1.7)
            p_in = (cx + rr * 0.25 * math.cos(a), cy + rr * 0.2 * elev, cz + rr * 0.25 * math.sin(a))
            p_out = (cx + rr * math.cos(a), cy + rr * elev, cz + rr * math.sin(a))
            _put_line(game, p_in, p_out, 5, "=" if k % 2 == 0 else "-", c_hot if prog < 0.35 else c_red)
        for i in range(28):
            a = math.tau * i / 28.0
            game._put_world((cx + rr * math.cos(a), cy + 0.5 * math.sin(a * 3), cz + rr * math.sin(a)), "#" if i % 4 == 0 else "*", c_dark)

    elif sid == "hollow_purple":
        # Blue & Red twin helix merging into a giant violet-white imaginary mass beam!
        c_core, c_purp, c_blue, c_red = res("#ffffff"), res("#d966ff"), res("#4db8ff"), res("#ff4d6d")
        dx, dy, dz = fx.direction
        # Orthogonal basis around beam direction
        rx, rz = -dz, dx
        rl = max(1e-4, math.hypot(rx, rz))
        rx, rz = rx / rl, rz / rl
        for step in range(24):
            dist = (step - 4) * (fx.radius * 0.14)
            bx, by, bz = cx + dx * dist, cy + dy * dist, cz + dz * dist
            game._put_world((bx, by, bz), "@" if step % 2 == 0 else "*", c_core)
            a = step * 0.75 - t * 10.0
            rad = 1.8 + 0.6 * math.sin(step * 0.5)
            # Twin Blue & Red outer spirals + Purple vortex ring
            game._put_world((bx + rx * rad * math.cos(a), by + rad * math.sin(a), bz + rz * rad * math.cos(a)), "o", c_blue)
            game._put_world((bx - rx * rad * math.cos(a), by - rad * math.sin(a), bz - rz * rad * math.cos(a)), "o", c_red)
            if step % 3 == 0:
                for k in range(8):
                    ka = math.tau * k / 8.0 + t * 8.0
                    game._put_world((bx + rx * (rad * 1.45) * math.cos(ka), by + (rad * 1.45) * math.sin(ka), bz + rz * (rad * 1.45) * math.cos(ka)), "#", c_purp)

    elif sid == "limitless_infinity":
        # Crystalline geodesic spatial barrier around player
        c_ice, c_hi = res("#78e8ff"), res("#e8fbff")
        r = fx.radius * 0.65
        for lat in (-0.6, 0.0, 0.6):
            ring_r = r * math.cos(lat)
            yy = cy + r * math.sin(lat)
            for i in range(18):
                a = math.tau * i / 18.0 + t * (0.8 if lat == 0 else -0.6)
                game._put_world((cx + ring_r * math.cos(a), yy, cz + ring_r * math.sin(a)), "◇" if i % 3 == 0 else "·", c_hi if i % 3 == 0 else c_ice)

    elif sid == "fuga_flame":
        # Rising twin-helix fire pillar + fiery arrow shaft & drifting embers
        c_hot, c_org, c_red = res("#fff3b0"), res("#ff8c2b"), res("#e63946")
        for s in range(28):
            frac = s / 27.0
            yy = cy - 1.0 + frac * 14.0
            rad = max(0.5, (1.2 + frac * 3.8) * (1.0 - 0.3 * prog))
            a1 = frac * 9.0 - t * 8.0
            a2 = a1 + math.pi
            col = c_hot if frac < 0.3 else (c_org if frac < 0.7 else c_red)
            game._put_world((cx + rad * math.cos(a1), yy, cz + rad * math.sin(a1)), "^" if s % 2 == 0 else "~", col)
            game._put_world((cx + rad * math.cos(a2), yy, cz + rad * math.sin(a2)), "A" if s % 3 == 0 else "*", col)

    elif sid == "gravity_crush":
        # 3 heavy descending pressure rings + downward gravity arrows
        c_hi, c_deep = res("#d0a2ff"), res("#7b2cbf")
        for tier in range(3):
            drop_y = cy + max(0.2, (10.0 - tier * 2.8) * (1.0 - prog))
            rr = fx.radius * (0.45 + tier * 0.22)
            for i in range(20):
                a = math.tau * i / 20.0
                game._put_world((cx + rr * math.cos(a), drop_y, cz + rr * math.sin(a)), "v" if i % 3 == 0 else "=", c_hi if tier == 0 else c_deep)

    elif sid == "vortex_lift":
        # Classic inverted-cone 3D tornado funnel
        c_top, c_mid = res("#c8fff4"), res("#48bfe3")
        for s in range(36):
            frac = s / 35.0
            yy = cy - 0.8 + frac * 13.0
            rr = 0.8 + (frac ** 1.4) * (fx.radius * 0.55)
            a = frac * 16.0 + t * 9.0
            game._put_world((cx + rr * math.cos(a), yy, cz + rr * math.sin(a)), "~" if s % 2 == 0 else "/", c_top if frac > 0.6 else c_mid)

    elif sid == "frost_nova":
        # 6-point symmetrical ice crystal snowflake rays + frost spikes
        c_w, c_ice = res("#ffffff"), res("#90e0ef")
        rr = max(1.2, fx.radius * (0.25 + 0.75 * prog))
        for arm in range(6):
            a = math.tau * arm / 6.0
            p_end = (cx + rr * math.cos(a), cy + 0.4, cz + rr * math.sin(a))
            _put_line(game, (cx, cy + 0.4, cz), p_end, 7, "*" if arm % 2 == 0 else "+", c_w if prog < 0.4 else c_ice)
            game._put_world((p_end[0], cy + 1.6, p_end[2]), "^", c_w)

    elif sid == "lightning_chain":
        # Jagged zig-zag lightning bolts striking outward
        c_w, c_yel = res("#ffffff"), res("#ffe600")
        for bolt in range(5):
            a = math.tau * bolt / 5.0 + int(t * 14) * 0.5
            px, py, pz = cx, cy + 5.5, cz
            for seg in range(7):
                frac = (seg + 1) / 7.0
                jit = (0.9 if seg % 2 == 0 else -0.9)
                nx = cx + fx.radius * 0.75 * frac * math.cos(a) + jit * math.sin(a)
                ny = cy + 5.5 * (1.0 - frac) + 0.4 * jit
                nz = cz + fx.radius * 0.75 * frac * math.sin(a) - jit * math.cos(a)
                _put_line(game, (px, py, pz), (nx, ny, nz), 3, "Z" if seg % 2 == 0 else "/", c_w if seg < 3 else c_yel)
                px, py, pz = nx, ny, nz

    elif sid == "starfall_meteor":
        # Flaming meteor descending diagonally from sky + molten crater ring
        c_w, c_org, c_red = res("#fff1a8"), res("#ff6d00"), res("#d00000")
        m_h = max(0.5, 16.0 * (1.0 - min(1.0, prog * 1.4)))
        mx, my, mz = cx - m_h * 0.45, cy + m_h, cz - m_h * 0.3
        _put_line(game, (mx - 3.5, my + 7.5, mz - 2.4), (mx, my, mz), 10, "~", c_org)
        for ox, oy in ((0, 0), (0.7, 0), (-0.7, 0), (0, 0.7), (0, -0.7)):
            game._put_world((mx + ox, my + oy, mz), "@", c_w)
        if prog > 0.55:
            cr = fx.radius * (prog - 0.5) * 1.8
            for i in range(24):
                a = math.tau * i / 24.0
                game._put_world((cx + cr * math.cos(a), cy + 0.3, cz + cr * math.sin(a)), "^" if i % 3 == 0 else "*", c_red)

    elif sid == "arcane_impact":
        # Hexagram arcane star + twin cyan-white shockwave rings
        c_w, c_cy = res("#e8ffff"), res("#00f5d4")
        rr = max(1.2, fx.radius * (0.25 + 0.75 * prog))
        for tri in (0.0, math.pi / 3.0):
            pts = [(cx + rr * 0.65 * math.cos(tri + math.tau * k / 3.0), cy + 0.5, cz + rr * 0.65 * math.sin(tri + math.tau * k / 3.0)) for k in range(3)]
            for k in range(3):
                _put_line(game, pts[k], pts[(k + 1) % 3], 6, "=", c_cy)
        for i in range(24):
            a = math.tau * i / 24.0
            game._put_world((cx + rr * math.cos(a), cy + 0.4, cz + rr * math.sin(a)), "<>"[i % 2], c_w)

    elif sid == "time_rewind":
        # Floating 3D counter-clockwise clock face (12 ticks + spinning hands!)
        c_cy, c_gold = res("#7ef9ff"), res("#ffe066")
        r = min(fx.radius * 0.45, 7.5)
        for i in range(24):
            a = math.tau * i / 24.0 - t * 3.0
            game._put_world((cx + r * math.cos(a), cy + 3.2, cz + r * math.sin(a)), "O" if i % 2 == 0 else "·", c_gold if i % 2 == 0 else c_cy)
        # Reversing minute & hour hands
        a_min, a_hr = -t * 7.0, -t * 2.2
        _put_line(game, (cx, cy + 3.2, cz), (cx + r * 0.85 * math.cos(a_min), cy + 3.2, cz + r * 0.85 * math.sin(a_min)), 6, "<", c_cy)
        _put_line(game, (cx, cy + 3.2, cz), (cx + r * 0.52 * math.cos(a_hr), cy + 3.2, cz + r * 0.52 * math.sin(a_hr)), 4, "-", c_gold)

    elif sid == "restore_heal":
        # Rising emerald-gold life motes + glowing ground cross
        c_w, c_grn, c_gold = res("#ffffff"), res("#52ffb8"), res("#ffe88a")
        for i in range(28):
            a = math.tau * i / 28.0 + t * 2.2
            h = ((i * 0.45 + t * 4.5) % 7.0)
            rr = 2.0 + (i % 5) * 1.4
            game._put_world((cx + rr * math.cos(a), cy + h, cz + rr * math.sin(a)), "+" if i % 2 == 0 else "*", c_grn if i % 3 else c_w)
        _put_line(game, (cx - 4.0, cy + 0.4, cz), (cx + 4.0, cy + 0.4, cz), 7, "+", c_gold)
        _put_line(game, (cx, cy + 0.4, cz - 4.0), (cx, cy + 0.4, cz + 4.0), 7, "+", c_gold)

    else:
        # Clean fallback for custom JSON mod skills (dual-ring pulse with skill's own sigil & accent)
        col = res(skill_composition.COMPONENT_ACCENTS.get(sid, "#75e8ff"))
        hi = res("#ffffff")
        rr = max(1.0, fx.radius * (0.25 + 0.75 * prog))
        gl = skill_composition.COMPONENT_SIGILS.get(sid, "*")[0]
        for i in range(24):
            a = math.tau * i / 24.0 + t * 3.0
            game._put_world((cx + rr * math.cos(a), cy + 0.7 * math.sin(a * 2), cz + rr * math.sin(a)), gl, hi if i % 4 == 0 else col)


def _draw_domain_vfx(game, dom):
    cx, cy, cz = dom.center
    t = game.elapsed
    res = game.grid._resolve_color

    if dom.kind == "unlimited_void":
        # Event-horizon white singularity ring + overhead starry cosmic dome + info rays
        c_w, c_cy, c_vio = res("#ffffff"), res("#70d6ff"), res("#b892ff")
        for i in range(36):
            a = math.tau * i / 36.0 + t * 0.9
            game._put_world((cx + 5.5 * math.cos(a), cy + 9.5, cz + 5.5 * math.sin(a)), "◎" if i % 4 == 0 else "=", c_w)
        for i in range(44):
            a = math.tau * i / 44.0 + t * 0.4
            r = dom.radius * (0.45 + 0.55 * ((i * 7) % 10) / 10.0)
            y = cy + 6.0 + 7.5 * abs(math.sin(i * 1.3 + t * 0.6))
            game._put_world((cx + r * math.cos(a), y, cz + r * math.sin(a)), "*" if i % 3 == 0 else ".", c_cy if i % 2 == 0 else c_vio)

    elif dom.kind == "malevolent_shrine":
        # Crimson shrine pillars + chaotic flashing 3D slash storm everywhere inside domain!
        c_w, c_red, c_dark = res("#ffffff"), res("#ff2a3c"), res("#8f0d1a")
        for p in range(4):
            a = math.tau * p / 4.0 + math.pi * 0.25
            px, pz = cx + 6.5 * math.cos(a), cz + 6.5 * math.sin(a)
            _put_line(game, (px, cy, pz), (px, cy + 9.0, pz), 7, "|", c_dark)
        _put_line(game, (cx - 7.5, cy + 9.0, cz), (cx + 7.5, cy + 9.0, cz), 11, "=", c_red)
        phase = int(t * 12.0)
        for s in range(14):
            seed = (s * 37 + phase * 13) % 97
            a = math.tau * seed / 97.0
            r = dom.radius * (0.2 + 0.75 * ((seed * 11) % 10) / 10.0)
            sx, sy, sz = cx + r * math.cos(a), cy + 1.5 + (seed % 7) * 1.1, cz + r * math.sin(a)
            _put_line(game, (sx - 1.4, sy - 0.9, sz), (sx + 1.4, sy + 0.9, sz), 4, "/" if s % 2 == 0 else "\\", c_w if s % 3 == 0 else c_red)

    else:
        # Arcane Domain: glowing emerald-gold hexagon + 6 rising rune pillars
        c_grn, c_gold = res("#8affc1"), res("#ffe066")
        verts = [(cx + dom.radius * 0.8 * math.cos(math.tau * k / 6.0 + t * 0.3), cy + 0.6, cz + dom.radius * 0.8 * math.sin(math.tau * k / 6.0 + t * 0.3)) for k in range(6)]
        for k in range(6):
            _put_line(game, verts[k], verts[(k + 1) % 6], 8, "=", c_grn)
            _put_line(game, verts[k], (verts[k][0], cy + 8.0, verts[k][2]), 6, "|", c_gold)


def draw_fields_and_domains(game):
    for fx in game.vector_fields:
        _draw_vector_field_vfx(game, fx)
    for dom in game.active_domains:
        _draw_domain_vfx(game, dom)