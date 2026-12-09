"""Universal Domain / Reality Marble / Ghost Domain Engine.

A scene- and franchise-agnostic rule system unifying diverse supernatural domain mechanics:
- Jujutsu Kaisen (领域展开): Refinement tug-of-war, Closed vs Open Barrier exterior shatter,
  Sure-Hit neutralization during clashes, 0.01s timing edge, Cursed Technique Burnout,
  and Open-Domain Dust-Fuel -> Thermobaric Fuga detonation.
- Fate (固有结界 / Reality Marble, e.g. Unlimited Blade Works): World overwrite, continuous
  World Counter-Force (世界抑止力) decay, weapon-field barrage.
- 神秘复苏 (鬼域 / Ghost Domain): Multi-layer Tier suppression (higher tier >= +2 instantly
  swallows lower-tier domains; local space-distortion & rule pressure).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import scene_destruction
import sound_fx


VOID_CLASH_STUN_SECONDS = 1.2
VOID_STUN_COOLDOWN_SECONDS = 12.0
GOJO_DOMAIN_RCT_PER_SECOND = 30.0


@dataclass(frozen=True)
class DomainSpec:
    domain_id: str
    display_name: str
    domain_type: str             # "closed_barrier" | "open_barrier" | "reality_marble" | "ghost_domain"
    tier: int = 3                # 1..6 (Ghost Domain layer / ontological rank)
    refinement: float = 80.0     # 0..100 (JJK domain polish / tug-of-war power)
    radius: float = 28.0
    duration: float = 12.0
    barrier_hp: float = 420.0
    sure_hit_effect: str = "endless_slash"  # "info_overload" | "endless_slash" | "sword_barrage" | "ghost_suppression"
    sure_hit_dps: float = 42.0
    tint_rgb: tuple[int, int, int] = (30, 12, 48)
    burnout_seconds: float = 16.0


@dataclass
class ActiveDomainInstance:
    spec: DomainSpec
    owner_id: str
    faction: str
    center: tuple[float, float, float]
    remaining: float
    barrier_hp: float
    max_barrier_hp: float
    clashing: bool = False
    dust_fuel: float = 0.0       # Accumulated pulverized building dust (for Thermobaric Fuga!)
    fuga_detonated: bool = False
    tick_accum: float = 0.0


@dataclass
class DomainClashState:
    domain_a_owner: str
    domain_b_owner: str
    balance: float = 0.0         # -1.0 (B wins) .. +1.0 (A wins)
    elapsed: float = 0.0
    reason: str = ""


# Built-in Universal Domain Library (JJK + Fate + 神秘复苏 + extensible for mods!)
BUILTIN_DOMAINS: dict[str, DomainSpec] = {
    "unlimited_void": DomainSpec(
        domain_id="unlimited_void",
        display_name="无量空处",
        domain_type="closed_barrier",
        tier=4,
        refinement=98.0,
        radius=26.0,
        duration=11.0,
        barrier_hp=460.0,
        sure_hit_effect="info_overload",
        sure_hit_dps=48.0,
        tint_rgb=(14, 24, 62),
    ),
    "malevolent_shrine": DomainSpec(
        domain_id="malevolent_shrine",
        display_name="伏魔御厨子",
        domain_type="open_barrier",
        tier=4,
        refinement=98.0,
        radius=42.0,
        duration=12.5,
        barrier_hp=520.0,
        sure_hit_effect="endless_slash",
        sure_hit_dps=50.0,
        tint_rgb=(58, 10, 16),
    ),
    "unlimited_blade_works": DomainSpec(
        domain_id="unlimited_blade_works",
        display_name="无限剑制",
        domain_type="reality_marble",
        tier=3,
        refinement=86.0,
        radius=34.0,
        duration=10.5,
        barrier_hp=380.0,
        sure_hit_effect="sword_barrage",
        sure_hit_dps=44.0,
        tint_rgb=(56, 26, 12),
    ),
    "ghost_domain_crimson": DomainSpec(
        domain_id="ghost_domain_crimson",
        display_name="五层鬼域·猩红重启",
        domain_type="ghost_domain",
        tier=5,
        refinement=90.0,
        radius=38.0,
        duration=13.0,
        barrier_hp=500.0,
        sure_hit_effect="ghost_suppression",
        sure_hit_dps=46.0,
        tint_rgb=(46, 6, 12),
    ),
    "abyss_cathedral": DomainSpec(
        domain_id="abyss_cathedral",
        display_name="深渊圣堂领域",
        domain_type="closed_barrier",
        tier=3,
        refinement=82.0,
        radius=30.0,
        duration=11.0,
        barrier_hp=410.0,
        sure_hit_effect="sword_barrage",
        sure_hit_dps=40.0,
        tint_rgb=(28, 12, 52),
    ),
}

PRESET_DOMAIN_MAP: dict[str, str] = {
    "gojo_satoru": "unlimited_void",
    "ryomen_sukuna": "malevolent_shrine",
    "sukuna_vessel": "malevolent_shrine",
    "merlin_archmage": "unlimited_blade_works",
    "abyss_seraph": "abyss_cathedral",
    "mirror_phantom": "ghost_domain_crimson",
}


def register_domain(spec: DomainSpec, *, preset: str | None = None):
    """Register any custom DomainSpec (JJK, Reality Marble, Ghost Domain, or mod)."""
    BUILTIN_DOMAINS[spec.domain_id] = spec
    if preset:
        PRESET_DOMAIN_MAP[preset] = spec.domain_id


def get_actor_domain_spec(actor) -> DomainSpec | None:
    custom_id = getattr(actor, "domain_id", "")
    if custom_id and custom_id in BUILTIN_DOMAINS:
        return BUILTIN_DOMAINS[custom_id]
    mapped = PRESET_DOMAIN_MAP.get(getattr(actor, "preset", ""))
    return BUILTIN_DOMAINS.get(mapped) if mapped else None


class DomainManager:
    """Authoritative engine judge for Domain expansion, clashes, suppression, burnout & Fuga fuel."""

    def __init__(self):
        self.active: dict[str, ActiveDomainInstance] = {}   # owner_id -> ActiveDomainInstance
        self.clash: DomainClashState | None = None
        self.events: list[str] = []

    def reset(self):
        self.active.clear()
        self.clash = None
        self.events.clear()

    def _emit(self, game, text: str):
        self.events.append(text)
        if len(self.events) > 24:
            self.events.pop(0)
        vre = getattr(game, "vector_rule_engine", None)
        if vre is not None and hasattr(vre, "record_rule"):
            if "对拼" in text or "对冲" in text:
                rid = "R64"
            elif "熔断" in text:
                rid = "R67"
            elif "反转" in text:
                rid = "R68"
            elif "压制" in text:
                rid = "R65"
            elif "灶" in text or "FUGA" in text.upper():
                rid = "R76"
            else:
                rid = "R61"
            vre.record_rule(
                rid,
                text[:48],
                outcome="domain",
                elapsed=float(getattr(game, "elapsed", 0.0)),
                cooldown=0.4,
            )
        if game is not None and hasattr(game, "_set_message"):
            game._set_message(text)

    def _apply_void_clash_stun(self, game, target) -> bool:
        """Apply Unlimited Void's one-shot 1.2s clinch stun with a control cooldown."""
        if target is None:
            return False
        now = float(getattr(game, "elapsed", 0.0))
        immune_until = float(getattr(target, "_void_stun_immune_until", 0.0))
        if now < immune_until:
            return False
        target.time_lock_remaining = max(
            float(getattr(target, "time_lock_remaining", 0.0)),
            VOID_CLASH_STUN_SECONDS,
        )
        target._void_stun_immune_until = now + VOID_STUN_COOLDOWN_SECONDS
        return True

    def _publish_visual_domain(self, game, owner, spec: DomainSpec):
        if game is None or not hasattr(game, "active_domains"):
            return
        import skill_runtime

        arena_c = getattr(getattr(game, "world", None), "shrine", owner.anchor)
        center = (float(arena_c[0]), 0.0, float(arena_c[1]) - 10.0)
        game.active_domains = [
            domain
            for domain in game.active_domains
            if domain.kind != spec.domain_id
        ]
        game.active_domains.append(
            skill_runtime.DomainExpansionField(
                spec.domain_id,
                center,
                float(spec.duration),
                float(spec.duration),
                float(spec.radius),
                1.35,
                visual_only=True,
                owner_id=owner.identifier,
            )
        )

    def can_expand(self, actor) -> bool:
        if not actor.alive:
            return False
        if float(getattr(actor, "domain_burnout", 0.0)) > 0.0:
            return False
        if actor.identifier in self.active:
            return False
        return get_actor_domain_spec(actor) is not None

    def expand(self, game, owner, spec: DomainSpec | None = None, *, timing_edge: float = 0.0, _is_counter: bool = False) -> ActiveDomainInstance | None:
        """Expand an actor's domain and immediately judge tier suppression or domain clash!"""
        spec = spec or get_actor_domain_spec(owner)
        if spec is None or not self.can_expand(owner):
            return None

        ax, az = owner.anchor
        by = float(getattr(owner, "base_y", 0.0))
        inst = ActiveDomainInstance(
            spec=spec,
            owner_id=owner.identifier,
            faction=getattr(owner, "faction", "hostile"),
            center=(float(ax), by + 1.5, float(az)),
            remaining=spec.duration,
            barrier_hp=spec.barrier_hp,
            max_barrier_hp=spec.barrier_hp,
        )

        # Check against any existing hostile active domain!
        import boss_ai

        hostile_existing = [
            d for d in self.active.values()
            if boss_ai.are_factions_hostile(inst.faction, d.faction)
        ]
        if hostile_existing:
            rival = hostile_existing[0]
            tier_diff = spec.tier - rival.spec.tier
            # Rule 1 (Ghost Domain / Ontological Tier Domination): >=2 tiers higher instantly swallows rival!
            if tier_diff >= 2:
                self._collapse_domain(game, rival, f"层数压制！{spec.domain_id.upper().replace('_', ' ')}(Lv.{spec.tier}) 瞬间吞噬了 {rival.spec.display_name}(Lv.{rival.spec.tier})！")
                self.active[owner.identifier] = inst
                self._publish_visual_domain(game, owner, spec)
                return inst
            if tier_diff <= -2:
                owner.domain_burnout = spec.burnout_seconds
                self._emit(game, f"展开失败！{spec.domain_id.upper().replace('_', ' ')}(Lv.{spec.tier}) 被 {rival.spec.display_name}(Lv.{rival.spec.tier}) 层数彻底压制！")
                return None

            # Rule 2 (JJK / Peer-Tier Domain Clash): enter active tug-of-war!
            inst.clashing = True
            rival.clashing = True
            owner.domain_clashed = True
            if game is not None and hasattr(game, "roster"):
                rival_actor = game.roster.actors.get(rival.owner_id)
                if rival_actor is not None:
                    rival_actor.domain_clashed = True
            self.active[owner.identifier] = inst
            # Initial balance incorporates tier difference (+/-1) + refinement + 0.01s timing edge
            init_bal = max(-0.45, min(0.45, tier_diff * 0.22 + (spec.refinement - rival.spec.refinement) * 0.006 + timing_edge))
            self.clash = DomainClashState(
                domain_a_owner=owner.identifier,
                domain_b_owner=rival.owner_id,
                balance=init_bal,
            )
            if (
                spec.domain_id == "unlimited_void"
                and rival.spec.domain_id == "malevolent_shrine"
                and float(timing_edge) >= 0.01
                and rival_actor is not None
            ):
                self._apply_void_clash_stun(game, rival_actor)
            self._publish_visual_domain(game, owner, spec)
            sound_fx.play("domain")
            vre = getattr(game, "vector_rule_engine", None)
            if vre is not None and hasattr(vre, "record_rule"):
                vre.record_rule("R61", f"领域对拼·{spec.display_name} VS {rival.spec.display_name}", outcome="domain", dom=3.0, elapsed=float(getattr(game, "elapsed", 0.0)), cooldown=0.5)
            self._emit(game, f"DOMAIN CLASH! {spec.domain_id.upper()} VS {rival.spec.domain_id.upper()}")
            return inst

        self.active[owner.identifier] = inst
        self._publish_visual_domain(game, owner, spec)
        sound_fx.play("domain")
        self._emit(game, f"领域展开 · {spec.domain_id.upper().replace('_', ' ')} ({spec.domain_type.upper()} Lv.{spec.tier})")

        # V21: Guaranteed Rival Counter-Domain Expansion so Unlimited Void vs Malevolent Shrine clash is always visibly staged!
        if not _is_counter and game is not None and hasattr(game, "roster"):
            for cand in game.roster.actors.values():
                if cand is owner or not getattr(cand, "alive", False):
                    continue
                if not boss_ai.are_factions_hostile(inst.faction, getattr(cand, "faction", "hostile")):
                    continue
                cand_spec = get_actor_domain_spec(cand)
                if cand_spec is None or abs(cand_spec.tier - spec.tier) >= 2:
                    continue
                if self.can_expand(cand):
                    self.expand(game, cand, cand_spec, timing_edge=0.0, _is_counter=True)
                    break
        return inst

    def _collapse_domain(self, game, dom: ActiveDomainInstance, reason: str):
        self.active.pop(dom.owner_id, None)
        if game is not None and hasattr(game, "active_domains"):
            game.active_domains = [
                visual
                for visual in game.active_domains
                if not (
                    visual.kind == dom.spec.domain_id
                    and getattr(visual, "owner_id", "") == dom.owner_id
                )
            ]
        if game is not None and hasattr(game, "roster"):
            owner = game.roster.actors.get(dom.owner_id)
            if owner is not None:
                owner.domain_burnout = max(float(getattr(owner, "domain_burnout", 0.0)), float(dom.spec.burnout_seconds))
                self._emit(game, f"术式熔断！{owner.preset.upper().replace('_', ' ')} 领域崩解后陷入 {owner.domain_burnout:.1f}s 术式熔断（无法使用固有术式）！")
        if self.clash is not None and dom.owner_id in (self.clash.domain_a_owner, self.clash.domain_b_owner):
            other_id = (
                self.clash.domain_b_owner
                if dom.owner_id == self.clash.domain_a_owner
                else self.clash.domain_a_owner
            )
            other = self.active.get(other_id)
            if other is not None:
                other.clashing = False
            self.clash = None
        vre = getattr(game, "vector_rule_engine", None)
        if vre is not None and hasattr(vre, "record_rule"):
            vre.record_rule("R78", f"领域结界破碎·碎片离心飞散 ({dom.spec.display_name})", outcome="domain", dom=2.2, elapsed=float(getattr(game, "elapsed", 0.0)), cooldown=0.2)
        self._emit(game, reason)

    def notify_owner_damaged(self, game, owner_id: str, damage: float):
        """Taking damage directly shakes the caster's domain barrier (JJK canon!)."""
        dom = self.active.get(owner_id)
        if dom is None:
            return
        dom.barrier_hp -= float(damage) * (0.55 if dom.clashing else 1.15)
        if self.clash is not None:
            shift = min(0.10, float(damage) / 720.0)
            if owner_id == self.clash.domain_a_owner:
                self.clash.balance -= shift
            elif owner_id == self.clash.domain_b_owner:
                self.clash.balance += shift
        if dom.barrier_hp <= 0.0:
            self._collapse_domain(game, dom, f"{dom.spec.domain_id.upper().replace('_', ' ')} 因施法者重伤而崩解！(术式熔断)")

    def update(self, game, dt: float):
        """Step domain burnout timers, active clashes, sure-hit effects, and Shrine Dust-Fuel -> Fuga."""
        if dt <= 0.0:
            return
        import boss_ai

        # 1) Decay domain burnout on all actors
        actors = list(game.roster.actors.values()) if (game is not None and hasattr(game, "roster")) else []
        by_id = {a.identifier: a for a in actors}
        for a in actors:
            a._domain_rct_active = False
            bo = float(getattr(a, "domain_burnout", 0.0))
            if bo > 0.0:
                a.domain_burnout = max(0.0, bo - dt)

        # 2) Expire dead-owner or timed-out domains
        for oid, dom in list(self.active.items()):
            owner = by_id.get(oid)
            # Reality Marbles experience extra World Counter-Force (世界抑止力) drain!
            decay = 1.25 if dom.spec.domain_type == "reality_marble" else 1.0
            dom.remaining -= dt * decay
            if owner is None or not owner.alive:
                self._collapse_domain(game, dom, f"{dom.spec.domain_id.upper().replace('_', ' ')} 随施法者倒下而消散。")
            elif dom.remaining <= 0.0:
                self._collapse_domain(game, dom, f"{dom.spec.domain_id.upper().replace('_', ' ')} 持续时间结束。")

        # 3) Judge active Domain Clash (Tug-of-War + Open vs Closed Barrier Exterior Shatter!)
        if self.clash is not None:
            dom_a = self.active.get(self.clash.domain_a_owner)
            dom_b = self.active.get(self.clash.domain_b_owner)
            if dom_a is None or dom_b is None:
                self.clash = None
            else:
                self.clash.elapsed += dt
                # Refinement & tier drift
                rate = (
                    (dom_a.spec.refinement - dom_b.spec.refinement) * 0.012
                    + (dom_a.spec.tier - dom_b.spec.tier) * 0.14
                )
                # Open Barrier vs Closed Barrier (e.g., Malevolent Shrine slashing Unlimited Void from outside!)
                if dom_a.spec.domain_type == "open_barrier" and dom_b.spec.domain_type == "closed_barrier":
                    dom_b.barrier_hp -= 24.0 * dt
                    rate += 0.045
                elif dom_b.spec.domain_type == "open_barrier" and dom_a.spec.domain_type == "closed_barrier":
                    dom_a.barrier_hp -= 24.0 * dt
                    rate -= 0.045
                self.clash.balance = max(-1.0, min(1.0, self.clash.balance + rate * dt))

                if dom_b.barrier_hp <= 0.0 or self.clash.balance >= 1.0:
                    self._collapse_domain(game, dom_b, f"领域对拼胜负已分！{dom_a.spec.display_name} 击碎了 {dom_b.spec.display_name}！")
                elif dom_a.barrier_hp <= 0.0 or self.clash.balance <= -1.0:
                    self._collapse_domain(game, dom_a, f"领域对拼胜负已分！{dom_b.spec.display_name} 击碎了 {dom_a.spec.display_name}！")

        # 4) Execute Uncontested Sure-Hit Effects (while clashing, sure-hits cancel out!)
        for oid, dom in list(self.active.items()):
            if dom.clashing:
                continue
            dom.tick_accum += dt
            if dom.tick_accum < 0.65:
                continue
            dom.tick_accum = 0.0
            owner = by_id.get(oid)
            if owner is None or not owner.alive:
                continue

            # Environment shredding & Shrine Dust-Fuel accumulation (only when NOT clashing!)
            if dom.spec.sure_hit_effect == "endless_slash" and game is not None:
                hits = scene_destruction.destroy(game, "shred", dom.center, min(dom.spec.radius * 0.55, 14.0), strength=1.35)
                dom.dust_fuel += 22.0 + min(30.0, hits * 0.15)

            # Apply Sure-Hit to all hostile actors inside radius
            for target in actors:
                if target is owner or not target.alive:
                    continue
                if not boss_ai.are_factions_hostile(dom.faction, getattr(target, "faction", "hostile")):
                    continue
                dist = math.hypot(target.anchor[0] - dom.center[0], target.anchor[1] - dom.center[2])
                if dist > dom.spec.radius:
                    continue
                dmg = dom.spec.sure_hit_dps * 0.65
                if dom.spec.sure_hit_effect == "info_overload":
                    # Unlimited Void's damage/rule pressure is authoritative here. Hard control
                    # is granted only once by the explicit 0.01s clash winner above.
                    target.vector_mode = "domain_void"
                    target.vector_control_remaining = max(
                        float(getattr(target, "vector_control_remaining", 0.0)),
                        0.18,
                    )
                elif dom.spec.sure_hit_effect == "ghost_suppression":
                    target.speed = max(0.55, target.speed * 0.96)
                if hasattr(target, "apply_damage"):
                    target.apply_damage(dmg, poise_damage=dmg * 0.5)
                else:
                    target.hp = max(0.0, target.hp - dmg)

            # Canonical Chapter 259: Uncontested Open-Barrier Shrine + full Dust Fuel -> Thermobaric Fuga!
            if (
                dom.spec.sure_hit_effect == "endless_slash"
                and not dom.fuga_detonated
                and dom.dust_fuel >= 100.0
            ):
                dom.fuga_detonated = True
                if game is not None:
                    scene_destruction.queue_wave(game, "erase", dom.center, min(dom.spec.radius * 0.65, 18.0), strength=2.0, speed=30.0)
                for target in actors:
                    if target is owner or not target.alive:
                        continue
                    if not boss_ai.are_factions_hostile(dom.faction, getattr(target, "faction", "hostile")):
                        continue
                    dist = math.hypot(target.anchor[0] - dom.center[0], target.anchor[1] - dom.center[2])
                    if dist <= dom.spec.radius:
                        # Thermobaric Fuga obliterates unadapted Mahoraga & deals huge AoE damage!
                        burst = 360.0 if target.preset == "mahoraga" and "fire" not in target.adaptation_immune else 175.0
                        if hasattr(target, "apply_damage"):
                            target.apply_damage(burst, poise_damage=200.0)
                        else:
                            target.hp = max(0.0, target.hp - burst)
                sound_fx.play("fuga")
                self._emit(game, f"灶·开 (THERMOBARIC FUGA)！{dom.spec.domain_id.upper().replace('_', ' ')} 引爆漫天建筑粉尘产生温压核爆！")

        # Gojo's max-output reverse cursed technique belongs to the authoritative
        # domain duel rules, not the legacy ASCII field ticker.
        if self.active:
            for actor in actors:
                if actor.preset != "gojo_satoru" or not actor.alive:
                    continue
                actor._domain_rct_active = True
                actor.hp = min(
                    actor.max_hp,
                    actor.hp + GOJO_DOMAIN_RCT_PER_SECOND * dt,
                )

    def hud_status(self) -> str:
        """Concise status string for WorldGame HUD."""
        if self.clash is not None:
            da = self.active.get(self.clash.domain_a_owner)
            db = self.active.get(self.clash.domain_b_owner)
            if da and db:
                pct = int((self.clash.balance + 1.0) * 50.0)
                return f"DOMAIN CLASH [{da.spec.domain_id.upper().replace('_', ' ')} {pct}% | {100 - pct}% {db.spec.domain_id.upper().replace('_', ' ')}]"
        if self.active:
            dom = next(iter(self.active.values()))
            fuel = f" FUEL:{min(100, int(dom.dust_fuel))}%" if dom.spec.sure_hit_effect == "endless_slash" else ""
            return f"DOMAIN ACTIVE: {dom.spec.domain_id.upper().replace('_', ' ')} (Lv.{dom.spec.tier} {dom.remaining:.1f}s{fuel})"
        return ""
