import tempfile
import unittest
from pathlib import Path

import sound_fx
import world_game


class SoundAndLaunchPolishTest(unittest.TestCase):
    def test_procedural_sound_bank_synthesizes_valid_wav_clips_and_throttles(self):
        bank = sound_fx.ProceduralSoundBank(enabled=True)
        names = bank.clip_names()
        for expected in ("wheel_klang", "slash", "black_flash", "collapse", "domain", "fuga"):
            self.assertIn(expected, names)
            wav = bank.get_wav(expected)
            self.assertIsNotNone(wav)
            self.assertTrue(wav.startswith(b"RIFF"))
            self.assertIn(b"WAVE", wav[:16])
            self.assertGreater(len(wav), 2000)

        self.assertTrue(bank.play("wheel_klang", cooldown=1.0))
        self.assertFalse(bank.play("wheel_klang", cooldown=1.0))

    def test_bullet_time_slow_motion_and_shinjuku_duel_launch(self):
        with tempfile.TemporaryDirectory(prefix="shinjuku-launch-") as td:
            game = world_game.WorldGame(
                140,
                44,
                backend="raster",
                runtime_dir=Path(td),
                scene_id="shibuya_crossing",
                duel_preset="shinjuku",
            )
            try:
                presets = {a.preset for a in game.roster.actors.values() if a.alive}
                self.assertIn("gojo_satoru", presets)
                self.assertIn("ryomen_sukuna", presets)

                self.assertEqual(game.time_scale, 1.0)
                self.assertAlmostEqual(game.toggle_slow_motion(), 0.25)
                game.render()
                self.assertAlmostEqual(game.toggle_slow_motion(), 1.0)
            finally:
                game.close()


if __name__ == "__main__":
    unittest.main()
