import tempfile
import unittest
from pathlib import Path

import numpy as np

import scene_destruction
import skill_runtime
import world_game


class SceneDestructionTest(unittest.TestCase):
    def _game(self):
        directory = tempfile.TemporaryDirectory(prefix="scene-destruction-")
        game = world_game.WorldGame(
            96,
            32,
            backend="raster",
            runtime_dir=Path(directory.name),
        )
        self.addCleanup(directory.cleanup)
        self.addCleanup(game.close)
        return game

    @staticmethod
    def _center(game, part):
        index = next(
            index
            for index, glyph in enumerate(game.world.entity.glyphs)
            if glyph.part == part
        )
        return tuple(
            float(value)
            for value in (
                game.rasterizer.positions[index]
                + game.rasterizer.offsets[index]
            )
        )

    def test_black_hole_uproots_bounded_environment_and_update_moves_it(self):
        game = self._game()
        center = self._center(game, "building-wall")
        before = game.rasterizer.offsets.copy()

        game.cast_black_hole(center)
        self.assertTrue(game.debris_chunks)
        self.assertTrue(game.displaced_env_indexes)
        displaced = np.asarray(
            sorted(game.displaced_env_indexes),
            dtype=np.intp,
        )

        scene_destruction.update(game, 0.05)
        moved = np.any(
            game.rasterizer.offsets[displaced] != before[displaced],
            axis=1,
        )
        self.assertTrue(np.any(moved))

    def test_erase_is_bounded_and_game_reset_restores_environment(self):
        game = self._game()
        center = self._center(game, "building-wall")
        count = game.destruct_environment(
            "erase",
            center,
            5.0,
        )

        self.assertGreater(count, 0)
        self.assertTrue(game.erased_env_indexes)
        erased = np.asarray(sorted(game.erased_env_indexes), dtype=np.intp)
        self.assertFalse(np.any(game.rasterizer.active[erased]))

        game.reset()
        self.assertFalse(game.erased_env_indexes)
        self.assertFalse(np.any(game.slash_system.claimed[erased]))
        self.assertTrue(np.all(game.rasterizer.active[erased]))
        self.assertTrue(np.all(game.rasterizer.offsets[erased] == 0.0))

    def test_runtime_restore_reactivates_erased_environment(self):
        game = self._game()
        center = self._center(game, "building-wall")

        self.assertGreater(
            game.destruct_environment("erase", center, 5.0),
            0,
        )
        erased = np.asarray(
            sorted(game.erased_env_indexes),
            dtype=np.intp,
        )
        self.assertGreater(
            skill_runtime.restore_environment(
                game,
                "rewind",
                center,
                5.0,
                duration=0.1,
            ),
            0,
        )
        self.assertTrue(game.rasterizer.active[erased].all())
        skill_runtime.update_fields_and_domains(game, 0.2)
        self.assertFalse(game.restore_waves)
        self.assertFalse(game.rasterizer.offsets[erased].any())


if __name__ == "__main__":
    unittest.main()
