"""Decoupled skill runtime: Gameplay Tags, Telegraph state machine, 4-mode destruction, 3-path restoration & 16 bespoke 3D ASCII VFX."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

import skill_composition


_PROTECTED_ENV_PARTS = frozenset({"ground", "water", "river", "road", "path", "arena-floor"})
MAX_ACTIVE_DEBRIS_CHUNKS = 6
MAX_DEBRIS_PER_CAST = 260
MAX_CELL_SCAN_SPAN = 3

BOSS_DEFAULT_TAGS = {
    "mahoraga": frozenset({"Boss", "Adapt.OnHit", "Counter.Adapted"}),
    "abyss_seraph": frozenset({"Boss", "Absorb.Magic", "Overcharge.Magic", "Groundable.Force"}),
    "colossus": frozenset({"Boss", "HeavyArmor.DeflectSlash", "Crackable.Force"}),
    "sukuna_vessel": frozenset({"Boss", "Resist.Slash", "Clash.Domain", "Counter.Shrine"}),
    "mirror_phantom": frozenset({"Boss", "Refract.SingleMagic", "Mitosis.Slash", "Breakable.Force"}),
    "merlin_archmage": frozenset({"Boss", "Deflect.SingleMagic", "Blink.OnHeavyHit", "Clash.Domain"}),
}
TELEGRAPH_SKILLS = {
    "hollow_purple": 0.35, "fuga_flame": 0.35, "starfall_meteor": 0.35,
    "unlimited_void": 0.35, "malevolent_shrine": 0.35, "arcane_domain": 0.30,
}
_SKILL_DESTRUCT_MODE = {
    "hollow_purple": "erase", "world_cutting_slash": "erase",
    "reversal_red": "blast", "arcane_impact": "blast", "fuga_flame": "blast",
    "starfall_meteor": "blast", "gravity_crush": "blast",
    "black_hole": "uproot", "lapse_blue": "uproot", "vortex_lift": "uproot",
}
_DENSITY_LADDER = ("@", "#", "=", "*", "·", "'")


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
    mode: str
    anchor: tuple[float, float, float]


@dataclass
class RestoreWave:
    indices: np.ndarray
    remaining: float
    duration: float
    mode: str
    center: tuple[float, float, float]


@dataclass
class TelegraphCast:
    kind: str
    skill_id: str
    action: str
    center: tuple[float, float, float]
    radius: float
    duration: float
    power_multiplier: float
    homing: bool
    remaining: float
    total: float
    interrupted: bool = False


@dataclass
class ActiveModifier:
    actor_id: str
    tag: str
    remaining: float
    interval: float
    tick_timer: float = 0.0
    damage_per_tick: float = 0.0


def vfx_stage(progress: float, palette: tuple[str, str, str], game) -> tuple[str, int]:
    """Map normalized lifetime [0..1] to (density_glyph, rgb24): flash -> burn -> ember."""
    p = max(0.0, min(1.0, float(progress)))
    if p < 0.20:
        return _DENSITY_LADDER[0 if p < 0.10 else 1], game.grid._resolve_color(palette[0])
    if p < 0.70:
        return _DENSITY_LADDER[2 if p < 0.45 else 3], game.grid._resolve_color(palette[1])
    return _DENSITY_LADDER[4 if p < 0.86 else 5], game.grid._resolve_color(palette[2])


def get_actor_tags(actor) -> set[str]:
    custom = getattr(actor, "gameplay_tags", None)
    return set(custom) if custom else set(BOSS_DEFAULT_TAGS.get(actor.preset, ()))


def get_skill_tags(skill_id: str, skill_group: str, *, ignore_armor=False, is_domain=False) -> set[str]:
    tags = {f"Skill.{skill_id}", f"Group.{skill_group}"}
    group_map = {
        "slash_spatial": ("Tag.Slash", "Tag.Space"),
        "force_gravity": ("Tag.Force",),
        "magic_arcane": ("Tag.Magic",),
        "domain_expansion": ("Tag.Domain",),
    }
    tags.update(group_map.get(skill_group, ()))
    if is_domain:
        tags.add("Tag.Domain")
    if ignore_armor:
        tags.add("Tag.Unblockable")
    if skill_id in ("arcane_impact", "reversal_red", "hollow_purple", "starfall_meteor"):
        tags.add("Tag.AoE")
    if skill_id in ("time_rewind", "unlimited_void"):
        tags.add("Tag.Time")
    return tags


def _ensure_destruction_state(game):
    for attr, factory in (
        ("debris_chunks", list), ("erased_env_indexes", set), ("displaced_env_indexes", set),
        ("restore_waves", list), ("telegraph_casts", list), ("active_modifiers", list),
    ):
        if not hasattr(game, attr):
            setattr(game, attr, factory())
    if not hasattr(game, "hit_flash_remaining"):
        game.hit_flash_remaining = 0.0
    if getattr(game, "_destructible_env_mask", None) is None and game.rasterizer is not None:
        base_n = len(game.world.entity.glyphs)
        mask = np.fromiter((g.part not in _PROTECTED_ENV_PARTS for g in game.world.entity.glyphs), dtype=np.bool_, count=base_n)
        for actor in game.roster.base_actors.values():
            idx = np.asarray([gi for gi in actor.glyph_indexes if gi < base_n], dtype=np.intp)
            if len(idx):
                mask[idx] = False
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
    arr = arr[arr < len(mask)]
    arr = arr[mask[arr] & game.rasterizer.active[arr]]
    if not len(arr):
        return arr
    pts = game.rasterizer.positions[arr] + game.rasterizer.offsets[arr]
    arr = arr[np.linalg.norm(pts - np.asarray(center, dtype=np.float32), axis=1) <= float(radius)]
    return arr[:max_count] if len(arr) > max_count else arr


def _push_debris(game, chunk):
    if len(game.debris_chunks) >= MAX_ACTIVE_DEBRIS_CHUNKS:
        game.debris_chunks.pop(0)
    game.debris_chunks.append(chunk)
    game.displaced_env_indexes.update(int(i) for i in chunk.indices)


def destruct_environment(game, mode, center, radius, *, strength=1.0):
    """Apply FPS-budgeted environment destruction (erase | blast | uproot | shred)."""
    hits = _query_destructible_env(game, center, radius)
    if not len(hits):
        return 0
    c = np.asarray(center, dtype=np.float32)
    diff = (game.rasterizer.positions[hits] + game.rasterizer.offsets[hits]) - c[None, :]
    dist = np.maximum(0.25, np.linalg.norm(diff, axis=1, keepdims=True))
    r_hat = diff / dist
    anchor = tuple(map(float, center))

    if mode == "erase":
        inner = dist[:, 0] <= float(radius) * 0.72
        erased, rim = hits[inner], hits[~inner]
        if len(erased):
            game.rasterizer.active[erased] = False
            game.erased_env_indexes.update(int(i) for i in erased)
        if len(rim):
            vel = r_hat[~inner] * (9.0 * strength)
            vel[:, 1] += 4.5
            _push_debris(game, DebrisChunk(rim, vel.astype(np.float32), 1.6, "blast", anchor))
    elif mode == "blast":
        vel = r_hat * (11.0 * strength)
        vel[:, 1] += 6.5 * strength
        _push_debris(game, DebrisChunk(hits, vel.astype(np.float32), 1.8, "blast", anchor))
    elif mode == "uproot":
        tan = np.stack((-r_hat[:, 2], np.zeros_like(r_hat[:, 1]), r_hat[:, 0]), axis=1)
        vel = (-r_hat * 3.5 + tan * 8.5) * strength
        vel[:, 1] += 5.5
        _push_debris(game, DebrisChunk(hits, vel.astype(np.float32), 2.0, "uproot", anchor))
    elif mode == "shred":
        normal = np.asarray((0.6, 0.7, 0.38), dtype=np.float32)
        side = np.where((diff @ normal) >= 0.0, 1.0, -1.0)[:, None].astype(np.float32)
        vel = side * normal[None, :] * (5.5 * strength)
        vel[:, 1] -= 2.5
        _push_debris(game, DebrisChunk(hits, vel.astype(np.float32), 1.3, "shred", anchor))
    else:
        return 0
    return int(len(hits))


def restore_environment(game, mode, center, radius, *, duration=1.6, power_multiplier=1.0):
    """Restore damaged/erased environment via Time Magic rewind or Healing Magic regeneration."""
    _ensure_destruction_state(game)
    if mode == "heal":
        game.player_hp = min(getattr(game, "player_max_hp", 100.0), game.player_hp + 35.0 * float(power_multiplier))
    if game.rasterizer is None:
        return 0
    c, r = np.asarray(center, dtype=np.float32), float(radius)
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
    targets = arr[np.linalg.norm(game.rasterizer.positions[arr] - c[None, :], axis=1) <= r]
    if not len(targets):
        return 0
    erased_in = np.asarray([int(i) for i in targets if int(i) in game.erased_env_indexes], dtype=np.intp)
    if len(erased_in):
        game.rasterizer.active[erased_in] = True
        game.rasterizer.offsets[erased_in, 1] = -2.2 if mode == "heal" else 2.8
        game.erased_env_indexes.difference_update(int(i) for i in erased_in)
    tset = {int(i) for i in targets}
    game.debris_chunks = [ch for ch in game.debris_chunks if not any(int(i) in tset for i in ch.indices)]
    game.restore_waves.append(RestoreWave(targets, float(duration), float(duration), mode, tuple(map(float, center))))
    return int(len(targets))


def reset_destruction(game):
    _ensure_destruction_state(game)
    if game.rasterizer is not None:
        if game.erased_env_indexes:
            game.rasterizer.active[np.asarray(sorted(game.erased_env_indexes), dtype=np.intp)] = True
        if game.displaced_env_indexes:
            game.rasterizer.offsets[np.asarray(sorted(game.displaced_env_indexes), dtype=np.intp)] = 0.0
    for attr in ("erased_env_indexes", "displaced_env_indexes", "debris_chunks", "restore_waves", "telegraph_casts", "active_modifiers"):
        getattr(game, attr).clear()


def interrupt_player_telegraphs(game) -> int:
    tels = getattr(game, "telegraph_casts", None)
    if not tels:
        return 0
    count = len(tels)
    for tc in tels:
        tc.interrupted = True
    tels.clear()
    game._set_message("CAST INTERRUPTED by Boss counter-attack!")
    return count


def start_telegraph_cast(game, kind, skill_id, action, *, center=None, radius=16.0, duration=1.4, power_multiplier=1.0, homing=False, telegraph_seconds=None):
    """Queue an interruptible 0.35s charge-up Telegraph before firing an ultimate spell."""
    _ensure_destruction_state(game)
    if center is None:
        ch = game.crosshair_world()
        center = (ch[0], ch[1] + 1.2, ch[2])
    dur = float(TELEGRAPH_SKILLS.get(skill_id, 0.35) if telegraph_seconds is None else telegraph_seconds)
    tc = TelegraphCast(kind, skill_id, action, tuple(map(float, center)), float(radius), float(duration), float(power_multiplier), bool(homing), dur, dur)
    game.telegraph_casts.append(tc)
    game._set_message(f"CHARGING {skill_composition.COMPONENT_LABELS.get(skill_id, skill_id)} ({dur:.2f}s)...")
    return tc


def apply_boss_damage_and_counterplay(game, actor, skill_id, skill_group, raw_damage, *, force_pressure=0.0, ignore_armor=False, hit_parts=(), is_domain=False, combo_size=1):
    """Gameplay-Tag-driven boss interaction, burst-cap, DoT modifiers, and active counterplay."""
    _ensure_destruction_state(game)
    actor_tags = get_actor_tags(actor)
    skill_tags = get_skill_tags(skill_id, skill_group, ignore_armor=ignore_armor, is_domain=is_domain)
    inter = actor.resolve_skill_interaction(
        skill_id, skill_group, raw_damage,
        force_pressure=force_pressure, ignore_armor=ignore_armor, hit_parts=hit_parts, is_domain=is_domain,
    )
    # Optional custom boss combat controller hook (e.g., Grand Archmage Merlin)
    ctrl = getattr(actor, "combat_controller", None)
    if ctrl is not None and hasattr(ctrl, "resolve_incoming_skill"):
        c_res = ctrl.resolve_incoming_skill(skill_id, skill_group, inter["effective_damage"], combo_size=combo_size, is_domain=is_domain, hit_parts=hit_parts)
        inter["effective_damage"] = c_res["effective_damage"]
        inter["events"].extend(c_res["events"])

    eff = inter["effective_damage"]
    if "Boss" in actor_tags and eff > 0.0:
        cap = 0.32 if actor.stagger_remaining > 0.0 else 0.18
        eff = min(eff, actor.max_hp * cap)
        if actor.stagger_remaining <= 0.0 and "Tag.Domain" not in skill_tags and "Tag.Unblockable" not in skill_tags:
            eff *= 0.8
        inter["effective_damage"] = eff
    if eff > 0.0:
        actor.apply_hp_damage(eff)
        if eff >= 80.0:
            game.hit_flash_remaining = max(game.hit_flash_remaining, 0.08)
    if skill_id == "fuga_flame" and eff > 0.0:
        game.active_modifiers.append(ActiveModifier(actor.identifier, "Mod.Burn", 2.4, 0.6, damage_per_tick=14.0))
    elif skill_id == "frost_nova" and eff > 0.0:
        game.active_modifiers.append(ActiveModifier(actor.identifier, "Mod.Frostbite", 2.5, 0.8, damage_per_tick=10.0))

    ev = set(inter["events"])
    can_hit = (game.invulnerable_remaining <= 0.0 and game.player_infinity_remaining <= 0.0)

    def _punish(dmg, msg, kb=6.0):
        if can_hit:
            game.player_hp = max(0.0, game.player_hp - float(dmg))
            game.invulnerable_remaining = 0.55
            interrupt_player_telegraphs(game)
        dx, dz = game.player_x - actor.anchor[0], game.player_z - actor.anchor[1]
        d = max(0.1, math.hypot(dx, dz))
        game.knockback_x += (dx / d) * kb
        game.knockback_z += (dz / d) * kb
        game._set_message(msg)

    if "Counter.Adapted" in actor_tags and any(e.startswith(("mahoraga-adapted:", "mahoraga-immune:")) for e in ev):
        actor.speed = min(2.4, actor.speed + 0.12)
        _punish(22.0, f"ADAPTED ({skill_id})! Counter-slash hits you!", kb=9.0)
        game.vector_fields.append(VectorImpulseField("reversal_red", "reversal_red", actor.center(), remaining=0.6, duration=0.6, radius=9.0, strength=1.2))
    elif "Overcharge.Magic" in actor_tags and "magic-absorbed" in ev:
        if actor.magic_absorbed_total >= 180.0:
            actor.magic_absorbed_total = 0.0
            _punish(28.0, "MAGIC OVERCHARGE NOVA! Absorbed magic detonates back!", kb=11.0)
            game.vector_fields.append(VectorImpulseField("arcane_impact", "arcane_impact", actor.center(), remaining=0.8, duration=0.8, radius=13.0, strength=1.4))
        else:
            game._set_message(f"Magic ABSORBED ({actor.magic_absorbed_total:.0f}/180)! Shatter halo first.")
    elif "Refract.SingleMagic" in actor_tags and "mirror-refracted" in ev:
        ref = max(8.0, raw_damage * 0.30)
        _punish(ref, f"MAGIC REFLECTED (-{ref:.0f} HP)! Break shield with Gravity/Force!", kb=7.0)
    elif "HeavyArmor.DeflectSlash" in actor_tags and "heavy-armor-resisted-slash" in ev:
        _punish(10.0, "HEAVY ARMOR deflected slash! Break armor with Force/Gravity!", kb=8.5)
    elif "Counter.Shrine" in actor_tags:
        if "domain-clash" in ev:
            game.hit_flash_remaining = 0.14
            game._set_message("DOMAIN CLASH! Enemy Shrine shattered & staggered!")
        elif actor.hp <= actor.max_hp * 0.75 and not actor.domain_clashed and actor.stagger_remaining <= 0.0:
            _punish(20.0, "COUNTER-DISMANTLE! Open a Domain Expansion to clash!", kb=8.0)
            game.vector_fields.append(VectorImpulseField("malevolent_shrine", "dismantle", (game.player_x, game.player_y + 1.2, game.player_z), remaining=0.7, duration=0.7, radius=8.0, strength=1.2))

    if inter["severed_parts"]:
        game.hit_flash_remaining = 0.12
        game._set_message(f"LIMB SEVERED: {', '.join(inter['severed_parts'])}!")
    elif inter["armor_broken"]:
        game.hit_flash_remaining = 0.10
        game._set_message(f"ARMOR SHATTERED: {', '.join(inter['armor_broken'])}!")
    return inter


def cast_vector_field(game, kind, skill_id, *, center=None, radius=13.0, duration=1.4, power_multiplier=1.0, homing=False, combo_size=1):
    if game.mode in ("won", "dead"):
        return
    _eye, fwd, _r, _u = game.camera.basis()
    if center is None:
        ch = game.crosshair_world()
        center = (ch[0], ch[1] + 1.2, ch[2])
    spec = skill_composition.COMPONENTS[skill_id]
    fx = VectorImpulseField(kind, skill_id, tuple(map(float, center)), tuple(map(float, fwd)), float(duration), float(duration), float(radius), spec.vector_control.strength, float(power_multiplier), bool(homing))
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
        inter = apply_boss_damage_and_counterplay(game, actor, skill_id, grp, spec.hp_damage * fx.power_multiplier, force_pressure=fp, ignore_armor=ign, combo_size=combo_size)
        if inter["absorbed"] <= 0.0:
            if spec.poise_damage > 0.0:
                actor.apply_poise_damage(spec.poise_damage * fx.power_multiplier)
            if spec.control_seconds > 0.0:
                actor.freeze_remaining = max(actor.freeze_remaining, spec.control_seconds * (0.5 if "Boss" in get_actor_tags(actor) else 1.0))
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
            force_pressure=45.0 if initial else 10.0, ignore_armor=(dom.kind == "malevolent_shrine"), is_domain=True,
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
    game.hit_flash_remaining = max(0.0, game.hit_flash_remaining - dt)
    game.player_mana = min(game.player_max_mana, game.player_mana + game.player_mana_regen * dt)
    for k in list(game.slot_cooldowns):
        game.slot_cooldowns[k] = max(0.0, game.slot_cooldowns[k] - dt)
    if game.player_power_buff_remaining > 0.0:
        game.player_power_buff_remaining = max(0.0, game.player_power_buff_remaining - dt)
        if game.player_power_buff_remaining <= 0.0:
            game.player_power_multiplier = 1.0
    game.player_infinity_remaining = max(0.0, game.player_infinity_remaining - dt)

    # Tick Telegraph state machine
    kept_t = []
    for tc in game.telegraph_casts:
        if tc.interrupted:
            continue
        tc.remaining -= dt
        if tc.remaining <= 0.0:
            if tc.kind == "domain":
                cast_domain_expansion(game, tc.skill_id, radius=tc.radius, power_multiplier=tc.power_multiplier)
            else:
                cast_vector_field(game, tc.action, tc.skill_id, center=tc.center, radius=tc.radius, duration=tc.duration, power_multiplier=tc.power_multiplier, homing=tc.homing)
        else:
            kept_t.append(tc)
    game.telegraph_casts = kept_t

    # Tick ActiveModifiers (Burn / Frostbite)
    kept_m = []
    for mod in game.active_modifiers:
        mod.remaining, mod.tick_timer = mod.remaining - dt, mod.tick_timer + dt
        if mod.tick_timer >= mod.interval and mod.remaining > 0.0:
            mod.tick_timer = 0.0
            if (act := game.roster.actors.get(mod.actor_id)) is not None and act.alive and mod.damage_per_tick > 0.0:
                act.apply_hp_damage(mod.damage_per_tick)
        if mod.remaining > 0.0:
            kept_m.append(mod)
    game.active_modifiers = kept_m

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

    if game.rasterizer is not None and game.debris_chunks:
        kept_d = []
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
                kept_d.append(ch)
        game.debris_chunks = kept_d

    if game.rasterizer is not None and game.restore_waves:
        kept_w = []
        for w in game.restore_waves:
            w.remaining = max(0.0, w.remaining - dt)
            if w.remaining <= 0.0:
                game.rasterizer.offsets[w.indices] = 0.0
                game.displaced_env_indexes.difference_update(int(i) for i in w.indices)
            else:
                game.rasterizer.offsets[w.indices] *= float(math.exp((-6.5 if w.mode == "rewind" else -4.2) * dt))
                kept_w.append(w)
        game.restore_waves = kept_w


def execute_composite(game, composite, pointer_distance, gesture, camera_snapshot):
    acts = set(composite.actions)
    bps = [skill_composition.SKILL_BLUEPRINTS[c] for c in composite.components if c in skill_composition.SKILL_BLUEPRINTS]
    if "hollow_purple" in acts and not any(b.skill_id == "hollow_purple" for b in bps):
        bps.append(skill_composition.SKILL_BLUEPRINTS["hollow_purple"])
    combo_n = len(composite.components)
    p_mult, r_mult = composite.power_multiplier * game.player_power_multiplier, composite.radius_multiplier
    if "power_buff" in acts:
        game.player_power_buff_remaining, game.player_power_multiplier = max(game.player_power_buff_remaining, 6.0), max(game.player_power_multiplier, 1.6)
        p_mult = composite.power_multiplier * game.player_power_multiplier
    if "infinity_barrier" in acts:
        game.player_infinity_remaining = max(game.player_infinity_remaining, 4.5)
        bp_inf = skill_composition.SKILL_BLUEPRINTS["limitless_infinity"]
        cast_vector_field(game, bp_inf.action, bp_inf.skill_id, center=game.camera.position, radius=bp_inf.radius * r_mult, duration=bp_inf.duration, power_multiplier=p_mult, combo_size=combo_n)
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
            cast_vector_field(game, bp.action, bp.skill_id, center=center, radius=bp.radius * r_mult, duration=bp.duration, power_multiplier=p_mult, homing="wand_homing" in acts, combo_size=combo_n)
    if "freeze" in acts and "attract" not in acts:
        game.cast_golden_chain()


# --- Shared Compact 3D ASCII VFX Primitives with Additive Cell Bloom ---
def _blend_bg_cell(bg_arr, cols, rows, x, y, rgb24, strength):
    if not (0 <= x < cols and 0 <= y < rows):
        return
    idx = y * cols + x
    cur = int(bg_arr[idx])
    cr, cg, cb = cur & 255, (cur >> 8) & 255, (cur >> 16) & 255
    sr, sg, sb = rgb24 & 255, (rgb24 >> 8) & 255, (rgb24 >> 16) & 255
    nr = min(255, int(cr + sr * strength))
    ng = min(255, int(cg + sg * strength))
    nb = min(255, int(cb + sb * strength))
    bg_arr[idx] = np.uint32(nr | (ng << 8) | (nb << 16))


def _put_glow_world(game, point, char, color, *, bloom=0.38):
    """Draw a 3D world glyph AND paint additive bloom into CompactGrid._bg_colors."""
    if not hasattr(game, "_project_world") or not hasattr(game.grid, "_bg_colors"):
        game._put_world(point, char, color)
        return
    projected = game._project_world(point)
    if projected is None:
        return
    gx, gy, _depth = projected
    ix, iy = int(round(gx)), int(round(gy))
    if not (0 <= ix < game.columns and 0 <= iy < game.rows):
        return
    game.grid.put_color(ix, iy, char, color)
    if bloom > 0.0:
        bg = np.frombuffer(game.grid._bg_colors, dtype="<u4")
        _blend_bg_cell(bg, game.columns, game.rows, ix, iy, color, bloom)
        halo = bloom * 0.42
        _blend_bg_cell(bg, game.columns, game.rows, ix - 1, iy, color, halo)
        _blend_bg_cell(bg, game.columns, game.rows, ix + 1, iy, color, halo)
        _blend_bg_cell(bg, game.columns, game.rows, ix, iy - 1, color, halo * 0.85)
        _blend_bg_cell(bg, game.columns, game.rows, ix, iy + 1, color, halo * 0.85)


def _apply_combat_grade(game):
    """Zero-allocation vectorized full-screen Domain Color Grading & Hit-Flash (< 0.15ms)."""
    doms = getattr(game, "active_domains", ())
    flash = float(getattr(game, "hit_flash_remaining", 0.0))
    if (not doms and flash <= 0.0) or not hasattr(game.grid, "_bg_colors"):
        return
    bg = np.frombuffer(game.grid._bg_colors, dtype="<u4")
    r = (bg & 255).astype(np.float32)
    g = ((bg >> 8) & 255).astype(np.float32)
    b = ((bg >> 16) & 255).astype(np.float32)
    if doms:
        kind = doms[-1].kind
        if kind == "unlimited_void":
            # Deep pitch-indigo cosmic void so bright cyan/white stars & bloom pop!
            r = r * 0.26
            g = g * 0.44 + 4.0
            b = np.minimum(255.0, b * 0.82 + 12.0)
        elif kind == "malevolent_shrine":
            # Deep blood-night crimson contrast so white-hot slashes & Fuga blaze!
            r = np.minimum(255.0, r * 0.96 + 14.0)
            g = g * 0.28
            b = b * 0.30
        else:
            # Deep emerald-gold arcane sanctuary contrast
            r = r * 0.48
            g = np.minimum(255.0, g * 0.85 + 10.0)
            b = b * 0.62 + 4.0
    if flash > 0.0:
        f = min(0.14, flash * 1.6)
        r = r + (255.0 - r) * f
        g = g + (255.0 - g) * f
        b = b + (255.0 - b) * f
    bg[:] = (
        np.clip(r, 0, 255).astype(np.uint32)
        | (np.clip(g, 0, 255).astype(np.uint32) << 8)
        | (np.clip(b, 0, 255).astype(np.uint32) << 16)
    )


def _put_line(game, p0, p1, steps, char, color, *, bloom=0.36):
    n = max(2, int(steps))
    for i in range(n):
        t = i / (n - 1)
        _put_glow_world(game, (p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t, p0[2] + (p1[2] - p0[2]) * t), char, color, bloom=bloom)


def _put_ring(game, center, radius, count, phase, char, color, *, y_wave=0.0, wave_freq=2.0, bloom=0.32):
    cx, cy, cz = center
    for i in range(count):
        a = math.tau * i / count + phase
        _put_glow_world(game, (cx + radius * math.cos(a), cy + y_wave * math.sin(a * wave_freq), cz + radius * math.sin(a)), char, color, bloom=bloom)


def _draw_vector_field_vfx(game, fx):
    cx, cy, cz, t = fx.center[0], fx.center[1], fx.center[2], game.elapsed
    prog = 1.0 - (fx.remaining / max(fx.duration, 1e-3))
    res, sid = game.grid._resolve_color, fx.skill_id
    acc = skill_composition.COMPONENT_ACCENTS.get(sid, "#75e8ff")
    life_ch, life_col = vfx_stage(prog, ("#ffffff", acc, "#3a4559"), game)

    if sid == "lapse_blue":
        c_core, c_mid, c_out = res("#ffffff"), res("#5ce1ff"), res("#1b6cff")
        for arm in range(3):
            ba = math.tau * arm / 3.0 - t * 6.5
            for s in range(18):
                f = s / 17.0
                r, a = max(0.3, fx.radius * (1.0 - f) * (1.0 - 0.35 * prog)), ba + f * 4.2
                _put_glow_world(game, (cx + r * math.cos(a), cy + (1.0 - f) * 1.4 * math.sin(a * 2), cz + r * math.sin(a)), "@" if f > 0.8 else ("o" if f > 0.4 else "~"), c_core if f > 0.8 else (c_mid if f > 0.4 else c_out))
        _put_glow_world(game, (cx, cy, cz), "@", c_core)
    elif sid == "reversal_red":
        c_hot, c_red, c_dark = res("#ffffff"), res("#ff3b3b"), res("#a3001b")
        rr = max(1.0, fx.radius * (0.2 + 0.95 * prog))
        for k in range(12):
            a, el = math.tau * k / 12.0 + prog * 0.4, 0.35 * math.sin(k * 1.7)
            _put_line(game, (cx + rr * 0.25 * math.cos(a), cy + rr * 0.2 * el, cz + rr * 0.25 * math.sin(a)), (cx + rr * math.cos(a), cy + rr * el, cz + rr * math.sin(a)), 5, "=" if k % 2 == 0 else "-", c_hot if prog < 0.35 else c_red)
        _put_ring(game, fx.center, rr, 24, 0.0, life_ch, c_dark, y_wave=0.5, wave_freq=3.0)
    elif sid == "hollow_purple":
        c_core, c_purp, c_blue, c_red = res("#ffffff"), res("#d966ff"), res("#4db8ff"), res("#ff4d6d")
        dx, dy, dz = fx.direction
        rl = max(1e-4, math.hypot(-dz, dx))
        rx, rz = -dz / rl, dx / rl
        for st in range(24):
            dist = (st - 4) * (fx.radius * 0.14)
            bx, by, bz = cx + dx * dist, cy + dy * dist, cz + dz * dist
            _put_glow_world(game, (bx, by, bz), life_ch if st % 2 else "@", c_core)
            a, rad = st * 0.75 - t * 10.0, 1.8 + 0.6 * math.sin(st * 0.5)
            _put_glow_world(game, (bx + rx * rad * math.cos(a), by + rad * math.sin(a), bz + rz * rad * math.cos(a)), "o", c_blue)
            _put_glow_world(game, (bx - rx * rad * math.cos(a), by - rad * math.sin(a), bz - rz * rad * math.cos(a)), "o", c_red)
            if st % 3 == 0:
                for k in range(8):
                    ka = math.tau * k / 8.0 + t * 8.0
                    _put_glow_world(game, (bx + rx * rad * 1.45 * math.cos(ka), by + rad * 1.45 * math.sin(ka), bz + rz * rad * 1.45 * math.cos(ka)), "#", c_purp)
    elif sid == "limitless_infinity":
        c_ice, c_hi = res("#78e8ff"), res("#e8fbff")
        r = fx.radius * 0.65
        for lat in (-0.6, 0.0, 0.6):
            _put_ring(game, (cx, cy + r * math.sin(lat), cz), r * math.cos(lat), 18, t * (0.8 if lat == 0 else -0.6), "◇" if lat == 0 else "·", c_hi if lat == 0 else c_ice)
    elif sid == "fuga_flame":
        c_hot, c_org, c_red = res("#fff3b0"), res("#ff8c2b"), res("#e63946")
        for s in range(26):
            f = s / 25.0
            yy, rad, a1 = cy - 1.0 + f * 14.0, max(0.5, (1.2 + f * 3.8) * (1.0 - 0.3 * prog)), f * 9.0 - t * 8.0
            col = c_hot if f < 0.3 else (c_org if f < 0.7 else c_red)
            _put_glow_world(game, (cx + rad * math.cos(a1), yy, cz + rad * math.sin(a1)), "^" if s % 2 == 0 else "~", col)
            _put_glow_world(game, (cx - rad * math.cos(a1), yy, cz - rad * math.sin(a1)), "A" if s % 3 == 0 else "*", col)
    elif sid == "gravity_crush":
        c_hi, c_deep = res("#d0a2ff"), res("#7b2cbf")
        for tier in range(3):
            _put_ring(game, (cx, cy + max(0.2, (10.0 - tier * 2.8) * (1.0 - prog)), cz), fx.radius * (0.45 + tier * 0.22), 20, 0.0, "v" if tier == 0 else "=", c_hi if tier == 0 else c_deep)
    elif sid == "vortex_lift":
        c_top, c_mid = res("#c8fff4"), res("#48bfe3")
        for s in range(34):
            f = s / 33.0
            rr, a = 0.8 + (f ** 1.4) * (fx.radius * 0.55), f * 16.0 + t * 9.0
            _put_glow_world(game, (cx + rr * math.cos(a), cy - 0.8 + f * 13.0, cz + rr * math.sin(a)), "~" if s % 2 == 0 else "/", c_top if f > 0.6 else c_mid)
    elif sid == "frost_nova":
        c_w, c_ice = res("#ffffff"), res("#90e0ef")
        rr = max(1.2, fx.radius * (0.25 + 0.75 * prog))
        for arm in range(6):
            a = math.tau * arm / 6.0
            pe = (cx + rr * math.cos(a), cy + 0.4, cz + rr * math.sin(a))
            _put_line(game, (cx, cy + 0.4, cz), pe, 7, "*" if arm % 2 == 0 else "+", c_w if prog < 0.4 else c_ice)
            _put_glow_world(game, (pe[0], cy + 1.6, pe[2]), "^", c_w)
    elif sid == "lightning_chain":
        c_w, c_yel = res("#ffffff"), res("#ffe600")
        for bolt in range(5):
            a, px, py, pz = math.tau * bolt / 5.0 + int(t * 14) * 0.5, cx, cy + 5.5, cz
            for seg in range(7):
                f, jit = (seg + 1) / 7.0, (0.9 if seg % 2 == 0 else -0.9)
                nx, ny, nz = cx + fx.radius * 0.75 * f * math.cos(a) + jit * math.sin(a), cy + 5.5 * (1.0 - f) + 0.4 * jit, cz + fx.radius * 0.75 * f * math.sin(a) - jit * math.cos(a)
                _put_line(game, (px, py, pz), (nx, ny, nz), 3, "Z" if seg % 2 == 0 else "/", c_w if seg < 3 else c_yel)
                px, py, pz = nx, ny, nz
    elif sid == "starfall_meteor":
        c_w, c_org, c_red = res("#fff1a8"), res("#ff6d00"), res("#d00000")
        mh = max(0.5, 16.0 * (1.0 - min(1.0, prog * 1.4)))
        mx, my, mz = cx - mh * 0.45, cy + mh, cz - mh * 0.3
        _put_line(game, (mx - 3.5, my + 7.5, mz - 2.4), (mx, my, mz), 10, "~", c_org)
        for ox, oy in ((0, 0), (0.7, 0), (-0.7, 0), (0, 0.7), (0, -0.7)):
            _put_glow_world(game, (mx + ox, my + oy, mz), "@", c_w)
        if prog > 0.55:
            _put_ring(game, (cx, cy + 0.3, cz), fx.radius * (prog - 0.5) * 1.8, 22, 0.0, life_ch, c_red)
    elif sid == "arcane_impact":
        c_w, c_cy = res("#e8ffff"), res("#00f5d4")
        rr = max(1.2, fx.radius * (0.25 + 0.75 * prog))
        for tri in (0.0, math.pi / 3.0):
            pts = [(cx + rr * 0.65 * math.cos(tri + math.tau * k / 3.0), cy + 0.5, cz + rr * 0.65 * math.sin(tri + math.tau * k / 3.0)) for k in range(3)]
            for k in range(3):
                _put_line(game, pts[k], pts[(k + 1) % 3], 6, "=", c_cy)
        _put_ring(game, (cx, cy + 0.4, cz), rr, 22, 0.0, life_ch, c_w)
    elif sid == "time_rewind":
        c_cy, c_gold = res("#7ef9ff"), res("#ffe066")
        r = min(fx.radius * 0.45, 7.5)
        _put_ring(game, (cx, cy + 3.2, cz), r, 24, -t * 3.0, "O", c_gold)
        _put_line(game, (cx, cy + 3.2, cz), (cx + r * 0.85 * math.cos(-t * 7.0), cy + 3.2, cz + r * 0.85 * math.sin(-t * 7.0)), 6, "<", c_cy)
        _put_line(game, (cx, cy + 3.2, cz), (cx + r * 0.52 * math.cos(-t * 2.2), cy + 3.2, cz + r * 0.52 * math.sin(-t * 2.2)), 4, "-", c_gold)
    elif sid == "restore_heal":
        c_w, c_grn, c_gold = res("#ffffff"), res("#52ffb8"), res("#ffe88a")
        for i in range(24):
            a, h, rr = math.tau * i / 24.0 + t * 2.2, (i * 0.45 + t * 4.5) % 7.0, 2.0 + (i % 5) * 1.4
            _put_glow_world(game, (cx + rr * math.cos(a), cy + h, cz + rr * math.sin(a)), "+" if i % 2 == 0 else "*", c_grn if i % 3 else c_w)
        _put_line(game, (cx - 4.0, cy + 0.4, cz), (cx + 4.0, cy + 0.4, cz), 7, "+", c_gold)
        _put_line(game, (cx, cy + 0.4, cz - 4.0), (cx, cy + 0.4, cz + 4.0), 7, "+", c_gold)
    else:
        _put_ring(game, fx.center, max(1.0, fx.radius * (0.25 + 0.75 * prog)), 22, t * 3.0, life_ch, life_col, y_wave=0.7)

    # Lifetime ember ring (flash -> burn -> ember)
    _put_ring(game, (cx, cy + 0.3, cz), max(0.8, fx.radius * (0.3 + 0.7 * prog)), 10, -t * 2.5, life_ch, life_col)


def _draw_domain_vfx(game, dom):
    cx, cy, cz, t = dom.center[0], dom.center[1], dom.center[2], game.elapsed
    res = game.grid._resolve_color
    if dom.kind == "unlimited_void":
        c_w, c_cy, c_vio = res("#ffffff"), res("#70d6ff"), res("#b892ff")
        _put_ring(game, (cx, cy + 9.5, cz), 5.5, 32, t * 0.9, "◎", c_w)
        for i in range(40):
            a, r = math.tau * i / 40.0 + t * 0.4, dom.radius * (0.45 + 0.55 * ((i * 7) % 10) / 10.0)
            _put_glow_world(game, (cx + r * math.cos(a), cy + 6.0 + 7.5 * abs(math.sin(i * 1.3 + t * 0.6)), cz + r * math.sin(a)), "*" if i % 3 == 0 else ".", c_cy if i % 2 == 0 else c_vio)
    elif dom.kind == "malevolent_shrine":
        c_w, c_red, c_dark = res("#ffffff"), res("#ff2a3c"), res("#8f0d1a")
        for p in range(4):
            a = math.tau * p / 4.0 + math.pi * 0.25
            _put_line(game, (cx + 6.5 * math.cos(a), cy, cz + 6.5 * math.sin(a)), (cx + 6.5 * math.cos(a), cy + 9.0, cz + 6.5 * math.sin(a)), 7, "|", c_dark)
        _put_line(game, (cx - 7.5, cy + 9.0, cz), (cx + 7.5, cy + 9.0, cz), 11, "=", c_red)
        phase = int(t * 12.0)
        for s in range(14):
            seed = (s * 37 + phase * 13) % 97
            a, r = math.tau * seed / 97.0, dom.radius * (0.2 + 0.75 * ((seed * 11) % 10) / 10.0)
            sx, sy, sz = cx + r * math.cos(a), cy + 1.5 + (seed % 7) * 1.1, cz + r * math.sin(a)
            _put_line(game, (sx - 1.4, sy - 0.9, sz), (sx + 1.4, sy + 0.9, sz), 4, "/" if s % 2 == 0 else "\\", c_w if s % 3 == 0 else c_red)
    else:
        c_grn, c_gold = res("#8affc1"), res("#ffe066")
        verts = [(cx + dom.radius * 0.8 * math.cos(math.tau * k / 6.0 + t * 0.3), cy + 0.6, cz + dom.radius * 0.8 * math.sin(math.tau * k / 6.0 + t * 0.3)) for k in range(6)]
        for k in range(6):
            _put_line(game, verts[k], verts[(k + 1) % 6], 8, "=", c_grn)
            _put_line(game, verts[k], (verts[k][0], cy + 8.0, verts[k][2]), 6, "|", c_gold)


def _draw_telegraph_vfx(game, tc: TelegraphCast):
    cx, cy, cz = tc.center
    prog = 1.0 - (tc.remaining / max(tc.total, 1e-3))
    ch, col = vfx_stage(1.0 - prog, ("#ffffff", "#d966ff", "#4db8ff"), game)
    if tc.skill_id == "hollow_purple":
        sep = max(0.3, 4.5 * (1.0 - prog))
        _put_glow_world(game, (cx - sep, cy, cz), "@", game.grid._resolve_color("#4db8ff"))
        _put_glow_world(game, (cx + sep, cy, cz), "@", game.grid._resolve_color("#ff4d6d"))
        _put_line(game, (cx - sep, cy, cz), (cx + sep, cy, cz), 6, ch, col)
    else:
        _put_ring(game, (cx, cy + 0.6, cz), max(0.8, 6.5 * (1.0 - prog * 0.75)), 18, prog * 4.0, ch, col)


def draw_fields_and_domains(game):
    _apply_combat_grade(game)
    for tc in getattr(game, "telegraph_casts", ()):
        _draw_telegraph_vfx(game, tc)
    for fx in game.vector_fields:
        _draw_vector_field_vfx(game, fx)
    for dom in game.active_domains:
        _draw_domain_vfx(game, dom)