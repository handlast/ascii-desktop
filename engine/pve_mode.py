"""PvE Wave Gauntlet & Player Hero Mode for ASCAI Vector Engine.

Decoupled PvE game-mode controller supporting:
- Playable Hero selection: Gojo Satoru (`gojo_satoru`) OR Ryomen Sukuna (`ryomen_sukuna`)
- Character-specific 1-5 skill bindings (Lapse Blue / Red / Purple / Black Flash / Void
  vs. Dismantle / Cleave / Fuga / Black Flash / Malevolent Shrine)
- 4-Wave Escalating Shibuya Gauntlet:
    Wave 1: Cursed Spirit Swarm (showcases R58 Overwhelming Power-Scale Instant Kill!)
    Wave 2: Merged Beast Agito + Cursed Vanguard
    Wave 3: Colossal Mahoraga (Adaptation Wheel Boss)
    Wave 4: Special Grade Rival Boss (Sukuna if playing Gojo; Gojo if playing Sukuna)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import boss_ai
import shinjuku_duel
import world_runtime


PLAYER_SKILL_SETS: dict[str, dict[str, tuple[str, str]]] = {
    "gojo_satoru": {
        "1": ("lapse_blue", "苍"),
        "2": ("reversal_red", "赫"),
        "3": ("hollow_purple", "虚式·茈"),
        "4": ("black_flash", "黑闪"),
        "5": ("unlimited_void", "无量空处"),
    },
    "ryomen_sukuna": {
        "1": ("dismantle", "解"),
        "2": ("cleave", "捌"),
        "3": ("fuga_flame", "灶·开"),
        "4": ("black_flash", "黑闪"),
        "5": ("malevolent_shrine", "伏魔御厨子"),
    },
}


@dataclass(frozen=True)
class WaveSpec:
    wave_num: int
    title: str
    subtitle: str
    enemies: tuple[tuple[str, float, float, float, float], ...]  # (preset, hp, size, offset_x, offset_z)


def build_gauntlet_waves(player_hero: str) -> list[WaveSpec]:
    rival = "ryomen_sukuna" if player_hero == "gojo_satoru" else "gojo_satoru"
    rival_title = "两面宿傩 · 诅咒之王" if rival == "ryomen_sukuna" else "五条悟 · 现代最强"
    return [
        WaveSpec(
            wave_num=1,
            title="WAVE 1 · 涩谷咒灵群袭",
            subtitle="触发 [R58] 绝对量级碾压秒杀",
            enemies=(
                ("cursed_spirit", 170.0, 0.85, -12.0, -14.0),
                ("cursed_spirit", 170.0, 0.85, 0.0, -18.0),
                ("cursed_spirit", 170.0, 0.85, 12.0, -14.0),
            ),
        ),
        WaveSpec(
            wave_num=2,
            title="WAVE 2 · 嵌合兽·颚吐突袭",
            subtitle="高速回血强敌 · 集中火力爆发",
            enemies=(
                ("merged_beast_agito", 720.0, 1.12, 0.0, -22.0),
                ("cursed_spirit", 220.0, 0.90, -15.0, -18.0),
                ("cursed_spirit", 220.0, 0.90, 15.0, -18.0),
            ),
        ),
        WaveSpec(
            wave_num=3,
            title="WAVE 3 · 八握剑异戒神将·魔虚罗",
            subtitle="切换多属性技能击破法轮适应",
            enemies=(
                ("mahoraga", 1350.0, 1.35, 0.0, -24.0),
            ),
        ),
        WaveSpec(
            wave_num=4,
            title=f"FINAL WAVE · {rival_title}",
            subtitle="特级宿敌决战 · 领域对冲与黑闪博弈",
            enemies=(
                (rival, 1850.0, 1.0, 0.0, -24.0),
            ),
        ),
    ]


class PvEModeController:
    """Manages active PvE session state, wave spawning, scoring, and skill routing."""

    def __init__(self):
        self.active: bool = False
        self.player_hero: str = "gojo_satoru"
        self.player_actor_id: str | None = None
        self.wave_index: int = 0  # 0-based into waves
        self.waves: list[WaveSpec] = []
        self.kills: int = 0
        self.score: int = 0
        self.status: str = "idle"  # idle | fighting | wave_clear | victory | defeat
        self.intermission_timer: float = 0.0
        self._wave_enemy_ids: list[str] = []
        self._counted_dead: set[str] = set()

    def start(self, bridge, hero_preset: str = "gojo_satoru") -> dict:
        if hero_preset not in PLAYER_SKILL_SETS:
            hero_preset = "gojo_satoru"
        self.active = True
        self.player_hero = hero_preset
        self.waves = build_gauntlet_waves(hero_preset)
        self.wave_index = 0
        self.kills = 0
        self.score = 0
        self.status = "fighting"
        self.intermission_timer = 0.0
        self._wave_enemy_ids.clear()
        self._counted_dead.clear()

        game = bridge.game
        # Clear default BvB actors and spawn player hero cleanly at Shibuya center
        for aid in list(game.roster.actors.keys()):
            a = game.roster.actors.pop(aid, None)
            if a is not None and game.rasterizer is not None and getattr(a, "glyph_indexes", None):
                idx = [i for i in a.glyph_indexes if 0 <= i < len(game.rasterizer.active)]
                if idx:
                    game.rasterizer.active[idx] = False

        sp = world_runtime.basic_spawn(
            hero_preset,
            anchor=(0.0, 12.0),
            hp=1950.0,
            faction="player",
            identifier=f"pve-hero-{hero_preset}",
        )
        hero = game.roster._create_dynamic_actor(sp)
        game.roster.actors[hero.identifier] = hero
        hero._player_controlled = True
        hero._last_player_input_at = float(game.elapsed)
        hero.aggro_table = {}
        self.player_actor_id = hero.identifier

        self._spawn_current_wave(bridge)
        game._set_message(f"PvE 闯关开启 · {self.waves[0].title}", 3.5)
        return self.public_state(bridge)

    def stop(self):
        self.active = False
        self.status = "idle"
        self.player_actor_id = None
        self._wave_enemy_ids.clear()
        self._counted_dead.clear()

    def _spawn_current_wave(self, bridge):
        game = bridge.game
        self._wave_enemy_ids.clear()
        spec = self.waves[self.wave_index]
        hero = game.roster.actors.get(self.player_actor_id)
        hx, hz = hero.anchor if hero is not None else (0.0, 10.0)

        for idx, (preset, hp, size, ox, oz) in enumerate(spec.enemies):
            sx = max(-42.0, min(42.0, hx + ox))
            sz = max(-42.0, min(42.0, hz + oz))
            aid = f"pve-w{spec.wave_num}-{idx}-{preset}"
            # Map cursed_spirit to a lightweight fodder preset supported by world_runtime
            spawn_preset = preset if preset in ("gojo_satoru", "ryomen_sukuna", "mahoraga", "merged_beast_agito") else "merged_beast_agito"
            sp = world_runtime.basic_spawn(
                spawn_preset,
                anchor=(sx, sz),
                hp=hp,
                faction="hostile",
                identifier=aid,
            )
            enemy = game.roster._create_dynamic_actor(sp)
            game.roster.actors[enemy.identifier] = enemy
            enemy.size = size
            enemy._player_controlled = False
            if preset == "cursed_spirit":
                # Explicitly tag as low-tier fodder so R58 Overwhelming Kill triggers cleanly!
                enemy._pve_role = "cursed_spirit"
                enemy.power_scale = 0.35
            if hero is not None:
                boss_ai.register_aggro(enemy, hero.identifier, 999.0)
            self._wave_enemy_ids.append(enemy.identifier)

        game.battle_phase = spec.wave_num
        game.battle_phase_label = spec.title
        game._set_message(f"{spec.title} — {spec.subtitle}", 3.5)

    def resolve_skill_key(self, key: str) -> str | None:
        mapping = PLAYER_SKILL_SETS.get(self.player_hero, PLAYER_SKILL_SETS["gojo_satoru"])
        entry = mapping.get(str(key))
        return entry[0] if entry else None

    def step(self, bridge, dt: float):
        if not self.active or self.status in ("victory", "defeat"):
            return
        game = bridge.game
        hero = game.roster.actors.get(self.player_actor_id)
        if hero is None or not hero.alive:
            self.status = "defeat"
            game._set_message("PvE 挑战失败！按 [R] 重新开始闯关", 5.0)
            return

        # Keep player actor strictly player-controlled (never hijacked by idle AI timeout!)
        hero._player_controlled = True
        hero._last_player_input_at = float(game.elapsed)

        # Count newly defeated wave enemies
        alive_enemies = 0
        for eid in self._wave_enemy_ids:
            en = game.roster.actors.get(eid)
            if en is not None and en.alive:
                alive_enemies += 1
            elif eid not in self._counted_dead:
                self._counted_dead.add(eid)
                self.kills += 1
                self.score += 250 * (self.wave_index + 1)

        if self.status == "fighting" and alive_enemies == 0:
            if self.wave_index + 1 >= len(self.waves):
                self.status = "victory"
                self.score += 2000
                game._set_message("PvE 全 4 波制霸！涉谷最高特级认证！", 6.0)
            else:
                self.status = "wave_clear"
                self.intermission_timer = 2.4
                # Reward wave clear with +35% HP RCT recovery & clear burnout
                heal = min(hero.max_hp - hero.hp, hero.max_hp * 0.35)
                hero.hp += heal
                hero.domain_burnout = 0.0
                game._set_message(
                    f"WAVE {self.wave_index + 1} CLEAR! 反转术式回复 +{heal:.0f} HP，下一波来袭...",
                    2.4,
                )
        elif self.status == "wave_clear":
            self.intermission_timer -= dt
            if self.intermission_timer <= 0.0:
                self.wave_index += 1
                self.status = "fighting"
                self._spawn_current_wave(bridge)

    def public_state(self, bridge) -> dict:
        if not self.active:
            return {"active": False, "mode": "bvb"}
        spec = self.waves[min(self.wave_index, len(self.waves) - 1)] if self.waves else None
        alive_enemies = sum(
            1
            for eid in self._wave_enemy_ids
            if (e := bridge.game.roster.actors.get(eid)) is not None and e.alive
        )
        skills_ui = [
            {"key": k, "skill": sk, "label": lbl}
            for k, (sk, lbl) in PLAYER_SKILL_SETS[self.player_hero].items()
        ]
        return {
            "active": True,
            "mode": "pve",
            "hero": self.player_hero,
            "player_actor_id": self.player_actor_id,
            "wave": self.wave_index + 1,
            "total_waves": len(self.waves),
            "wave_title": spec.title if spec else "",
            "wave_subtitle": spec.subtitle if spec else "",
            "enemies_left": alive_enemies,
            "kills": self.kills,
            "score": self.score,
            "status": self.status,
            "skills": skills_ui,
        }
