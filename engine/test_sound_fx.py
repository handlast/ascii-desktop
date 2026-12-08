import tempfile
from unittest.mock import Mock, patch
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

        driver = Mock(SND_FILENAME=1, SND_ASYNC=2, SND_NODEFAULT=4)
        with patch.object(sound_fx, "_winsound", driver):
            self.assertTrue(bank.play("wheel_klang", cooldown=1.0))
            self.assertFalse(bank.play("wheel_klang", cooldown=1.0))
            path, flags = driver.PlaySound.call_args.args
            self.assertEqual(flags, 7)
            self.assertEqual(Path(path).read_bytes(), bank.get_wav("wheel_klang"))
            bank.close()
            self.assertFalse(Path(path).exists())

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
                t0 = game.elapsed
                game.update(0.04)
                self.assertAlmostEqual(game.elapsed - t0, 0.01)
                game.roster.sync(force=True)
                self.assertEqual(set(game.summary()["duel_fighters"]), {"gojo_satoru", "ryomen_sukuna"})
                game.render()
                self.assertAlmostEqual(game.toggle_slow_motion(), 1.0)
            finally:
                game.close()


if __name__ == "__main__":
    unittest.main()
