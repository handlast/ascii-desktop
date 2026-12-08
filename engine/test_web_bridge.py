import unittest

import web_bridge


class WebBridgeTest(unittest.TestCase):
    def test_required_state_stream_has_no_ghost_colossus(self):
        bridge = web_bridge.ArenaBridge()
        try:
            for _ in range(12):
                bridge.advance(1 / 60)
            state = bridge.public_state()
            for key in (
                "scene_id",
                "battle_phase",
                "battle_phase_label",
                "time_scale",
                "message",
                "winner",
                "actors",
                "buildings",
                "rigid_blocks",
                "projectiles",
                "black_holes",
                "slash_arcs",
                "domains",
                "shock_rings",
                "impact_flash",
            ):
                self.assertIn(key, state)
            self.assertEqual(
                {actor["preset"] for actor in state["actors"]},
                {"gojo_satoru", "ryomen_sukuna"},
            )
            self.assertFalse(state["audit"]["colossus_present"])
            self.assertFalse(state["audit"]["shrine_hard_control_on_gojo"])
            for actor in state["actors"]:
                self.assertGreater(actor["hp"], 0.0)
                self.assertEqual(len(actor["pos"]), 3)
                self.assertIn(
                    actor["pose"],
                    {
                        "idle",
                        "run",
                        "windup",
                        "combo_0",
                        "combo_1",
                        "combo_2",
                        "dash",
                        "jump",
                        "hit",
                        "stun",
                    },
                )
        finally:
            bridge.close()

    def test_prompt_rule_injects_domain_time_and_black_hole(self):
        bridge = web_bridge.ArenaBridge()
        try:
            clash = bridge.apply_prompt("开启 0.25x 领域对波")
            self.assertTrue(clash["ok"])
            self.assertIn(
                {"type": "set_time_scale", "scale": 0.25},
                clash["rule"]["actions"],
            )
            self.assertIn({"type": "domain_clash"}, clash["rule"]["actions"])
            state = bridge.public_state()
            self.assertEqual(state["time_scale"], 0.25)
            self.assertEqual(
                {domain["id"] for domain in state["domains"]},
                {"unlimited_void", "malevolent_shrine"},
            )

            black_hole = bridge.apply_prompt("召唤黑洞吞噬大楼")
            self.assertIn(
                {
                    "type": "spawn_black_hole",
                    "target": "nearest_building",
                    "radius": 13.0,
                },
                black_hole["rule"]["actions"],
            )
            self.assertTrue(bridge.game.black_holes)
            self.assertTrue(bridge.public_state()["black_holes"])
        finally:
            bridge.close()

    def test_prompt_rule_can_spawn_scale_and_heal(self):
        bridge = web_bridge.ArenaBridge()
        try:
            gojo = bridge._duelist("gojo_satoru")
            gojo.hp = 400.0
            heal = bridge.apply_prompt("给五条悟满血并放无限制茈")
            self.assertEqual(gojo.hp, gojo.max_hp)
            self.assertTrue(
                any(
                    effect.get("skill") == "unlimited_purple"
                    for effect in heal["effects"]
                )
            )
            spawn = bridge.apply_prompt("召唤魔虚罗")
            self.assertTrue(
                any(effect.get("preset") == "mahoraga" and effect.get("ok") for effect in spawn["effects"])
            )
            sukuna = bridge._duelist("ryomen_sukuna")
            scale = bridge.apply_prompt("把宿傩体型放大1.5倍")
            self.assertEqual(sukuna.size, 1.5)
            self.assertTrue(
                any(effect.get("scale") == 1.5 for effect in scale["effects"])
            )
            gravity = bridge.apply_prompt("重力减半")
            self.assertEqual(bridge.game.gravity_scale, 0.5)
            self.assertTrue(
                any(effect.get("scale") == 0.5 for effect in gravity["effects"])
            )
        finally:
            bridge.close()

    def test_scene_reset_and_slowmo_commands(self):
        bridge = web_bridge.ArenaBridge()
        try:
            self.assertEqual(
                bridge.apply_command({"type": "toggle_slowmo"})["time_scale"],
                0.25,
            )
            response = bridge.apply_command(
                {"type": "switch_scene", "scene_id": "shinjuku_ruins"}
            )
            self.assertTrue(response["ok"])
            self.assertEqual(bridge.scene_id, "shinjuku_ruins")
            self.assertEqual(bridge.game.time_scale, 1.0)
            with self.assertRaises(ValueError):
                bridge.apply_command(
                    {"type": "switch_scene", "scene_id": "https://example.com"}
                )
        finally:
            bridge.close()

    def test_player_control_moves_selected_actor_and_casts(self):
        bridge = web_bridge.ArenaBridge()
        try:
            actor = bridge._duelist("gojo_satoru")
            before = actor.anchor
            response = bridge.apply_command(
                {
                    "type": "player_control",
                    "actor_id": actor.identifier,
                    "forward": 1.0,
                    "strafe": 0.0,
                    "active": True,
                }
            )
            self.assertTrue(response["ok"])
            self.assertNotEqual(actor.anchor, before)
            self.assertTrue(actor._player_controlled)
            cast = bridge.apply_command(
                {
                    "type": "player_control",
                    "actor_id": actor.identifier,
                    "skill_key": "1",
                    "active": True,
                }
            )
            self.assertTrue(cast["ok"])
        finally:
            bridge.close()


if __name__ == "__main__":
    unittest.main()
