import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import boss_ai
import domain_engine
import shinjuku_duel
import world_game
import world_runtime


class UniversalDomainEngineTest(unittest.TestCase):
    def test_priority_domain_clash_open_vs_closed_barrier_and_burnout(self):
        with tempfile.TemporaryDirectory(prefix="domain-clash-") as td:
            game = world_game.WorldGame(120, 40, backend="raster", runtime_dir=Path(td), scene_id="shibuya_crossing")
            try:
                game.world.boss.roster_visible = False
                game.world.boss.dead = True
                sp_g = world_runtime.basic_spawn(shinjuku_duel.GOJO_PRESET, anchor=(-7.0, -4.0), hp=1800.0, faction="team_a")
                sp_s = world_runtime.basic_spawn(shinjuku_duel.SUKUNA_PRESET, anchor=(7.0, -4.0), hp=1850.0, faction="team_b")
                gojo = game.roster._create_dynamic_actor(sp_g)
                sukuna = game.roster._create_dynamic_actor(sp_s)
                game.roster._apply_spawn_stats(gojo, sp_g)
                game.roster._apply_spawn_stats(sukuna, sp_s)
                game.roster.actors[gojo.identifier] = gojo
                game.roster.actors[sukuna.identifier] = sukuna

                # Step 1 tick: both domain-capable bosses immediately prioritize Domain Expansion -> Domain Clash!
                events = boss_ai.step_all(game, 0.05)
                self.assertIsNotNone(game.domain_manager.clash, f"Expected immediate Domain Clash, events={events}")
                self.assertIn("DOMAIN CLASH", game.domain_manager.hud_status())
                self.assertTrue(game.domain_manager.hud_bar())
                rows, _ = game.render().out()
                self.assertIn(game.domain_manager.hud_status(), rows[5])
                self.assertIn(game.domain_manager.hud_bar(), rows[6])
                shrine = game.domain_manager.active[sukuna.identifier]
                shrine.dust_fuel = 99.0
                hp = (gojo.hp, sukuna.hp)
                game.domain_manager.update(game, 0.7)
                self.assertEqual((gojo.hp, sukuna.hp), hp)
                self.assertEqual(shrine.dust_fuel, 99.0)
                self.assertFalse(shrine.fuga_detonated)
                balance = game.domain_manager.clash.balance
                game.domain_manager.notify_owner_damaged(game, sukuna.identifier, 42.0)
                self.assertNotEqual(game.domain_manager.clash.balance, balance)

                # Step until Open-Barrier Malevolent Shrine shatters Closed-Barrier Unlimited Void from outside
                for _ in range(160):
                    game.domain_manager.update(game, 0.05)
                    if game.domain_manager.clash is None:
                        break
                self.assertIsNone(game.domain_manager.clash)
                self.assertAlmostEqual(gojo.domain_burnout, 3.5)
                self.assertLess(gojo.hp, hp[0])
            finally:
                game.close()

    def test_ghost_domain_tier_suppression_swallows_lower_tier_reality_marble(self):
        with tempfile.TemporaryDirectory(prefix="ghost-tier-") as td:
            game = world_game.WorldGame(96, 32, backend="raster", runtime_dir=Path(td), scene_id="shibuya_crossing")
            try:
                game.world.boss.roster_visible = False
                game.world.boss.dead = True
                sp_m = world_runtime.basic_spawn("merlin_archmage", anchor=(-6.0, -4.0), faction="team_a")
                sp_g = world_runtime.basic_spawn("mirror_phantom", anchor=(6.0, -4.0), faction="team_b")
                merlin = game.roster._create_dynamic_actor(sp_m)
                ghost = game.roster._create_dynamic_actor(sp_g)
                game.roster._apply_spawn_stats(merlin, sp_m)
                game.roster._apply_spawn_stats(ghost, sp_g)
                game.roster.actors[merlin.identifier] = merlin
                game.roster.actors[ghost.identifier] = ghost

                # Merlin expands Lv.3 Reality Marble (Unlimited Blade Works)
                d1 = game.domain_manager.expand(game, merlin)
                self.assertIsNotNone(d1)
                self.assertEqual(d1.spec.tier, 3)

                # Mirror Phantom expands Lv.5 Ghost Domain -> >=2 tiers higher instantly swallows Lv.3!
                d2 = game.domain_manager.expand(game, ghost)
                self.assertIsNotNone(d2)
                self.assertEqual(d2.spec.tier, 5)
                self.assertNotIn(merlin.identifier, game.domain_manager.active)
                self.assertIn(ghost.identifier, game.domain_manager.active)
                self.assertIsNone(game.domain_manager.clash)
            finally:
                game.close()

    def test_uncontested_shrine_builds_dust_fuel_and_detonates_thermobaric_fuga(self):
        with tempfile.TemporaryDirectory(prefix="shrine-fuga-") as td:
            game = world_game.WorldGame(96, 32, backend="raster", runtime_dir=Path(td), scene_id="shibuya_crossing")
            try:
                maho = game.world.boss
                maho.faction = "team_a"
                maho_hp0 = maho.hp
                sp_s = world_runtime.basic_spawn(shinjuku_duel.SUKUNA_PRESET, anchor=(5.0, -4.0), faction="team_b")
                sukuna = game.roster._create_dynamic_actor(sp_s)
                game.roster._apply_spawn_stats(sukuna, sp_s)
                game.roster.actors[sukuna.identifier] = sukuna

                dom = game.domain_manager.expand(game, sukuna)
                self.assertIsNotNone(dom)
                for _ in range(90):
                    game.domain_manager.update(game, 0.05)
                self.assertTrue(dom.fuga_detonated, "Uncontested Shrine must accumulate dust fuel and detonate Thermobaric Fuga!")
                self.assertLess(maho.hp, maho_hp0 - 300.0)
            finally:
                game.close()

    def test_reality_marble_world_counter_force_decays_faster(self):
        dm = domain_engine.DomainManager()
        owner = SimpleNamespace(identifier="caster", preset="merlin_archmage",
                                anchor=(0.0, 0.0), alive=True, faction="team_a")
        target = SimpleNamespace(identifier="target", preset="thrall", anchor=(2.0, 0.0),
                                 alive=True, faction="team_b", hp=1000.0)
        game = SimpleNamespace(roster=SimpleNamespace(actors={"caster": owner, "target": target}))
        dom = dm.expand(game, owner)
        self.assertEqual(dom.spec.domain_type, "reality_marble")
        remaining = dom.remaining
        dm.update(game, 1.0)
        self.assertAlmostEqual(remaining - dom.remaining, 1.25)
        self.assertAlmostEqual(target.hp, 1000.0 - dom.spec.sure_hit_dps * 0.65)

    def test_shrine_does_not_build_fuel_without_building_damage(self):
        dm = domain_engine.DomainManager()
        owner = SimpleNamespace(identifier="caster", preset="ryomen_sukuna",
                                anchor=(0.0, 0.0), alive=True, faction="team_a")
        game = SimpleNamespace(roster=SimpleNamespace(actors={"caster": owner}))
        dom = dm.expand(game, owner)
        with patch.object(domain_engine.scene_destruction, "destroy", return_value=0) as destroy:
            for _ in range(9):
                dm.update(game, 0.65)
        self.assertTrue(destroy.call_args.kwargs["buildings_only"])
        self.assertFalse(destroy.call_args.kwargs["deform_ground"])
        self.assertEqual(dom.dust_fuel, 0.0)
        self.assertFalse(dom.fuga_detonated)

    def test_equal_domains_use_real_opening_order_at_one_centisecond(self):
        dm = domain_engine.DomainManager()
        a = SimpleNamespace(identifier="a", anchor=(0.0, 0.0), alive=True, faction="team_a")
        b = SimpleNamespace(identifier="b", anchor=(2.0, 0.0), alive=True, faction="team_b")
        game = SimpleNamespace(elapsed=2.0, roster=SimpleNamespace(actors={"a": a, "b": b}))
        spec = domain_engine.BUILTIN_DOMAINS["unlimited_void"]
        dm.expand(game, a, spec)
        game.elapsed += .01
        dm.expand(game, b, spec)
        self.assertAlmostEqual(dm.clash.balance, -.01)



if __name__ == "__main__":
    unittest.main()
